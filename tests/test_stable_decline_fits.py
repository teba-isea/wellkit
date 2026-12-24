"""Stable rate-time and cumulative fits: printed values, the JSON route and refusals.

The NIST StRD problems are laboratory data, not well data. They are used because
their curves are Arps curves and their least-squares solutions are certified.
"""

import json
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

import wellkit
from wellkit import WellkitError, decline
from wellkit.serialize import dumps, loads, to_dict


CASES = json.loads((Path(__file__).resolve().parents[1] / "specs" / "cases"
                    / "nist-strd-decline.json").read_text())["cases"]
ORIGIN = date(2024, 1, 1)


def day(n):
    return ORIGIN + timedelta(days=n)


def certified(name, key):
    return float(CASES[name]["certified"][key])


def call(operation, **arguments):
    """Run through wellkit.call with a request that survives a JSON round trip."""
    def wire(value):
        if type(value) is date:
            return value.isoformat()
        if isinstance(value, (list, tuple)):
            return [wire(item) for item in value]
        return to_dict(value) if hasattr(value, "__dataclass_fields__") else value

    request = json.loads(json.dumps({key: wire(value) for key, value in arguments.items()}))
    return wellkit.call(operation, request)


def both_routes(function, **arguments):
    """The direct result, checked against its stored form and the JSON route."""
    result = function(**arguments)
    assert loads(dumps(result)) == result
    response = call(f"decline.{function.__name__}", **arguments)
    assert response["ok"], response
    assert response["result"] == to_dict(result)
    return result


# NIST x is scaled so that one unit is 10 days and every x is a whole day. In Arps
# terms q0 = b1*b2/10 bbl/day and D = factor*b2/10 per day, with b fixed by the model.
@pytest.mark.parametrize("name, b, factor", [
    ("Misra1a", 0, 1), ("Misra1b", 1 / 3, 1.5), ("Misra1c", 2 / 3, 3), ("Misra1d", 0.5, 2),
    ("BoxBOD", 0, 1),
])
def test_cumulative_fit_reaches_nist_certified_values(name, b, factor):
    points = [decline.CumulativeTimePoint(day(round(10 * x)), y) for y, x in CASES[name]["data"]]
    fit = both_routes(decline.fit_cumulative_time, points=points, origin=ORIGIN,
                      cumulative_origin_bbl=0, basis="surface", b=b,
                      decline_bounds_per_day=(0, 1))
    b1, b2 = certified(name, "b1"), certified(name, "b2")
    assert (fit.status, fit.identification) == ("converged", "identified")
    # The certified values carry 11 digits; the profile search stops near 1e-8.
    assert fit.model.q0_bbl_day == pytest.approx(b1 * b2 / 10, rel=1e-7)
    assert fit.model.decline_per_day == pytest.approx(factor * b2 / 10, rel=1e-7)


def bennett5():
    # Time is round(1e5*x) days: 1e6 would pass the last date Python can hold.
    return [decline.RatePoint(day(round(1e5 * x)), -y) for y, x in CASES["Bennett5"]["data"]]


def assert_bennett5(q0, decline_per_day, b):
    b1, b2, b3 = (certified("Bennett5", key) for key in ("b1", "b2", "b3"))
    # Rounding x to whole days moves the optimum itself by 6e-7 in q0, 5.3e-6 in D
    # and 2.4e-5 in b (evaluation/evaluate_decline_fits.py computes that shift).
    assert q0 == pytest.approx(-b1 * b2**(-1 / b3), rel=2e-6)
    assert decline_per_day == pytest.approx(1 / (b2 * b3 * 1e5), rel=2e-5)
    assert b == pytest.approx(b3, rel=5e-5)


FREE = dict(reference_rate_bbl_day=10, rate_bounds_bbl_day=(1, 1000),
            decline_bounds_per_day=(1e-8, 1e-6), b_bounds=(0, 1))


def test_free_b_least_squares_reaches_bennett5():
    options = decline.RateTimeOptions(rate_bounds_bbl_day=(1, 1000),
                                      decline_bounds_per_day=(1e-9, 1e-4), max_nfev=5000)
    fit = both_routes(decline.fit_rate_time, points=bennett5(), spec=options, origin=ORIGIN,
                      b_bounds=(0, 1))
    assert (fit.status, fit.active_constraints) == ("converged", ())
    assert_bennett5(fit.model.q0_bbl_day, fit.model.decline_per_day, fit.model.b)
    assert fit.loss == pytest.approx(float(CASES["Bennett5"]["residual_sum_of_squares"]),
                                     rel=2e-4)


