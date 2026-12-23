"""Stable monthly and interval rate fits: printed values, weights, windows and the JSON route.

The published problems are curve-fitting, regression and laboratory data, not well data.
They are used because their curves are Arps curves with printed or certified answers.
"""

import json
import warnings
from datetime import date, timedelta
from math import exp, fsum, hypot, log
from pathlib import Path

import numpy as np
import pytest
from scipy.optimize import least_squares

import wellkit
from wellkit import ExperimentalWarning, WellkitError, decline, production
from wellkit._kernels.decline import historical_rate_window as history_fit
from wellkit._warnings import _warned
from wellkit.production_clock import IntervalReport, MonthlyReport
from wellkit.serialize import dumps, loads, to_dict
from wellkit.series import Period

SPECS = Path(__file__).resolve().parents[1] / "specs" / "cases"
PUBLISHED = json.loads((SPECS / "monthly-rate-published.json").read_text())["cases"]
NIST = json.loads((SPECS / "nist-strd-decline.json").read_text())["cases"]["Bennett5"]
ORIGIN = date(2001, 1, 1)
MONTH_DAYS = 365.25 / 12
MONTHLY = "decline.fit_monthly_rate_window"
INTERVAL = "decline.fit_interval_rate"


def month(i):
    return date(2001 + i // 12, i % 12 + 1, 1)


def reports(rates):
    return [MonthlyReport(month(i), month(i + 1), month(i + 1),
                          q * (month(i + 1) - month(i)).days, (month(i + 1) - month(i)).days)
            for i, q in enumerate(rates)]


def options(**changes):
    values = {"rate_bounds_bbl_day": (1e-3, 1e4), "decline_bounds_per_day": (1e-9, 0.1),
              "max_nfev": 5000}
    return decline.RateTimeOptions(**{**values, **changes})


def transformed(method="ordinary", **changes):
    return decline.TransformedRateOptions(
        rate_bounds_bbl_day=(1e-2, 1e7), decline_bounds_per_day=(0, 0.1), method=method, **changes)


def wire(value):
    if type(value) is date:
        return value.isoformat()
    if isinstance(value, (list, tuple)):
        return [wire(item) for item in value]
    return to_dict(value) if hasattr(value, "__dataclass_fields__") else value


def call(operation, **arguments):
    """Run through wellkit.call with a request that survives a JSON round trip."""
    request = {key: wire(value) for key, value in arguments.items()}
    return wellkit.call(operation, json.loads(json.dumps(request)))


def both_routes(function, data, **arguments):
    """The direct result without any warning, checked against JSON storage and wellkit.call."""
    with warnings.catch_warnings():
        warnings.simplefilter("error", ExperimentalWarning)
        result = function(data, **arguments)
        response = call(f"decline.{function.__name__}", reports=data, **arguments)
    assert loads(dumps(result)) == result
    assert response["ok"], response
    assert response["result"] == to_dict(result)
    return result


def ceres(length):
    """The Ceres points read backwards, so that y = exp(m x + c) declines with time."""
    case = PUBLISHED["Ceres curve fitting"]
    data = sorted(case["data"], reverse=True)
    return data[0][0], [y for _, y in data][:length], case["printed"]


def test_ceres_curve_on_declared_intervals():
    last_x, rates, printed = ceres(None)
    periods = [Period(ORIGIN + timedelta(30 * i), ORIGIN + timedelta(30 * i + 30))
               for i in range(len(rates))]
    rows = [IntervalReport(p.start, p.stop, p.stop, 30 * q, 30) for p, q in zip(periods, rates)]
    fit = both_routes(decline.fit_interval_rate, rows, periods=periods, history_start=ORIGIN,
                      cutoff=periods[-1].stop, options=options(), b=0)
    m = fit.model.decline_per_day * 30 / 0.075
    c = log(fit.model.q0_bbl_day) - fit.model.decline_per_day * 15 - m * last_x
    # Ceres stops on its own function tolerance, short of the optimum in the fifth digit of m.
    assert m == pytest.approx(float(printed["m"]), rel=5e-5)
    assert c == pytest.approx(float(printed["c"]), abs=5e-5)
    assert fit.loss / 2 == pytest.approx(float(printed["final_cost"]), abs=5e-7)


def test_ceres_curve_on_calendar_months():
    last_x, rates, printed = ceres(None)
    fit = both_routes(decline.fit_monthly_rate_window, reports(rates), history_start=ORIGIN,
                      cutoff=month(len(rates)), options=options(), b=0)
    m = fit.model.decline_per_day * MONTH_DAYS / 0.075
    c = log(fit.model.q0_bbl_day) - fit.model.decline_per_day * MONTH_DAYS / 2 - m * last_x
    # Calendar months have 28 to 31 days and x is evenly spaced: 0.1 % covers that difference.
    assert m == pytest.approx(float(printed["m"]), rel=1e-3)
    assert c == pytest.approx(float(printed["c"]), abs=1e-3)


def test_anscombe_line_in_logarithm():
    case = PUBLISHED["Anscombe I"]
    data = sorted(case["data"], reverse=True)
    rates = [exp(y) for _, y in data]
    fit = both_routes(decline.fit_monthly_rate_window, reports(rates), history_start=ORIGIN,
                      cutoff=month(len(rates)), options=transformed(), b=0)
    assert fit.objective == "transformed_residual_sse"
    # Calendar midpoints are not evenly spaced, so the printed slope holds to 0.2 %.
    assert fit.model.decline_per_day * MONTH_DAYS == pytest.approx(
        float(case["printed"]["slope"]), abs=1e-3)
    ages = [(month(i) - ORIGIN).days + (month(i + 1) - month(i)).days / 2 for i in range(len(data))]
    slope, intercept = np.polyfit(ages, [y for _, y in data], 1)
    assert fit.model.decline_per_day == pytest.approx(-slope, rel=1e-12)
    assert log(fit.model.q0_bbl_day) == pytest.approx(intercept, rel=1e-12)


def test_nist_bennett5_on_irregular_intervals_with_free_b():
    # Columns are [y, x]. q = -y is an Arps curve in days = 1e5 x, one day per observation.
    days = {round(x * 1e5 - 0.5): -y for y, x in NIST["data"]}
    periods, rows, previous = [], [], 0
    for at in sorted(days):
        if at > previous:
            periods.append(Period(ORIGIN + timedelta(previous), ORIGIN + timedelta(at)))
        period = Period(ORIGIN + timedelta(at), ORIGIN + timedelta(at + 1))
        periods.append(period)
        rows.append(IntervalReport(period.start, period.stop, period.stop, days[at], 1))
        previous = at + 1
    fit = both_routes(decline.fit_interval_rate, rows, periods=periods, history_start=ORIGIN,
                      cutoff=periods[-1].stop,
                      options=options(rate_bounds_bbl_day=(1, 1000),
                                      decline_bounds_per_day=(1e-9, 1e-4)), b_bounds=(0, 1))
    b1, b2, b3 = (float(NIST["certified"][key]) for key in ("b1", "b2", "b3"))
    q0, D, b = -b1 * b2 ** (-1 / b3), 1 / (b3 * b2 * 1e5), b3
    assert fit.status == "converged"
    # x is rounded to whole days, which moves the certified answer in the fifth digit.
    assert (fit.model.q0_bbl_day, fit.model.decline_per_day, fit.model.b) == pytest.approx(
        (q0, D, b), rel=1e-4)
    assert fit.loss == pytest.approx(float(NIST["residual_sum_of_squares"]), rel=1e-3)
    low, high = fit.free_b.b_interval
    assert low < b < high
    assert (fit.free_b.level, fit.free_b.degrees_of_freedom) == (0.95, len(days) - 3)


def noisy(count=24, b=0.6):
    return [900 / (1 + b * 0.004 * ((month(i) - ORIGIN).days + 15)) ** (1 / b)
            * (1 + 0.04 * float(np.sin(7 * i))) for i in range(count)]


def independent_optimum(rates, ages, weights, *, b=None, scale=None):
    """Weighted least squares from several starts at tight tolerance, without library code."""
    q, t, w = map(np.asarray, (rates, ages, weights))

    def residuals(point):
        q0, D = point[:2]
        exponent = b if len(point) == 2 else point[2]
        error = q0 * (1 + exponent * D * t) ** (-1 / exponent) - q
        if scale is None:
            return np.sqrt(w) * error
        # The square root of 2 s^2 (sqrt(1 + (e/s)^2) - 1), written without cancellation.
        return error * np.sqrt(2 * w / (np.sqrt(1 + (error / scale) ** 2) + 1))

    starts = [(500, 0.001), (900, 0.004), (1500, 0.02)]
    best = min((least_squares(residuals, start if b is not None else (*start, 0.4),
                              x_scale="jac", xtol=1e-15, ftol=1e-15, gtol=1e-15)
                for start in starts), key=lambda opt: opt.cost)
    return best.x, 2 * best.cost


AGES = [(month(i) - ORIGIN).days + (month(i + 1) - month(i)).days / 2 for i in range(24)]


@pytest.mark.parametrize("scale", [None, 8.0])
def test_window_and_weights_against_an_independent_optimum(scale):
    rates = noisy()
    weights = [(month(i), 0 if i == 9 else 1 + (i % 3)) for i in range(4, 20)]
    spec = options() if scale is None else options(method="soft_l1", loss_scale_bbl_day=scale)
    fit = both_routes(decline.fit_monthly_rate_window, reports(rates), history_start=ORIGIN,
                      cutoff=month(24), options=spec, b=0.6, start=month(4), stop=month(20),
                      weights=weights)
    kept = [i for i in range(4, 20) if i != 9]
    point, loss = independent_optimum([rates[i] for i in kept], [AGES[i] for i in kept],
                                      [1 + (i % 3) for i in kept], b=0.6, scale=scale)
    assert (fit.model.q0_bbl_day, fit.model.decline_per_day) == pytest.approx(tuple(point), rel=2e-5)
    # The objective is flat here: the two optima differ by less than 1e-8 in the loss.
    assert fit.loss == pytest.approx(loss, rel=1e-8)
    assert (fit.start, fit.stop) == (month(4), month(20))
    assert [o.month for o in fit.observations] == [month(i) for i in kept]
    assert [o.effective_weight for o in fit.observations] == [1 + (i % 3) for i in kept]
    assert (month(9), "zero_weight") in fit.exclusions
    assert (month(2), "outside_window") in fit.exclusions


def test_free_b_interval_ends_sit_on_the_f_threshold():
    from scipy.stats import f

    rates = noisy()
    fit = both_routes(decline.fit_monthly_rate_window, reports(rates), history_start=ORIGIN,
                      cutoff=month(24), options=options(), b_bounds=(0, 1))
    point, loss = independent_optimum(rates, AGES, [1] * 24)
    assert fit.status == "converged"
    assert fit.model.b == pytest.approx(point[2], rel=1e-5)
    target = loss * (1 + f.ppf(0.95, 1, 21) / 21)
    for end in fit.free_b.b_interval:
        assert independent_optimum(rates, AGES, [1] * 24, b=end)[1] == pytest.approx(target, rel=1e-4)


def test_free_b_without_identification_returns_no_model():
    rates = [900 * exp(-0.004 * age) for age in AGES]
    fit = both_routes(decline.fit_monthly_rate_window, reports(rates), history_start=ORIGIN,
                      cutoff=month(24), options=options(), b_bounds=(0, 1))
    assert (fit.status, fit.model) == ("bound_limited", None)
    assert "b_lower" in fit.active_constraints
    assert fit.free_b.candidate_b == pytest.approx(0, abs=1e-6)

    fit = both_routes(decline.fit_monthly_rate_window, reports(noisy(5)), history_start=ORIGIN,
                      cutoff=month(5), options=options(), b_bounds=(0, 1))
    assert fit.model is None and fit.status in ("bound_limited", "b_unidentified")


@pytest.mark.parametrize("base_weight, half_life", [("exposure", 4), ("volume", None), ("uniform", 6)])
def test_explicit_weights_reproduce_recency_and_exposure(base_weight, half_life):
    rows = reports(noisy())
    rows[5] = MonthlyReport(month(5), month(6), month(6), rows[5].volume / 2, 15)
    old = history_fit.fit(rows, history_start=ORIGIN, cutoff=month(24), options=options(), b=0.6,
                          base_weight=base_weight, half_life_months=half_life)
    base = {"uniform": lambda r: 1.0, "volume": lambda r: r.volume,
            "exposure": lambda r: r.active_days / (r.through - r.month).days}[base_weight]
    weights = [(r.month, base(r) * (1 if half_life is None else 2 ** ((i - 23) / half_life)))
               for i, r in enumerate(rows)]
    new = decline.fit_monthly_rate_window(rows, history_start=ORIGIN, cutoff=month(24),
                                          options=options(), b=0.6, weights=weights)
    assert (new.model.q0_bbl_day, new.model.decline_per_day) == pytest.approx(
        (old.model.q0_bbl_day, old.model.decline_per_day), rel=1e-9)


def test_transformed_stable_route_reports_a_vanishing_curve_instead_of_refusing():
    rows = reports([1000] * 3 + [1] * 21)
    fit = both_routes(decline.fit_monthly_rate_window, rows, history_start=ORIGIN,
                      cutoff=month(24), options=transformed(), b=1)
    assert fit.status == "solved" and fit.model is not None


@pytest.mark.parametrize("arguments, field", [
    ({"start_rule": "latest_peak"}, "start_rule"),
    ({"b": None, "b_grid": (0, 0.5, 1), "options": transformed()}, "b_grid"),
    ({"options": transformed("soft_l1", transform_scale=0.1, loss_scale_bbl_day=5)}, "options.method"),
    ({"b": None, "b_bounds": (0, 1),
      "options": options(method="soft_l1", loss_scale_bbl_day=5)}, "options.method"),
])
def test_each_experimental_option_warns_alone_and_is_refused_by_call(arguments, field, monkeypatch):
    monkeypatch.setattr("wellkit._warnings._warned", set())
    request = {"history_start": ORIGIN, "cutoff": month(24), "options": options(), "b": 0.5,
               **arguments}
    with pytest.warns(ExperimentalWarning):
        decline.fit_monthly_rate_window(reports(noisy()), **request)
    reply = call(MONTHLY, reports=reports(noisy()), **request)
    assert (reply["error"]["code"], reply["error"]["field"]) == ("experimental_operation", field)


def test_duong_is_still_experimental():
    assert decline.fit_monthly_rate_duong.__stability__ == "experimental"
    spec = decline.DuongRateOptions(
        origin=ORIGIN, anchor=month(3), rate_bounds_bbl_day=(1, 6000), a_bounds=(0.01, 10),
        m_bounds=(1.01, 3), method="ordinary")
    rows = reports(noisy())
    plain = decline.fit_monthly_rate_duong(rows, history_start=ORIGIN, cutoff=month(24),
                                           options=spec)
    doubled = decline.fit_monthly_rate_duong(
        rows, history_start=ORIGIN, cutoff=month(24), options=spec,
        weights=[(month(i), 2) for i in range(24)])
    assert doubled.model == plain.model
    assert doubled.objective_bbl_day2 == pytest.approx(2 * plain.objective_bbl_day2, rel=1e-12)
    assert call("decline.fit_monthly_rate_duong")["error"]["code"] == "unknown_operation"


@pytest.mark.parametrize("arguments, code, field", [
    ({"start": date(2001, 2, 3)}, "invalid_window", "start"),
    ({"start": date(2000, 1, 1)}, "invalid_window", "start"),
    ({"stop": month(30)}, "invalid_window", "stop"),
    ({"start": month(3), "stop": month(3)}, "invalid_window", "stop"),
    ({"cutoff": "2003-01-01x"}, "invalid_envelope", "cutoff"),
    ({"weights": [(month(0), 1)]}, "invalid_weights", "weights"),
    ({"b": 2}, "invalid_b", "b"),
    ({"b": None}, "invalid_b", None),
])
def test_rejections_name_the_field(arguments, code, field):
    request = {"history_start": ORIGIN, "cutoff": month(24), "options": options(), "b": 0.5,
               **arguments}
    reply = call(MONTHLY, reports=reports(noisy()), **request)
    assert reply["error"]["code"] == code, reply
    if field is not None:
        assert reply["error"].get("field") == field, reply


def test_interval_window_keeps_whole_periods():
    periods = [Period(month(i), month(i + 1)) for i in range(12)]
    rows = [IntervalReport(r.month, r.through, r.available_on, r.volume, r.active_days)
            for r in reports(noisy(12))]
    request = dict(periods=periods, history_start=ORIGIN, cutoff=month(12), options=options(), b=0.6)
    fit = both_routes(decline.fit_interval_rate, rows, start=month(2), stop=month(9), **request)
    assert [o.period.start for o in fit.observations] == [month(i) for i in range(2, 9)]
    with pytest.raises(WellkitError) as caught:
        decline.fit_interval_rate(rows, start=month(2) + timedelta(1), **request)
    assert (caught.value.code, caught.value.field) == ("invalid_window", "start")


@pytest.mark.parametrize("function", [production.forecast_monthly, production.compare_monthly,
                                      production.compare_monthly_or_persistence])
def test_free_b_monthly_volume_routes_are_stable(function):
    curve = decline.Arps(ORIGIN, 900, 0.004, 0.6)
    history = [decline.MonthlyVolume(month(i), curve.volume(month(i), month(i + 1)))
               for i in range(24)]
    spec = decline.FreeB(b_bounds=(0.05, 0.95), decline_bounds_per_day=(0, 0.1))
    with warnings.catch_warnings():
        warnings.simplefilter("error", ExperimentalWarning)
        result = function(history, spec, as_of=date(2002, 12, 31), months=3)
        reply = call(f"production.{function.__name__}", history=history, model=spec,
                     as_of=date(2002, 12, 31), months=3)
    assert loads(dumps(result)) == result
    assert reply["ok"] and reply["result"] == to_dict(result), reply


@pytest.mark.parametrize("change", [dict(b_grid=(0, 0.5, 1)), dict(start_rule="latest_peak")])
def test_experimental_option_warning_points_at_the_caller(change):
    rows = reports(noisy())
    chosen = transformed() if "b_grid" in change else options()
    exponent = {} if "b_grid" in change else dict(b=0.5)
    candidate = decline.ArpsRateCandidate(label="c", options=chosen, **exponent,
                                          **{k: v for k, v in change.items() if k == "b_grid"})
    rule = {k: v for k, v in change.items() if k == "start_rule"}
    calls = (
        lambda: decline.fit_monthly_rate_window(
            rows, history_start=ORIGIN, cutoff=month(20), options=chosen, **exponent, **change),
        lambda: decline.compare_monthly_rate_curves(
            rows, history_start=ORIGIN, test_start=month(20), test_stop=month(24),
            candidates=[candidate], **rule),
    )
    for run in calls:
        _warned.clear()
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            run()
        (warning,) = [w for w in seen if issubclass(w.category, ExperimentalWarning)]
        assert (warning.filename, warning.lineno) == (__file__, run.__code__.co_firstlineno)


def test_interval_fit_warning_points_at_the_caller():
    rows = [IntervalReport(r.month, r.through, r.available_on, r.volume, r.active_days)
            for r in reports(noisy(12))]
    periods = [Period(month(i), month(i + 1)) for i in range(12)]
    spec = options(method="soft_l1", loss_scale_bbl_day=5)

    def run():
        decline.fit_interval_rate(rows, periods=periods, history_start=ORIGIN, cutoff=month(12),
                                  options=spec, b_bounds=(0, 1))

    _warned.clear()
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        run()
    (warning,) = [w for w in seen if issubclass(w.category, ExperimentalWarning)]
    assert warning.filename == __file__
    assert warning.lineno == run.__code__.co_firstlineno + 1
