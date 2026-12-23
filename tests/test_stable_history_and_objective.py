"""Hand-worked cases for prepare_monthly_history and statistical_decline.objective.

Wellkit defines both methods, so every expectation is arithmetic written out here.
"""

import subprocess
import sys
from dataclasses import replace
from datetime import date
from math import log, pi
from typing import get_args, get_type_hints

import pytest

from wellkit import WellkitError, call, dumps, loads, to_dict
from wellkit.production_clock import MonthlyReport, prepare_monthly_history
from wellkit.statistical_decline import Noise, Observation, PowerLoss, Weights, objective


def month(number):
    return date(2024, number, 1)


REPORTS = (
    MonthlyReport(month(1), month(2), month(2), 620, 20),
    MonthlyReport(month(2), month(3), month(3), 580, 29),
    # March has no report.
    MonthlyReport(month(4), date(2024, 4, 16), month(5), 150, 10),
    MonthlyReport(month(5), month(6), month(6), 0, 10),
    MonthlyReport(month(6), month(7), month(7), 0, 0),
    MonthlyReport(month(7), month(8), month(8), 310, 31),
    # A revision of January released after the cutoff.
    MonthlyReport(month(1), month(2), month(9), 930, 20),
)


@pytest.mark.parametrize("window", [
    {"start": 10**5000}, {"cutoff": 10**5000}, {"as_of": 10**5000},
])
def test_absurd_dates_raise_wellkit_errors(window):
    with pytest.raises(WellkitError) as error:
        prepare_monthly_history([], **{"start": month(1), "cutoff": month(3), **window})
    assert error.value.code == "invalid_history"


@pytest.mark.parametrize("change", [{"month": 10**5000}, {"through": 10**5000}])
def test_absurd_report_dates_raise_wellkit_errors(change):
    with pytest.raises(WellkitError) as error:
        prepare_monthly_history([replace(REPORTS[0], **change)], start=month(1), cutoff=month(3))
    assert error.value.code == "invalid_history"


def test_missing_partial_leap_and_zero_months():
    jan, feb, mar, apr, may, jun, jul = prepare_monthly_history(
        REPORTS, start=month(1), cutoff=month(8))
    # January: 620/31 = 20 per calendar day, 620/20 = 31 per active day.
    assert (jan.calendar_rate, jan.active_rate, jan.availability) == (20, 31, 20 / 31)
    # Midpoints: 31 - 31/2 = 15.5 calendar days, 20 - 20/2 = 10 active days.
    assert (jan.calendar_age_days, jan.productive_age_days) == (15.5, 10)
    # Leap February: 31 + 29 = 60 elapsed, 580/29 = 20, midpoint 60 - 14.5 = 45.5,
    # productive (20 + 29) - 14.5 = 34.5.
    assert (feb.calendar_days, feb.elapsed_days, feb.calendar_rate, feb.active_rate) == (29, 60, 20, 20)
    assert (feb.calendar_age_days, feb.productive_age_days) == (45.5, 34.5)
    # March has no data and nothing is filled in. 91 - 31/2 = 75.5.
    assert mar.exclusion == "missing_report" and mar.volume is mar.calendar_rate is None
    assert mar.calendar_age_days == 75.5 and mar.productive_age_days is None
    # April covers 15 of 30 days: 150/15 = 10, 150/10 = 15, availability 10/15.
    assert (apr.calendar_rate, apr.active_rate, apr.availability) == (10, 15, 10 / 15)
    assert apr.exclusion == "incomplete_coverage" and apr.calendar_days == 30
    # Zero volume with 10 active days is a measurement. Zero days is a closure.
    assert (may.volume, may.calendar_rate, may.active_rate, may.exclusion) == (0, 0, 0, "measured_zero")
    assert jun.closed and jun.active_rate is None and jun.exclusion == "closed"
    # July is the first eligible row after a break since February: 213 - 15.5.
    assert jul.restart and not feb.restart and jul.exclusion is None
    assert jul.calendar_age_days == 197.5 and jul.productive_age_days is None