def test_rate_time_free_b_reaches_bennett5():
    fit = decline.fit_rate_time(bennett5(), decline.RateTimeFreeB(**FREE), origin=ORIGIN)
    assert fit.status == "converged"
    assert_bennett5(fit.model.q0_bbl_day, fit.model.decline_per_day, fit.model.b)


def test_late_free_b_reaches_bennett5():
    points = bennett5()
    fit = decline.fit_late(points, decline.LateFreeB(**FREE), origin=ORIGIN,
                           bdf_since=points[0].at, bdf_until=points[-1].at,
                           basis="empirical_arps_bdf")
    assert (fit.status, fit.identification) == ("converged", "not_flagged")
    assert_bennett5(fit.model.rate_scale_bbl_day, fit.model.decline_scale_per_day, fit.model.b)


def harmonic(days=(0, 5, 11, 20, 33, 50, 75)):
    return [decline.RatePoint(day(t), 100 / (1 + 0.04 * t)) for t in days]


def options(**changes):
    fields = dict(rate_bounds_bbl_day=(1, 1000), decline_bounds_per_day=(0, 1))
    return decline.RateTimeOptions(**(fields | changes))


RATE = dict(reference_rate_bbl_day=100, rate_bounds_bbl_day=(1, 1000),
            decline_bounds_per_day=(0, 1))


FREE_B_ROUTES = ("least_squares", "rate_time_free_b", "late_free_b")
DAYS = (3, 7, 12, 20, 31, 45, 70)  # the first rate is after ORIGIN, the date of q0


def rate_at(age, q0, decline_per_day, b):
    return q0 * (1 + b * decline_per_day * age)**(-1 / b)


def noisy(noise):
    return [decline.RatePoint(day(t), rate_at(t, 100, 0.05, 0.5) * (1 + noise * (-1)**i))
            for i, t in enumerate((0, *DAYS))][1:]


def free_b_fit(route, points):
    """The result by every route, and its objective recomputed from the candidate."""
    if route == "least_squares":
        fit = both_routes(decline.fit_rate_time, points=points, spec=options(), origin=ORIGIN,
                          b_bounds=(0, 1))
        reported, unit = fit.loss, 1
    elif route == "rate_time_free_b":
        fit = both_routes(decline.fit_rate_time, points=points,
                          spec=decline.RateTimeFreeB(**RATE, b_bounds=(0, 1)), origin=ORIGIN)
        reported, unit = fit.loss, 100**2
    else:
        fit = both_routes(decline.fit_late, points=points,
                          spec=decline.LateFreeB(**RATE, b_bounds=(0, 1)), origin=ORIGIN,
                          bdf_since=ORIGIN, bdf_until=day(70), basis="empirical_arps_bdf")
        reported, unit = fit.rate_sse_bbl2_day2, 1
    free = fit.free_b
    plain = sum((rate_at((p.at - ORIGIN).days, free.candidate_q0_bbl_day,
                         free.candidate_decline_per_day, free.candidate_b) - p.rate_bbl_day)**2
                for p in points)
    assert reported == pytest.approx(plain / unit, rel=1e-8)
    return fit


@pytest.mark.parametrize("route", FREE_B_ROUTES)
def test_an_identified_b_comes_with_its_interval(route):
    fit = free_b_fit(route, noisy(0.02))
    low, high = fit.free_b.b_interval
    assert fit.status == "converged" and fit.model is not None
    assert 0 < low < fit.free_b.candidate_b < high < 1
    assert (fit.free_b.level, fit.free_b.degrees_of_freedom, fit.free_b.interval_problem) \
        == (0.95, 4, None)


@pytest.mark.parametrize("route", FREE_B_ROUTES)
def test_an_unidentified_b_gives_the_numbers_but_no_model(route):
    fit = free_b_fit(route, noisy(0.05))
    assert (fit.status, fit.model, fit.active_constraints) == ("b_unidentified", None, ())
    assert fit.free_b.b_interval[1] == 1  # the data do not exclude the upper bound
    assert 0 < fit.free_b.candidate_b < 1


def cumulative(noise, days=(0, *DAYS)):
    # Arps b = 0.5: Q = 2 qi/D * (1 - 1/(1 + D t/2)).
    return [decline.CumulativeTimePoint(
        day(t), 4000 * (1 - 1 / (1 + 0.025 * t)) * (1 + noise * (-1)**i))
        for i, t in enumerate(days)]


