"""Common synthetic acceptance checks for Wellkit 5AD through an installed wheel.

    python -I evaluation/evaluate_rate_curves.py [transformed|duong|comparison|all]

Expected values live in specs/cases/. Cases with source "blind" were derived before the
contract was read and are stored verbatim; the unit and normalization conversions to the
contract are done here. Cases with source "post_contract" were written after reading it.

``transformed`` and ``duong`` run the kernel fits that the comparison runs and repeat
through the public functions every call those can express. ``comparison`` uses the
public wrapper in ``wellkit.decline``. ``all`` adds the checks that need both. A capability that is absent is reported as MISSING and fails the run.
"""

import importlib
import json
import sys
import warnings
from calendar import monthrange
from datetime import date, timedelta
from math import exp, expm1, isclose, isfinite, log, log1p, sqrt
from pathlib import Path
from statistics import median

import wellkit
from wellkit import ExperimentalWarning, WellkitError, decline
from wellkit.production_clock import MonthlyReport

CASE_DIR = Path(__file__).resolve().parents[1] / "specs/cases"
FILES = ("transformed-monthly-rate.json", "duong-rate-fit.json", "rate-curve-comparison.json")
BLIND_COUNT = 73
PARTS = ("transformed", "duong", "comparison")
TAU = 1e-11


class Missing(Exception):
    pass


def require(condition, *message):
    if not condition:
        raise AssertionError(" ".join(str(part) for part in message))


def near(got, expected, rel, abs_tol, label):
    require(isinstance(got, (int, float)) and isfinite(got)
            and isclose(got, expected, rel_tol=rel, abs_tol=abs_tol),
            f"{label}: got {got!r}, expected {expected!r} (rel {rel:g}, abs {abs_tol:g})")


PUBLIC_KEYS = {"b", "b_bounds", "b_grid", "window_start", "window_stop", "start_rule", "weights"}
PUBLIC_CHECKED = []


def check_public(fitted, public, reports, keywords, **passed):
    """Where the public function can express a kernel call, it must give the same curve.

    Selection by age, last_n, recency or base weights and the solver starts exist only in
    the comparison, so those calls are left to the kernel. The public function gives no
    model for a free b that is on a bound or not identified.
    """
    given = {key: value for key, value in keywords.items() if value is not None}
    if set(given) - PUBLIC_KEYS or ("weights" in given and "start_rule" in given):
        return
    if "weights" in given:
        months = [o.month for o in fitted.observations]
        months += [month for month, reason in fitted.exclusions if reason == "zero_weight"]
        given["weights"] = [(month, given["weights"].get(month, 1)) for month in sorted(months)]
    for old, new in (("window_start", "start"), ("window_stop", "stop")):
        if old in given:
            given[new] = given.pop(old)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ExperimentalWarning)
        result = public(reports, **passed, **given)
    PUBLIC_CHECKED.append(public.__name__)
    if getattr(result, "model", None) is None:
        assert "b_bounds" in given, (fitted.model, result)
        return
    for name, value in vars(fitted.model).items():
        other = getattr(result.model, name)
        if isinstance(value, float):
            assert isclose(other, value, rel_tol=1e-9, abs_tol=1e-12), (name, value, other)
        else:
            assert other == value, (name, value, other)


PUBLIC = {"transformed": "fit_monthly_rate_window", "duong": "fit_monthly_rate_duong"}


def with_public(kernel, public):
    def run(reports, *, history_start, cutoff, options, **kwargs):
        fitted = kernel(reports, history_start=history_start, cutoff=cutoff, options=options,
                        **kwargs)
        check_public(fitted, public, reports, kwargs, history_start=history_start,
                     cutoff=cutoff, options=options)
        return fitted
    return run


# ---------------------------------------------------------------- capability lookup

ROUTES = {
    "transformed": ("transformed_rate", None, "fit",
                    ("TransformedRateOptions",)),
    "duong": ("duong_rate_fit", None, "fit", ("DuongRateOptions",)),
    "comparison": ("rate_curve_comparison", "compare_monthly_rate_curves", "compare",
                   ("ArpsRateCandidate", "TransformedRateCandidate", "DuongRateCandidate")),
}


class Api:
    def __init__(self, public_only):
        self.public_only = public_only
        self.routes = {}

    def load(self, part):
        if part in self.routes:
            return self.routes[part]
        module_name, wrapper, function, classes = ROUTES[part]
        entry = None if wrapper is None else getattr(decline, wrapper, None)
        names, route = {}, f"wellkit.decline.{wrapper}"
        holder = decline
        if entry is None:
            if self.public_only and wrapper is not None:
                raise Missing(f"public wrapper wellkit.decline.{wrapper} is absent")
            path = f"wellkit._kernels.decline.{module_name}"
            try:
                holder = importlib.import_module(path)
            except ModuleNotFoundError as error:
                if error.name != path:
                    raise
                raise Missing(f"neither wellkit.decline.{wrapper} nor {path} exists") from None
            entry, route = getattr(holder, function, None), f"{path}.{function}"
            if entry is None:
                raise Missing(f"{path}.{function} is absent")
        for name in classes:
            value = getattr(holder, name, None)
            if value is None:
                raise Missing(f"{name} is absent from {holder.__name__}")
            names[name] = value
        if part in PUBLIC:
            entry = with_public(entry, getattr(decline, PUBLIC[part]))
            route += f" and wellkit.decline.{PUBLIC[part]}"
        self.routes[part] = (entry, names, route)
        return self.routes[part]


# ---------------------------------------------------------------- calendar data

def day(text):
    return date.fromisoformat(text)