def test_cutoff_inside_a_month_and_later_releases():
    cutoff = date(2024, 3, 11)
    rows = prepare_monthly_history(
        [*REPORTS, MonthlyReport(month(3), cutoff, cutoff, 100, 8)], start=month(1), cutoff=cutoff)
    # 10 days of March: 100/10 = 10, 100/8 = 12.5, midpoint 31 + 29 + 10 - 5 = 65.
    assert (rows[2].calendar_days, rows[2].calendar_rate, rows[2].active_rate) == (10, 10, 12.5)
    assert rows[2].calendar_age_days == 65 and not rows[2].incomplete_coverage
    assert rows[0].volume == 620
    revised = prepare_monthly_history(REPORTS, start=month(1), cutoff=month(2), as_of=month(9))
    assert revised[0].volume == 930 and revised[0].available_on == month(9)


@pytest.mark.parametrize("reports, code, field", [
    ([replace(REPORTS[0], volume=-1)], "invalid_history", "volume"),
    ([replace(REPORTS[0], volume=10**5000)], "numeric_range", "volume"),
    ([replace(REPORTS[0], active_days=32)], "conflicting_history", "active_days"),
    ([replace(REPORTS[0], active_days=0)], "conflicting_history", "volume"),
    ([replace(REPORTS[0], through=None)], "invalid_history", "through"),
    ([replace(REPORTS[0], month=None)], "invalid_history", "month"),
    ([replace(REPORTS[0], available_on=date(2024, 1, 15))], "invalid_history", "available_on"),
    ([REPORTS[0], REPORTS[0]], "conflicting_history", "available_on"),
    ([None], "invalid_history", "reports"),
    (None, "invalid_history", None),
])
def test_history_rejections(reports, code, field):
    with pytest.raises(WellkitError) as error:
        prepare_monthly_history(reports, start=month(1), cutoff=month(8))
    assert error.value.code == code
    assert error.value.field == field


# theta = (ln 10000, ln 100, 0) gives q0 = 10000/100 = 100, b = 0.5 and
# D = (1/100)/(1 - 0.5) = 0.02, so q(t) = 100/(1 + 0.01 t)^2: 100 at 0 and 25 at 100.
THETA = (log(10000), log(100), 0.)
ROWS = (Observation(0, 110, 1), Observation(100, 20, .5))
EQUAL = Weights(half_life=None, availability_power=0)
BY_EXPOSURE = Weights(half_life=None, availability_power=1)


@pytest.mark.parametrize("weights, expected", [
    # Raw (1, 0.5) already sums to the total availability 1.5.
    (BY_EXPOSURE, (1, .5)),
    # availability_power 0 removes exposure: (1, 1) scaled to 1.5.
    (EQUAL, (.75, .75)),
    # Raw (1^2 * 2^-1, 0.5^2 * 2^0) = (0.5, 0.25), scaled by 1.5/0.75 = 2.
    (Weights(half_life=100, availability_power=2), (1, .5)),
    # 2^(-100/0.05) = 2^-2000 underflows to a weight of exactly zero.
    (Weights(half_life=.05, availability_power=1), (0, 1.5)),
])
def test_rate_power_loss_and_weights(weights, expected):
    result = objective(THETA, ROWS, loss=PowerLoss(power=2, scale="rate"), weights=weights)
    assert result.weights == pytest.approx(expected)
    # Curve minus observed rate is (-10, 5). Its derivative in theta[0] is the curve
    # rate (100, 25), so the first gradient entry is 2 w1 (-10) 100 + 2 w2 (5) 25.
    assert result.gradient[0] == pytest.approx(-2000 * expected[0] + 250 * expected[1])
    assert result.data == pytest.approx(expected[0] * 100 + expected[1] * 25)
    assert result.total == result.data and result.penalty == 0
    assert len(result.gradient) == 3


def test_power_one_and_log_scale():
    absolute = objective(THETA, ROWS, loss=PowerLoss(1, "rate"), weights=BY_EXPOSURE)
    assert absolute.data == pytest.approx(1 * 10 + .5 * 5)
    # sign(residual) times the curve rate: 1 (-1) 100 + 0.5 (+1) 25 = -87.5.
    assert absolute.gradient[0] == pytest.approx(-87.5)
    logarithmic = objective(THETA, ROWS, loss=PowerLoss(2, "log"), weights=BY_EXPOSURE)
    assert logarithmic.data == pytest.approx(log(100/110)**2 + .5 * log(25/20)**2)