@pytest.mark.filterwarnings("ignore::wellkit.ExperimentalWarning")
@pytest.mark.parametrize("noise, status", [(0.005, "converged"), (0.03, "b_unidentified")])
def test_cumulative_free_b_carries_the_candidate_and_interval(noise, status):
    points = cumulative(noise)
    fit = decline.fit_cumulative_time(points=points, origin=ORIGIN,
                      cumulative_origin_bbl=0, basis="surface", b=None,
                      decline_bounds_per_day=(0, 1))
    assert fit.status == status and (fit.model is None) == (status != "converged")
    assert fit.identification == ("identified" if status == "converged" else "weak")
    assert loads(dumps(fit)) == fit
    free = fit.free_b
    q0, d, b = free.candidate_q0_bbl_day, free.candidate_decline_per_day, free.candidate_b
    residuals = [q0 / (d * (1 - b)) * (1 - (1 + b * d * age)**(-(1 - b) / b)) - p.cumulative_bbl
                 for p in points for age in [(p.at - ORIGIN).days]]
    rmse = (sum(r**2 for r in residuals) / len(residuals))**0.5
    assert fit.rmse_bbl == pytest.approx(rmse, rel=1e-6)
    assert free.degrees_of_freedom == 4  # the age-zero observation says nothing
    assert free.b_interval[0] <= b <= free.b_interval[1]


def test_no_degrees_of_freedom_is_said():
    # Three rates and three parameters: the curve is exact and b has no interval.
    fit = decline.fit_rate_time(harmonic((0, 20, 75)), decline.RateTimeFreeB(**RATE, b_bounds=(0, 1)),
                                origin=ORIGIN)
    assert fit.model is None
    assert (fit.free_b.b_interval, fit.free_b.degrees_of_freedom, fit.free_b.interval_problem) \
        == (None, 0, "no_degrees_of_freedom")
    assert fit.free_b.level is None


# Interval ends computed without the library: evaluation/evaluate_decline_fits.py.
def test_bennett5_interval_matches_an_independent_profile():
    fit = decline.fit_rate_time(bennett5(), decline.RateTimeFreeB(**FREE), origin=ORIGIN)
    assert fit.free_b.b_interval == pytest.approx((0.8921001678, 0.9722729267), abs=1e-6)
    assert fit.free_b.degrees_of_freedom == 151


@pytest.mark.filterwarnings("ignore::wellkit.ExperimentalWarning")
def test_misra1b_rests_on_b_and_shows_the_interval():
    points = [decline.CumulativeTimePoint(day(round(10 * x)), y)
              for y, x in CASES["Misra1b"]["data"]]
    fit = decline.fit_cumulative_time(points, origin=ORIGIN, cumulative_origin_bbl=0,
                                      basis="surface", b=None, decline_bounds_per_day=(0, 1))
    assert (fit.status, fit.model, fit.free_b.candidate_b) == ("bound_limited", None, 1)
    assert fit.free_b.b_interval == pytest.approx((0.8225812630, 1), abs=1e-6)


def test_soft_l1_free_b_has_no_call_route():
    spec = to_dict(options(method="soft_l1", loss_scale_bbl_day=1.0))
    response = wellkit.call("decline.fit_rate_time", {
        "points": [to_dict(point) for point in harmonic()], "spec": spec,
        "origin": ORIGIN.isoformat(), "b_bounds": [0, 1]})
    assert response["error"]["code"] == "experimental_operation"
    assert response["error"]["field"] == "spec.method"
    assert "soft_l1 with b_bounds" in response["error"]["message"]


def test_cumulative_free_b_has_no_call_route():
    response = wellkit.call("decline.fit_cumulative_time", {
        "points": [to_dict(point) for point in cumulative(0)], "origin": ORIGIN.isoformat(),
        "cumulative_origin_bbl": 0, "basis": "surface", "b": None,
        "decline_bounds_per_day": [0, 1]})
    assert (response["error"]["code"], response["error"]["field"]) == ("experimental_operation", "b")
    assert "fit rates" in response["error"]["message"]
    assert "Declare b" in response["error"]["message"]


