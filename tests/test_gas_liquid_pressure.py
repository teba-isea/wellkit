"""``tubing.gas_liquid_pressure`` against specs/cases/gas-liquid-tubing.json and closed forms."""
import json
import math
from pathlib import Path

import pytest

from wellkit import WellkitError, tubing

CASES = json.loads((Path(__file__).parents[1] / "specs/cases/gas-liquid-tubing.json").read_text())
FLUID = CASES["fluid"]


def fluid(viscosity=None, dissolved=0.0):
    viscosity = FLUID["liquid_viscosity_cp"] if viscosity is None else viscosity
    return [tubing.GasLiquidPoint(
        FLUID["temperature_degf"], pressure, dissolved,
        FLUID["liquid_volume_factor_bbl_per_stb"], FLUID["liquid_density_lb_per_ft3"], viscosity,
        FLUID["surface_tension_dyn_cm"], FLUID["gas_z_factor"], FLUID["gas_viscosity_cp"])
        for pressure in (20, 5200)]


def run(rate=1500, ratio=500, wellhead=800, length=1.0, tvd=None, diameter=None, rod=0.0,
        points=None):
    temperature = FLUID["temperature_degf"]
    return tubing.gas_liquid_pressure(
        [tubing.Station(0, 0, temperature),
         tubing.Station(length, length if tvd is None else tvd, temperature)],
        [tubing.TubingSection(length, diameter or FLUID["inner_diameter_in"],
                              FLUID["roughness_in"], rod)],
        fluid() if points is None else points, liquid_rate_stb_day=rate,
        gas_liquid_ratio_scf_stb=ratio,
        gas_specific_gravity=FLUID["gas_specific_gravity"], wellhead_pressure_psia=wellhead,
        step_tolerance_psi=0.01)


@pytest.mark.parametrize("case", CASES["cases"], ids=lambda c: c["id"])
def test_published_equations_against_an_independent_program(case):
    rise = math.sin(math.radians(case["angle_from_horizontal_deg"]))
    # the 1 ft well is centred on the pressure of the case
    result = run(case["liquid_rate_stb_day"], case["gas_liquid_ratio_scf_stb"],
                 case["pressure_psia"] - 0.5 * case["gradient_psi_per_ft"], tvd=rise)
    gradient = result.bottom_pressure_psia - result.wellhead_pressure_psia
    assert gradient == pytest.approx(case["gradient_psi_per_ft"],
                                     rel=CASES["tolerance_fraction"])
    assert result.profile[0].flow_pattern == case["id"].replace("deviated_45", "intermittent")
    assert ("deviated_not_checked" in result.diagnostics) == (rise < 0.999)


def test_without_free_gas_it_is_the_liquid_column():
    """Dissolved gas equal to the ratio: the answer of ``tubing_pressure``."""
    gas = run(ratio=300, length=4000, points=fluid(dissolved=300))
    temperature = FLUID["temperature_degf"]
    liquid = tubing.tubing_pressure(
        [tubing.Station(0, 0, temperature), tubing.Station(4000, 4000, temperature)],
        [tubing.TubingSection(4000, FLUID["inner_diameter_in"], FLUID["roughness_in"])],
        [tubing.FluidPoint(temperature, p, FLUID["liquid_volume_factor_bbl_per_stb"],
                           FLUID["liquid_density_lb_per_ft3"], FLUID["liquid_viscosity_cp"])
         for p in (20, 5200)],
        liquid_rate_stb_day=1500, wellhead_pressure_psia=800, step_tolerance_psi=0.01)
    assert gas.bottom_pressure_psia == pytest.approx(liquid.bottom_pressure_psia, abs=0.02)
    assert gas.gas_length_ft == 0 and gas.acceleration_psi == 0
    assert {point.flow_pattern for point in gas.profile} == {"liquid"}


def test_parts_add_up_and_deviation_lengthens_the_pipe():
    vertical = run(length=4000)
    deviated = run(length=5000, tvd=4000)
    for result in (vertical, deviated):
        assert result.bottom_pressure_psia - 800 == pytest.approx(
            result.gravity_psi + result.friction_psi + result.acceleration_psi, abs=1e-6)
    assert deviated.friction_psi > vertical.friction_psi


