"""Answers from doubtful data, through the installed public API. Every number is synthetic."""

import json
import warnings
from datetime import date, timedelta
from pathlib import Path

import pytest

from wellkit import ExperimentalWarning, WellkitError, decline, production
from wellkit.serialize import dumps, loads

with warnings.catch_warnings():
    warnings.simplefilter("ignore", ExperimentalWarning)
    from wellkit.diagnostics import hall_plot, hall_slope
    from wellkit.fluids import BlackOil, heavy_oil
    from wellkit.production_clock import MonthlyReport, prepare_monthly_history
    from wellkit.well import WellTest, calibrate_inflow


CASES = Path(__file__).resolve().parents[1] / "specs/cases"
HALL = json.loads((CASES / "hall-plot.json").read_text(encoding="utf-8"))
INFLOW = json.loads((CASES / "well-inflow.json").read_text(encoding="utf-8"))
GOOD_TESTS = (WellTest(date(2025, 6, 10), 220.0, 0.09, 504.15),
              WellTest(date(2025, 9, 15), 240.0, 0.125, 552.86))
BAD_TEST = WellTest(date(2025, 11, 1), 90.0, 0.11, 324.19)


def inflow(tests=GOOD_TESTS, *, bubblepoint=300.0, errors=(100.0, 50.0, 0.1)):
    return calibrate_inflow(
        tests, reservoir_pressure_psia=1400.0, bubblepoint_pressure_psia=bubblepoint,
        reservoir_pressure_uncertainty_psi=errors[0],
        bottomhole_pressure_uncertainty_psi=errors[1], rate_uncertainty_fraction=errors[2])


def injection(pressures, active=(10, 10, 10, 10)):
    """Four synthetic months of 1000 bbl and one average injection pressure for each."""
    reports = []
    for month, days in zip(range(1, 5), active):
        stop = date(2024, month + 1, 1)
        reports.append(MonthlyReport(date(2024, month, 1), stop, stop, 1000, days))
    rows = prepare_monthly_history(reports, start=date(2024, 1, 1), cutoff=date(2024, 5, 1))
    return rows, list(pressures)


def plot(pressures=(1100, 1200, 1300, 1400), reservoir=1000, **changes):
    rows, values = injection(pressures, **changes)
    return hall_plot(rows, values, reservoir_pressure_psi=reservoir, prior_volume=0,
                     smoothing_decades=0.0)


def slope(series):
    return hall_slope(series, start_volume=0, stop_volume=10_000)


# Inflow: a test that is not representative, and a range that looks exact.

def test_inflow_from_tests_that_agree_carries_no_diagnostic():
    assert inflow().diagnostics == ()


def test_inflow_says_the_tests_disagree_beyond_the_declared_errors():
    result = inflow(GOOD_TESTS + (BAD_TEST,))
    assert round(inflow().max_liquid_rate_stb_per_d) == 334
    assert round(result.max_liquid_rate_stb_per_d) == 235
    assert result.diagnostics == ("tests_disagree",)


def test_inflow_from_one_test_without_declared_errors_says_both():
    result = inflow(GOOD_TESTS[:1], errors=(0, 0, 0))
    assert result.max_liquid_rate_low_stb_per_d == result.max_liquid_rate_high_stb_per_d
    assert result.diagnostics == ("single_test", "no_declared_uncertainty")


def test_inflow_from_one_test_with_declared_errors_says_it_is_one():
    assert inflow(GOOD_TESTS[:1]).diagnostics == ("single_test",)


def test_equal_tests_without_declared_errors_do_not_disagree():
    result = inflow((GOOD_TESTS[0], GOOD_TESTS[0]), errors=(0, 0, 0))
    assert result.diagnostics == ("no_declared_uncertainty",)


# Hall: a reservoir pressure above the injection pressure, and no injecting days.

def test_hall_slope_says_the_reservoir_pressure_is_not_below_the_injection_pressure():
    result = slope(plot(reservoir=2000))
    assert result.slope_psi_days_per_volume < 0
    assert result.diagnostics == ("nonpositive_pressure_difference",)


def test_hall_slope_flags_one_such_period_even_when_the_slope_stays_positive():
    result = slope(plot((1500, 1500, 900, 1500)))
    assert result.slope_psi_days_per_volume > 0
    assert result.diagnostics == ("nonpositive_pressure_difference",)


def test_hall_slope_ignores_a_period_that_does_not_enter_the_slope():
    assert slope(plot((900, 1500, 1500, 1500))).diagnostics == ()


def test_hall_slope_compares_nothing_when_the_reservoir_pressure_is_omitted():
    assert slope(plot((900, 0, 900, 900), reservoir="omitted")).diagnostics == ()