def test_a_direct_cumulative_free_b_call_warns_and_a_declared_b_does_not():
    code = """
import warnings
from datetime import date, timedelta
from wellkit import ExperimentalWarning, decline
points = [decline.CumulativeTimePoint(date(2024, 1, 1) + timedelta(days=t),
                                      4000 * (1 - 1 / (1 + 0.025 * t)))
          for t in (0, 3, 7, 12, 20, 31, 45, 70)]
options = dict(origin=date(2024, 1, 1), cumulative_origin_bbl=0, basis="surface",
               decline_bounds_per_day=(0, 1))
with warnings.catch_warnings():
    warnings.simplefilter("error", ExperimentalWarning)
    decline.fit_cumulative_time(points, b=0.5, **options)
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    fit = decline.fit_cumulative_time(points, b=None, **options)
assert sorted(item.category.__name__ for item in caught) == ["DeprecationWarning", "ExperimentalWarning"], caught
assert {item.filename for item in caught} == {"<string>"}, caught
assert fit.status == "converged"
"""
    subprocess.run([sys.executable, "-I", "-c", code], check=True)


def test_converged_does_not_mean_precise():
    # The example on the page of fit_rate_time.
    points = [decline.RatePoint(day(t), 100 * (1 + 0.5 * 0.05 * t)**-2 * (1 + 0.03 * (-1)**i))
              for i, t in enumerate((0, *DAYS))]
    fit = decline.fit_rate_time(points, options(), origin=ORIGIN, b_bounds=(0, 1))
    assert fit.status == "converged"
    assert fit.model.b == pytest.approx(0.56, abs=0.005)
    assert fit.free_b.b_interval == pytest.approx((0.23, 0.93), abs=0.005)


@pytest.mark.parametrize("route", ("rate_time_free_b", "late_free_b"))
def test_a_search_that_stops_short_is_caught_by_the_profile(route):
    # A loss tolerance of 1 stops the search and the final descent at a grid point.
    spec = dict(**RATE, b_bounds=(0, 1), controls=decline.RefinementControls(loss_atol=1.0))
    if route == "rate_time_free_b":
        fit = both_routes(decline.fit_rate_time, points=noisy(0.02),
                          spec=decline.RateTimeFreeB(**spec), origin=ORIGIN)
    else:
        fit = both_routes(decline.fit_late, points=noisy(0.02), spec=decline.LateFreeB(**spec),
                          origin=ORIGIN, bdf_since=ORIGIN, bdf_until=day(70),
                          basis="empirical_arps_bdf")
    assert fit.model is None and fit.status != "converged"
    assert (fit.free_b.b_interval, fit.free_b.interval_problem) == (
        None, "profile_found_lower_objective")
    assert "profile_found_lower_objective" in fit.diagnostics
    assert fit.free_b.level is None


def test_a_direct_soft_l1_free_b_call_warns_and_a_fixed_b_call_does_not():
    # A new process: the warning is given once per process.
    code = """
import warnings
from datetime import date, timedelta
from wellkit import ExperimentalWarning, decline
day = lambda n: date(2024, 1, 1) + timedelta(days=n)
points = [decline.RatePoint(day(t), 100 / (1 + 0.04 * t)) for t in (0, 5, 11, 20, 33, 50, 75)]
options = decline.RateTimeOptions(rate_bounds_bbl_day=(1, 1000), decline_bounds_per_day=(0, 1),
                                  method="soft_l1", loss_scale_bbl_day=1)
with warnings.catch_warnings():
    warnings.simplefilter("error", ExperimentalWarning)
    decline.fit_rate_time(points, options, origin=day(0), b=1)
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    decline.fit_rate_time(points, options, origin=day(0), b_bounds=(0, 1))
assert sorted(item.category.__name__ for item in caught) == ["DeprecationWarning", "ExperimentalWarning"], caught
"""
    subprocess.run([sys.executable, "-I", "-c", code], check=True)


def test_free_b_on_a_bound_returns_no_model():
    for spec, extra in ((decline.RateTimeFreeB(**RATE, b_bounds=(0, 1)), {}),
                        (options(), {"b_bounds": (0, 1)})):
        fit = both_routes(decline.fit_rate_time, points=harmonic(), spec=spec, origin=ORIGIN,
                          **extra)
        assert (fit.status, fit.model) == ("bound_limited", None)
        assert "b_upper" in fit.active_constraints
    late = decline.fit_late(harmonic(), decline.LateFreeB(**RATE, b_bounds=(0, 1)), origin=ORIGIN,
                            bdf_since=ORIGIN, bdf_until=day(75), basis="empirical_arps_bdf")
    assert (late.status, late.model) == ("bound_limited", None)


