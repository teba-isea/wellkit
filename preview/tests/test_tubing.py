"""The gas traverse against published examples and measurements, and its limits."""

import json
from math import cos, pi, radians
from pathlib import Path

import pytest

from wellkit import WellkitError, tubing
from wellkit_preview._kernels.tubing_flow import beggs_brill_gradient
from wellkit_preview.tubing import GasFluidPoint, gas_tubing_pressure

CASES = json.loads((Path(__file__).resolve().parents[2] / "specs/cases/tubing-flow.json")
                   .read_text(encoding="utf-8"))
M_PER_FT = 0.3048
KG_PER_LB = 0.45359237
PA_PER_PSI = 6894.757293168361


def _printed(expected):
    value, tolerance = expected
    return pytest.approx(value, abs=tolerance, rel=0)


def _area_ft2(inner_in, rod_in=0.0):
    return pi / 4 * (inner_in**2 - rod_in**2) / 144


def _rate(velocity_ft_per_s, inner_in, rod_in=0.0):
    return velocity_ft_per_s * _area_ft2(inner_in, rod_in) * 86400 / 5.614583333333333


def _straight(depth=5000.0, temperature=100.0):
    return [tubing.Station(0, 0, temperature), tubing.Station(depth, depth, temperature)]


def _liquid(viscosity=1000.0, density=60.0, temperatures=(100.0,), pressures=(1.0, 1e5)):
    return [tubing.FluidPoint(t, p, 1.0, density, viscosity)
            for t in temperatures for p in pressures]


def _gas(viscosity=1.0, gas_at_1000=2.0, pressures=(50.0, 1000.0, 4000.0)):
    """Liquid with an ideal gas that never dissolves."""
    return [GasFluidPoint(100, p, 1.0, 55.0, viscosity, gas_at_1000 * 1000 / p, 0.004 * p,
                              0.015, 30) for p in pressures]


def _solve(stations, sections, fluid, rate=300.0, wellhead=100.0, tolerance=0.01):
    gassy = isinstance(fluid[0], GasFluidPoint)
    solve = gas_tubing_pressure if gassy else tubing.tubing_pressure
    return solve(stations, sections, fluid, liquid_rate_stb_day=rate,
                 wellhead_pressure_psia=wellhead, step_tolerance_psi=tolerance)


def _rejects(code, call, *args, field=None, **kwargs):
    with pytest.raises(WellkitError) as caught:
        call(*args, **kwargs)
    assert caught.value.code == code
    if field is not None:
        assert caught.value.field == field
    return caught.value


def _two_phase(case, inner, liquid, gas, pressure, rise, length):
    """One short pipe at one state, from superficial velocities in ft/s."""
    rate = _rate(liquid, inner)
    volume = gas * _area_ft2(inner) * 86400 / rate
    fluid = case.get("assumed", case)
    points = [GasFluidPoint(
        fluid["temperature_degf"], p, 1.0, fluid["liquid_density_lb_per_ft3"],
        fluid["liquid_viscosity_cp"], volume * pressure / p,
        fluid["gas_density_lb_per_ft3"] * p / pressure, fluid["gas_viscosity_cp"],
        fluid["surface_tension_dyn_per_cm"]) for p in (0.5 * pressure, 2 * pressure)]
    stations = [tubing.Station(0, 0, fluid["temperature_degf"]),
                tubing.Station(length, length * rise, fluid["temperature_degf"])]
    return _solve(stations, [tubing.TubingSection(length, inner, case["roughness_in"])], points,
                  rate=rate, wellhead=pressure, tolerance=1e-6)



# Gas and liquid

def test_published_beggs_and_brill_example():
    """The pipe is 16 in, wider than the measurements, so the public function refuses it."""
    case = CASES["beggs_brill_worked"]
    state = beggs_brill_gradient(
        diameter_ft=case["inner_diameter_in"] / 12, relative_roughness=0, rise=0,
        laminar_limit=2100, **{name: case[name] for name in (
            "liquid_velocity_ft_per_s", "gas_velocity_ft_per_s", "liquid_viscosity_cp",
            "gas_viscosity_cp", "surface_tension_dyn_per_cm", "pressure_psia")},
        liquid_density=case["liquid_density_lb_per_ft3"],
        gas_density=case["gas_density_lb_per_ft3"])
    assert state.pattern == case["pattern"]
    assert state.liquid_holdup == _printed(case["liquid_holdup"])
    assert state.reynolds == _printed(case["reynolds"])
    assert state.friction == _printed(case["friction_psi_per_ft"])
    error = _rejects("outside_gas_evidence", _two_phase, case, case["inner_diameter_in"],
                     case["liquid_velocity_ft_per_s"], case["gas_velocity_ft_per_s"],
                     case["pressure_psia"], rise=0, length=1, field="inner_diameter")
    assert error.context["limit"] == 11.7


