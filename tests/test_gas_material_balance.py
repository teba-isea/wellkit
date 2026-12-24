"""Gas in place from p/z through the public API: published cases, known answers and refusals."""
import json
import runpy
from dataclasses import replace
from math import inf, nan, sqrt
from pathlib import Path

import numpy as np
import pytest

from wellkit import WellkitError
from wellkit.reservoir import GasMaterialBalancePoint, gas_material_balance

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "specs/cases/gas-material-balance.json").read_text(encoding="utf-8"))
EVALUATION = runpy.run_path(str(ROOT / "evaluation/evaluate_gas_material_balance.py"))
PSI, SCF = 6894.757293168, 0.028316846592
BILLION = 1e9 * SCF


ALWAYS = ("undeclared_drives_not_excluded", "pressures_not_verified_as_reservoir_average")


def point(pressure_psia, z, gas_m3):
    return GasMaterialBalancePoint(pressure_pa=float(pressure_psia * PSI),
                                   z_factor=z, cumulative_gas_m3=float(gas_m3))


def solve(points, error=10, **changes):
    arguments = dict(pressure_error_pa=error * PSI, initial_pressure_error_pa=error * PSI,
                     production_relative_error=0.01, z_relative_error=0.0)
    return gas_material_balance(points, **arguments | changes)


def volumetric(gas_in_place, produced, start=5000.0):
    """Exact points with Z = 1."""
    return [point(start * (1 - gas / gas_in_place), 1.0, gas) for gas in produced]


def rejected(*args, **kwargs):
    with pytest.raises(WellkitError) as caught:
        solve(*args, **kwargs)
    return caught.value


# Published cases.

def test_bell_gas_field():
    case = DATA["bell"]
    points = [point(pressure, z, gas * SCF) for pressure, z, gas in case["rows"]]
    result = solve(points)
    gas = result.gas_in_place_m3 / SCF
    pressure, z, _ = case["rows"][0]
    volume = (gas * case["standard_pressure_psia"] / case["standard_temperature_rankine"]
              * z * case["temperature_rankine"] / pressure)
    assert volume == pytest.approx(case["printed_pore_volume_cubic_feet"], abs=0.005e6)
    assert [limit / SCF / 1e9 for limit in result.gas_in_place_interval_m3] == pytest.approx(
        [9.63, 11.11], abs=0.0051)
    assert result.degrees_of_freedom == 0 and result.r_squared == pytest.approx(1)
    assert result.error_probability is result.trend_probability is None
    assert result.diagnostics == ALWAYS
    # A Z that drifts by 1 % widens the limits and leaves G.
    wider = solve(points, z_relative_error=0.01)
    assert wider.gas_in_place_m3 == result.gas_in_place_m3
    assert wider.gas_in_place_interval_m3[1] > 1.1 * result.gas_in_place_interval_m3[1]


@pytest.mark.parametrize("case", DATA["nist"]["cases"], ids=lambda case: case["name"])
def test_nist_certified_line_through_a_fixed_point(case):
    # y of the data set is the fall of p/z, in thousandths of the initial one, and x the gas.
    points = [point(5000, 1.0, 0)] + [point(5000 * (1 - y / 1000), 1.0, x) for y, x in case["rows"]]
    result = solve(points)
    assert 1000 / result.gas_in_place_m3 == pytest.approx(case["slope"], rel=1e-12)
    assert result.r_squared == pytest.approx(case["r_squared"], rel=1e-12)
    assert result.degrees_of_freedom == case["degrees_of_freedom"]
    deviation = sqrt(sum((row.residual_pa / (5 * PSI)) ** 2 for row in result.rows)
                     / result.degrees_of_freedom)
    assert deviation == pytest.approx(case["residual_standard_deviation"], rel=1e-11)


def offshore_louisiana(count):
    rows = DATA["offshore_louisiana"]["rows"][:count + 1]
    return solve([point(ratio, 1.0, gas * BILLION) for gas, ratio in rows], error=50)


@pytest.mark.parametrize("count", [5, 8, 10])
def test_offshore_louisiana_is_straight_and_too_high(count):
    # An abnormally pressured reservoir: the limits of the line leave the published answers out.
    result = offshore_louisiana(count)
    case = DATA["offshore_louisiana"]
    (_, first), *rows = case["rows"][:count + 1]
    line = sum(gas**2 for gas, _ in rows) / sum(gas * (1 - ratio / first) for gas, ratio in rows)
    assert result.gas_in_place_m3 / BILLION == pytest.approx(line, rel=1e-9)
    assert result.gas_in_place_interval_m3[0] / BILLION > max(case["published_gas_in_place_bscf"])
    assert result.r_squared > 0.98 and result.trend_probability > 0.05
    assert result.diagnostics == ALWAYS


@pytest.mark.parametrize("count", [11, 12, 13])
def test_offshore_louisiana_shows_its_bend_at_the_end(count):
    result = offshore_louisiana(count)
    assert result.trend_probability < 0.01
    assert result.rows[1].p_over_z_pa == pytest.approx(7422.809 * PSI)


# Known answers.

@pytest.mark.parametrize("count", [1, 2, 3, 12])
def test_exact_histories(count):
    result = solve(volumetric(80.0, np.linspace(0, 48, count + 1)))
    assert result.gas_in_place_m3 == pytest.approx(80, rel=1e-12)
    low, high = result.gas_in_place_interval_m3
    assert low < 80 < high
    assert result.degrees_of_freedom == count - 1
    assert (result.error_probability is None) == (count < 2)
    assert (result.trend_probability is None) == (count < 3)
    assert all(row.residual_pa == pytest.approx(0, abs=1e-3) for row in result.rows)