def test_free_b_that_the_data_cannot_separate_returns_no_model():
    # Scattered rates over a short, shallow decline: every b fits about as well.
    points = [decline.RatePoint(day(t), q)
              for t, q in zip(range(0, 12, 2), (100, 97.2, 98.9, 95.1, 96.8, 93.9))]
    fit = decline.fit_rate_time(points, options(), origin=ORIGIN, b_bounds=(0.1, 0.9))
    assert fit.status in ("b_unidentified", "bound_limited") and fit.model is None
    free = decline.fit_rate_time(points, decline.RateTimeFreeB(**RATE, b_bounds=(0.1, 0.9)),
                                 origin=ORIGIN)
    assert free.status in ("b_unidentified", "bound_limited") and free.model is None


@pytest.mark.filterwarnings("ignore::wellkit.ExperimentalWarning")
def test_cumulative_free_b_on_a_bound_returns_no_model():
    points = [decline.CumulativeTimePoint(day(t), 80 * t) for t in (0, 20, 45, 90, 150, 240)]
    fit = decline.fit_cumulative_time(points=points, origin=ORIGIN,
                      cumulative_origin_bbl=0, basis="surface", b=None,
                      decline_bounds_per_day=(0, 0.05))
    assert (fit.status, fit.model) == ("bound_limited", None)


def test_window_keeps_positions_and_leaves_the_other_specs_unchanged():
    spec = decline.RateTimeFixedB(b=1, **RATE)
    rows = [decline.RatePoint(day(-3), 7), *harmonic(), decline.RatePoint(day(80), 7)]
    fit = both_routes(decline.fit_rate_time, points=rows, spec=spec, origin=ORIGIN,
                      start=ORIGIN, stop=day(80))
    assert fit == decline.fit_rate_time(harmonic(), spec, origin=ORIGIN)
    least = both_routes(decline.fit_rate_time, points=rows, spec=options(), origin=ORIGIN,
                        start=ORIGIN, stop=day(80), b=1)
    assert least.selected_indices == tuple(range(1, 8))
    assert least.model.q0_bbl_day == pytest.approx(100)


def test_weights_are_explicit_and_a_zero_weight_sets_a_point_aside():
    points = harmonic()
    points[3] = decline.RatePoint(points[3].at, 900)
    weights = [(point.at, 0 if i == 3 else 2) for i, point in enumerate(points)]
    for method, scale in (("ordinary", None), ("soft_l1", 2.0)):
        spec = options(method=method, loss_scale_bbl_day=scale)
        fit = both_routes(decline.fit_rate_time, points=points, spec=spec, origin=ORIGIN, b=1,
                          weights=weights)
        assert fit.status == "solved"
        assert fit.weights == (2, 2, 2, 0, 2, 2, 2)
        assert fit.fit_indices == (0, 1, 2, 4, 5, 6)
        assert len(fit.residuals_bbl_day) == 7
        assert fit.model.q0_bbl_day == pytest.approx(100)
        assert fit.rmse_bbl_day == pytest.approx(0, abs=1e-6)
    # Unit weights are the unweighted fit.
    unit = [(point.at, 1) for point in points]
    plain = decline.fit_rate_time(points, options(), origin=ORIGIN, b=1)
    same = decline.fit_rate_time(points, options(), origin=ORIGIN, b=1, weights=unit)
    assert same.model.q0_bbl_day == pytest.approx(plain.model.q0_bbl_day, rel=1e-9)
    assert same.loss == pytest.approx(plain.loss, rel=1e-9)


@pytest.mark.parametrize("changes, code, field", [
    (dict(weights=[(ORIGIN, 1)], b=1), "invalid_weights", "weights"),
    (dict(weights=[(day(1), 1)], b=1), "invalid_weights", "weights"),
    (dict(weights=[(ORIGIN, -1)], b=1), "invalid_weights", "weights[0]"),
    (dict(weights=[(ORIGIN, 10**400)], b=1), "invalid_weights", "weights[0]"),
    (dict(weights=[(ORIGIN, 1), (ORIGIN, 1)], b=1), "invalid_weights", "weights[1]"),
    (dict(weights=7, b=1), "invalid_weights", "weights"),
    (dict(start=day(9), stop=day(9), b=1), "invalid_window", "stop"),
    (dict(start="2024-01-01", b=1), "invalid_window", "start"),
    (dict(), "invalid_b", None),
    (dict(origin=day(1), b=1), "time_before_anchor", "points[0]"),
])
def test_least_squares_refusals(changes, code, field):
    arguments = dict(origin=ORIGIN) | changes
    with pytest.raises(WellkitError) as error:
        decline.fit_rate_time(harmonic(), options(), **arguments)
    assert error.value.code == code
    if field:
        assert error.value.field == field


