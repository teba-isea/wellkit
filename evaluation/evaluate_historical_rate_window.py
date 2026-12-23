"""Compare 5AC with calendar arithmetic, a profiled SSE, and a leakage control."""

from datetime import date, timedelta
from dataclasses import replace
from math import exp, fsum, hypot, isclose
from pathlib import Path
import json
import sys
import warnings

from wellkit import ExperimentalWarning, WellkitError, decline, production_clock as clock, statistical_decline
# The selection, weighting and solver-start rules below are those of the kernel that the
# reserved-month comparison runs; check_public repeats through the public function every
# call that it can express.
from wellkit._kernels.decline.historical_rate_window import fit as history_fit


CASE = json.loads((Path(__file__).resolve().parents[1] /
                   "specs/cases/historical-rate-window.json").read_text())
START = date.fromisoformat(CASE["history_start"])
CUTOFF = date.fromisoformat(CASE["cutoff"])
MODEL = CASE["model"]
AGES = CASE["midpoint_ages_days"]
HALF_LIFE = CASE["half_life_months"]
TOL = CASE["relative_tolerance"]
BOUNDS = dict(rate_bounds_bbl_day=(1, 400), decline_bounds_per_day=(0, .03))


def month(i):
    return CUTOFF if i == 13 else date(2024, i, 1)


def reports(*, noise=False):
    rows = []
    for i, (midpoint, active) in enumerate(zip(AGES, CASE["active_days"], strict=True), 1):
        if i == 3:
            continue
        q0, decline_per_day, b = MODEL.values()
        rate = q0 * (1 + b * decline_per_day * midpoint)**(-1/b)
        rate = CASE["fixed_rates_bbl_day"].get(str(i), rate)
        if noise:
            rate += {4: 12, 9: 27}.get(i, 0)
        rows.append(clock.MonthlyReport(month(i), month(i + 1), month(i + 1),
                                        rate * (10 if active is None else active), active))
    return tuple(rows)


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


def kernel_and_public(source, *, history_start, cutoff, options, **kwargs):
    fitted = history_fit(source, history_start=history_start, cutoff=cutoff, options=options,
                         **kwargs)
    check_public(fitted, decline.fit_monthly_rate_window, source, kwargs,
                 history_start=history_start, cutoff=cutoff, options=options)
    return fitted


def explicit_weights():
    return {month(i): {2: 2, CASE["zero_weight_month"]: 0}.get(i, 1)
            for i in (1, 2, 4, 7, 8, 9, 11, 12)}


def legacy_snapshot():
    """Print full records for exact same-interpreter comparison across wheels."""
    source = reports()
    print(clock.prepare_monthly_history(source, start=START, cutoff=CUTOFF))
    complete = tuple(row for row in source if row.volume and row.active_days)
    observations = tuple(decline.MonthlyVolume(row.month, row.volume) for row in complete)
    for model in (decline.Exponential(), decline.WeightedExponential(half_life_months=3)):
        print(decline.fit_monthly(observations, model))
    points = tuple(decline.RatePoint(row.month, row.volume / row.active_days) for row in complete)
    for options in (decline.RateTimeOptions(**BOUNDS),
                    decline.RateTimeOptions(**BOUNDS, method="soft_l1", loss_scale_bbl_day=4)):
        print(decline.fit_rate_time(points, options, origin=START, start=START, stop=CUTOFF, b=.4))
    print(statistical_decline.fit_monthly(source, start=START, cutoff=CUTOFF,
                                         clock="calendar", time_unit="day"))


def fit(source=None, **kwargs):
    options = kwargs.pop("options", decline.RateTimeOptions(**BOUNDS))
    if "b_bounds" not in kwargs:
        kwargs.setdefault("b", .4)
    return kernel_and_public(reports() if source is None else source, history_start=START,
                             cutoff=CUTOFF, options=options, **kwargs)


