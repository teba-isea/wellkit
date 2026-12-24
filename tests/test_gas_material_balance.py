"""Gas in place from p/z through the public API: published cases, known answers and refusals."""
import json
import runpy
import warnings
from dataclasses import replace
from math import inf, nan
from pathlib import Path

import numpy as np
import pytest

from wellkit import ExperimentalWarning, WellkitError

with warnings.catch_warnings():
    warnings.simplefilter("ignore", ExperimentalWarning)
    from wellkit.reservoir import GasMaterialBalancePoint, gas_material_balance

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "specs/cases/gas-material-balance.json").read_text(encoding="utf-8"))
EVALUATION = runpy.run_path(str(ROOT / "evaluation/evaluate_gas_material_balance.py"))
PSI, SCF = 6894.757293168, 0.028316846592
BILLION = 1e9 * SCF


def point(time, pressure_psia, z, gas_m3):
    return GasMaterialBalancePoint(time_s=time, pressure_pa=float(pressure_psia * PSI),
                                   z_factor=z, cumulative_gas_m3=float(gas_m3))


def solve(points, error=10, **changes):
    arguments = dict(pressure_error_pa=error * PSI, initial_pressure_error_pa=error * PSI,
                     production_relative_error=0.01, z_relative_error=0.0)
    return gas_material_balance(points, **arguments | changes)


def volumetric(gas_in_place, produced, start=5000.0):
    """Exact points with Z = 1 at evenly spaced times."""
    return [point(index, start * (1 - gas / gas_in_place), 1.0, gas)
            for index, gas in enumerate(produced)]


def rejected(*args, **kwargs):
    with pytest.raises(WellkitError) as caught:
        solve(*args, **kwargs)
    return caught.value


# Published cases.

def test_bell_gas_field():
    case = DATA["bell"]
    points = [point(index, pressure, z, gas * SCF)
              for index, (pressure, z, gas) in enumerate(case["rows"])]
    result = solve(points)
    gas = result.gas_in_place_m3 / SCF
    pressure, z, _ = case["rows"][0]
    volume = (gas * case["standard_pressure_psia"] / case["standard_temperature_rankine"]
              * z * case["temperature_rankine"] / pressure)
    assert volume == pytest.approx(case["printed_pore_volume_cubic_feet"], abs=0.005e6)
    assert [limit / SCF / 1e9 for limit in result.gas_in_place_interval_m3] == pytest.approx(
        [9.63, 11.11], abs=0.0051)
    assert result.status == "conditional"
    assert result.reasons == ("too_few_points", "missing_drive_not_excluded")
    assert result.lowest_gas_in_place_m3 is result.error_probability is None
    assert result.trend_probability is None
    # A Z that drifts by 1 % widens the limits and leaves G.
    wider = solve(points, z_relative_error=0.01)
    assert wider.gas_in_place_m3 == result.gas_in_place_m3
    assert wider.gas_in_place_interval_m3[1] > 1.1 * result.gas_in_place_interval_m3[1]


def offshore_louisiana(count):
    rows = DATA["offshore_louisiana"]["rows"][:count + 1]
    return solve([point(index, ratio, 1.0, gas * BILLION)
                  for index, (gas, ratio) in enumerate(rows)], error=50)


@pytest.mark.parametrize("count, gas, low, high", [
    (3, 571, 474, 718), (5, 619, 557, 696), (8, 631, 592, 676), (10, 618, 588, 652)])
def test_offshore_louisiana_is_conditional_and_too_high(count, gas, low, high):
    result = offshore_louisiana(count)
    assert result.status == "conditional"
    assert "missing_drive_not_excluded" in result.reasons
    assert result.lowest_gas_in_place_m3 is None
    assert result.gas_in_place_m3 / BILLION == pytest.approx(gas, abs=0.51)
    assert [limit / BILLION for limit in result.gas_in_place_interval_m3] == pytest.approx(
        [low, high], abs=0.51)
    assert result.gas_in_place_m3 / BILLION > max(
        DATA["offshore_louisiana"]["published_gas_in_place_bscf"])