@pytest.mark.parametrize("extra, code", [
    ({"weights": [(ORIGIN, 1)]}, "invalid_weights"), ({"b": 1}, "invalid_b"),
    ({"b_bounds": (0, 1)}, "invalid_b"),
])
def test_other_specs_never_ignore_least_squares_inputs(extra, code):
    with pytest.raises(WellkitError) as error:
        decline.fit_rate_time(harmonic(), decline.RateTimeFixedB(b=1, **RATE), origin=ORIGIN,
                              **extra)
    assert error.value.code == code


@pytest.mark.parametrize("changes, code, field", [
    (dict(controls=None), "invalid_controls", "controls"),
    (dict(b_bounds=(0, 2)), "invalid_bounds", "b_bounds"),
    (dict(b_bounds=5), "invalid_bounds", "b_bounds"),
    (dict(rate_bounds_bbl_day=(1, 2, 3)), "invalid_bounds", "rate_bounds_bbl_day"),
    (dict(decline_bounds_per_day=(0, 10**400)), "invalid_number", "decline_bounds_per_day"),
    (dict(reference_rate_bbl_day=0), "invalid_reference_rate", "reference_rate_bbl_day"),
])
def test_free_b_refusals_name_the_field(changes, code, field):
    spec = decline.RateTimeFreeB(**(RATE | {"b_bounds": (0, 1)} | changes))
    with pytest.raises(WellkitError) as error:
        decline.fit_rate_time(harmonic(), spec, origin=ORIGIN)
    assert (error.value.code, error.value.field) == (code, field)


def test_ransac_has_no_call_route():
    spec = to_dict(options())
    spec["data"]["method"] = "ransac"
    response = wellkit.call("decline.fit_rate_time", {
        "points": [to_dict(point) for point in harmonic()], "spec": spec,
        "origin": ORIGIN.isoformat(), "b": 1})
    assert response["error"]["code"] == "experimental_operation"


def interior():
    return [decline.RatePoint(day(t), 100 * (1 + 0.5 * 0.05 * t)**-2)
            for t in (0, 3, 7, 12, 20, 31, 45, 70)]


def test_interior_free_b_runs_directly_stored_and_through_call():
    spec = decline.RateTimeFreeB(**RATE, b_bounds=(0, 1))
    fit = both_routes(decline.fit_rate_time, points=interior(), spec=spec, origin=ORIGIN)
    late = both_routes(decline.fit_late, points=interior(),
                       spec=decline.LateFreeB(**RATE, b_bounds=(0, 1)), origin=ORIGIN,
                       bdf_since=ORIGIN, bdf_until=day(70), basis="empirical_arps_bdf")
    assert (fit.status, late.status) == ("converged", "converged")
    assert fit.model.b == pytest.approx(0.5, rel=1e-6)
    assert late.model.b == pytest.approx(0.5, rel=1e-6)


SCATTER = (100, 97.2, 98.9, 95.1, 96.8, 93.9, 95.0, 92.5)


@pytest.mark.filterwarnings("ignore::wellkit.ExperimentalWarning")
@pytest.mark.parametrize("outlier", [False, True])
@pytest.mark.parametrize("weighted", [False, True])
def test_soft_l1_free_b_still_refuses_data_that_cannot_separate_b(outlier, weighted):
    rates = list(SCATTER)
    if outlier:
        rates[3] = 300
    points = [decline.RatePoint(day(2 * i), q) for i, q in enumerate(rates)]
    weights = [(p.at, 0.5 + i / 8) for i, p in enumerate(points)] if weighted else None
    fit = decline.fit_rate_time(points, options(method="soft_l1", loss_scale_bbl_day=1.0),
                                origin=ORIGIN, b_bounds=(0.1, 0.9), weights=weights)
    assert fit.status in ("b_unidentified", "bound_limited") and fit.model is None