def check_window():
    fitted = fit(start_rule="latest_peak", weights=explicit_weights(),
                 base_weight="exposure", half_life_months=HALF_LIFE)
    peak = month(CASE["peak_month"])
    assert (fitted.history_start, fitted.cutoff) == (START, CUTOFF)
    assert (fitted.window_start, fitted.window_stop, fitted.proposed_start) == (peak, CUTOFF, peak)
    assert fitted.exclusions == tuple((month(i), why) for i, why in CASE["exclusions"])
    assert tuple(row.month for row in fitted.observations) == tuple(map(month, CASE["included_months"]))
    assert tuple(row.age_days for row in fitted.observations) == tuple(
        AGES[i - 1] for i in CASE["included_months"])
    raw = CASE["exposure_and_explicit_raw_weights"]
    for row, weight in zip(fitted.observations, raw, strict=True):
        assert isclose(row.effective_weight, len(raw) * weight / fsum(raw), rel_tol=1e-13)
    for name, expected in MODEL.items():
        assert isclose(getattr(fitted.model, name), expected, rel_tol=TOL)
    assert fitted.model.anchor == START
    assert fitted.objective_bbl_day2 < 1e-12
    free = fit(b_bounds=(0, 1), start_rule="latest_peak")
    assert isclose(free.model.b, MODEL["b"], rel_tol=TOL)
    assert fit(age_window_days=(45.5, 340)) == fit(window_start=month(2), window_stop=month(12))
    tail = fit(last_n=4, weights=explicit_weights())
    assert tuple(row.month for row in tail.observations) == tuple(map(month, (8, 9, 11, 12)))
    assert (tail.window_start, tail.window_stop) == (month(8), CUTOFF)
    assert (month(7), "zero_weight") in tail.exclusions
    assert (month(4), "before_last_n") in tail.exclusions


def check_leakage():
    source = reports()
    weights = explicit_weights()
    kwargs = dict(start_rule="latest_peak", half_life_months=HALF_LIFE)
    original = fit(source, weights=weights, **kwargs)
    revised = clock.MonthlyReport(month(8), month(9), CUTOFF + timedelta(days=1), 4000, 20)
    next_month = date(2025, 2, 1)
    future = clock.MonthlyReport(CUTOFF, next_month, next_month, 15000, 30)
    assert fit(iter((*source, revised, future)),
               weights={**weights, CUTOFF: float("nan")}, **kwargs) == original
    leaked = fit((*source, replace(revised, available_on=CUTOFF)), weights=weights, **kwargs)
    assert leaked.proposed_start == month(8)
    assert leaked.observations != original.observations and leaked.model != original.model


def check_objective():
    source = reports(noise=True)
    weights = explicit_weights()
    kwargs = dict(b=0, weights=weights, base_weight="volume", half_life_months=HALF_LIFE)
    result = fit(source, **kwargs)
    ids = (1, *CASE["included_months"])
    measured = {row.month: row for row in source}
    inputs = [measured[month(i)] for i in ids]
    ages = [AGES[i - 1] for i in ids]
    rates = [row.volume / row.active_days for row in inputs]
    raw = [row.volume * weights[row.month] * 2**((i - 12)/HALF_LIFE)
           for i, row in zip(ids, inputs, strict=True)]
    effective = [len(raw) * w / fsum(raw) for w in raw]

    # Profile q0 analytically for each D, then minimize the resulting scalar SSE
    # by ternary interval reduction. This oracle never calls either SciPy solver.
    def profile(d):
        x = [exp(-d*t) for t in ages]
        q0 = fsum(w*y*a for w, y, a in zip(effective, rates, x, strict=True))
        q0 /= fsum(w*a*a for w, a in zip(effective, x, strict=True))
        q0 = min(400, max(1, q0))
        return fsum(w*(q0*a-y)**2 for w, a, y in zip(effective, x, rates, strict=True)), q0

    low, high = 0., .03
    for _ in range(100):
        left, right = (2*low+high)/3, (low+2*high)/3
        if profile(left)[0] <= profile(right)[0]:
            high = right
        else:
            low = left
    d = (low + high)/2
    objective, q0 = profile(d)
    assert isclose(result.model.q0_bbl_day, q0, rel_tol=TOL)
    assert isclose(result.model.decline_per_day, d, rel_tol=TOL)
    assert isclose(result.objective_bbl_day2, objective, rel_tol=1e-10)

    s = 4
    robust = fit(source, options=decline.RateTimeOptions(
        **BOUNDS, method="soft_l1", loss_scale_bbl_day=s), **kwargs)
    q0, d = robust.model.q0_bbl_day, robust.model.decline_per_day
    x = [exp(-d*t) for t in ages]
    residuals = [q0*a-y for a, y in zip(x, rates, strict=True)]
    objective = fsum(w * 2*s*(hypot(s, r)-s) for w, r in zip(effective, residuals, strict=True))
    assert isclose(robust.objective_bbl_day2, objective, rel_tol=1e-12)
    score = [w*r*s/hypot(s, r)*a for w, r, a in zip(effective, residuals, x, strict=True)]
    assert abs(fsum(score)) < 2e-6
    assert abs(fsum(t*v for t, v in zip(ages, score, strict=True))) < 2e-4
    assert robust.model != result.model


