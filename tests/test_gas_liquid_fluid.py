"""The fluid table of the gas and liquid traverse, built from named correlations."""
import pytest

from wellkit import WellkitError, call
from wellkit.serialize import from_dict
from wellkit.tubing import Station, TubingSection, gas_liquid_fluid, gas_liquid_pressure

LIGHT = dict(
    oil_model="black_oil", stock_tank_api=32, gas_specific_gravity=0.75,
    gas_oil_ratio_scf_stb=400, water_fraction=0, temperatures_degf=[100, 175],
    pressures_psia=[150, *range(300, 2801, 200)], surface_tension_dyn_cm=25,
    volume_factor_correlation="standing_1947", dead_oil_correlation="ng_egbogah_1983")
HEAVY = dict(
    oil_model="heavy_oil", stock_tank_api=10, gas_specific_gravity=0.6,
    gas_oil_ratio_scf_stb=10, water_fraction=0, temperatures_degf=[150, 200],
    pressures_psia=[150, *range(300, 2701, 100)], surface_tension_dyn_cm=30,
    dead_oil_viscosities_cp=[1500, 400], bubblepoint_pressures_psia=[800, 850])


def point(table, temperature, pressure):
    return next(p for p in table.points
                if (p.temperature_degf, p.pressure_psia) == (temperature, pressure))


def test_black_oil_point_against_the_printed_standing_equations():
    # Standing as printed by McCain (1991), written here apart from the library.
    api, gravity, temperature, pressure = 32, 0.75, 175, 500
    rs = gravity * ((pressure / 18.2 + 1.4) * 10 ** (0.0125 * api - 0.00091 * temperature)
                    ) ** (1 / 0.83)
    oil_gravity = 141.5 / (api + 131.5)
    bo = 0.9759 + 0.00012 * (rs * (gravity / oil_gravity) ** 0.5 + 1.25 * temperature) ** 1.2
    built = point(gas_liquid_fluid(**LIGHT), temperature, pressure)
    assert built.solution_gas_liquid_ratio_scf_stb == pytest.approx(rs, rel=2e-3)
    assert built.liquid_volume_factor_bbl_per_stb == pytest.approx(bo, rel=2e-3)


def test_table_runs_the_traverse_and_reports_the_spread():
    table = gas_liquid_fluid(**LIGHT)
    assert {s.other_correlation for s in table.spread} == {
        "al_marhoun_1992", "mccain_hill_1995", "beggs_robinson_1975"}
    result = gas_liquid_pressure(
        [Station(0, 0, 100), Station(5000, 5000, 175)], [TubingSection(5000, 2.441, 0.0006)],
        table.points, liquid_rate_stb_day=500,
        gas_liquid_ratio_scf_stb=table.produced_gas_liquid_ratio_scf_stb,
        gas_specific_gravity=table.gas_specific_gravity, wellhead_pressure_psia=150,
        step_tolerance_psi=1)
    assert 150 < result.bottom_pressure_psia < 2800
    response = call("tubing.gas_liquid_fluid", LIGHT)
    assert from_dict(response["result"]) == table


def test_water_is_mixed_by_volume():
    dry = point(gas_liquid_fluid(**LIGHT), 175, 500)
    wet = gas_liquid_fluid(**dict(LIGHT, water_fraction=0.5, water_volume_factor_bbl_per_stb=1.02,
                                  water_density_lb_per_ft3=64, water_viscosity_cp=0.4))
    built = point(wet, 175, 500)
    factor = 0.5 * dry.liquid_volume_factor_bbl_per_stb + 0.5 * 1.02
    assert built.liquid_volume_factor_bbl_per_stb == pytest.approx(factor)
    assert built.liquid_density_lb_per_ft3 * factor == pytest.approx(
        0.5 * dry.liquid_volume_factor_bbl_per_stb * dry.liquid_density_lb_per_ft3 + 32 * 1.02)
    assert wet.produced_gas_liquid_ratio_scf_stb == 200
    assert "water_viscosity_averaged_by_volume" in wet.diagnostics


def test_heavy_oil_table():
    table = gas_liquid_fluid(**HEAVY)
    assert point(table, 150, 800).solution_gas_liquid_ratio_scf_stb == pytest.approx(10)
    assert point(table, 150, 400).solution_gas_liquid_ratio_scf_stb == pytest.approx(5)
    assert "measured_dead_oil_viscosity" in table.correlations


@pytest.mark.parametrize("base, changes, field", [
    (LIGHT, {"volume_factor_correlation": None}, "volume_factor_correlation"),
    (LIGHT, {"dead_oil_correlation": None}, "dead_oil_correlation"),
    (LIGHT, {"water_viscosity_cp": 1}, "water_viscosity_cp"),
    (LIGHT, {"water_fraction": 0.2}, "water_volume_factor_bbl_per_stb"),
    (LIGHT, {"oil_model": "volatile"}, "oil_model"),
    (LIGHT, {"pressures_psia": [300, 200]}, "pressures_psia"),
    (HEAVY, {"water_fraction": 0.2, "water_volume_factor_bbl_per_stb": 1,
             "water_density_lb_per_ft3": 62, "water_viscosity_cp": 1}, "water_fraction"),
    (HEAVY, {"dead_oil_viscosities_cp": None}, "dead_oil_viscosities_cp"),
    (HEAVY, {"bubblepoint_pressures_psia": None}, "solubility_correlation"),
    (HEAVY, {"dead_oil_viscosities_cp": [1500]}, "dead_oil_viscosities_cp")])
def test_refusals(base, changes, field):
    with pytest.raises(WellkitError) as error:
        gas_liquid_fluid(**dict(base, **changes))
    assert error.value.field == field


def test_a_coarse_pressure_grid_is_marked():
    assert "coarse_pressure_grid" not in gas_liquid_fluid(**LIGHT).diagnostics
    coarse = gas_liquid_fluid(**dict(LIGHT, pressures_psia=[150, 7000]))
    assert "coarse_pressure_grid" in coarse.diagnostics