@pytest.mark.parametrize("changes, points, code, field", [
    ({}, harmonic()[:2], "insufficient_points", "points"),
    ({}, [decline.RatePoint(day(t), -1) for t in (0, 1, 2)], "negative_rate",
     "points[0].rate_bbl_day"),
    ({}, [decline.RatePoint(day(t), 5) for t in (-1, 1, 2)], "time_before_anchor", "points[0]"),
    (dict(decline_bounds_per_day=(0, 100)), harmonic(), "scaled_time_out_of_range",
     "decline_bounds_per_day"),
    (dict(controls=decline.RefinementControls(starts=0)), harmonic(), "invalid_starts",
     "controls.starts"),
    (dict(controls=decline.RefinementControls(max_iter=0)), harmonic(), "invalid_budget",
     "controls.max_iter"),
])
def test_free_b_kernel_refusals_carry_value_and_limit(changes, points, code, field):
    spec = decline.RateTimeFreeB(**(RATE | {"b_bounds": (0, 1)} | changes))
    with pytest.raises(WellkitError) as error:
        decline.fit_rate_time(points, spec, origin=ORIGIN)
    assert (error.value.code, error.value.field) == (code, field)
    assert str(error.value) != code


@pytest.mark.parametrize("changes, code, field", [
    (dict(rate_bounds_bbl_day=(0, 1000)), "invalid_bounds", "rate_bounds_bbl_day"),
    (dict(b_bounds=(0, 2)), "invalid_b_bounds", "b_bounds"),
    (dict(reference_rate_bbl_day=0), "positive_required", "reference_rate_bbl_day"),
    (dict(sensitivity_det_floor=2), "invalid_identification_threshold", "sensitivity_det_floor"),
])
def test_late_free_b_keeps_its_codes(changes, code, field):
    spec = decline.LateFreeB(**(RATE | {"b_bounds": (0, 1)} | changes))
    with pytest.raises(WellkitError) as error:
        decline.fit_late(harmonic(), spec, origin=ORIGIN, bdf_since=ORIGIN, bdf_until=day(75),
                         basis="empirical_arps_bdf")
    assert (error.value.code, error.value.field) == (code, field)
    assert str(error.value) != code


@pytest.mark.parametrize("call_, code, field, text", [
    (lambda: decline.fit_rate_time(harmonic(), decline.RateTimeFreeB(
        **RATE, b_bounds=(0, 1), controls=decline.RefinementControls(starts=21)), origin=ORIGIN),
     "invalid_starts", "controls.starts", "from 1 to 20; got starts=21"),
    (lambda: decline.fit_late(harmonic(), decline.LateFreeB(**RATE, b_bounds=(0, 1)),
                              origin=ORIGIN, bdf_since=ORIGIN, bdf_until=day(75), basis="bogus"),
     "invalid_basis", "basis", "'empirical_arps_bdf', got 'bogus'"),
    (lambda: decline.fit_cumulative_time(cumulative(0), origin=ORIGIN, cumulative_origin_bbl=0,
                                         basis="surface", b=0.5, decline_bounds_per_day=(0, 1),
                                         max_iterations=0),
     "invalid_budget", "max_iterations", "1 or more, got 0"),
    (lambda: decline.fit_cumulative_time(cumulative(0), origin=ORIGIN, cumulative_origin_bbl=0,
                                         basis="surface", b=0.5, decline_bounds_per_day=(0, 1),
                                         max_iterations=1),
     "fit_not_converged", "max_iterations", "max_iterations=1 "),
    (lambda: decline.fit_rate_time(harmonic(), "x", origin=ORIGIN),
     "invalid_model", "spec", "got str"),
    (lambda: decline.fit_late(harmonic(), options(), origin=ORIGIN, bdf_since=ORIGIN,
                              bdf_until=day(75), basis="empirical_arps_bdf"),
     "invalid_model", "spec", "got RateTimeOptions"),
    (lambda: decline.fit_rate_time(harmonic(), options(), origin=ORIGIN, b=0.5, b_bounds=(0, 1)),
     "invalid_b", "b", "got b=0.5 and b_bounds=(0, 1)"),
    (lambda: decline.fit_rate_time(harmonic(), options(), origin=ORIGIN),
     "invalid_b", "b", "got b=None and b_bounds=None"),
])
def test_refusals_say_value_limit_and_field(call_, code, field, text):
    with pytest.raises(WellkitError) as error:
        call_()
    assert (error.value.code, error.value.field) == (code, field)
    assert text in str(error.value)