@pytest.mark.parametrize("changes, field", [
    ({"rate": 30}, "liquid_rate_stb_day"), ({"rate": 7001}, "liquid_rate_stb_day"),
    ({"ratio": 2801}, "gas_liquid_ratio_scf_stb"), ({"wellhead": 19}, "pressure_psia"),
    ({"wellhead": 5199.9, "length": 100}, "pressure_psia"), ({"length": 12501}, "tvd_ft"),
    ({"diameter": 1.9}, "inner_diameter_in"), ({"diameter": 4.4}, "inner_diameter_in"),
    ({"rod": 1.0}, "rod_diameter_in")])
def test_refused_outside_the_measured_wells(changes, field):
    with pytest.raises(WellkitError) as error:
        run(**changes)
    assert (error.value.code, error.value.field) == ("outside_measured_range", field)


def test_viscous_liquid_is_refused_only_with_much_free_gas():
    with pytest.raises(WellkitError) as error:
        run(ratio=2000, wellhead=100, points=fluid(viscosity=2000))
    assert (error.value.code, error.value.field) == ("outside_measured_range",
                                                     "liquid_viscosity_cp")
    little = run(ratio=20, points=fluid(viscosity=2000))
    assert "viscous_liquid_with_free_gas" in little.diagnostics
    assert run(ratio=300, points=fluid(2000, dissolved=300)).diagnostics == (
        "shallower_than_measured_wells",)


def test_flow_upward_only():
    with pytest.raises(WellkitError) as error:
        run(tvd=0.0)
    assert error.value.code == "invalid_station"


def _saturated_table(cap=None):
    """0.2 scf/STB per psi, with volume factor and density that follow the dissolved gas."""
    points = []
    for pressure in (20, 100, 250, 750, 1500, 3000, 5200):
        dissolved = 0.2 * pressure if cap is None else min(0.2 * pressure, cap)
        points.append(tubing.GasLiquidPoint(
            FLUID["temperature_degf"], pressure, dissolved, 1.0 + 0.0004 * dissolved,
            57.0 - 0.008 * dissolved, 5.0, 28.0, 0.9, 0.015))
    return points


@pytest.mark.parametrize("ratio", [50, 150])
def test_dissolved_gas_above_the_produced_ratio_is_read_at_the_bubblepoint(ratio):
    """Liquid cannot hold more gas than comes up with it: the answer of the capped table."""
    well = dict(rate=600, ratio=ratio, wellhead=300, length=9000)
    capped = run(points=_saturated_table(cap=ratio), **well)
    result = run(points=_saturated_table(), **well)
    assert result.bottom_pressure_psia == pytest.approx(capped.bottom_pressure_psia, abs=0.05)
    assert "dissolved_gas_capped_at_ratio" in result.diagnostics
    assert "dissolved_gas_capped_at_ratio" not in capped.diagnostics


def test_bubblepoint_below_the_fluid_table_is_refused():
    with pytest.raises(WellkitError) as error:
        run(ratio=2, wellhead=300, points=_saturated_table())
    assert (error.value.code, error.value.field) == ("fluid_outside_grid",
                                                     "solution_gas_liquid_ratio_scf_stb")


@pytest.mark.parametrize("gravity", [0.56, 1.72, 20.0])
def test_gas_gravity_outside_the_measured_wells(gravity, monkeypatch):
    monkeypatch.setitem(FLUID, "gas_specific_gravity", gravity)
    with pytest.raises(WellkitError) as error:
        run()
    assert (error.value.code, error.value.field) == ("outside_measured_range",
                                                     "gas_specific_gravity")


@pytest.mark.parametrize("field, value", [("gas_z_factor", 80.0), ("gas_z_factor", 0.1),
                                          ("surface_tension_dyn_cm", 0.028),
                                          ("surface_tension_dyn_cm", 300.0)])
def test_gas_values_in_the_wrong_unit_are_refused(field, value):
    values = dict(temperature_degf=150, pressure_psia=100, solution_gas_liquid_ratio_scf_stb=0,
                  liquid_volume_factor_bbl_per_stb=1.1, liquid_density_lb_per_ft3=55,
                  liquid_viscosity_cp=2, surface_tension_dyn_cm=30, gas_z_factor=0.9,
                  gas_viscosity_cp=0.015)
    with pytest.raises(WellkitError) as error:
        tubing.GasLiquidPoint(**{**values, field: value})
    assert (error.value.code, error.value.field) == ("invalid_fluid", field)


def test_a_well_shallower_than_the_measured_ones_is_named():
    assert "shallower_than_measured_wells" in run(length=500).diagnostics
    assert "shallower_than_measured_wells" not in run(length=4000).diagnostics