@pytest.mark.parametrize("pipe, count, mean, absolute", [
    (0, 40, 0.05, 0.18), (1, 28, 0.08, 0.12), (2, 63, 0.16, 0.27)])
def test_measured_vertical_air_and_water(pipe, count, mean, absolute):
    """Over all the runs of one pipe, the error stays inside what the specification states."""
    case = CASES["vertical_air_water"]
    pressure, length = case["assumed"]["pressure_psia"], 0.1
    errors = []
    for liquid, gas, measured in case["pipes"][pipe]["rows"]:
        result = _two_phase(case, case["pipes"][pipe]["inner_diameter_in"], liquid / M_PER_FT,
                            gas / M_PER_FT, pressure, rise=1, length=length)
        gradient = (result.bottom_pressure_psia - pressure) / length
        errors.append(gradient * PA_PER_PSI / M_PER_FT / 1000 / measured - 1)
    assert len(errors) == count
    assert abs(sum(errors) / count) < mean
    assert sum(map(abs, errors)) / count < absolute


def test_free_gas_starts_where_the_fluid_states_it():
    fluid = [GasFluidPoint(100, 100, 1.0, 55, 2.0, 5.0, 0.4, 0.013, 25),
             GasFluidPoint(100, 1000, 1.05, 53, 1.5, 0),
             GasFluidPoint(100, 5000, 1.04, 54, 1.7, 0)]
    result = _solve(_straight(6000), [tubing.TubingSection(6000, 2.441, 0.0018)], fluid,
                    rate=800)
    assert 0 < result.gas_length_ft < 6000
    assert result.profile[0].flow_pattern != "liquid"
    assert result.profile[-1].flow_pattern == "liquid"
    assert result.diagnostics == ("tubing_size_rests_on_one_well",)
    assert result.step_error_psi <= 0.01


def test_the_step_error_holds_where_the_flow_pattern_switches():
    fluid = [GasFluidPoint(100, p, 1.0, 55.0, 2.0,
                                  30 * (1200 - p) / p if p < 1200 else 0, 0.004 * p, 0.015, 30)
             for p in (50, 200, 600, 1000, 1190, 1200, 1210, 2000, 4000)]
    section = [tubing.TubingSection(3000, 2.441, 0.0018)]
    reported, fine = (_solve(_straight(3000), section, fluid, rate=800, tolerance=tolerance)
                      for tolerance in (0.01, 1e-4))
    # The limit of a plain midpoint march in steps of 0.05 ft that does not locate the switch.
    assert fine.bottom_pressure_psia == pytest.approx(505.1243, abs=1e-4)
    assert abs(reported.bottom_pressure_psia - fine.bottom_pressure_psia) <= reported.step_error_psi


def test_heavy_oil_with_gas_is_refused():
    heavy = _gas(viscosity=2000.0)
    section = [tubing.TubingSection(3000, 2.992, 0.0018)]
    error = _rejects("outside_gas_evidence", _solve, _straight(3000), section, heavy,
                     field="liquid_viscosity")
    assert error.context["limit"] == 6.557 and error.context["unit"] == "cP"
    assert error.context["value"] == pytest.approx(2000)
    _rejects("gas_with_rods", _solve, _straight(3000),
             [tubing.TubingSection(3000, 2.992, 0.0018, 0.875)], _gas())


def _short_pipe(viscosity=2.0, inner=2.441, liquid=2.0, gas=5.0):
    """One foot at 1,000 psia with superficial velocities in ft/s."""
    volume = 5.614583333333333 * gas / liquid
    return _solve(_straight(1), [tubing.TubingSection(1, inner, 0)],
                  _gas(viscosity, volume, pressures=(100.0, 10000.0)), rate=_rate(liquid, inner),
                  wellhead=1000, tolerance=0.001)