def rejection(code, **kwargs):
    try:
        fit(**kwargs)
    except WellkitError as error:
        assert error.code == code, (code, error)
        return error.to_dict().get("context", {})
    raise AssertionError(f"expected {code}")


def check_rejections_and_attempts():
    insufficient = rejection("insufficient_data", last_n=2)
    assert insufficient["required"] == 3 and insufficient["retained"] == 2
    rejection("insufficient_data", last_n=20)
    rejection("invalid_window", window_start=month(2), age_window_days=(0, 100))
    rejection("invalid_window", last_n=True)
    for value in (-1, float("inf"), float("nan"), True):
        rejection("invalid_weights", weights={**explicit_weights(), month(2): value})
    weights = explicit_weights()
    del weights[month(11)]
    rejection("invalid_weights", weights=weights)
    rejection("invalid_weights", weights={**explicit_weights(), month(3): 1})
    rejection("invalid_weights", half_life_months=0)
    rejection("numeric_range", half_life_months=1e-300)
    rejection("invalid_options", options=statistical_decline.FitOptions())
    rejection("invalid_options", options=decline.RateTimeOptions(
        **BOUNDS, method="ransac", ransac=decline.RansacControls(seed=2, trials=3, threshold_bbl_day=4)))

    poor = decline.FitStart(initial=(250, .015), max_nfev=1)
    diagnostics = rejection("fit_failed", primary=poor, start_rule="latest_peak")
    (failure,) = diagnostics["attempts"]
    assert failure["status"] == 0 and failure["evaluations"] == 1 and not failure["success"]
    assert failure["objective_bbl_day2"] > 0 and failure["message"]
    recovered = fit(start_rule="latest_peak", primary=poor, alternatives=(
        decline.FitStart(method="dogbox", initial=(220, .01), max_nfev=1),
        decline.FitStart(method="dogbox", initial=(170, .003)),
        poor,
    ))
    assert [a.method for a in recovered.attempts] == ["trf", "dogbox", "dogbox"]
    assert [a.success for a in recovered.attempts] == [False, False, True]
    winner = recovered.attempts[-1]
    assert winner.initial == (170, .003)
    assert winner.initial_objective_bbl_day2 > winner.objective_bbl_day2 == recovered.objective_bbl_day2
    bounded = fit(start_rule="latest_peak", options=decline.RateTimeOptions(
        rate_bounds_bbl_day=(1, 160), decline_bounds_per_day=(0, .03)))
    assert ("q0_bbl_day", "upper") in bounded.attempts[-1].active_bounds
    assert isclose(bounded.model.q0_bbl_day, 160, rel_tol=1e-10)