def test_noise_likelihood_with_a_known_lag():
    # p = 2 gives ln(a) + ln(pi)/2 + (v/a)^2 with a = sigma sqrt(tau): 0.5 and 0.25.
    # Each weight is (1 + 0.25)/2 = 0.625 and phi = 0, so v = ln(observed/curve).
    half = Observation(100, 20, .25)
    result = objective(THETA, (ROWS[0], half), loss=Noise(sigma=.5, phi=0, p=2),
                       weights=EQUAL, previous_residual=0)
    first = log(.5) + log(pi)/2 + 4 * log(1.1)**2
    second = log(.25) + log(pi)/2 + 16 * log(.8)**2
    assert result.data == pytest.approx(.625 * (first + second))
    assert result.weights == (.625, .625) and len(result.gradient) == 6


def test_noise_likelihood_at_the_boundary_and_after_a_restart():
    # sigma = 0.8, phi = 0.6, p = 2: the stationary variance is
    # 0.64 / (2 (1 - 0.36)) = 0.5, so a boundary term is ln(pi)/2 + r^2.
    noise = Noise(sigma=.8, phi=.6, p=2)
    weights = BY_EXPOSURE
    r1, r2 = log(1.1), log(.8)
    linked = objective(THETA, ROWS, loss=noise, weights=weights)
    # Second row: v = r2 - 0.6 r1 and a = 0.8 sqrt(0.5), so a^2 = 0.32.
    assert linked.data == pytest.approx(
        1 * (log(pi)/2 + r1**2) + .5 * (log(.32)/2 + log(pi)/2 + (r2 - .6*r1)**2 / .32))
    reset = objective(THETA, (ROWS[0], replace(ROWS[1], restart=True)), loss=noise, weights=weights)
    assert reset.data == pytest.approx(1 * (log(pi)/2 + r1**2) + .5 * (log(pi)/2 + r2**2))


def test_weights_and_loss_have_no_defaults():
    with pytest.raises(TypeError):
        Weights()
    with pytest.raises(TypeError):
        PowerLoss()
    with pytest.raises(TypeError):
        objective(THETA, ROWS, loss=PowerLoss(2, "log"))


GOOD = dict(theta=THETA, observations=ROWS, loss=PowerLoss(2, "log"), weights=EQUAL)


@pytest.mark.parametrize("change, code, field", [
    ({"theta": None}, "invalid_statistical_input", None),
    ({"theta": (1, 2)}, "invalid_statistical_input", "theta"),
    ({"theta": (10**5000, 1, 0)}, "invalid_statistical_input", "theta"),
    ({"theta": (1e308, -1e308, 0)}, "numeric_range", None),
    ({"observations": ()}, "invalid_statistical_input", "observations"),
    ({"observations": ROWS[::-1]}, "invalid_statistical_input", "observations"),
    ({"loss": "log"}, "invalid_statistical_input", "loss"),
    ({"weights": None}, "invalid_statistical_input", "weights"),
    ({"prior": 1}, "invalid_statistical_input", "prior"),
    ({"previous_residual": 0}, "invalid_statistical_input", "previous_residual"),
])
def test_objective_rejections(change, code, field):
    with pytest.raises(WellkitError) as error:
        objective(**{**GOOD, **change})
    assert error.value.code == code
    assert field is None or error.value.field == field


@pytest.mark.parametrize("build", [
    lambda: Observation(0, 0, 1),
    lambda: Observation(0, 1, 0),
    lambda: Weights(half_life=0, availability_power=0),
    lambda: Weights(half_life=None, availability_power=10**5000),
    lambda: PowerLoss(3, "log"),
    lambda: PowerLoss(2, []),
    lambda: Noise(1, 1, 2),
])
def test_record_rejections(build):
    with pytest.raises(WellkitError) as error:
        build()
    assert error.value.code == "invalid_statistical_input"


