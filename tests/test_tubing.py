"""Published cases, constructed curves and limits of ``wellkit.tubing``."""

import json
import warnings
from datetime import date
from math import cos, log, pi, radians
from pathlib import Path

import pytest

from wellkit import ExperimentalWarning, WellkitError, tubing, well
from wellkit._kernels.tubing import beggs_brill_gradient


pytestmark = pytest.mark.filterwarnings("ignore::wellkit.ExperimentalWarning")

CASES = json.loads((Path(__file__).resolve().parents[1] / "specs/cases/tubing-flow.json")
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
    return [tubing.GasFluidPoint(100, p, 1.0, 55.0, viscosity, gas_at_1000 * 1000 / p, 0.004 * p,
                              0.015, 30) for p in pressures]


def _solve(stations, sections, fluid, rate=300.0, wellhead=100.0, tolerance=0.01):
    gassy = isinstance(fluid[0], tubing.GasFluidPoint)
    solve = tubing.gas_tubing_pressure if gassy else tubing.tubing_pressure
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
    points = [tubing.GasFluidPoint(
        fluid["temperature_degf"], p, 1.0, fluid["liquid_density_lb_per_ft3"],
        fluid["liquid_viscosity_cp"], volume * pressure / p,
        fluid["gas_density_lb_per_ft3"] * p / pressure, fluid["gas_viscosity_cp"],
        fluid["surface_tension_dyn_per_cm"]) for p in (0.5 * pressure, 2 * pressure)]
    stations = [tubing.Station(0, 0, fluid["temperature_degf"]),
                tubing.Station(length, length * rise, fluid["temperature_degf"])]
    return _solve(stations, [tubing.TubingSection(length, inner, case["roughness_in"])], points,
                  rate=rate, wellhead=pressure, tolerance=1e-6)


# Liquid

@pytest.mark.parametrize("ratio, printed", CASES["annulus_laminar"]["rows"])
def test_published_laminar_annulus(ratio, printed):
    inner, rod, density, viscosity, velocity = 2.0, 2.0 * ratio, 60.0, 500.0, 1.0
    result = _solve([tubing.Station(0, 0, 100), tubing.Station(1000, 0, 100)],
                    [tubing.TubingSection(1000, inner, 0, rod)], _liquid(viscosity, density),
                    rate=_rate(velocity, inner, rod))
    hydraulic = (inner - rod) / 12
    # Fanning f = dp D / (2 rho v^2 L), and the Reynolds number is the one the library reports.
    fanning = (result.friction_psi * 144 * 32.174 * hydraulic / (2 * density * velocity**2 * 1000))
    assert fanning * result.profile[0].reynolds == pytest.approx(
        printed, abs=CASES["annulus_laminar"]["tolerance"])


@pytest.mark.parametrize("case", CASES["smooth_pipe"]["surveys"], ids=lambda case: case["id"])
def test_measured_smooth_pipe_friction(case):
    inner = case["diameter_m"] / M_PER_FT * 12
    velocity = case["velocity_m_per_s"] / M_PER_FT
    result = _solve(
        [tubing.Station(0, 0, 70), tubing.Station(10, 0, 70)], [tubing.TubingSection(10, inner, 0)],
        _liquid(case["viscosity_pa_s"] * 1000, case["density_kg_per_m3"] / KG_PER_LB * M_PER_FT**3,
                temperatures=(70.0,)), rate=_rate(velocity, inner))
    measured = case["pressure_drop_pa_per_m"] * 10 * M_PER_FT / PA_PER_PSI
    assert result.friction_psi == pytest.approx(
        measured, rel=CASES["smooth_pipe"]["tolerance_fraction"])
    assert result.profile[0].reynolds == pytest.approx(case["reynolds"], rel=1e-3)


@pytest.mark.parametrize("ratio, log_reynolds, log_factor", CASES["rough_pipe"]["rows"])
def test_measured_rough_pipe_friction(ratio, log_reynolds, log_factor):
    inner, density, viscosity, target = 4.0, 62.4, 1.0, 10**log_reynolds
    velocity = target * viscosity / (1488.16 * density * inner / 12)
    result = _solve([tubing.Station(0, 0, 100), tubing.Station(10, 0, 100)],
                    [tubing.TubingSection(10, inner, inner / (2 * ratio))],
                    _liquid(viscosity, density), rate=_rate(velocity, inner))
    drop = density * velocity**2 * 10 / (2 * 32.174 * inner / 12) / 144
    factor = result.friction_psi / drop
    assert factor == pytest.approx(10**log_factor / 100,
                                   rel=CASES["rough_pipe"]["tolerance_fraction"])
    # Colebrook is implicit: put the factor back in it.
    assert factor**-0.5 == pytest.approx(
        -2 * log(1 / (2 * ratio) / 3.7 + 2.51 / (target * factor**0.5), 10), rel=1e-6)


def test_laminar_liquid_follows_hagen_poiseuille_and_vertical_depth():
    # Deviated below 2000 ft: 3000 ft along the hole for 1500 ft of depth.
    stations = [tubing.Station(0, 0, 100), tubing.Station(2000, 2000, 100),
                tubing.Station(5000, 3500, 100)]
    result = _solve(stations, [tubing.TubingSection(5000, 3.0, 0.002)], _liquid(800, 61))
    velocity = 300 / 86400 * 5.614583333333333 / _area_ft2(3.0)
    # 32 mu v L / D^2 in SI.
    friction = (32 * 0.8 * velocity * M_PER_FT * 5000 * M_PER_FT / (3.0 * 0.0254)**2 / PA_PER_PSI)
    assert result.gravity_psi == pytest.approx(61 * 3500 / 144, rel=1e-9)
    assert result.friction_psi == pytest.approx(friction, rel=1e-4)
    assert result.bottom_pressure_psia == pytest.approx(
        100 + result.gravity_psi + result.friction_psi)
    assert result.bottom_pressure_low_psia == result.bottom_pressure_psia
    assert result.diagnostics == ()


def test_the_transition_zone_returns_both_answers():
    inner, density, viscosity, target = 3.0, 60.0, 50.0, 3000.0
    velocity = target * viscosity / (1488.16 * density * inner / 12)
    result = _solve([tubing.Station(0, 0, 100), tubing.Station(1000, 0, 100)],
                    [tubing.TubingSection(1000, inner, 0)], _liquid(viscosity, density),
                    rate=_rate(velocity, inner))
    assert result.profile[0].reynolds == pytest.approx(target, rel=1e-4)
    assert result.diagnostics == ("transition_zone",)
    drop = density * velocity**2 * 1000 / (2 * 32.174 * inner / 12) / 144
    assert result.bottom_pressure_low_psia - 100 == pytest.approx(64 / target * drop, rel=1e-3)
    # Colebrook is implicit: put the factor back in it.
    factor = (result.bottom_pressure_psia - 100) / drop
    assert factor**-0.5 == pytest.approx(
        -2 * log(2.51 / (target * factor**0.5), 10), rel=1e-6)


def test_each_section_takes_its_own_diameter():
    both = _solve(_straight(3000), [tubing.TubingSection(1000, 2.0, 0),
                                    tubing.TubingSection(3000, 3.0, 0)], _liquid())
    narrow = _solve(_straight(1000), [tubing.TubingSection(1000, 2.0, 0)], _liquid())
    wide = _solve(_straight(2000), [tubing.TubingSection(2000, 3.0, 0)], _liquid())
    assert both.friction_psi == pytest.approx(narrow.friction_psi + wide.friction_psi)
    assert [point.md_ft for point in both.profile] == [0, 1000, 3000]


def test_halving_the_step_changes_the_answer_by_the_reported_error():
    stations = [tubing.Station(0, 0, 90), tubing.Station(4000, 4000, 160)]
    fluid = [tubing.FluidPoint(t, p, 1.0, 60.0, mu)
             for t, mu in ((90, 8000.0), (160, 300.0)) for p in (50, 6000)]
    section = [tubing.TubingSection(4000, 2.992, 0.002)]
    coarse = _solve(stations, section, fluid, tolerance=1.0)
    fine = _solve(stations, section, fluid, tolerance=1e-4)
    assert coarse.step_error_psi <= 1.0 and fine.step_error_psi <= 1e-4
    assert fine.step_ft < coarse.step_ft
    assert abs(coarse.bottom_pressure_psia - fine.bottom_pressure_psia) <= coarse.step_error_psi
    # The viscosity falls exponentially with depth, so the friction has a closed form.
    velocity = 300 / 86400 * 5.614583333333333 / _area_ft2(2.992)
    mean = (8000 - 300) / log(8000 / 300) / 1000
    exact = (32 * mean * velocity * M_PER_FT * 4000 * M_PER_FT / (2.992 * 0.0254)**2 / PA_PER_PSI)
    assert fine.friction_psi == pytest.approx(exact, rel=1e-4)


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
    fluid = [tubing.GasFluidPoint(100, 100, 1.0, 55, 2.0, 5.0, 0.4, 0.013, 25),
             tubing.GasFluidPoint(100, 1000, 1.05, 53, 1.5, 0),
             tubing.GasFluidPoint(100, 5000, 1.04, 54, 1.7, 0)]
    result = _solve(_straight(6000), [tubing.TubingSection(6000, 2.441, 0.0018)], fluid,
                    rate=800)
    assert 0 < result.gas_length_ft < 6000
    assert result.profile[0].flow_pattern != "liquid"
    assert result.profile[-1].flow_pattern == "liquid"
    assert result.diagnostics == ("tubing_size_rests_on_one_well",)
    assert result.step_error_psi <= 0.01


def test_the_step_error_holds_where_the_flow_pattern_switches():
    fluid = [tubing.GasFluidPoint(100, p, 1.0, 55.0, 2.0,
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
    gas_free = [tubing.GasFluidPoint(100, p, 1.0, 60.0, 1000.0, 0) for p in (1.0, 1e5)]
    section = [tubing.TubingSection(5000, 2.992, 0.0018, 0.875)]
    gassy, liquid = (_solve(_straight(), section, fluid) for fluid in (gas_free, _liquid()))
    assert gassy.gas_length_ft == gassy.acceleration_psi == 0 and gassy.diagnostics == ()
    assert gassy.bottom_pressure_psia == liquid.bottom_pressure_psia
    assert gassy.step_error_psi == liquid.step_error_psi


def test_the_stable_function_takes_no_gas():
    arguments = dict(liquid_rate_stb_day=300, wellhead_pressure_psia=100, step_tolerance_psi=0.01)
    section = [tubing.TubingSection(5000, 3, 0)]
    _rejects("invalid_fluid", tubing.tubing_pressure, _straight(), section, _gas(), **arguments)
    with pytest.raises(TypeError):
        tubing.FluidPoint(100, 1000, 1, 60, 5, 2.0)
    with warnings.catch_warnings():
        warnings.simplefilter("error", ExperimentalWarning)
        tubing.tubing_pressure(_straight(), section, _liquid(), **arguments)


# Rejections

def test_the_fluid_is_never_extrapolated():
    section = [tubing.TubingSection(5000, 3, 0)]
    error = _rejects("fluid_outside_grid", _solve, _straight(), section,
                     _liquid(pressures=(50, 500)), field="pressure_psia")
    assert error.context["limit"] == 500 and error.context["unit"] == "psia"
    _rejects("fluid_outside_grid", _solve, _straight(temperature=120), section, _liquid(),
             field="temperature_degf")
    _rejects("incomplete_fluid_grid", _solve, _straight(), section,
             _liquid(temperatures=(90, 110))[:3])


@pytest.mark.parametrize("code, change", [
    ("invalid_rate", {"rate": 0}), ("invalid_rate", {"rate": float("nan")}),
    ("invalid_pressure", {"wellhead": -1}), ("invalid_tolerance", {"tolerance": 0}),
    ("invalid_tolerance", {"tolerance": 1.1}),
    ("step_not_converged", {"tolerance": 1e-14}),
])
def test_invalid_arguments(code, change):
    fluid = [tubing.FluidPoint(t, p, 1.0, 60.0, mu)
             for t, mu in ((90, 8000.0), (160, 300.0)) for p in (50, 9000)]
    _rejects(code, _solve, [tubing.Station(0, 0, 90), tubing.Station(3000, 3000, 160)],
             [tubing.TubingSection(3000, 3, 0)], fluid, **change)


@pytest.mark.parametrize("stations", [
    [(0, 0, 100)], [(10, 10, 100), (100, 100, 100)], [(0, 0, 100), (100, 120, 100)],
    [(0, 0, 100), (100, 100, 100), (200, 50, 100)], [(0, 0, 100), (100, 50, 100), (100, 60, 100)],
])
def test_invalid_paths(stations):
    path = [tubing.Station(*row) for row in stations]
    _rejects("invalid_station", _solve, path,
             [tubing.TubingSection(path[-1].md_ft or 1, 3, 0)], _liquid())


def test_invalid_sections_and_fluids():
    _rejects("invalid_section", _solve, _straight(), [tubing.TubingSection(4000, 3, 0)], _liquid())
    _rejects("invalid_section", _solve, _straight(), [tubing.TubingSection(5000, 3, 0)] * 2,
             _liquid())
    _rejects("invalid_section", tubing.TubingSection, 100, 3, 1.0, field="roughness_in")
    _rejects("invalid_section", tubing.TubingSection, 100, 3, 0, 3, field="rod_diameter_in")
    _rejects("invalid_fluid", tubing.FluidPoint, 100, 1000, 1, 60, 0, field="liquid_viscosity_cp")
    _rejects("gas_properties_required", tubing.GasFluidPoint, 100, 1000, 1, 60, 5, 2.0,
             field="gas_density_lb_per_ft3")
    _rejects("annulus_not_laminar", _solve, _straight(),
             [tubing.TubingSection(5000, 3, 0, 0.875)], _liquid(1.0), rate=2000)
    _rejects("invalid_station", tubing.Station, 0, 0, -500, field="temperature_degf")


# Operating points

def _inflow(index=1.0, reservoir=2000.0, bubblepoint=0.0, water_cut=0.0, reservoir_error=0.0,
            pressure_error=0.0, rate_error=0.0):
    """Straight line by default: Pwf = Pr - q / J."""
    return well.calibrate_inflow(
        [_test(index, reservoir, water_cut)], reservoir_pressure_psia=reservoir,
        bubblepoint_pressure_psia=bubblepoint,
        reservoir_pressure_uncertainty_psi=reservoir_error,
        bottomhole_pressure_uncertainty_psi=pressure_error, rate_uncertainty_fraction=rate_error)


def _test(index=1.0, reservoir=2000.0, water_cut=0.0):
    return well.WellTest(date=date(2026, 1, 1), liquid_rate_stb_day=index * 500,
                         water_cut=water_cut, bottomhole_pressure_psia=reservoir - 500)


def _curve(*rows):
    return [tubing.OutflowPoint(*row) for row in rows]


def _operate(inflow, outflow, **extra):
    extra.setdefault("inflow_to_node_psi", 0)
    extra.setdefault("pressure_tolerance_psi", 0.01)
    return tubing.operating_points(inflow, outflow, **extra)


def test_published_natural_flow_point():
    case = CASES["natural_flow"]
    # At a flowing pressure above the bubblepoint the test gives the printed index exactly.
    inflow = well.calibrate_inflow(
        [well.WellTest(date=date(2026, 1, 1), water_cut=0, bottomhole_pressure_psia=2000,
                       liquid_rate_stb_day=200 * case["productivity_index_stb_day_per_psi"])],
        reservoir_pressure_psia=case["reservoir_pressure_psia"],
        bubblepoint_pressure_psia=case["bubblepoint_pressure_psia"],
        reservoir_pressure_uncertainty_psi=0, bottomhole_pressure_uncertainty_psi=0,
        rate_uncertainty_fraction=0)
    result = _operate(inflow, _curve(*case["outflow"]))
    assert inflow.max_liquid_rate_stb_day == _printed(case["max_rate_stb_day"])
    stable = [row for row in result.crossings if row.stability == "stable"]
    assert [row.liquid_rate_stb_day for row in stable] == [_printed(case["liquid_rate_stb_day"])]


def test_two_crossings_are_both_reported_with_their_stability():
    # Pwf = 2000 - q against 2300 - 3 q to q = 400, then 1100 + (q - 400) / 2.
    result = _operate(_inflow(water_cut=0.25), _curve((0, 2300), (400, 1100), (1400, 1600)))
    low, high = result.crossings
    assert (low.liquid_rate_stb_day, low.stability) == (pytest.approx(150), "unstable")
    assert (high.liquid_rate_stb_day, high.stability) == (pytest.approx(2200 / 3), "stable")
    assert high.bottomhole_pressure_psia == pytest.approx(2000 - 2200 / 3)
    assert high.oil_rate_stb_day == pytest.approx(550)
    assert (high.outflow_rate_below_stb_day, high.outflow_rate_above_stb_day) == (400, 1400)
    assert result.status == "crossing"
    assert result.declared_range.liquid_rate_low_stb_day == pytest.approx(2200 / 3)


def test_a_touching_curve_is_neutral():
    # Pwf = 2000 - q touches the corner of the outflow at q = 500.
    result = _operate(_inflow(), _curve((0, 2500), (500, 1500), (1000, 1500)))
    assert [(row.liquid_rate_stb_day, row.stability) for row in result.crossings] == [
        (pytest.approx(500), "neutral")]
    assert result.declared_range.cases_without_stable_crossing == 1


def _tangent(touch, first, last, offset=0.0, tolerance=0.01):
    """Vogel with Pr = 2000 and J = 1.125 against the line tangent to it at ``touch``."""
    index, reservoir = 1.125, 2000.0
    ratio = (-0.2 + (0.04 + 3.2 * (1 - touch * 1.8 / (index * reservoir)))**0.5) / 1.6
    slope = 1.8 / (index * (-0.2 - 1.6 * ratio))
    inflow = well.calibrate_inflow(
        [_test()], reservoir_pressure_psia=reservoir, bubblepoint_pressure_psia=reservoir,
        reservoir_pressure_uncertainty_psi=0, bottomhole_pressure_uncertainty_psi=0,
        rate_uncertainty_fraction=0)
    return _operate(inflow, _curve(*((q, ratio * reservoir + slope * (q - touch) + offset)
                                     for q in (first, last))), pressure_tolerance_psi=tolerance)


@pytest.mark.parametrize("touch, last", [(600, 900), (200, 500)])
@pytest.mark.parametrize("offset, expected", [
    (0, ["neutral"]), (0.009, ["neutral"]), (-0.009, ["neutral"]),
    (0.011, []), (-0.011, ["unstable", "stable"]), (1, []), (-1, ["unstable", "stable"])])
def test_a_smooth_touch_within_the_tolerance_is_one_neutral_crossing(touch, last, offset, expected):
    result = _tangent(touch, 0, last, offset)
    assert [row.stability for row in result.crossings] == expected
    if expected == ["neutral"]:
        assert result.crossings[0].liquid_rate_stb_day == pytest.approx(touch, abs=0.01)
    if not expected:
        assert result.status == "outflow_above_inflow"


@pytest.mark.parametrize("first, last", [(0, 603), (597, 900), (597, 603)])
def test_a_touch_where_the_searched_rates_end_is_neutral(first, last):
    # The surplus at 597 and at 603 is about -0.004 psi, inside the tolerance of 0.01.
    result = _tangent(600, first, last)
    (point,) = result.crossings
    assert (point.liquid_rate_stb_day, point.stability) == (pytest.approx(600, abs=0.01),
                                                              "neutral")
    assert first <= point.neutral_rate_low_stb_day < 600 < point.neutral_rate_high_stb_day
    assert point.neutral_rate_high_stb_day <= last
    assert result.declared_range.cases_without_stable_crossing == 1


def test_a_merged_pair_shows_its_rates_and_the_tolerance():
    apart = _tangent(600, 0, 900, offset=-0.5)
    low, high = (point.liquid_rate_stb_day for point in apart.crossings)
    assert [point.neutral_rate_low_stb_day for point in apart.crossings] == [None, None]
    merged = _tangent(600, 0, 900, offset=-0.5, tolerance=1)
    (point,) = merged.crossings
    assert point.stability == "neutral" and merged.pressure_tolerance_psi == 1
    assert point.neutral_rate_low_stb_day < low < high < point.neutral_rate_high_stb_day
    for tolerance in (2, 100):
        error = _rejects("invalid_tolerance", _tangent, 600, 0, 900, -1, tolerance,
                         field="pressure_tolerance_psi")
        assert error.context["limit"] == 1


def test_a_touch_from_above_and_curves_that_coincide_are_neutral():
    # Pwf = 2000 - q stays above the outflow except at its corner at q = 500.
    above = _operate(_inflow(), _curve((0, 1500), (500, 1500), (1000, 500)))
    assert [(row.liquid_rate_stb_day, row.stability) for row in above.crossings] == [
        (pytest.approx(500), "neutral")]
    same = _operate(_inflow(), _curve((0, 2000), (1000, 1000)))
    assert [row.stability for row in same.crossings] == ["neutral"]


def test_a_crossing_at_a_point_of_the_outflow_is_one_crossing():
    result = _operate(_inflow(), _curve((0, 1000), (500, 1500), (1000, 2000)))
    assert [(row.liquid_rate_stb_day, row.stability) for row in result.crossings] == [
        (pytest.approx(500), "stable")]


def test_a_straight_line_inflow_is_read_up_to_its_maximum_rate():
    # Rounding can take the last rate a hair past the reservoir pressure.
    for reservoir in range(1000, 1200):
        inflow = _inflow(index=0.7, reservoir=reservoir + 0.1)
        result = _operate(inflow, _curve((0, 5000), (5000, 5000)))
        assert result.status == "outflow_above_inflow"


def test_one_common_rate_is_enough():
    # At q = 1500 the inflow leaves 500 psia, all of it taken below the node.
    alone = _operate(_inflow(), _curve((1500, 0), (3000, 400)), inflow_to_node_psi=500)
    assert [row.liquid_rate_stb_day for row in alone.crossings] == [pytest.approx(1500)]
    short = _operate(_inflow(), _curve((1500, 100), (3000, 400)), inflow_to_node_psi=500)
    assert short.status == "outflow_above_inflow"
    assert short.searched_rate_low_stb_day == short.searched_rate_high_stb_day


def test_a_side_that_changes_across_a_gap_is_said():
    # The pump passes the outflow rates, 100 to 200, once going up and once coming back.
    pump = [tubing.PumpPoint(0, 100), tubing.PumpPoint(100, 200), tubing.PumpPoint(200, 900),
            tubing.PumpPoint(3000, 200), tubing.PumpPoint(3100, 100)]
    result = _operate(_inflow(), _curve((100, 3500), (200, 3500)), pump=pump)
    assert result.status == "gap_in_searched_rates" and result.crossings == ()


def test_no_crossing_says_which_side_is_above():
    dead = _operate(_inflow(), _curve((100, 2500), (1000, 2600)))
    assert dead.status == "outflow_above_inflow" and dead.crossings == ()
    assert dead.declared_range.liquid_rate_high_stb_day is None
    beyond = _operate(_inflow(), _curve((100, 200), (300, 210)))
    assert beyond.status == "inflow_above_outflow"
    assert (beyond.searched_rate_low_stb_day, beyond.searched_rate_high_stb_day) == (100, 300)


def test_a_pump_adds_its_pressure_at_its_rate():
    # Pump rate 600 - dp / 5, so dp = 3000 - 5 q; need 2500 + q / 10; intake 300 psi above.
    # 2000 - q - 300 + 3000 - 5 q = 2500 + q / 10 gives q = 2200 / 6.1.
    pump = [tubing.PumpPoint(0, 600), tubing.PumpPoint(3000, 0)]
    result = _operate(_inflow(), _curve((0, 2500), (1000, 2600)), pump=pump, inflow_to_node_psi=300)
    (point,) = result.crossings
    assert point.liquid_rate_stb_day == pytest.approx(2200 / 6.1)
    assert point.added_pressure_psi == pytest.approx(3000 - 5 * 2200 / 6.1)
    assert point.node_pressure_psia == pytest.approx(1700 - 2200 / 6.1)
    assert point.stability == "stable"


def test_a_pump_of_constant_rate_and_its_declared_ends():
    pump = [tubing.PumpPoint(dp, 400, 350, 420) for dp in (0, 1000, 3000)]
    result = _operate(_inflow(), _curve((0, 2500, 2400, 2700), (1000, 2600, 2500, 2800)), pump=pump)
    (point,) = result.crossings
    assert point.liquid_rate_stb_day == pytest.approx(400)
    # 2500 + 40 is needed and the well gives 1600.
    assert point.added_pressure_psi == pytest.approx(940)
    assert point.stability == "stable"
    span = result.declared_range
    assert (span.liquid_rate_low_stb_day, span.liquid_rate_high_stb_day) == (
        pytest.approx(350), pytest.approx(420))
    assert (span.bottomhole_pressure_low_psia, span.bottomhole_pressure_high_psia) == (
        pytest.approx(1580), pytest.approx(1650))
    assert (span.cases, span.cases_without_stable_crossing) == (9, 0)


def test_declared_errors_give_a_range_that_holds_the_answer():
    errors = dict(reservoir_error=50, pressure_error=20, rate_error=0.1)
    inflow = _inflow(**errors)
    outflow = _curve((0, 1200, 1150, 1260), (2000, 1600, 1500, 1720))
    assert _operate(inflow, outflow).diagnostics == ("inflow_errors_not_in_range",)
    corners = tubing.inflow_corners(
        [_test()], reservoir_pressure_psia=2000, bubblepoint_pressure_psia=0,
        reservoir_pressure_uncertainty_psi=50, bottomhole_pressure_uncertainty_psi=20,
        rate_uncertainty_fraction=0.1)
    assert all(corner.diagnostics == inflow.diagnostics == ("single_test",) for corner in corners)
    result = _operate(inflow, outflow, inflow_alternatives=corners)
    # By hand: Pr +-50, test pressure 1500 +-20, rate 500 +-10 %, against each outflow line.
    rates = []
    for reservoir in (1950, 2000, 2050):
        for tested in (1480, 1500, 1520):
            for rate in (450, 500, 550):
                index = rate / (reservoir - tested)
                rates += [(reservoir - start) / (1 / index + (end - start) / 2000)
                          for start, end in ((1200, 1600), (1150, 1500), (1260, 1720))]
    span = result.declared_range
    assert span.liquid_rate_low_stb_day == pytest.approx(min(rates))
    assert span.liquid_rate_high_stb_day == pytest.approx(max(rates))
    assert span.cases == 27 and result.diagnostics == ()


def test_the_doubts_about_the_inflow_reach_the_answer():
    def calibrate(tests, reservoir_error):
        return well.calibrate_inflow(
            tests, reservoir_pressure_psia=2000, bubblepoint_pressure_psia=0,
            reservoir_pressure_uncertainty_psi=reservoir_error,
            bottomhole_pressure_uncertainty_psi=0, rate_uncertainty_fraction=0)

    second = well.WellTest(date=date(2026, 2, 1), liquid_rate_stb_day=800, water_cut=0,
                           bottomhole_pressure_psia=1200)
    outflow = _curve((0, 1200), (2000, 1600))
    doubtful = _operate(calibrate([_test()], 0), outflow)
    assert doubtful.inflow_diagnostics == ("single_test", "no_declared_uncertainty")
    assert doubtful.diagnostics == ()
    healthy = calibrate([_test(), second], 50)
    result = _operate(healthy, outflow, inflow_alternatives=[calibrate([_test()], 0)])
    assert (result.inflow_diagnostics, result.diagnostics) == ((), ())


def test_invalid_operating_inputs():
    inflow, outflow = _inflow(), _curve((0, 1200), (1000, 1300))
    _rejects("invalid_inflow", _operate, 1.0, outflow)
    _rejects("invalid_outflow", _operate, inflow, outflow[:1])
    _rejects("invalid_outflow", _operate, inflow, outflow[::-1])
    _rejects("invalid_outflow", tubing.OutflowPoint, 100, 1000, 900,
             field="pressure_high_psia")
    _rejects("invalid_outflow", tubing.OutflowPoint, 100, 1000, 1100, 1200,
             field="pressure_low_psia")
    _rejects("invalid_pump", tubing.PumpPoint, -1, 100, field="added_pressure_psi")
    _rejects("invalid_pump", _operate, inflow, outflow, pump=[tubing.PumpPoint(0, 100)])
    _rejects("invalid_pressure", _operate, inflow, outflow, inflow_to_node_psi=-5)
    _rejects("invalid_tolerance", _operate, inflow, outflow, pressure_tolerance_psi=0,
             field="pressure_tolerance_psi")
    _rejects("no_common_rates", _operate, inflow, _curve((2500, 1200), (3000, 1300)))
    _rejects("no_common_rates", _operate, inflow, outflow, inflow_to_node_psi=2500)
    _rejects("invalid_test", tubing.inflow_corners, [], reservoir_pressure_psia=2000,
             bubblepoint_pressure_psia=0, reservoir_pressure_uncertainty_psi=0,
             bottomhole_pressure_uncertainty_psi=0, rate_uncertainty_fraction=0)


def test_a_deviated_well_needs_less_pressure_than_a_vertical_one_of_equal_length():
    angle = 40
    stations = [tubing.Station(0, 0, 100), tubing.Station(3000, 3000 * cos(radians(angle)), 100)]
    section = [tubing.TubingSection(3000, 2.992, 0.0018)]
    deviated = _solve(stations, section, _gas())
    vertical = _solve(_straight(3000), section, _gas())
    assert deviated.gravity_psi < vertical.gravity_psi
    assert deviated.bottom_pressure_psia < vertical.bottom_pressure_psia