def late_fit(years, rates, *, unit=1, prior=300, loss_scale=None, rate_bounds=(1, 20000),
             decline_bounds=(0, .02), **selection):
    edges = [date(2025 - years + i//12, i%12 + 1, 1) for i in range(12*years + 1)]
    rates = (prior,) * (len(edges) - 1 - len(rates)) + tuple(rates)
    history = tuple(clock.MonthlyReport(a, z, z, q * unit * (z-a).days, (z-a).days)
                    for a, z, q in zip(edges[:-1], edges[1:], rates, strict=True))
    options = decline.RateTimeOptions(
        rate_bounds_bbl_day=tuple(v * unit for v in rate_bounds),
        decline_bounds_per_day=decline_bounds, method="ordinary" if loss_scale is None else "soft_l1",
        loss_scale_bbl_day=None if loss_scale is None else loss_scale * unit,
    )
    return kernel_and_public(history, history_start=edges[0], cutoff=edges[-1],
                             options=options, b=0, **selection)


def check_late_windows():
    # Review D1 reproduction: the window begins in July of the last year.
    # Compare with a feasible constant witness, independently of SciPy.
    cases = (
        (10, (900, 700, 540, 420, 320, 250), dict(last_n=6)),
        (15, (900, 740, 610, 500, 420, 350), dict(last_n=6)),
        (15, (400, 410, 395, 405, 400, 150), dict(last_n=6)),
        (20, (200, 198, 100), dict(last_n=3)),
        (10, (1500, 1000, 700, 450, 300), dict(start_rule="latest_peak", prior=100)),
        (10, (900, 700, 540, 420, 320, 250), dict(last_n=6, loss_scale=10)),
    )
    for years, rates, kwargs in cases:
        fitter = late_fit(years, rates, **kwargs)
        assert len(fitter.attempts) == 1 and fitter.attempts[0].method == "trf"
        assert len(fitter.observations) == len(rates)
        mid = fsum(rates) / len(rates)
        s = kwargs.get("loss_scale")
        witness = (fsum((mid-y)**2 for y in rates) if s is None else
                   fsum(2*s*(hypot(s, mid-y)-s) for y in rates))
        assert fitter.objective_bbl_day2 < witness, (years, rates, fitter.objective_bbl_day2, witness)
        assert fitter.model.anchor == date(2025 - years, 1, 1)


def check_plateau_and_controls():
    declining = (900, 700, 540, 420, 320, 250)
    for unit in (.01, 1, 100):
        for scale in (None, 10):
            bad = decline.FitStart(initial=(900 * unit, .015))
            sh = dict(last_n=6, unit=unit, loss_scale=scale, primary=bad)
            try:
                late_fit(10, declining, **sh)
            except WellkitError as error:
                assert error.code == "fit_failed"
                (stalled,) = error.context["attempts"]
                assert not stalled["success"] and stalled["status"] == 1
                assert stalled["evaluations"] == 1 and "lower-decline" in stalled["message"]
            else:
                raise AssertionError("accepted a vanishing explicit start")
            good = decline.FitStart(method="dogbox", initial=(20000 * unit, .002))
            fitted = late_fit(10, declining, alternatives=(good,), **sh)
            failed, winner = fitted.attempts
            assert not failed.success and winner.success and winner.method == "dogbox"
            assert fitted.objective_bbl_day2 < failed.objective_bbl_day2

    # A first-step stop is valid when already at a true optimum.
    flat = late_fit(10, (120, 120, 120), last_n=3,
                    primary=decline.FitStart(method="dogbox", initial=(120, 0)))
    assert flat.objective_bbl_day2 == 0 and flat.attempts[0].evaluations == 1
    noisy = late_fit(10, (100, 250, 100), last_n=3)
    # Check the same noisy optimum exactly at the boundary. TRF may stop
    # within objective tolerance while its iterate is still interior.
    noisy_boundary = late_fit(10, (100, 250, 100), last_n=3,
                             primary=decline.FitStart(method="dogbox", initial=(150, 0)))
    assert noisy_boundary.attempts[0].evaluations == 1
    assert ("decline_per_day", "lower") in noisy_boundary.attempts[0].active_bounds
    increasing = late_fit(10, (100, 150, 200), last_n=3)
    for fit, expected in ((noisy, 15000), (noisy_boundary, 15000), (increasing, 5000)):
        assert isclose(fit.objective_bbl_day2, expected, rel_tol=1e-7)
    assert ("decline_per_day", "lower") in increasing.attempts[0].active_bounds

    # All predictions are practically zero, but the rate is at its upper
    # bound and decline at its positive lower bound. Every feasible curve
    # predicts even less, so this is a genuine constrained optimum.
    limited = late_fit(10, declining, last_n=6, decline_bounds=(.015, .02),
                       primary=decline.FitStart(method="dogbox", initial=(20000, .015)))
    assert limited.attempts[0].success and limited.attempts[0].evaluations == 1
    assert limited.model.q0_bbl_day == 20000 and limited.model.decline_per_day == .015

    # Converting exact synthetic rates to measured volumes and scaling them
    # again can give all six residuals the same sign at roundoff scale.
    anchor = date(2000, 1, 1)
    edges = [date(2009, month, 1) for month in range(7, 13)] + [date(2010, 1, 1)]
    reports = []
    for month, end in zip(edges[:-1], edges[1:], strict=True):
        length = (end - month).days
        age = (month - anchor).days + length / 2
        reports.append(clock.MonthlyReport(month, end, end, 10 * exp(-.005 * age) * length, length))
    near_exact = kernel_and_public(
        reports, history_start=anchor, cutoff=edges[-1], last_n=6, b=0,
        primary=decline.FitStart(initial=(10, .005)),
        options=decline.RateTimeOptions(rate_bounds_bbl_day=(1, 20), decline_bounds_per_day=(0, .02)),
    )
    assert near_exact.attempts[0].evaluations == 1
    for row in near_exact.observations:
        assert isclose(row.predicted_rate_bbl_day, row.observed_rate_bbl_day, rel_tol=5e-14)

    empty = rejection("insufficient_data", age_window_days=(0, 1))
    assert empty["window_start"] is empty["window_stop"] is None
    assert empty["age_window_days"] == [0, 1]


def review_fit(rates, *, year=2024, cap=20000, scale=None, free=False, **kwargs):
    edges = [date(year + i//12, i%12 + 1, 1) for i in range(len(rates)+1)]
    reports = [clock.MonthlyReport(a, z, z, q*(z-a).days, (z-a).days)
               for a, z, q in zip(edges[:-1], edges[1:], rates, strict=True) if q is not None]
    options = decline.RateTimeOptions(
        rate_bounds_bbl_day=(1, cap), decline_bounds_per_day=(0, .02),
        method="ordinary" if scale is None else "soft_l1", loss_scale_bbl_day=scale)
    return kernel_and_public(
        reports, history_start=edges[0], cutoff=edges[-1], options=options,
        b=None if free else 0, b_bounds=(0, 1) if free else None, **kwargs)


def check_bounded_optima():
    # Every feasible prediction is <= cap. The constant cap attains the lower bound.
    for rates, cap in (([900]*3, 900), ([900]*3, 899),
                       ([1000, 1010, 1005, 1015, 1008, 1012], 1000),
                       ([900, 700, 540, 420, 320, 250], 200)):
        fit = review_fit(rates, cap=cap)
        assert abs(fit.objective_bbl_day2 - sum((q-cap)**2 for q in rates)) < 1e-4


def check_bound_reporting():
    bounded = review_fit([100, 250, 100], cap=150)
    assert set(bounded.attempts[0].active_bounds) == {
        ("q0_bbl_day", "upper"), ("decline_per_day", "lower")}
    assert not review_fit([900, 700, 540, 420]).attempts[0].active_bounds


def check_gap():
    fit = review_fit([900] + [None]*48 + [700, 540, 420], year=2000,
                     primary=decline.FitStart(initial=(5000, .005)),
                     alternatives=(decline.FitStart(method="dogbox"),))
    assert [a.success for a in fit.attempts] == [False, True]
    assert fit.objective_bbl_day2 < 37000


def check_sparse_weights():
    rates = [900]*114 + [900, 700, 540, 420, 320, 250]
    for first, initial in ((1, (900, .00837211663700695)), (1e-12, (20000, .01))):
        weights = {date(2015+i//12, i%12+1, 1): first if i == 0 else int(i >= 114)
                   for i in range(120)}
        try:
            review_fit(rates, year=2015, weights=weights, primary=decline.FitStart(initial=initial))
        except WellkitError as error:
            assert error.code == "fit_failed"
            assert error.context["attempts"][0]["objective_bbl_day2"] > 1900000
        else:
            raise AssertionError("accepted a stalled sparse-weight start")


def check_dogbox_stalls():
    import numpy as np

    for n, scale, witness_d in ((60, None, .001794), (360, 5, .00035532)):
        edges = [date(2000+i//12, i%12+1, 1) for i in range(n+1)]
        ages = [(a-edges[0]).days + (z-a).days/2 for a, z in zip(edges, edges[1:])]
        noise = np.random.default_rng(1).standard_normal(n)
        rates = [8000 * (.2 if i < n-24 else exp(-.008*(age-(edges[-25]-edges[0]).days)))
                 * exp(.05*noise[i]) for i, age in enumerate(ages)]
        errors = [20000*exp(-witness_d*t)-q for t, q in zip(ages[-24:], rates[-24:])]
        witness = sum(r*r if scale is None else 2*scale*(hypot(scale, r)-scale) for r in errors)
        fit = review_fit(rates, year=2000, last_n=24, scale=scale, free=True,
                         primary=decline.FitStart(method="dogbox"), alternatives=(decline.FitStart(),))
        assert [a.success for a in fit.attempts] == [False, True]
        assert fit.objective_bbl_day2 <= witness < .95*fit.attempts[0].objective_bbl_day2


if __name__ == "__main__":
    if "--legacy-only" in sys.argv[1:]:
        legacy_snapshot()
    else:
        for check in (check_window, check_leakage, check_objective, check_rejections_and_attempts,
                      check_late_windows, check_plateau_and_controls,
                      check_bounded_optima, check_bound_reporting, check_gap, check_sparse_weights, check_dogbox_stalls):
            check()
            print(f"{check.__name__} passed")
        repeated = len(PUBLIC_CHECKED)
        assert repeated, "no call was repeated through the public function"
        print(f"{repeated} calls repeated through the public function")