@pytest.mark.parametrize("count", [11, 12, 13])
def test_offshore_louisiana_gets_no_number_once_it_bends(count):
    result = offshore_louisiana(count)
    assert result.status == "not_determined" and "residual_trend" in result.reasons
    assert result.gas_in_place_m3 is result.gas_in_place_interval_m3 is None
    assert all(row.line_p_over_z_pa is row.residual_pa is None for row in result.rows)
    assert result.rows[1].p_over_z_pa == pytest.approx(7422.809 * PSI)


# Known answers.

@pytest.mark.parametrize("count", [1, 2, 3, 12])
def test_exact_histories(count):
    result = solve(volumetric(80.0, np.linspace(0, 48, count + 1)))
    assert result.gas_in_place_m3 == pytest.approx(80, rel=1e-12)
    low, high = result.gas_in_place_interval_m3
    assert low < 80 < high
    assert ("too_few_points" in result.reasons) == (count < 4)
    assert all(row.residual_pa == pytest.approx(0, abs=1e-3) for row in result.rows)


def test_a_long_accurate_history_is_consistent_with_a_volumetric_reservoir():
    result = solve(volumetric(80.0, np.linspace(0, 48, 13)))
    assert (result.status, result.reasons) == ("consistent_with_volumetric", ())
    assert 80 / 1.25 < result.lowest_gas_in_place_m3 <= result.gas_in_place_interval_m3[0]


@pytest.mark.parametrize("points", [
    volumetric(80.0, np.linspace(0, 48, 13)), volumetric(80.0, [0, 20]),
    volumetric(80.0, [0, 0.5, 1.0])])
def test_every_result_says_that_the_pressures_were_not_verified(points):
    assert solve(points).diagnostics == ("pressures_not_verified_as_reservoir_average",)


def test_short_shut_ins_on_a_straight_line_are_only_told_by_the_diagnostic():
    # The true G is 80. Each shut-in reads half as much again of the true fall of pressure.
    points = [replace(p, pressure_pa=5000 * PSI - 1.5 * (5000 * PSI - p.pressure_pa))
              for p in volumetric(80.0, np.linspace(0, 40, 13))]
    result = solve(points)
    assert result.gas_in_place_m3 == pytest.approx(80 / 1.5, rel=1e-12)
    assert (result.status, result.reasons) == ("consistent_with_volumetric", ())
    assert result.gas_in_place_interval_m3[1] < 80
    assert result.diagnostics == ("pressures_not_verified_as_reservoir_average",)


def test_known_influx_makes_the_line_too_high_and_the_lower_limit_covers_it():
    # Water in equilibrium enters 0.4 of the pressure fall, as a fraction of the gas volume.
    ratio = np.linspace(1, 0.6, 9)
    gas = 80.0 * (1 - ratio * (1 - 0.4 * (1 - ratio)))
    result = solve([point(index, 5000 * r, 1.0, g) for index, (r, g) in enumerate(
        zip(ratio, gas))], error=100)
    assert result.gas_in_place_m3 > 1.2 * 80
    assert result.status == "conditional"
    assert result.lowest_gas_in_place_m3 is None or result.lowest_gas_in_place_m3 < 80


def test_units_do_not_matter():
    points = volumetric(80.0, np.linspace(0, 40, 9))
    scaled = [replace(p, cumulative_gas_m3=p.cumulative_gas_m3 * 1e9, time_s=p.time_s * 3e7)
              for p in points]
    first, second = solve(points), solve(scaled)
    assert second.gas_in_place_m3 == pytest.approx(first.gas_in_place_m3 * 1e9, rel=1e-12)
    assert second.lowest_gas_in_place_m3 == pytest.approx(
        first.lowest_gas_in_place_m3 * 1e9, rel=1e-9)
    assert first.reasons == second.reasons


def test_a_constant_error_of_z_cancels():
    points = volumetric(80.0, np.linspace(0, 40, 9))
    moved = [replace(p, z_factor=1.03) for p in points]
    assert solve(moved).gas_in_place_m3 == pytest.approx(80, rel=1e-12)