def test_call_matches_python_for_both_operations():
    wire = lambda value: to_dict(value)
    rows = prepare_monthly_history(REPORTS, start=month(1), cutoff=month(8))
    reply = call("production_clock.prepare_monthly_history", {
        "reports": [wire(report) for report in REPORTS], "start": "2024-01-01", "cutoff": "2024-08-01"})
    assert reply["ok"] and loads(dumps(rows)) == rows
    assert [loads(dumps(row)) for row in rows] == list(rows)
    assert reply["result"] == to_dict(rows)
    for loss in (PowerLoss(1.5, "rate"), Noise(.5, .2, 1.5)):
        result = objective(**{**GOOD, "loss": loss})
        reply = call("statistical_decline.objective", {
            "theta": list(THETA), "observations": [wire(row) for row in ROWS],
            "loss": wire(loss), "weights": wire(EQUAL)})
        assert reply["ok"], reply
        assert reply["result"] == to_dict(result) and loads(dumps(result)) == result


def test_prior_is_experimental_in_the_signature_and_refused_by_call():
    hint = get_type_hints(objective)["prior"]
    assert get_args(hint)[0].__module__ == "wellkit.statistical_decline"
    reply = call("statistical_decline.objective", {
        "theta": list(THETA), "observations": [to_dict(row) for row in ROWS],
        "loss": to_dict(PowerLoss(2, "log")), "weights": to_dict(EQUAL),
        "prior": {"wellkit": "0.6.0", "type": "statistical_decline.Prior", "data": {}}})
    assert (reply["error"]["code"], reply["error"]["field"]) == ("experimental_operation", "prior")
    assert reply["error"]["message"] == (
        "experimental_operation: prior = Prior. Expected an option with a stable call contract")


def test_stable_path_is_silent_and_experimental_neighbours_warn():
    code = """
import warnings
from datetime import date
from wellkit import ExperimentalWarning, call, dumps, loads, to_dict
warnings.filterwarnings("error", category=ExperimentalWarning)
from wellkit.production_clock import MonthlyReport, prepare_monthly_history
from wellkit.statistical_decline import Observation, PowerLoss, Weights, objective

report = MonthlyReport(date(2024, 1, 1), date(2024, 2, 1), date(2024, 2, 1), 310, 31)
rows = prepare_monthly_history([report], start=date(2024, 1, 1), cutoff=date(2024, 3, 1))
assert loads(dumps(rows)) == rows
assert call("production_clock.prepare_monthly_history",
            {"reports": [to_dict(report)], "start": "2024-01-01", "cutoff": "2024-03-01"})["ok"]
args = dict(theta=(1, 1, 0), observations=[Observation(0, 1, 1)], loss=PowerLoss(2, "log"),
            weights=Weights(None, 0))
assert loads(dumps(objective(**args))) == objective(**args)
assert call("statistical_decline.objective", {
    "theta": [1, 1, 0], "observations": [to_dict(Observation(0, 1, 1))],
    "loss": to_dict(PowerLoss(2, "log")), "weights": to_dict(Weights(None, 0))})["ok"]

from wellkit import production_clock, statistical_decline
for module, names in ((production_clock, ("interpolate_monthly_history", "HistoryInterpolation")),
                      (statistical_decline, ("fit_monthly", "Prior"))):
    for name in names:
        try:
            getattr(module, name)
        except ExperimentalWarning as error:
            assert name in str(error)
        else:
            raise AssertionError(name)
# Filling warns at the call even after another export of its module has warned.
try:
    vars(production_clock)["interpolate_monthly_history"](
        rows, interpolation=vars(production_clock)["HistoryInterpolation"](1))
except ExperimentalWarning as error:
    assert "interpolate_monthly_history" in str(error)
else:
    raise AssertionError("interpolate_monthly_history")
# A Prior already in hand still warns at the call.
prior = vars(statistical_decline)["Prior"]()
try:
    objective(**args, prior=prior)
except ExperimentalWarning as error:
    assert "Prior" in str(error)
else:
    raise AssertionError("Prior")
# The fit uses its own route and never warns by itself.
reports = [MonthlyReport(date(2024, m, 1), date(2024, m + 1, 1), date(2024, m + 1, 1),
                         900 - 80 * m, 25) for m in range(1, 9)]
fit = vars(statistical_decline)["fit_monthly"](
    reports, start=date(2024, 1, 1), cutoff=date(2024, 9, 1), clock="productive", time_unit="day")
assert fit.success
"""
    subprocess.run([sys.executable, "-I", "-c", code], check=True)