def test_hall_slope_at_a_constant_pressure_below_the_reservoir_pressure():
    result = slope(plot((900,) * 4))
    case = HALL["against_the_reservoir"]
    assert result.slope_psi_days_per_volume == case["slope"]
    assert list(result.diagnostics) == case["diagnostics"]


@pytest.mark.parametrize("case", INFLOW["agreement"], ids=lambda case: str(case["rates"]))
def test_inflow_tests_disagree_only_when_their_ranges_part(case):
    tests = tuple(WellTest(date(2025, 6, day), rate, 0, 500)
                  for day, rate in enumerate(case["rates"], 1))
    result = calibrate_inflow(tests, reservoir_pressure_psia=1000, bubblepoint_pressure_psia=0,
                              reservoir_pressure_uncertainty_psi=0,
                              bottomhole_pressure_uncertainty_psi=0, rate_uncertainty_fraction=0.1)
    assert list(result.diagnostics) == case["diagnostics"]


def test_hall_plot_without_injecting_days_refuses_and_says_why():
    with pytest.raises(WellkitError, match="active_days") as error:
        plot(active=(None,) * 4)
    assert error.value.code == "insufficient_points"
    assert error.value.context["excluded"] == {"missing_exposure": 4}
    restored = loads(dumps(error.value))
    assert restored.context == error.value.context


# Stable functions and joins the library leaves to the caller: what the documents tell them.

def test_documented_route_for_a_partial_month():
    covered = date(2025, 6, 21)
    rows = prepare_monthly_history(
        [MonthlyReport(date(2025, 6, 1), covered, covered, 2000, 20)],
        start=date(2025, 6, 1), cutoff=date(2025, 7, 1))
    assert rows[0].incomplete_coverage
    history = [decline.MonthlyVolume(rows[0].month, rows[0].volume, complete=False)]
    with pytest.raises(WellkitError) as error:
        decline.fit_monthly(history, decline.Exponential())
    assert error.value.code == "partial_month"


def monthly(*volumes):
    return [decline.MonthlyVolume(date(2024, month, 1), volume)
            for month, volume in enumerate(volumes, 1)]


def test_documented_route_for_a_shut_in_month():
    history = monthly(3100, 0, 2900, 2700, 2600)
    arguments = dict(as_of=date(2024, 5, 31), months=2)
    with pytest.raises(WellkitError) as error:
        production.forecast_monthly(history, decline.Exponential(), **arguments)
    assert error.value.code == "measured_zero"
    zeros = [row.month for row in history if row.volume_bbl == 0]
    assert zeros == [date(2024, 2, 1)]
    after = (zeros[-1] + timedelta(32)).replace(day=1)
    result = production.forecast_monthly(history, decline.Exponential(), start=after, **arguments)
    assert result.used_months[0] == date(2024, 3, 1)


@pytest.mark.parametrize("model", [
    decline.Exponential(),
    decline.WeightedExponential(half_life_months=6),
    decline.Hyperbolic(b=0.5),
], ids=lambda model: type(model).__name__)
def test_documented_route_for_an_estimated_month(model):
    # A synthetic hyperbolic decline with one month replaced by an estimate 15 % high.
    curve = decline.Arps(date(2024, 1, 1), 200.0, 0.01, 0.5)
    starts = [date(2024, month, 1) for month in range(1, 10)]
    history = monthly(*(curve.volume(start, stop) for start, stop in zip(starts, starts[1:])))
    estimated = {date(2024, 3, 1)}
    history[2] = decline.MonthlyVolume(date(2024, 3, 1), history[2].volume_bbl * 1.15)
    arguments = dict(as_of=date(2024, 8, 31), months=2)
    every = production.forecast_monthly(history, model, **arguments)
    assert estimated <= set(every.used_months)
    measured = production.forecast_monthly(
        [row for row in history if row.month not in estimated], model, **arguments)
    assert estimated.isdisjoint(measured.used_months)
    assert measured.forecast[-1].cumulative_bbl != every.forecast[-1].cumulative_bbl


def test_documented_check_of_a_declared_bubblepoint():
    oil = BlackOil(temperature_f=140, stock_tank_api=12.5, gas_specific_gravity=0.8,
                   solution_gor_at_bubblepoint_scf_stb=60)
    estimate = heavy_oil(oil, pressure_psia=600,
                         correlation_set="de_ghetto_1995_heavy").bubblepoint_pressure_psia
    assert round(estimate) == 659
    assert round(inflow(bubblepoint=estimate).max_liquid_rate_stb_per_d) == 296
