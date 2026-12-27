"""Volumetrics, the static gas column and the plain forms of balance and inflow calibration."""
import json
from datetime import date
from pathlib import Path

import pytest

from wellkit import WellkitError, fluids, reservoir, tubing, well

COLUMN = json.loads((Path(__file__).parents[1] / "specs/cases/static-gas-column.json").read_text())
# Largest error stated, by gravity: without and with may_condense.
BOUNDS = ((0.60, 0.005, 0.005), (0.70, 0.021, 0.028), (0.81, 0.029, 0.075))
STATIC = dict(surface_pressure_psia=2000, gas_specific_gravity=0.65, surface_temperature_degf=80,
              bottom_temperature_degf=180, depth_tvd_ft=8000)
ROCK = dict(area_acres=400, net_thickness_ft=40, porosity=0.25, water_saturation=0.25)


@pytest.mark.parametrize("case", COLUMN["states"])
def test_static_column_against_a_reference_equation_of_state(case):
    result = well.static_gas_column(**{k: case[k] for k in STATIC})
    clean, flagged = next(row[1:] for row in BOUNDS if case["gas_specific_gravity"] <= row[0])
    bound = flagged if "may_condense" in result.diagnostics else clean
    for figure in ("0.5 %", "2.1 %", "2.9 %", "2.8 %", "7.5 %"):
        assert figure in well.static_gas_column.__doc__
    assert result.bottom_pressure_psia == pytest.approx(case["bottom_reference_psia"], rel=bound)


@pytest.mark.parametrize("changes, field", [
    ({"surface_pressure_psia": 6000}, "surface_pressure_psia"),
    ({"gas_specific_gravity": 0.9}, "gas_specific_gravity"),
    ({"depth_tvd_ft": 13000}, "depth_tvd_ft"),
    ({"surface_temperature_degf": 40}, "surface_temperature_degf")])
def test_static_column_refusals(changes, field):
    with pytest.raises(WellkitError) as error:
        well.static_gas_column(**dict(STATIC, **changes))
    assert error.value.field == field


def test_volumetrics():
    oil = reservoir.volumetric_oil_in_place(**ROCK, oil_volume_factor_rb_stb=1.2)
    assert oil.volume == pytest.approx(7758 * 400 * 40 * 0.25 * 0.75 / 1.2, rel=1e-4)
    assert oil.diagnostics == ("no_range_given",)
    assert (oil.low_volume, oil.high_volume, oil.sensitivity) == (oil.volume, oil.volume, ())
    gas = reservoir.volumetric_gas_in_place(
        **dict(ROCK, porosity=(0.2, 0.25, 0.3)), gas_volume_factor_rcf_scf=0.005)
    assert gas.volume == pytest.approx(43560 * 400 * 40 * 0.25 * 0.75 / 0.005)
    assert gas.low_volume == pytest.approx(gas.volume * 0.8)
    assert gas.high_volume == pytest.approx(gas.volume * 1.2)
    for wrong in ((0.3, 0.25, 0.2), (0.2, 0.3), 0.9):
        with pytest.raises(WellkitError):
            reservoir.volumetric_oil_in_place(**dict(ROCK, porosity=wrong),
                                              oil_volume_factor_rb_stb=1.2)


def point(pressure, produced, bo, rs, bg):
    return reservoir.MaterialBalancePoint(
        pressure_pa=pressure, cumulative_oil_m3=produced, cumulative_net_gas_m3=produced * 100,
        cumulative_net_water_m3=0, oil_volume_factor_m3_m3=bo, solution_gas_ratio_m3_m3=rs,
        gas_volume_factor_m3_m3=bg)


def test_balance_by_point_as_by_hand():
    first, second = point(20e6, 0, 1.30, 90, 0.005), point(18e6, 1e5, 1.28, 80, 0.0056)
    result = reservoir.oil_material_balance_by_point(
        (first, second), water_volume_factor_m3_m3=1, connate_water_saturation=0.2,
        water_compressibility_per_pa=4e-10, rock_compressibility_per_pa=6e-10, gas_cap_ratio=0,
        influx_m3=None)
    withdrawal = 1e5 * (1.28 + (100 - 80) * 0.0056)
    expansion = 1.28 - 1.30 + (90 - 80) * 0.0056 + 1.30 * (4e-10 * 0.2 + 6e-10) / 0.8 * 2e6
    assert result.points[0].oil_in_place_m3 == pytest.approx(withdrawal / expansion)
    assert result.diagnostics == ("no_range_given",)
    with pytest.raises(WellkitError):
        reservoir.oil_material_balance_by_point(
            (first,), water_volume_factor_m3_m3=1, connate_water_saturation=0.2,
            water_compressibility_per_pa=0, rock_compressibility_per_pa=0, gas_cap_ratio=0,
            influx_m3=None)