def add_months(at, count):
    index = at.year * 12 + at.month - 1 + count
    return date(index // 12, index % 12 + 1, 1)


def report(month, rate=None, *, volume=None, active=None, through=None, released=None):
    end = add_months(month, 1)
    days = (end - month).days
    if rate is not None:
        active = days if active is None else active
        volume = rate * active
    return MonthlyReport(month, through or end, released or end, volume, active)


def reports_from_rows(rows, weights=None, scale=1.0):
    """Blind month rows to releases; a zero-weight month is left unreported."""
    out = []
    for index, row in enumerate(rows):
        if weights is not None and weights[index] == 0:
            continue
        month, state = day(row["month"]), row["state"]
        if state == "missing":
            continue
        if state == "closed":
            out.append(report(month, volume=0.0, active=0))
        else:
            out.append(report(month, row["rate"] * scale))
    return out


def reports_from_series(series):
    """[month, rate] or [month, rate, {"active":, "volume":, "through":, "released":}]."""
    out = []
    for item in series:
        month, rate = day(item[0]), item[1]
        extra = dict(item[2]) if len(item) > 2 else {}
        for key in ("through", "released"):
            if key in extra:
                extra[key] = day(extra[key])
        out.append(report(month, rate, **extra))
    return out


def history_start_of(rows):
    first = rows[0]
    month = day(first["month"])
    return month - timedelta(days=round(first["age"] - monthrange(month.year, month.month)[1] / 2))


def age_of(month, history_start):
    return (month - history_start).days + monthrange(month.year, month.month)[1] / 2


def sample_of(reports, history_start, cutoff):
    """(month, age, rate) of the eligible months, latest release on or before cutoff."""
    latest = {}
    for item in reports:
        if item.available_on <= cutoff and history_start <= item.month < cutoff:
            if item.month not in latest or item.available_on > latest[item.month].available_on:
                latest[item.month] = item
    out = []
    for month in sorted(latest):
        item = latest[month]
        if (item.through == add_months(month, 1) and item.volume and item.active_days
                and item.volume > 0):
            out.append((month, age_of(month, history_start), item.volume / item.active_days))
    return out


def normalized(factors):
    total = sum(factors)
    return [value * len(factors) / total for value in factors]


# ---------------------------------------------------------------- independent curves and criteria

def arps(t, q0, d, b):
    if b == 0:
        return q0 * exp(-d * t)
    return q0 * exp(-log1p(b * d * t) / b)


def duong(u, anchor_age, q_anchor, a, m):
    exponent = a / (1 - m) * (u**(1 - m) - anchor_age**(1 - m))
    return q_anchor * exp(-m * log(u / anchor_age) + exponent)


def z_of(rate, reference, b):
    ratio = log(rate) - log(reference)
    return ratio if b == 0 else -expm1(-b * ratio) / b


def loss(residual, scale):
    if scale is None:
        return residual * residual
    return 2 * scale * scale * (sqrt(1 + (residual / scale)**2) - 1)


def transformed_objective(predicted, observed, weights, reference, b, scale):
    return sum(w * loss(z_of(p, reference, b) - z_of(q, reference, b), scale)
               for p, q, w in zip(predicted, observed, weights))


def rate_objective(predicted, observed, weights, scale=None):
    return sum(w * loss(p - q, scale) for p, q, w in zip(predicted, observed, weights))


def margin(objective, observed, weights, scale=None):
    zero = sum(w * loss(q, scale) for q, w in zip(observed, weights))
    return sqrt(TAU) * objective + 10 * TAU * zero


def side_present(active_bounds, parameter, side):
    words = {"q0": ("q0", "rate"), "D": ("decline",), "q_anchor": ("q_anchor",)}[parameter]
    return any(any(word in name for word in words) and where == side
               for name, where in active_bounds)


# ---------------------------------------------------------------- transformed fits

def transformed_options(api, spec, bounds, scale):
    _, names, _ = api.load("transformed")
    return names["TransformedRateOptions"](
        rate_bounds_bbl_day=tuple(bounds["q0"]), decline_bounds_per_day=tuple(bounds["D"]),
        method=spec.get("method", "ordinary"), transform_scale=scale,
        loss_scale_bbl_day=spec.get("loss_scale_bbl_day"))


def contract_scale(spec, inputs, reference, b):
    """Blind robust scales are on ln q or on q^-b; z residuals equal those times r^b/b."""
    if "f_scale_ln" in inputs:
        return inputs["f_scale_ln"]
    if "f_scale" in inputs:
        return inputs["f_scale"] * reference**b / b
    return spec.get("transform_scale")


def check_transformed_curve(model, expected, sample, weights, history_start, scale, label,
                            objective_abs=1e-12, strict_reference=True):
    """The returned curve must attain the declared optimum; return its predictions."""
    observed = [row[2] for row in sample]
    reference = median(observed)
    b = expected["b"]
    require(model.b == b, label, "model b", model.b, "expected", b)
    require(model.anchor == history_start, label, "model anchor", model.anchor)
    predicted = [arps(t, model.q0_bbl_day, model.decline_per_day, model.b) for _, t, _ in sample]
    target = [arps(t, expected["q0"], expected["D"], b) for _, t, _ in sample]
    value = transformed_objective(predicted, observed, weights, reference, b, scale)
    best = transformed_objective(target, observed, weights, reference, b, scale)
    tolerance = 1e-6 * best + objective_abs * len(sample)
    require(value <= best + tolerance, label, f"F={value!r} above optimum {best!r}")
    if strict_reference:
        require(value >= best - tolerance, label,
                f"F={value!r} below the reference {best!r}: reference or criterion wrong")
    # F - F* <= 1e-6 F* allows about 1e-3 of the residual scale in the fitted line.
    rtol = 2e-6 + 5e-3 * sqrt(best / len(sample))
    for got, want, (month, _, _) in zip(predicted, target, sample):
        near(got, want, rtol, 1e-12, f"{label} curve at {month}")
    return predicted


def check_fit_record(result, sample, weights, scale, loss_scale, label):
    """Reported fields must follow from the returned model (consistency, not evidence)."""
    observed = [row[2] for row in sample]
    reference = median(observed)
    model = result.model
    near(result.reference_rate_bbl_day, reference, 1e-12, 0, f"{label} reference rate")
    require([o.month for o in result.observations] == [row[0] for row in sample],
            label, "retained months", [str(o.month) for o in result.observations])
    predicted = []
    for item, (month, age, rate), weight in zip(result.observations, sample, weights):
        value = arps(age, model.q0_bbl_day, model.decline_per_day, model.b)
        predicted.append(value)
        near(item.age_days, age, 0, 1e-9, f"{label} age {month}")
        near(item.observed_rate_bbl_day, rate, 1e-12, 0, f"{label} rate {month}")
        near(item.effective_weight, weight, 1e-12, 0, f"{label} weight {month}")
        near(item.predicted_rate_bbl_day, value, 1e-9, 1e-300, f"{label} prediction {month}")
        near(item.transformed_residual, z_of(value, reference, model.b)
             - z_of(rate, reference, model.b), 1e-6, 1e-9, f"{label} residual (predicted-observed)")
    total = sum(weights)
    scale_rate = max(observed)
    near(result.transformed_objective,
         transformed_objective(predicted, observed, weights, reference, model.b, scale),
         1e-6, 1e-15, f"{label} transformed_objective")
    near(result.objective_bbl_day2, rate_objective(predicted, observed, weights, loss_scale),
         1e-8, 1e-16 * scale_rate**2, f"{label} objective_bbl_day2")
    near(result.weighted_rmse_bbl_day,
         sqrt(sum(w * (p - q)**2 for p, q, w in zip(predicted, observed, weights)) / total),
         1e-8, 1e-8 * scale_rate, f"{label} weighted_rmse")
    near(result.weighted_mean_error_bbl_day,
         sum(w * (p - q) for p, q, w in zip(predicted, observed, weights)) / total,
         1e-7, 1e-8 * scale_rate, f"{label} weighted_mean_error (predicted-observed)")


def training_setup(case, check):
    """Releases, history start, cutoff, factor list aligned with the sample, and fit options."""
    inputs = case["blind"]["inputs"] if case.get("blind") else check
    rows_key = check.get("rows", "rows") if case.get("blind") else "rows"
    keywords = dict(check.get("fit_args", {}))
    for key in ("window_start",):
        if key in keywords:
            keywords[key] = day(keywords[key])
    if "series" in check:
        reports = reports_from_series(check["series"])
        history_start = day(check["history_start"])
        cutoff = day(check["cutoff"])
        factors = None
    else:
        rows = inputs[rows_key]
        raw = inputs.get("weights")
        factors = raw if isinstance(raw, list) else None
        reports = reports_from_rows(rows, factors)
        history_start = history_start_of(rows)
        cutoff = add_months(day(rows[-1]["month"]), 1)
    sample = sample_of(reports, history_start, cutoff)
    if "first_month" in check:
        sample = [row for row in sample if row[0] >= day(check["first_month"])]
    if factors is not None and len(set(factors)) > 1:
        by_month = {day(row["month"]): value for row, value in zip(inputs[rows_key], factors)}
        keywords["weights"] = {row[0]: by_month[row[0]] for row in sample}
        weights = normalized([by_month[row[0]] for row in sample])
    elif "half_life_months" in keywords:
        last = sample[-1][0]
        weights = normalized([
            0.5**(((last.year - m.year) * 12 + last.month - m.month) / keywords["half_life_months"])
            for m, _, _ in sample])
    else:
        weights = [1.0] * len(sample)
    return inputs, reports, history_start, cutoff, sample, weights, keywords


def run_transformed(api, case, check):
    fit = api.load("transformed")[0]
    try:
        inputs, reports, start, cutoff, sample, weights, keywords = training_setup(case, check)
    except WellkitError as error:  # a report that cannot exist cannot reach a fit
        require(error.code in check.get("error", ()), "report rejected", error.code, str(error))
        return
    bounds = check.get("bounds") or inputs.get("bounds") or {"q0": [1e-3, 1e6], "D": [0.0, 0.1]}
    b = check.get("b", inputs.get("b"))
    observed = [row[2] for row in sample]
    scale = contract_scale(check, inputs, median(observed), b) if observed else None
    if scale is not None:
        check = dict(check, method="soft_l1",
                     loss_scale_bbl_day=check.get("loss_scale_bbl_day", 50.0))
    options = transformed_options(api, check, bounds, scale)

    def call():
        return fit(reports, history_start=start, cutoff=cutoff, options=options, b=b, **keywords)

    if "error" in check:
        expect_error(call, check["error"])
        return
    result = call()
    expected = case["blind"]["expected"] if case.get("blind") else None
    for key in check.get("expected_path", []):
        expected = expected[key]
    if "params" in check:
        expected = check["params"]
    elif expected is not None:
        expected = expected.get("params", expected)
    predicted = check_transformed_curve(result.model, expected, sample, weights, start, scale,
                                        "fit", check.get("objective_abs", 1e-12))
    check_fit_record(result, sample, weights, scale, options.loss_scale_bbl_day, "fit")
    require(result.b_on_grid_edge is None and result.b_identified is None, "fixed b grid flags")
    trial = next((t for t in result.trials if t.b == b), None)
    if trial is not None:
        require(trial.optimality_gap <= trial.gap_tolerance, "certificate not met")
    diagnostics = set()
    for item in result.trials:
        diagnostics.update(item.diagnostics)
    for name in check.get("diagnostics", []):
        require(name in diagnostics, "missing diagnostic", name, "got", sorted(diagnostics))
    for name in check.get("no_diagnostics", []):
        require(name not in diagnostics, "unexpected diagnostic", name)
    for parameter, side in check.get("active_bounds", []):
        require(trial is not None and side_present(trial.active_bounds, parameter, side),
                "missing bound contact", parameter, side,
                None if trial is None else trial.active_bounds)
    listed = {(month.isoformat(), reason) for month, reason in result.exclusions}
    for month, reason in check.get("exclusions", []):
        require((month, reason) in listed, "exclusion not listed", month, reason, sorted(listed))
    if "window_start" in check:
        require(result.window_start == day(check["window_start"]), "window_start", result.window_start)
    if "expected_weights" in check:
        for item, want in zip(result.observations, normalized(check["expected_weights"]), strict=True):
            near(item.effective_weight, want, 1e-10, 0, "recency weight")
    if check.get("error_shown_above") is not None:
        require(result.objective_bbl_day2 >= check["error_shown_above"],
                "bbl/d error of the transformed optimum", result.objective_bbl_day2)
    if "closer_than_ordinary" in check:
        ordinary = fit(reports, history_start=start, cutoff=cutoff,
                       options=transformed_options(api, {}, bounds, None), b=b, **keywords)
        clean = check["closer_than_ordinary"]

        def distance(model):
            return sum((arps(t, model.q0_bbl_day, model.decline_per_day, model.b)
                        / arps(t, clean["q0"], clean["D"], clean["b"]) - 1)**2
                       for _, t, _ in sample)

        require(distance(result.model) < 0.25 * distance(ordinary.model),
                "soft-L1 is not closer to the clean curve than ordinary")
    return predicted


def grid_rows(case, check):
    if "rows_expected" in check:
        return check["rows_expected"]
    return [row["params"] for row in case["blind"]["expected"]["rows"]]


def run_grid(api, case, check):
    fit = api.load("transformed")[0]
    inputs, reports, start, cutoff, sample, weights, keywords = training_setup(case, check)
    bounds = check.get("bounds") or inputs.get("bounds") or {"q0": [1e-3, 1e6], "D": [0.0, 0.1]}
    grid = tuple(float(v) for v in check.get("b_grid", inputs.get("b_grid")))
    options = transformed_options(api, check, bounds, check.get("transform_scale"))

    def call(series, opts):
        return fit(series, history_start=start, cutoff=cutoff, options=opts, b_grid=grid, **keywords)

    if "error" in check:
        error = expect_error(lambda: call(reports, options), check["error"])
        if "statuses" in check:
            statuses = [(t["b"], t["status"]) for t in error.context["trials"]]
            require(statuses == [(float(b), s) for b, s in check["statuses"]],
                    "trial statuses", statuses)
        return
    result = call(reports, options)
    observed = [row[2] for row in sample]
    require([t.b for t in result.trials] == list(grid), "every grid value needs a trial")
    selectable = {}
    for trial, params in zip(result.trials, grid_rows(case, check)):
        if params is None:
            require("vanishing_curve" in trial.diagnostics, f"b={trial.b} must be vanishing_curve")
            require(not trial.tied, f"b={trial.b} vanishing trial marked tied")
            continue
        predicted = check_transformed_curve(trial.model, params, sample, weights, start,
                                            options.transform_scale,
                                            f"trial b={trial.b}", strict_reference=True)
        target = [arps(t, params["q0"], params["D"], params["b"]) for _, t, _ in sample]
        selectable[trial.b] = rate_objective(target, observed, weights)
        near(trial.objective_bbl_day2, rate_objective(predicted, observed, weights), 1e-8,
             1e-16 * max(observed)**2, f"trial b={trial.b} J")
    best = min(selectable.values())
    tied = [b for b, value in selectable.items()
            if value <= best + margin(best, observed, weights)]
    chosen = check.get("chosen_b", tied[0])
    require(chosen == tied[0], "fixture inconsistent: declared b differs from the J rule")
    require(result.model.b == chosen, "chosen b", result.model.b, "expected", chosen)
    require([t.b for t in result.trials if t.tied] == tied, "tied trials",
            [t.b for t in result.trials if t.tied], "expected", tied)
    require(result.b_identified is (len(tied) == 1), "b_identified", result.b_identified)
    require(result.b_on_grid_edge is (chosen in (grid[0], grid[-1])), "b_on_grid_edge")
    if "rate_unit_factor_for_rescaled_run" in inputs:
        factor = inputs["rate_unit_factor_for_rescaled_run"]
        scaled = [MonthlyReport(r.month, r.through, r.available_on, r.volume * factor, r.active_days)
                  for r in reports]
        other = call(scaled, transformed_options(
            api, check, {"q0": [v * factor for v in bounds["q0"]], "D": bounds["D"]}, None))
        require(other.model.b == chosen, "chosen b changes with the rate unit", other.model.b)
        near(other.model.q0_bbl_day, result.model.q0_bbl_day * factor, 1e-4, 0, "rescaled q0")


def expect_error(call, codes):
    try:
        call()
    except WellkitError as error:
        require(error.code in codes, "error code", error.code, "expected one of", codes)
        return error
    raise AssertionError(f"expected an error with code in {codes}, got a result")


# ---------------------------------------------------------------- Duong fits

def fit_start(spec):
    values = dict(spec)
    if "initial" in values:
        values["initial"] = tuple(values["initial"])
    return decline.FitStart(**values)


def duong_options(api, spec):
    _, names, _ = api.load("duong")
    values = dict(spec)
    values["origin"], values["anchor"] = day(values["origin"]), day(values["anchor"])
    for key in ("rate_bounds_bbl_day", "a_bounds", "m_bounds"):
        values[key] = tuple(values[key])
    return names["DuongRateOptions"](**values)


def duong_curve(model, sample, history_start):
    shift = (history_start - model.origin).days
    anchor_age = (model.anchor - model.origin).days
    return [duong(t + shift, anchor_age, model.q_anchor_bbl_day, model.a, model.m)
            for _, t, _ in sample]


def run_duong(api, case, check):
    fit = api.load("duong")[0]
    reports = reports_from_series(check["series"])
    start, cutoff = day(check["history_start"]), day(check["cutoff"])
    keywords = {}
    sample = sample_of(reports, start, cutoff)
    if "weights" in check:
        keywords["weights"] = {row[0]: w for row, w in zip(sample, check["weights"], strict=True)}
    weights = normalized(check.get("weights", [1.0] * len(sample))) if sample else []
    options = duong_options(api, check["options"])
    keywords.update(check.get("fit_args", {}))
    if "primary" in check:
        keywords["primary"] = fit_start(check["primary"])

    def call():
        return fit(reports, history_start=start, cutoff=cutoff, options=options, **keywords)

    if "error" in check:
        expect_error(call, check["error"])
        return
    try:
        result = call()
    except WellkitError as error:
        require(error.code == "fit_failed", f"fit raised {error.code}: {error}")
        if check.get("may_fail"):
            return
        require("primary" not in check and noisy(
            check["reference"]["objective"], [row[2] for row in sample], weights, options.loss_scale_bbl_day),
            f"fit_failed on noise-free data or a declared start: {error}")
        return TOLERATED
    require_contacts(result.attempts[-1] if check.get("active_bounds") else None, check)
    model = result.model
    require(model.origin == options.origin and model.anchor == options.anchor,
            "origin/anchor not the declared ones", model.origin, model.anchor)
    for name, value in (("rate_bounds_bbl_day", model.q_anchor_bbl_day),
                        ("a_bounds", model.a), ("m_bounds", model.m)):
        low, high = getattr(options, name)
        require(low * (1 - 1e-9) <= value <= high * (1 + 1e-9), name, "violated", value)
    observed = [row[2] for row in sample]
    predicted = duong_curve(model, sample, start)
    scale = options.loss_scale_bbl_day
    value = rate_objective(predicted, observed, weights, scale)
    best = check["reference"]["objective"]
    slack = margin(best, observed, weights, scale) + check.get("objective_abs", 0.0)
    require(value <= best + max(slack, 1e-6 * best), f"J={value!r} worse than reference {best!r}")
    require(value >= best - max(slack, 1e-5 * best) - 1e-9,
            f"J={value!r} below the reference {best!r}: reference is not optimal")
    for got, want, row in zip(predicted, check["reference"]["predicted"], sample, strict=True):
        near(got, want, check.get("prediction_rtol", 5e-3), 0, f"curve at {row[0]}")
    if "params" in check:
        for name, want in check["params"].items():
            near(getattr(model, name), want, 1e-4, 0, name)
    require([o.month for o in result.observations] == [row[0] for row in sample], "retained months")
    near(result.objective_bbl_day2, value, 1e-7, 1e-12, "objective_bbl_day2")
    total = sum(weights)
    near(result.weighted_rmse_bbl_day,
         sqrt(sum(w * (p - q)**2 for p, q, w in zip(predicted, observed, weights)) / total),
         1e-7, 1e-7, "weighted_rmse")
    near(result.weighted_mean_error_bbl_day,
         sum(w * (p - q) for p, q, w in zip(predicted, observed, weights)) / total,
         1e-6, 1e-7, "weighted_mean_error (predicted-observed)")


# ---------------------------------------------------------------- comparison

def rate_time_options(spec, bounds):
    return decline.RateTimeOptions(
        rate_bounds_bbl_day=tuple(bounds["q0"]), decline_bounds_per_day=tuple(bounds["D"]),
        method=spec.get("method", "ordinary"), loss_scale_bbl_day=spec.get("loss_scale_bbl_day"),
        max_nfev=spec.get("max_nfev", 500))


def pinned_bounds(q0, d):
    return {"q0": [q0 * (1 - 1e-9), q0 * (1 + 1e-9)],
            "D": [d * (1 - 1e-9), d * (1 + 1e-9)] if d > 0 else [0.0, 1e-12]}


def candidate(api, spec):
    names = api.load("comparison")[1]
    kind, label = spec["type"], spec["label"]
    if kind == "raw":
        if "pinned" in spec:
            p = spec["pinned"]
            return names["ArpsRateCandidate"](
                label=label, options=rate_time_options(spec, pinned_bounds(p["q0"], p["D"])),
                b=p["b"])
        keywords = {"b_bounds": tuple(spec["b_bounds"])} if "b_bounds" in spec else {"b": spec["b"]}
        bounds = spec.get("bounds", {"q0": [1e-3, 1e6], "D": [0.0, 0.1]})
        if "primary" in spec:
            keywords["primary"] = fit_start(spec["primary"])
        if "alternatives" in spec:
            keywords["alternatives"] = tuple(fit_start(item) for item in spec["alternatives"])
        return names["ArpsRateCandidate"](
            label=label, options=rate_time_options(spec, bounds), **keywords)
    if kind == "transformed":
        bounds = spec.get("bounds", {"q0": [1e-3, 1e6], "D": [0.0, 0.1]})
        _, transformed_names, _ = api.load("transformed")
        options = transformed_names["TransformedRateOptions"](
            rate_bounds_bbl_day=tuple(bounds["q0"]), decline_bounds_per_day=tuple(bounds["D"]),
            method=spec.get("method", "ordinary"), transform_scale=spec.get("transform_scale"),
            loss_scale_bbl_day=spec.get("loss_scale_bbl_day"))
        keywords = ({"b_grid": tuple(spec["b_grid"])} if "b_grid" in spec else {"b": spec["b"]})
        return names["TransformedRateCandidate"](label=label, options=options, **keywords)
    values = dict(spec["options"])
    values["origin"], values["anchor"] = day(values["origin"]), day(values["anchor"])
    for key in ("rate_bounds_bbl_day", "a_bounds", "m_bounds"):
        values[key] = tuple(values[key])
    _, duong_names, _ = api.load("duong")
    return names["DuongRateCandidate"](label=label, options=duong_names["DuongRateOptions"](**values))


def compare_window(args):
    out = dict(args)
    if "window_start" in out:
        out["window_start"] = day(out["window_start"])
    for key in ("weights", "refit_weights"):
        if key in out:
            out[key] = {day(month): value for month, value in out[key].items()}
    return out


def comparison_data(case, check):
    """Releases and the three month boundaries of a comparison check."""
    if "series" in check:
        reports = reports_from_series(check["series"])
        return reports, day(check["history_start"]), day(check["holdout_start"]), day(check["cutoff"])
    inputs = case["blind"]["inputs"]
    train = inputs[check.get("train", "train")]
    reserved = inputs.get(check.get("reserved", "reserved"), [])
    holdout = add_months(day(train[-1]["month"]), 1)
    cutoff = add_months(holdout, max(len(reserved), 1))
    return (reports_from_rows(train) + reports_from_rows(reserved), history_start_of(train),
            holdout, cutoff)


def call_compare(api, reports, start, holdout, cutoff, candidates, *, include_refit=False, **kw):
    compare = api.load("comparison")[0]
    result = compare(reports, history_start=start, holdout_start=holdout, cutoff=cutoff,
                     candidates=tuple(candidates), include_refit=include_refit, **kw)
    for outcome in result.outcomes:
        listed = getattr(outcome, "lower_objective_labels", None)
        require(isinstance(listed, tuple), outcome.label, "lower_objective_labels tuple is missing")
        if outcome.fit is None or outcome.method.startswith("transformed"):
            require(listed == (), outcome.label, "lower_objective_labels must be empty", listed)
    return result


def outcome_predictions(outcome):
    return dict(outcome.evaluation.predicted_rates_bbl_day)


def run_rank(api, case, check):
    reports, start, holdout, cutoff = comparison_data(case, check)
    candidates = [candidate(api, spec) for spec in check["candidates"]]
    result = call_compare(api, reports, start, holdout, cutoff, candidates,
                          **compare_window(check.get("args", {})))
    want = check["expected"]
    labels = [spec["label"] for spec in check["candidates"]]
    require([o.label for o in result.outcomes] == labels, "outcomes are not in input order",
            [o.label for o in result.outcomes])
    require(result.order_status == want["order_status"], "order_status", result.order_status)
    for outcome in result.outcomes:
        if outcome.label in want.get("refit_present", ()):
            require(outcome.refit is not None and outcome.refit_failure is None,
                    outcome.label, "refit missing after a failed ranked fit", outcome.refit_failure)
    require(result.required_months == 3, "required_months", result.required_months)
    require(result.scored_months == len(want["scored"]), "scored_months", result.scored_months)
    rows = {row.month.isoformat(): row for row in result.evaluation_months}
    require(sorted(rows) == [add_months(holdout, i).isoformat() for i in range(
        (cutoff.year - holdout.year) * 12 + cutoff.month - holdout.month)],
        "evaluation_months must list every reserved month")
    require([m for m in sorted(rows) if rows[m].scored] == sorted(want["scored"]),
            "scored months", [m for m in sorted(rows) if rows[m].scored], "expected", want["scored"])
    for month, reason in want.get("exclusions", {}).items():
        require(rows[month].exclusion == reason, month, "exclusion", rows[month].exclusion,
                "expected", reason)
    for month, value in want.get("observed", {}).items():
        near(rows[month].observed_rate_bbl_day, value, 1e-12, 1e-12, f"observed {month}")
    families = {"exponential", "harmonic", "hyperbolic", "duong"}
    if "not_requested" in want:
        require(set(result.families_not_requested) == set(want["not_requested"]),
                "families_not_requested", result.families_not_requested)
    else:
        require(set(result.families_not_requested) <= families, "families_not_requested")
    for spec, outcome in zip(check["candidates"], result.outcomes):
        label = spec["label"]
        failure = want.get("failures", {}).get(label)
        if failure:
            require(outcome.status == ("failed" if failure[0] == "fit" else outcome.status),
                    label, "status", outcome.status)
            require(outcome.failure is not None and outcome.failure.stage == failure[0]
                    and outcome.failure.code == failure[1], label, "failure", outcome.failure)
            require(outcome.evaluation is None and outcome.rank is None, label,
                    "a failed curve has no metrics or rank")
            require((outcome.fit is None) == (failure[0] == "fit"), label, "fit retention")
            continue
        require(outcome.status == "fitted" and outcome.failure is None, label, outcome.status,
                outcome.failure)
        if spec["type"] == "raw":
            require(outcome.method == "raw_" + spec.get("method", "ordinary"), label, "method",
                    outcome.method)
            b = spec["pinned"]["b"] if "pinned" in spec else spec.get("b")
            family = {0: "exponential", 1: "harmonic"}.get(b, "hyperbolic")
            require(outcome.family == family, label, "family", outcome.family)
        rank = want["ranks"].get(label)
        require(outcome.rank == rank, label, "rank", outcome.rank, "expected", rank)
        if rank is not None:
            shared = sum(1 for value in want["ranks"].values() if value == rank) > 1
            require(outcome.tied is shared, label, "tied", outcome.tied)
        predictions = outcome.evaluation
        require(predictions is not None, label, "evaluation missing")
        got = outcome_predictions(outcome)
        require(sorted(d.isoformat() for d in got) == sorted(want["scored"]), label,
                "predictions must cover exactly the scored months")
        if want["order_status"] == "insufficient_evaluation_months":
            require(predictions.rmse_bbl_day is None and predictions.mae_bbl_day is None
                    and predictions.mean_error_bbl_day is None, label,
                    "aggregate metrics must be None below three scored months")
        else:
            for name in ("rmse_bbl_day", "mae_bbl_day", "mean_error_bbl_day"):
                near(getattr(predictions, name), want["metrics"][label][name],
                     check.get("metric_rtol", 1e-6), check.get("metric_atol", 1e-5),
                     f"{label} {name}")
    reverse = call_compare(api, reports, start, holdout, cutoff, candidates[::-1],
                           **compare_window(check.get("args", {})))
    require({o.label: (o.status, o.rank, o.tied) for o in reverse.outcomes}
            == {o.label: (o.status, o.rank, o.tied) for o in result.outcomes},
            "candidate order changed a status, rank or tie")


TOLERATED = "noisy data: coded fit_failed (amendment A8 allows one per part)"


def noisy(best, observed, weights, scale):
    return best > 1e-8 * rate_objective([0.0] * len(observed), observed, weights, scale)


def require_contacts(attempt, check):
    for parameter, side in check.get("active_bounds", []):
        require(side_present(attempt.active_bounds, parameter, side), "missing bound contact",
                parameter, side, attempt.active_bounds)


def run_raw(api, case, check):
    """Raw fit through the comparison; three unreported reserved months give predictions only."""
    inputs = case["blind"]["inputs"] if case.get("blind") else check
    if "series" in check:
        reports = reports_from_series(check["series"])
        start, holdout = day(check["history_start"]), day(check["holdout_start"])
        factors = None
    else:
        rows = inputs["rows"]
        factors = inputs.get("weights")
        reports = reports_from_rows(rows, factors)
        start = history_start_of(rows)
        holdout = add_months(day(rows[-1]["month"]), 1)
    cutoff = add_months(holdout, 3)
    sample = sample_of(reports, start, holdout)
    weights, args = [1.0] * len(sample), {}
    if factors is not None and len(set(f for f in factors if f)) > 1:
        by_month = {day(row["month"]): value for row, value in zip(inputs["rows"], factors)}
        args["weights"] = {row[0]: by_month[row[0]] for row in sample}
        weights = normalized([by_month[row[0]] for row in sample])
    bounds = check.get("bounds") or inputs.get("bounds")
    spec = dict(check.get("fit", {}), type="raw", bounds=bounds)
    if "b_bounds" not in spec:
        spec["b"] = check.get("b", inputs.get("b"))
    if "b" in bounds:
        spec["b_bounds"] = bounds["b"]
        spec.pop("b", None)
    if inputs.get("loss") == "soft_l1":
        spec.update(method="soft_l1", loss_scale_bbl_day=inputs["f_scale_bbl_day"])
    pair = [candidate(api, dict(spec, label=name)) for name in ("first", "second")]
    result = call_compare(api, reports, start, holdout, cutoff, pair, **args)
    require(result.order_status == "insufficient_evaluation_months" and result.scored_months == 0,
            "three unreported months", result.order_status, result.scored_months)
    outcome = result.outcomes[0]
    expected = check.get("params") or case["blind"]["expected"]["params"]
    scale = spec.get("loss_scale_bbl_day")
    observed = [row[2] for row in sample]
    if outcome.status == "failed":
        require(outcome.failure.code == "fit_failed", "raw fit failed", outcome.failure.code,
                outcome.failure.message)
        if check.get("may_fail"):
            return
        target = [arps(t, expected["q0"], expected["D"], expected["b"]) for _, t, _ in sample]
        require(noisy(rate_objective(target, observed, weights, scale), observed, weights, scale),
                "raw fit failed on noise-free data", outcome.failure.message)
        return TOLERATED
    model = outcome.fit.model
    predicted = [arps(t, model.q0_bbl_day, model.decline_per_day, model.b) for _, t, _ in sample]
    target = [arps(t, expected["q0"], expected["D"], expected["b"]) for _, t, _ in sample]
    value = rate_objective(predicted, observed, weights, scale)
    best = rate_objective(target, observed, weights, scale)
    tolerance = case["blind"]["tolerance"] if case.get("blind") else {}
    slack = max(margin(best, observed, weights, scale), tolerance.get("obj_rtol", 1e-5) * best,
                tolerance.get("obj_atol", check.get("obj_atol", 0.0)))
    require(value <= best + slack, f"J={value!r} worse than the reference {best!r}")
    require(value >= best - slack - 1e-9, f"J={value!r} below the reference {best!r}")
    total = sum(weights)
    near(outcome.training_weighted_rmse_bbl_day,
         sqrt(sum(w * (p - q)**2 for p, q, w in zip(predicted, observed, weights)) / total),
         1e-7, 1e-7, "training weighted rmse")
    require_contacts(outcome.fit.attempts[-1] if check.get("active_bounds") else None, check)


def labelled_window(api, check, reverse=False):
    reports, start, holdout, cutoff = comparison_data(None, check)
    candidates = [candidate(api, spec) for spec in check["candidates"]]
    result = call_compare(api, reports, start, holdout, cutoff,
                          candidates[::-1] if reverse else candidates)
    require(all(o.status == "fitted" and o.fit is not None for o in result.outcomes),
            "every candidate must stay fitted", [(o.label, o.failure) for o in result.outcomes])
    return result


def run_labels(api, case, check):
    result = labelled_window(api, check)
    want = check["expected_labels"]
    got = {o.label: list(o.lower_objective_labels) for o in result.outcomes}
    require(got == want, "lower_objective_labels", got, "expected", want)
    backwards = labelled_window(api, check, reverse=True)
    order = [o.label for o in backwards.outcomes]
    require({o.label: list(o.lower_objective_labels) for o in backwards.outcomes}
            == {label: sorted(names, key=order.index) for label, names in want.items()},
            "labels must follow input order and not depend on it otherwise")
    if "records" not in check:
        return
    require(result.order_status == "ordered", "order_status", result.order_status)
    for outcome in result.outcomes:
        record, label = check["records"][outcome.label], outcome.label
        model = outcome.fit.model
        near(outcome.fit.objective_bbl_day2, record["J"], 1e-6, 0, f"{label} J")
        near(model.q0_bbl_day, record["q0"], 1e-4, 0, f"{label} q0")
        near(model.decline_per_day, record["D"], 1e-4, 0, f"{label} D")
        near(model.b, record["b"], 1e-4, 0, f"{label} b")
        near(outcome.evaluation.rmse_bbl_day, record["rmse"], 1e-4, 0, f"{label} rmse")
        require((outcome.rank, outcome.tied) == (record["rank"], record["tied"]), label,
                "rank and tie", outcome.rank, outcome.tied)
        require(len(outcome.fit.attempts) == 1 and outcome.fit.attempts[0].success, label,
                "exactly one successful attempt", len(outcome.fit.attempts))
        near(outcome.fit.attempts[0].improvement_tolerance_bbl_day2, record["M"], 1e-4, 0,
             f"{label} M(J)")


def run_default_probe(api, case, check):
    reports, start, holdout, cutoff = comparison_data(None, check)
    candidates = [candidate(api, spec) for spec in check["candidates"]]
    default, second = call_compare(api, reports, start, holdout, cutoff, candidates).outcomes
    require(second.fit is not None, "the second start must be fitted", second.failure)
    near(second.fit.objective_bbl_day2, check["second_objective"], 1e-6, 0, "second J")
    if default.fit is None:
        require(default.failure.code == "fit_failed", "default", default.failure)
        return
    gap = default.fit.objective_bbl_day2 - second.fit.objective_bbl_day2
    tolerance = default.fit.attempts[-1].improvement_tolerance_bbl_day2
    require(default.lower_objective_labels == (("second",) if gap > tolerance else ()),
            "default", "labels", default.lower_objective_labels, "gap", gap)


def leak_variants(case, check):
    base, start, holdout, cutoff = comparison_data(case, check)
    if "series" in check:
        perturbed = [reports_from_series(series) for series in check["perturbations"]]
    else:
        inputs = case["blind"]["inputs"]
        rows = inputs["reserved_perturbed"]
        cutoff = add_months(holdout, max(len(rows), len(inputs["reserved"])))
        perturbed = [reports_from_rows(inputs["train"]) + reports_from_rows(rows)]
    return base, perturbed, start, holdout, cutoff


def training_view(result):
    return (result.training_months, result.training_weights,
            tuple((o.label, o.status, o.fit, o.training_weighted_rmse_bbl_day,
                   o.training_weighted_mean_error_bbl_day,
                   None if o.fit is not None else o.failure) for o in result.outcomes))


def run_leak(api, case, check):
    base, variants, start, holdout, cutoff = leak_variants(case, check)
    candidates = [candidate(api, spec) for spec in check["candidates"]]
    args = compare_window(check.get("args", {}))
    reference = call_compare(api, base, start, holdout, cutoff, candidates,
                             include_refit=True, **args)
    require(all(o.status == "fitted" for o in reference.outcomes), "a candidate failed",
            [(o.label, o.failure) for o in reference.outcomes if o.failure])
    require(all(o.refit is not None and o.refit != o.fit for o in reference.outcomes),
            "refit must exist and use the reserved months")
    plain = call_compare(api, base, start, holdout, cutoff, candidates, **args)
    require(training_view(plain) == training_view(reference)
            and [(o.rank, o.evaluation) for o in plain.outcomes]
            == [(o.rank, o.evaluation) for o in reference.outcomes],
            "include_refit changes the ranked result")
    for number, series in enumerate(variants):
        other = call_compare(api, series, start, holdout, cutoff, candidates,
                             include_refit=True, **args)
        require(training_view(other) == training_view(reference),
                f"perturbation {number}: reserved information reached a ranked fit")
        require([o.evaluation for o in other.outcomes] != [o.evaluation for o in reference.outcomes]
                or other.evaluation_months != reference.evaluation_months
                or [o.refit for o in other.outcomes] != [o.refit for o in reference.outcomes],
                f"perturbation {number} has no visible effect: not a valid control")
    if "after_cutoff" in check:
        later = reports_from_series(check["after_cutoff"])
        other = call_compare(api, base + later, start, holdout, cutoff, candidates,
                             include_refit=True, **args)
        require(other == reference, "data after the cutoff changed the comparison")
    if "control_released_at_holdout" in check:
        seen = reports_from_series(check["control_released_at_holdout"])
        other = call_compare(api, seen, start, holdout, cutoff, candidates,
                             include_refit=True, **args)
        for before, after in zip(reference.outcomes, other.outcomes):
            require(before.fit != after.fit, before.label,
                    "a restatement released on holdout_start must change the fit")


def run_release(api, case, check):
    inputs = case["blind"]["inputs"]

    def releases(key):
        out = []
        for item in inputs[key]:
            month = day(item["month"])
            out.append(MonthlyReport(month, add_months(month, 1), day(item["released"]),
                                     item["volume"], item["days"]))
        return out

    start = day(inputs["training_months"][0])
    holdout = day(inputs["training_release_inclusive"])
    cutoff = day(inputs["final_cutoff_release_inclusive"])
    candidates = [candidate(api, spec) for spec in check["candidates"]]
    args = compare_window(check["args"])
    first = call_compare(api, releases("reports"), start, holdout, cutoff, candidates,
                         include_refit=True, **args)
    second = call_compare(api, releases("reports_with_later_releases"), start, holdout, cutoff,
                          candidates, include_refit=True, **args)
    require(first == second, "releases after the cutoffs changed the comparison")
    require(first.scored_months == 4, "scored months", first.scored_months)
    require(first.training_months[0] == day("2024-02-01"), "latest peak window",
            first.training_months)
    for outcome in first.outcomes:
        require(outcome.evaluation is not None, outcome.label, "not evaluated", outcome.failure)
        if outcome.label in check.get("rmse", {}):
            near(outcome.evaluation.rmse_bbl_day, check["rmse"][outcome.label], 1e-6, 0,
                 f"{outcome.label} reserved rmse")


def run_raises(api, case, check):
    reports, start, holdout, cutoff = comparison_data(case, check)
    candidates = [candidate(api, spec) for spec in check["candidates"]]
    args = compare_window(check["args"])
    include_refit = args.pop("include_refit", False)
    expect_error(lambda: call_compare(api, reports, start, holdout, cutoff, candidates,
                                      include_refit=include_refit, **args), check["error"])


RUNNERS = {"transformed_fit": run_transformed, "grid": run_grid, "duong_fit": run_duong,
           "rank": run_rank, "raw_fit": run_raw, "leak": run_leak, "release": run_release,
           "raises": run_raises, "labels": run_labels, "default_probe": run_default_probe}


def load_cases():
    cases = []
    for name in FILES:
        data = json.loads((CASE_DIR / name).read_text(encoding="utf-8"))
        cases.extend(data["cases"])
    identifiers = [case["id"] for case in cases]
    require(len(set(identifiers)) == len(identifiers), "duplicate case ids")
    blind = [case for case in cases if case["source"] == "blind"]
    require(len(blind) == BLIND_COUNT, "blind mapping must cover", BLIND_COUNT, "got", len(blind))
    for case in cases:
        if case["mapping"] == "does_not_apply":
            require(not case["checks"] and case["reason"], case["id"], "needs a reason only")
            if case["kind"] == "invariant":
                require(case.get("carried_by") in identifiers, case["id"], "invariant dropped")
        else:
            require(case["checks"], case["id"], "has no check")
    return cases


def main(argv):
    choice = argv[0] if argv else "all"
    if choice not in PARTS + ("all",):
        raise SystemExit(f"usage: evaluate_rate_curves.py [{'|'.join(PARTS + ('all',))}]")
    location = Path(wellkit.__file__).resolve()
    require("site-packages" in location.parts, f"expected an installed wheel, got {location}")
    api = Api(public_only=choice == "all")
    counts = {"PASS": 0, "FAIL": 0, "MISSING": 0}
    other_part = 0
    tolerated = {}
    cases = load_cases()
    for case in cases:
        for number, check in enumerate(case["checks"]):
            if choice != "all" and check["part"] != choice:
                other_part += 1
                continue
            label = f"{case['id']}#{number} [{check['part']}:{check['type']}]"
            try:
                if check["type"] in ("rank", "raw_fit", "leak", "release", "raises", "labels", "default_probe"):
                    api.load("comparison")
                note = RUNNERS[check["type"]](api, case, check)
                status, detail = "PASS", ""
                if note is TOLERATED:
                    tolerated.setdefault(check["part"], []).append(case["id"])
                if isinstance(note, str):
                    print(f"NOTE {label}: {note}")
            except Missing as error:
                status, detail = "MISSING", str(error)
            except Exception as error:  # every failure is reported; none is skipped
                status, detail = "FAIL", f"{type(error).__name__}: {error}"
            counts[status] += 1
            if status != "PASS":
                print(f"{status} {label}: {detail[:400]}")
            elif "-v" in argv:
                print(f"PASS {label}")
    for part, names in tolerated.items():
        if len(names) > 1:
            counts["FAIL"] += 1
            print(f"FAIL {part}: {len(names)} noisy fits ended in fit_failed: {', '.join(names)}")
    for part, (_, _, route) in api.routes.items():
        print(f"route {part}: {route}")
    not_applicable = sum(case["mapping"] == "does_not_apply" for case in cases)
    print(f"{choice}: {counts['PASS']} passed, {counts['FAIL']} failed, {counts['MISSING']} missing; "
          f"{other_part} checks belong to other parts; {not_applicable} blind cases do not apply.")
    if counts["FAIL"] or counts["MISSING"] or not counts["PASS"]:
        return 1
    print(f"{len(PUBLIC_CHECKED)} calls repeated through the public functions")
    print(f"PASS: 5AD {choice} expectations through {location.parent}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