def test_short_shut_ins_on_a_straight_line_are_only_told_by_the_diagnostic():
    # The true G is 80. Each shut-in reads half as much again of the true fall of pressure.
    points = [replace(p, pressure_pa=5000 * PSI - 1.5 * (5000 * PSI - p.pressure_pa))
              for p in volumetric(80.0, np.linspace(0, 40, 13))]
    result = solve(points)
    assert result.gas_in_place_m3 == pytest.approx(80 / 1.5, rel=1e-12)
    assert result.r_squared == pytest.approx(1) and result.gas_in_place_interval_m3[1] < 80
    assert result.diagnostics == ALWAYS


def test_an_ignored_influx_makes_the_line_too_high():
    # Water in equilibrium enters 0.4 of the pressure fall, as a fraction of the gas volume.
    ratio = np.linspace(1, 0.6, 9)
    gas = 80.0 * (1 - ratio * (1 - 0.4 * (1 - ratio)))
    result = solve([point(5000 * r, 1.0, g) for r, g in zip(ratio, gas)])
    assert result.gas_in_place_m3 > 1.2 * 80 and result.r_squared > 0.99
    assert result.gas_in_place_interval_m3[0] > 80


def test_the_limits_by_hand():
    # One point after the first: 1/G = d/Gp, and its variance adds the four errors.
    pressure, first, last = 4000.0, 5000.0, 20.0
    result = solve([point(first, 1, 0), point(pressure, 1, last)], z_relative_error=0.005)
    ratio, slope = pressure / first, (1 - pressure / first) / last
    error = sqrt((10 / first) ** 2 + (ratio * 10 / first) ** 2 + (ratio * 0.005) ** 2
                 + (slope * last * 0.01) ** 2) / last
    assert [1 / limit for limit in result.gas_in_place_interval_m3] == pytest.approx(
        [slope + 1.959964 * error, slope - 1.959964 * error], rel=1e-6)


def test_a_fall_within_the_errors_has_no_upper_limit():
    result = solve(volumetric(80.0, [0, 0.1, 0.2]), error=20)
    low, high = result.gas_in_place_interval_m3
    assert low < 80 and high is None


def test_a_line_that_ends_before_the_gas_produced_is_unphysical():
    result = solve([point(5000 * (1 - i / 10) ** 2, 1, 5.0 * i) for i in range(10)])
    assert result.gas_in_place_m3 < 45 and result.diagnostics == (*ALWAYS, "unphysical_estimate")


@pytest.mark.parametrize("pressure", [5000, 5100])
def test_a_line_that_does_not_fall_is_refused(pressure):
    error = rejected([point(5000, 1, 0), point(pressure, 1, 5)])
    assert (error.code, error.field) == ("no_depletion", "points")


def test_units_do_not_matter():
    points = volumetric(80.0, np.linspace(0, 40, 9))
    scaled = [replace(p, cumulative_gas_m3=p.cumulative_gas_m3 * 1e9)
              for p in points]
    first, second = solve(points), solve(scaled)
    assert second.gas_in_place_m3 == pytest.approx(first.gas_in_place_m3 * 1e9, rel=1e-12)
    assert second.gas_in_place_interval_m3 == pytest.approx(
        [limit * 1e9 for limit in first.gas_in_place_interval_m3], rel=1e-9)
    assert second.r_squared == pytest.approx(first.r_squared)


def test_a_constant_error_of_z_cancels():
    points = volumetric(80.0, np.linspace(0, 40, 9))
    moved = [replace(p, z_factor=1.03) for p in points]
    assert solve(moved).gas_in_place_m3 == pytest.approx(80, rel=1e-12)


def test_simulated_histories():
    # The spec has 2000 histories per case. These few guard its shares, with wide bounds.
    rng = np.random.default_rng(3)
    count, inside = 150, {}
    for case in ("volumetric", "linear aquifer"):
        pressure, final = EVALUATION["simulate"](case, count, rng)
        limits = [EVALUATION["answer"](pressure[:, index], final[index], int(rng.integers(1, 21)),
                                       30.0, case, rng)[0].gas_in_place_interval_m3
                  for index in range(count)]
        inside[case] = np.mean([low <= 1e9 and (high is None or high >= 1e9)
                                for low, high in limits])
    assert inside["volumetric"] > 0.88 and inside["linear aquifer"] < 0.2


def test_scatter_above_the_declared_errors_widens_the_limits():
    points = volumetric(80.0, np.linspace(0, 40, 9))
    noisy = [replace(p, pressure_pa=p.pressure_pa + (index % 2 * 2 - 1) * 60 * PSI * (index > 0))
             for index, p in enumerate(points)]
    calm, result = solve(points), solve(noisy)
    assert calm.error_probability > 0.99 and result.error_probability < 0.01
    assert np.ptp(result.gas_in_place_interval_m3) > 2 * np.ptp(calm.gas_in_place_interval_m3)


# Rejections.

START, LATER = volumetric(80.0, [0, 20])


@pytest.mark.parametrize("points, code, field", [
    ([START], "insufficient_observations", "points"),
    (volumetric(2000.0, range(1025)), "history_limit", "points"),
    (None, "invalid_observation", "points"),
    ([START, (1, 2, 3)], "invalid_observation", "points[1]"),
    ([replace(START, cumulative_gas_m3=1), LATER], "invalid_observation",
     "points[0].cumulative_gas_m3"),
    ([START, LATER, replace(LATER, cumulative_gas_m3=19)], "invalid_observation",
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