@pytest.mark.parametrize("field, limit, inside, outside", [
    ("liquid_viscosity", 6.557, {"viscosity": 6.55}, {"viscosity": 6.57}),
    ("inner_diameter", 11.7, {"inner": 11.69}, {"inner": 11.71}),
    ("inner_diameter", 1, {"inner": 1.01}, {"inner": 0.99}),
    ("liquid_velocity", 14.3, {"liquid": 14.29}, {"liquid": 14.31}),
    ("gas_velocity", 98, {"gas": 97.9}, {"gas": 98.1}),
])
def test_gas_is_refused_one_step_outside_each_measured_range(field, limit, inside, outside):
    assert _short_pipe(**inside).gas_length_ft == 1
    error = _rejects("outside_gas_evidence", _short_pipe, **outside, field=field)
    assert error.context["limit"] == limit


@pytest.mark.parametrize("liquid, gas, said", [(0.6, 3.4, True), (0.7, 3.4, False),
                                               (0.6, 3.2, False)])
def test_slow_liquid_under_fast_gas_is_said(liquid, gas, said):
    slow = ("slow_liquid_under_fast_gas",) if said else ()
    assert _short_pipe(liquid=liquid, gas=gas).diagnostics == (
        *slow, "tubing_size_rests_on_one_well")


def test_large_acceleration_is_said():
    # Near the atmosphere the gas expands fast. Deeper it does not.
    result = _solve(_straight(1), [tubing.TubingSection(1, 1.995, 0)],
                    _gas(gas_at_1000=1, pressures=(1.0, 5000.0)), rate=300, wellhead=5)
    drop = result.bottom_pressure_psia - 5
    assert result.acceleration_psi > 0.2 * drop
    assert "large_acceleration" in result.diagnostics
    deep = _solve(_straight(1), [tubing.TubingSection(1, 1.995, 0)],
                  _gas(gas_at_1000=1, pressures=(1.0, 5000.0)), rate=300, wellhead=500)
    assert deep.acceleration_psi < 0.01 * (deep.bottom_pressure_psia - 500)
    assert "large_acceleration" not in deep.diagnostics


def test_critical_flow_has_no_number():
    _rejects("critical_flow", _solve, _straight(1000), [tubing.TubingSection(1000, 1.995, 0)],
             _gas(gas_at_1000=1, pressures=(1.0, 5000.0)), rate=300, wellhead=2)


@pytest.mark.parametrize("inner, said", [
    (1.5, False), (1.995, True), (2.375, True), (2.992, True), (3.5, True), (3.82, False)])
def test_common_tubing_with_gas_says_it_rests_on_one_well(inner, said):
    result = _solve(_straight(3000), [tubing.TubingSection(3000, inner, 0.0018)],
                    _gas(viscosity=6.0, gas_at_1000=10 * 5.614583333333333),
                    rate=_rate(2, inner), wellhead=1000)
    assert ("tubing_size_rests_on_one_well" in result.diagnostics) is said


def test_without_free_gas_both_functions_agree_and_nothing_is_doubted():
    gas_free = [GasFluidPoint(100, p, 1.0, 60.0, 1000.0, 0) for p in (1.0, 1e5)]
    section = [tubing.TubingSection(5000, 2.992, 0.0018, 0.875)]
    gassy, liquid = (_solve(_straight(), section, fluid) for fluid in (gas_free, _liquid()))
    assert gassy.gas_length_ft == gassy.acceleration_psi == 0 and gassy.diagnostics == ()
    assert gassy.bottom_pressure_psia == liquid.bottom_pressure_psia
    assert gassy.step_error_psi == liquid.step_error_psi

def test_the_stable_function_takes_no_gas():
    arguments = dict(liquid_rate_stb_day=300, wellhead_pressure_psia=100, step_tolerance_psi=0.01)
    section = [tubing.TubingSection(5000, 3, 0)]
    _rejects("invalid_fluid", tubing.tubing_pressure, _straight(), section, _gas(), **arguments)


def test_gas_properties_come_with_gas():
    _rejects("gas_properties_required", GasFluidPoint, 100, 1000, 1, 60, 5, 2.0,
             field="gas_density_lb_per_ft3")


def test_a_deviated_well_needs_less_pressure_than_a_vertical_one_of_equal_length():
    angle = 40
    stations = [tubing.Station(0, 0, 100), tubing.Station(3000, 3000 * cos(radians(angle)), 100)]
    section = [tubing.TubingSection(3000, 2.992, 0.0018)]
    deviated = _solve(stations, section, _gas())
    vertical = _solve(_straight(3000), section, _gas())
    assert deviated.gravity_psi < vertical.gravity_psi
    assert deviated.bottom_pressure_psia < vertical.bottom_pressure_psia