def test_inflow_without_uncertainties_gives_no_range():
    tests = (well.WellTest(date(2026, 1, 1), 200, 0.0, 1000),)
    plain = well.calibrate_inflow(tests, reservoir_pressure_psia=2000,
                                  bubblepoint_pressure_psia=0)
    declared = well.calibrate_inflow(
        tests, reservoir_pressure_psia=2000, bubblepoint_pressure_psia=0,
        reservoir_pressure_uncertainty_psi=0, bottomhole_pressure_uncertainty_psi=0,
        rate_uncertainty_fraction=0)
    assert plain == declared
    assert "no_declared_uncertainty" in plain.diagnostics


@pytest.mark.parametrize("given", [
    {"reservoir_pressure_uncertainty_psi": 50},
    {"bottomhole_pressure_uncertainty_psi": 0, "rate_uncertainty_fraction": 0}])
def test_inflow_uncertainties_come_together(given):
    tests = (well.WellTest(date(2026, 1, 1), 200, 0.0, 1000),)
    with pytest.raises(WellkitError) as error:
        well.calibrate_inflow(tests, reservoir_pressure_psia=2000, bubblepoint_pressure_psia=0,
                              **given)
    assert error.value.code == "invalid_uncertainty"


def test_small_gas_volume_factor_is_accepted_and_flagged():
    result = reservoir.volumetric_gas_in_place(**ROCK, gas_volume_factor_rcf_scf=0.0009)
    assert "gas_volume_factor_may_be_rb_scf" in result.diagnostics


@pytest.mark.parametrize("value", [0, -0.01, (0, 0.01, 0.02)])
def test_gas_volume_factor_must_be_positive(value):
    with pytest.raises(WellkitError) as error:
        reservoir.volumetric_gas_in_place(**ROCK, gas_volume_factor_rcf_scf=value)
    assert error.value.code == "invalid_number"
    assert "RB/scf" not in str(error.value)


@pytest.mark.parametrize("reference", [
    {"standard_pressure_psia": 12.5},
    {"standard_pressure_psia": 1e-6, "standard_temperature_f": 1e9, "standard_z_factor": 1e6}])
def test_gas_volume_factor_at_any_admitted_reference_is_accepted(reference):
    bg = fluids.gas_from_gravity(gas_specific_gravity=0.554, pressure_psia=10000,
                                 temperature_f=0, **reference).formation_volume_factor_rcf_scf
    result = reservoir.volumetric_gas_in_place(**ROCK, gas_volume_factor_rcf_scf=bg)
    assert result.volume == pytest.approx(43560 * 400 * 40 * 0.25 * 0.75 / bg)
    assert "gas_volume_factor_may_be_rb_scf" in result.diagnostics


def test_high_pressure_gas_volume_factor_is_accepted_and_flagged():
    # Pure-methane-like gas at 10000 psia and 0 degF: a real factor below 0.002 rcf/scf.
    bg = fluids.gas_from_gravity(gas_specific_gravity=0.554, pressure_psia=10000,
                                 temperature_f=0).formation_volume_factor_rcf_scf
    result = reservoir.volumetric_gas_in_place(
        area_acres=400, net_thickness_ft=40, porosity=0.25, water_saturation=0.25,
        gas_volume_factor_rcf_scf=bg)
    assert result.volume == pytest.approx(43560 * 400 * 40 * 0.25 * 0.75 / 0.0019736692112131186)
    assert "gas_volume_factor_may_be_rb_scf" in result.diagnostics


def test_inflow_corners_refuses_missing_uncertainties_with_its_code():
    tests = (well.WellTest(date(2024, 3, 1), 320, 0.2, 1200),)
    with pytest.raises(WellkitError) as error:
        tubing.inflow_corners(
            tests, reservoir_pressure_psia=2800, bubblepoint_pressure_psia=0,
            reservoir_pressure_uncertainty_psi=None,
            bottomhole_pressure_uncertainty_psi=None, rate_uncertainty_fraction=None)
    assert error.value.code == "invalid_uncertainty"