def test_simulated_histories():
    # The spec has 2000 histories per case. These few guard the rules, with bounds five
    # standard deviations wide around its shares.
    rng = np.random.default_rng(3)
    count, inside, answers = 150, 0, 0
    for case in ("volumetric", "lagging aquifer", "linear aquifer", "rock and water, constant"):
        pressure, final = EVALUATION["simulate"](case, count, rng)
        for index in range(count):
            result, *_ = EVALUATION["answer"](pressure[:, index], final[index],
                                              int(rng.integers(1, 21)), 30.0, case, rng)
            if result.status == "consistent_with_volumetric":
                assert result.gas_in_place_m3 == pytest.approx(1e9, rel=0.25)
            if result.lowest_gas_in_place_m3 is not None:
                assert result.lowest_gas_in_place_m3 <= 1e9
            if case == "volumetric" and result.gas_in_place_m3 is not None:
                low, high = result.gas_in_place_interval_m3
                answers += 1
                inside += low <= 1e9 <= high
    assert answers > 0.88 * count and inside > 0.85 * answers


# Reasons for no number.

@pytest.mark.parametrize("points, error, reason", [
    (volumetric(80.0, [0, 0.5, 1.0]), 20, "small_pressure_drop"),
    (volumetric(80.0, [0, 5, 8]), 100, "wide_interval"),
    ([point(0, 5000, 1, 0), point(1, 5100, 1, 5)], 10, "unphysical_estimate"),
    ([point(0, 5000, 1, 0), point(1, 5000, 1, 5)], 10, "unphysical_estimate"),
    ([point(i, 5000 * (1 - i / 10) ** 2, 1, 5.0 * i) for i in range(8)], 10, "residual_trend")])
def test_no_number(points, error, reason):
    result = solve(points, error=error)
    assert result.status == "not_determined" and reason in result.reasons
    assert result.gas_in_place_m3 is result.lowest_gas_in_place_m3 is None


def test_scatter_above_the_declared_errors_widens_the_limits():
    points = volumetric(80.0, np.linspace(0, 40, 9))
    noisy = [replace(p, pressure_pa=p.pressure_pa + (index % 2 * 2 - 1) * 60 * PSI * (index > 0))
             for index, p in enumerate(points)]
    calm, result = solve(points), solve(noisy)
    assert "scatter_above_errors" in result.reasons and result.error_probability < 0.01
    assert np.ptp(result.gas_in_place_interval_m3) > 2 * np.ptp(calm.gas_in_place_interval_m3)


# Rejections.

START, LATER = volumetric(80.0, [0, 20])


@pytest.mark.parametrize("points, code, field", [
    ([START], "insufficient_observations", "points"),
    (volumetric(2000.0, range(1025)), "history_limit", "points"),
    (None, "invalid_observation", "points"),
    ([START, (1, 2, 3, 4)], "invalid_observation", "points[1]"),
    ([replace(START, cumulative_gas_m3=1), LATER], "invalid_observation",
     "points[0].cumulative_gas_m3"),
    ([replace(START, time_s=1), LATER], "invalid_observation", "points[0].time_s"),
    ([START, replace(LATER, time_s=0)], "invalid_time", "points[1].time_s"),
    ([START, LATER, replace(LATER, time_s=2, cumulative_gas_m3=19)], "invalid_observation",
     "points[2].cumulative_gas_m3"),
    ([START, replace(LATER, cumulative_gas_m3=0)], "invalid_observation",
     "points[1].cumulative_gas_m3"),
    ([START, replace(LATER, z_factor=0)], "invalid_observation", "points[1].z_factor"),
    ([START, replace(LATER, pressure_pa=nan)], "invalid_observation", "points[1].pressure_pa"),
    ([START, replace(LATER, pressure_pa=True)], "invalid_observation", "points[1].pressure_pa"),
    ([START, replace(LATER, cumulative_gas_m3=1e-320)], "model_range", "points")])
def test_rejected_points(points, code, field):
    error = rejected(points)
    assert (error.code, error.field) == (code, field)


@pytest.mark.parametrize("name", ["pressure_error_pa", "initial_pressure_error_pa",
                                  "production_relative_error", "z_relative_error"])
@pytest.mark.parametrize("value", [-1, inf, None, "1"])
def test_rejected_errors(name, value):
    error = rejected([START, LATER], **{name: value})
    assert (error.code, error.field) == ("invalid_error", name)


def test_the_pressure_error_cannot_be_zero():
    assert rejected([START, LATER], pressure_error_pa=0).code == "invalid_error"
