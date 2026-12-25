"""Stable black oil: published values, independent checks and data limits.

Expected numbers are copied from the pages cited beside them, or computed here
from the printed equations. None comes from the code under test.
"""
import json
import subprocess
import sys
from decimal import Decimal
from math import exp, inf, log, log10, nextafter, sqrt

import pytest

from wellkit import WellkitError, call, dumps, fluids, from_dict, loads
from wellkit._kernels.pvt.oil_transport import (
    _dead_viscosity, _live_viscosity, _undersaturated_viscosity,
)


def black_oil(temperature_f, stock_tank_api, gas_specific_gravity, solution_gor):
    return fluids.BlackOil(
        temperature_f=temperature_f, stock_tank_api=stock_tank_api,
        gas_specific_gravity=gas_specific_gravity,
        solution_gor_at_bubblepoint_scf_stb=solution_gor)


# Standing (1947), Figs. 7 and 8, the printed example.
STANDING = black_oil(200, 30, 0.75, 350)
# SPE Petroleum Engineering Handbook vol. I, Table 6.12 and Example 6.1.
HANDBOOK = black_oil(120, 37.9, 0.804, 769)
# Blasingame (1988), Texas A&M PVT notes, example A-9.
A9 = black_oil(220, 40.7, 0.786, 743.37)
OIL = black_oil(150, 35, 0.75, 600)


def bg(pressure_psia, value=0.003, temperature_f=150):
    return fluids.FreeGasVolumeFactor(
        formation_volume_factor_rb_scf=value, pressure_psia=pressure_psia,
        temperature_f=temperature_f)


def slope(function, x, step):
    """Five-point numerical derivative."""
    return (function(x - 2 * step) - 8 * function(x - step) + 8 * function(x + step)
            - function(x + 2 * step)) / (12 * step)


# Fig. 7 is read from a chart: the equation is within 2.1 % of the printed 1930 psia.
def test_bubblepoint_standing_chart():
    assert fluids.oil_bubblepoint(STANDING) == pytest.approx(1930, rel=0.021)


# The same chart read backwards: at 1930 psia the oil holds 350 scf/STB.
# Rs goes as p**1.2, so 2.1 % in pressure is 2.6 % in Rs.
def test_solution_gor_standing_chart():
    state = fluids.oil(black_oil(200, 30, 0.75, 600), pressure_psia=1930)
    assert state.solution_gor_scf_stb == pytest.approx(350, rel=0.026)


# Fig. 8, printed to three figures.
def test_volume_factor_standing_chart():
    state = fluids.oil(STANDING, pressure_psia=fluids.oil_bubblepoint(STANDING))
    assert state.formation_volume_factor_rb_stb == pytest.approx(1.22, abs=0.005)


def test_handbook_bubblepoint_and_two_known_differences():
    bubblepoint = fluids.oil_bubblepoint(HANDBOOK)
    assert bubblepoint == pytest.approx(2316, abs=0.5)
    state = fluids.oil(HANDBOOK, pressure_psia=bubblepoint)
    # The page's 1.410 is another published fit of the chart, 0.75 % above ours.
    factor = 769 * sqrt(0.804 / (141.5 / (131.5 + 37.9))) + 1.25 * 120
    assert 0.972 + 1.47e-4 * factor**1.175 == pytest.approx(1.410, abs=5e-4)
    assert state.formation_volume_factor_rb_stb == pytest.approx(1.410, rel=0.008)
    assert state.formation_volume_factor_rb_stb < 1.405
    # The page's 0.515 cP enters Beggs-Robinson with the Glasø dead oil.
    glaso = 3.141e10 * 120**-3.444 * log10(37.9)**(10.313 * log10(120) - 36.447)
    assert _live_viscosity(glaso, 769) == pytest.approx(0.515, abs=1e-3)
    assert state.viscosity_cp == pytest.approx(0.515 * 1.06, rel=0.002)


# The same page, step 11: 45.0 lbm/ft3 at 4500 psia from its own Bo of 1.346.
# It uses water of 62.42796 lbm/ft3 and 0.0136, which is 0.11 % above McCain.
def test_handbook_density_with_the_printed_volume_factor():
    assert (62.42796 * 0.8353 + 0.0136 * 0.804 * 769) / 1.346 == pytest.approx(45.0, abs=0.05)
    bubble = fluids.oil(HANDBOOK, pressure_psia=fluids.oil_bubblepoint(HANDBOOK))
    co = log(bubble.formation_volume_factor_rb_stb / 1.346) / (4500 - bubble.pressure_psia)
    state = fluids.oil(HANDBOOK, pressure_psia=4500, above_bubblepoint_compressibility_per_psi=co)
    assert state.formation_volume_factor_rb_stb == pytest.approx(1.346, rel=1e-12)
    assert state.density_lbm_ft3 == pytest.approx(45.0, rel=0.002)
    # Without a given co the Bo is 1.3627, 1.2 % above the page, and the density as much below.
    own = fluids.oil(HANDBOOK, pressure_psia=4500)
    assert own.density_lbm_ft3 == pytest.approx(45.0 * 1.346 / 1.3627, rel=0.002)


# Worked by hand in specs/pvt-oil-checked-state.md from McCain's equations 2-8, 11 and 52.
@pytest.mark.parametrize("pressure, co, tank_oil, gas, volume_factor, density", [
    (1500, None, 53.00344, 3.38636, 1.202733, 46.8847),
    (4000, None, 53.00344, 6.10650, 1.308148, 45.1860),
    (4000, 1e-5, 53.00344, 6.10650, 1.314824, 44.9565)])
def test_density_is_the_mass_of_oil_and_gas_over_the_volume(
        pressure, co, tank_oil, gas, volume_factor, density):
    assert (tank_oil + gas) / volume_factor == pytest.approx(density, abs=1e-4)
    state = fluids.oil(black_oil(180, 35, 0.75, 600), pressure_psia=pressure,
                       above_bubblepoint_compressibility_per_psi=co)
    assert state.density_lbm_ft3 == pytest.approx(density, abs=5e-5)


def test_gas_mass_factor_is_air_of_29_in_a_barrel():
    # McCain eq. 26 takes air as 29 lbm/lbmol; 14.65 psia, 60 degF, 5.614583 ft3/bbl.
    molar_volume = 10.732 * 519.67 / 14.65
    assert 29 / molar_volume / 5.614583 == pytest.approx(0.01357, abs=5e-6)


def test_density_above_bubblepoint_follows_equation_8():
    bubble = fluids.oil(OIL, pressure_psia=fluids.oil_bubblepoint(OIL))
    pb, at_pb = bubble.pressure_psia, bubble.density_lbm_ft3
    for co in (0, 1e-5):
        state = fluids.oil(OIL, pressure_psia=4000, above_bubblepoint_compressibility_per_psi=co)
        assert state.density_lbm_ft3 == pytest.approx(at_pb * exp(co * (4000 - pb)), rel=1e-13)

    def density(p):
        return fluids.oil(OIL, pressure_psia=p).density_lbm_ft3

    # McCain eq. 9c, with the Vazquez-Beggs co that changes with pressure.
    state = fluids.oil(OIL, pressure_psia=4000)
    assert slope(density, 4000, 1.0) / density(4000) == pytest.approx(
        state.compressibility_per_psi, rel=1e-8)


# A-9 is at 220 degF, above the Ng-Egbogah data, so the printed viscosities are
# checked on the internal equations. Printed to four decimals.
def test_blasingame_viscosities_through_the_internal_equations():
    dead = _dead_viscosity(220, 40.7)
    assert dead == pytest.approx(1.1520, abs=5e-5)
    assert _live_viscosity(dead, 569.54) == pytest.approx(0.4082, abs=5e-5)
    assert _live_viscosity(dead, 743.37) == pytest.approx(0.3603, abs=5e-5)
    assert _undersaturated_viscosity(0.3603, 2620, 4000) == pytest.approx(0.4165, abs=5e-5)


@pytest.mark.parametrize("pressure, printed, rounding", [
    (4000, 14.134e-6, 5e-10), (2620, 21.579e-6, 5e-10)])
def test_blasingame_compressibility_through_the_public_function(pressure, printed, rounding):
    state = fluids.oil(A9, pressure_psia=pressure)
    assert state.compressibility_per_psi == pytest.approx(printed, abs=rounding)
    assert state.viscosity_cp is None and "176 degF" in state.viscosity_unavailable_reason


# A-9 prints Bo = 1.4373 from Bob 1.4656 (another fit), Pb 2620 and a constant co.
def test_blasingame_volume_factor_constant_and_integrated_compressibility():
    assert 1.4656 * exp(14.134e-6 * (2620 - 4000)) == pytest.approx(1.4373, abs=5e-5)
    integrated = 1.4656 * (2620 / 4000)**(14.134e-6 * 4000)
    assert integrated == pytest.approx(1.43096, abs=5e-5)
    bubble = fluids.oil(A9, pressure_psia=fluids.oil_bubblepoint(A9))
    at = fluids.oil(A9, pressure_psia=4000, above_bubblepoint_compressibility_per_psi=14.134e-6)
    assert at.formation_volume_factor_rb_stb == pytest.approx(
        bubble.formation_volume_factor_rb_stb
        * exp(14.134e-6 * (bubble.bubblepoint_pressure_psia - 4000)), rel=1e-12)
    assert at.compressibility_branch == "caller_supplied_constant_eq6"
    assert at.compressibility_per_psi == 14.134e-6


def test_compressibility_above_bubblepoint_is_the_derivative_and_integral_of_bo():
    def bo(p):
        return fluids.oil(OIL, pressure_psia=p).formation_volume_factor_rb_stb

    state = fluids.oil(OIL, pressure_psia=4000)
    k = (-1433 + 5 * 600 + 17.2 * 150 - 1180 * 0.75 + 12.61 * 35) / 1e5
    assert state.compressibility_per_psi == pytest.approx(k / 4000, rel=1e-13)
    assert -slope(bo, 4000, 1.0) / bo(4000) == pytest.approx(k / 4000, rel=1e-8)
    # Simpson quadrature of -co from Pb, independent of the closed form.
    pb, n = state.bubblepoint_pressure_psia, 200
    h = (4000 - pb) / n
    total = sum((1 if i in (0, n) else 4 if i % 2 else 2) * k / (pb + i * h) for i in range(n + 1))
    assert bo(4000) == pytest.approx(bo(pb) * exp(-total * h / 3), rel=1e-10)


def test_below_bubblepoint_balance_from_numerical_derivatives():
    def at(p, name):
        return getattr(fluids.oil(OIL, pressure_psia=p), name)

    state = fluids.oil(OIL, pressure_psia=1000, gas_volume_factor=bg(1000))
    drs = slope(lambda p: at(p, "solution_gor_scf_stb"), 1000, 0.5)
    dbo = slope(lambda p: at(p, "formation_volume_factor_rb_stb"), 1000, 0.5)
    balance = (0.003 * drs - dbo) / state.formation_volume_factor_rb_stb
    assert state.compressibility_per_psi == pytest.approx(balance, rel=1e-8)
    assert state.formation_volume_factor_derivative_rb_stb_per_psi == pytest.approx(dbo, rel=1e-8)
    assert state.solution_gor_derivative_scf_stb_per_psi == pytest.approx(drs, rel=1e-8)


def test_continuity_at_bubblepoint():
    pb = fluids.oil_bubblepoint(OIL)
    at = fluids.oil(OIL, pressure_psia=pb)
    for side in (nextafter(pb, 0), nextafter(pb, inf)):
        near = fluids.oil(OIL, pressure_psia=side)
        for name in ("solution_gor_scf_stb", "formation_volume_factor_rb_stb", "density_lbm_ft3",
                     "viscosity_cp"):
            assert getattr(near, name) == pytest.approx(getattr(at, name), rel=1e-12)


def test_volume_factor_and_solution_gor_need_no_gas_state():
    state = fluids.oil(OIL, pressure_psia=1000)
    assert state.compressibility_per_psi is None
    assert "gas_volume_factor" in state.compressibility_unavailable_reason
    with_gas = fluids.oil(OIL, pressure_psia=1000, gas_volume_factor=bg(1000))
    assert with_gas.compressibility_unavailable_reason is None
    for name in ("solution_gor_scf_stb", "formation_volume_factor_rb_stb", "viscosity_cp"):
        assert getattr(state, name) == getattr(with_gas, name)


def test_gas_state_without_viscosity_works():
    gas = fluids.gas_from_gravity(gas_specific_gravity=0.9, pressure_psia=1000, temperature_f=150)
    assert gas.viscosity_cp is None
    state = fluids.oil(OIL, pressure_psia=1000, gas_volume_factor=gas)
    assert state.compressibility_per_psi > 0
    request = json.loads(json.dumps({
        "fluid": json.loads(dumps(OIL)), "pressure_psia": 1000,
        "gas_volume_factor": json.loads(dumps(gas))}))
    response = call("fluids.oil", request)
    assert response["ok"] and from_dict(response["result"]) == state


def test_gas_volume_factor_that_gives_no_positive_compressibility():
    state = fluids.oil(OIL, pressure_psia=1000, gas_volume_factor=bg(1000, 1e-8))
    assert state.compressibility_per_psi is None and state.compressibility_definition is None
    assert "1e-08 RB/scf" in state.compressibility_unavailable_reason
    assert state.formation_volume_factor_rb_stb > 1


def test_above_the_standing_data_the_result_says_so():
    hot = black_oil(300, 35, 0.75, 600)
    state = fluids.oil(hot, pressure_psia=1000)
    assert state.outside_data_reasons == (
        "standing_1947: temperature_f = 300 degF is above its upper data limit of 258 degF",)
    assert state.data_ranges["standing_1947"]["temperature_f"] == (100.0, 258.0)
    assert state.viscosity_cp is state.dead_oil_viscosity_cp is None
    assert "300 degF" in state.viscosity_unavailable_reason
    assert state.solution_gor_scf_stb > 0 and state.formation_volume_factor_rb_stb > 1
    assert not fluids.oil(OIL, pressure_psia=4000).outside_data_reasons


def test_solution_gor_below_the_data():
    state = fluids.oil(black_oil(150, 30, 0.75, 20), pressure_psia=130)
    assert state.solution_gor_scf_stb < 20
    assert "below its lower data limit of 20 scf/STB" in state.outside_data_reasons[0]
    assert state.viscosity_cp is None and state.bubblepoint_viscosity_cp > 0
    assert "beggs_robinson_1975" in state.viscosity_unavailable_reason


def test_viscosity_above_148_cp_above_the_bubblepoint():
    state = fluids.oil(black_oil(150, 17, 0.6, 20), pressure_psia=7000)
    assert state.bubblepoint_viscosity_cp < 148 and state.dead_oil_viscosity_cp > 0
    assert state.viscosity_cp is None
    assert "above its upper data limit of 148 cP" in state.viscosity_unavailable_reason


@pytest.mark.parametrize("temperature, has_viscosity", [(176, True), (176.5, False)])
def test_dead_oil_temperature_limit(temperature, has_viscosity):
    state = fluids.oil(black_oil(temperature, 35, 0.75, 600), pressure_psia=4000)
    assert (state.viscosity_cp is not None) is has_viscosity


def test_heavy_oil_without_vazquez_beggs_compressibility():
    fluid = black_oil(100, 16.5, 0.95, 20)
    pb = fluids.oil_bubblepoint(fluid)
    at = fluids.oil(fluid, pressure_psia=pb)
    assert at.compressibility_per_psi is None and at.formation_volume_factor_rb_stb > 1
    assert at.density_lbm_ft3 > 50
    assert "not positive" in at.compressibility_unavailable_reason
    given = fluids.oil(fluid, pressure_psia=1000, above_bubblepoint_compressibility_per_psi=1e-5)
    assert given.compressibility_per_psi == 1e-5
    rejected("missing_compressibility", "above_bubblepoint_compressibility_per_psi",
             fluid, pressure_psia=1000)


def rejected(code, field, fluid=OIL, **arguments):
    with pytest.raises(WellkitError) as error:
        fluids.oil(fluid, **arguments)
    assert (error.value.code, error.value.field) == (code, field), str(error.value)
    return str(error.value)


def test_refusals():
    assert "130 to 7000" in rejected("invalid_domain", "pressure_psia", pressure_psia=7001)
    rejected("invalid_number", "pressure_psia", pressure_psia=10**400)
    rejected("invalid_number", "temperature_f", black_oil("150", 35, 0.75, 600), pressure_psia=1000)
    rejected("invalid_domain", "temperature_f", black_oil(326, 35, 0.75, 600), pressure_psia=1000)
    rejected("invalid_fluid", "fluid", {"temperature_f": 150}, pressure_psia=1000)
    rejected("unused_gas_volume_factor", "gas_volume_factor",
             pressure_psia=4000, gas_volume_factor=bg(4000))
    rejected("unused_compressibility", "above_bubblepoint_compressibility_per_psi",
             pressure_psia=1000, above_bubblepoint_compressibility_per_psi=1e-5)
    rejected("invalid_domain", "above_bubblepoint_compressibility_per_psi",
             pressure_psia=4000, above_bubblepoint_compressibility_per_psi=0.01)
    rejected("invalid_domain", "gas_volume_factor.formation_volume_factor_rb_scf",
             pressure_psia=1000, gas_volume_factor=bg(1000, 2.0))
    rejected("invalid_gas_volume_factor", "gas_volume_factor",
             pressure_psia=1000, gas_volume_factor=0.003)


def test_deprecated_names():
    state = fluids.oil(OIL, pressure_psia=4000)
    with pytest.warns(DeprecationWarning, match="viscosity_cp"):
        assert state.live_oil_viscosity_cp == state.viscosity_cp
    with pytest.warns(DeprecationWarning, match="use oil") as caught:
        old = fluids.oil_equilibrium(OIL, pressure_psia=4000,
                                     above_bubblepoint_compressibility_per_psi=1e-5)
    assert caught[0].filename == __file__
    assert old == fluids.oil(OIL, pressure_psia=4000,
                             above_bubblepoint_compressibility_per_psi=1e-5)


def al_marhoun_bo(temperature_f, api, gas, rs):
    """Al-Marhoun (1992), the four printed coefficients, in decimal arithmetic.

    Read in the KFUPM thesis 9621 (appendix B) and in Restec, "Oil formation volume factor at
    bubblepoint"; the 1992 paper was not opened.
    """
    t, api, gas, rs = (Decimal(str(value)) for value in (temperature_f, api, gas, rs))
    oil_gravity = Decimal("141.5") / (Decimal("131.5") + api)
    return float(1 + Decimal("0.177342e-3") * rs + Decimal("0.220163e-3") * rs * gas / oil_gravity
                 + Decimal("4.292580e-6") * rs * (t - 60) * (1 - oil_gravity)
                 + Decimal("0.528707e-3") * (t - 60))


def bubble(fluid, **options):
    pb = fluids.oil(fluid, pressure_psia=7000, **options).bubblepoint_pressure_psia
    return fluids.oil(fluid, pressure_psia=pb, **options)


# Measured oils of Andaverde and Ramirez-Dolores, "PVT Oil Property Data", Mendeley Data v1,
# doi:10.17632/6mttycsgbw.1, CC BY 4.0: sheets Africa (from Labedi 1982) and Malaysia (from Omar
# and Todd 1993), the named ID. Printed: T degF, oil specific gravity, gas gravity, Rs, Bo.
# All have gas above 0.95 and were refused before.
MEASURED = [
    (193, 0.83186361, 1.003, 151, 1.167),    # Africa 4
    (236, 0.84402028, 1.002, 708, 1.502),    # Africa 269
    (128, 0.839115223, 1.225, 111, 1.108),   # Africa 323
    (224, 0.844272076, 1.14, 415, 1.246)]    # Malaysia 13


def test_volume_factor_of_measured_oils_with_heavy_gas():
    errors = []
    for temperature, oil_gravity, gas, rs, measured in MEASURED:
        api = 141.5 / oil_gravity - 131.5
        state = bubble(black_oil(temperature, api, gas, rs))
        assert state.formation_volume_factor_model == "al_marhoun_1992"
        assert state.formation_volume_factor_rb_stb == pytest.approx(
            al_marhoun_bo(temperature, api, gas, rs), rel=1e-12)
        errors.append(abs(state.formation_volume_factor_rb_stb / measured - 1))
    # specs/pvt-oil-checked-state.md, measured error with gas above 0.95: the largest mean of a
    # set is 4.9 %, and the largest single error on this set 18 %.
    assert max(errors) < 0.18 and sum(errors) / len(errors) < 0.049


@pytest.mark.parametrize("api, gas, rs, model", [
    (30, 0.95, 1425, "standing_eq4_5"),
    (nextafter(45, 0), 0.75, 600, "standing_eq4_5"),
    (45, 0.75, 600, "al_marhoun_1992"),
    (30, nextafter(0.95, 1), 600, "al_marhoun_1992"),
    (30, 0.75, nextafter(1425, inf), "al_marhoun_1992")])
def test_automatic_volume_factor_switches_at_the_former_limits(api, gas, rs, model):
    oil = black_oil(180, api, gas, rs)
    state = bubble(oil)
    assert state.formation_volume_factor_model == model
    assert state.bubblepoint_model == "standing_1947"
    assert ("al_marhoun_1992" in state.data_ranges) is (model == "al_marhoun_1992")
    other = "standing_1947" if model == "al_marhoun_1992" else "al_marhoun_1992"
    pinned = bubble(oil, volume_factor_correlation=other)
    assert pinned.formation_volume_factor_model != model
    assert pinned.bubblepoint_pressure_psia == state.bubblepoint_pressure_psia


def test_pinned_volume_factor_holds_over_every_branch():
    for pressure in (1000, 4000, 6000):
        state = fluids.oil(OIL, pressure_psia=pressure, volume_factor_correlation="al_marhoun_1992",
                           gas_volume_factor=bg(pressure) if pressure == 1000 else None)
        assert state.formation_volume_factor_model.startswith("al_marhoun_1992")
    pb = fluids.oil_bubblepoint(OIL)
    at_pb = al_marhoun_bo(150, 35, 0.75, 600)
    k = (-1433 + 5 * 600 + 17.2 * 150 - 1180 * 0.75 + 12.61 * 35) / 1e5
    above = fluids.oil(OIL, pressure_psia=4000, volume_factor_correlation="al_marhoun_1992")
    assert above.formation_volume_factor_rb_stb == pytest.approx(at_pb * (pb / 4000)**k, rel=1e-12)
    given = fluids.oil(OIL, pressure_psia=4000, volume_factor_correlation="al_marhoun_1992",
                       above_bubblepoint_compressibility_per_psi=1e-5)
    assert given.formation_volume_factor_rb_stb == pytest.approx(
        at_pb * exp(-1e-5 * (4000 - pb)), rel=1e-12)


def test_al_marhoun_below_bubblepoint_derivative_and_continuity():
    oil = black_oil(180, 35, 1.2, 600)

    def at(p, name):
        return getattr(fluids.oil(oil, pressure_psia=p), name)

    state = fluids.oil(oil, pressure_psia=1000, gas_volume_factor=bg(1000, temperature_f=180))
    drs = slope(lambda p: at(p, "solution_gor_scf_stb"), 1000, 0.5)
    dbo = slope(lambda p: at(p, "formation_volume_factor_rb_stb"), 1000, 0.5)
    assert state.formation_volume_factor_derivative_rb_stb_per_psi == pytest.approx(dbo, rel=1e-8)
    assert state.compressibility_per_psi == pytest.approx(
        (0.003 * drs - dbo) / state.formation_volume_factor_rb_stb, rel=1e-8)
    pb = bubble(oil).pressure_psia
    for side in (nextafter(pb, 0), nextafter(pb, inf)):
        assert at(side, "formation_volume_factor_rb_stb") == pytest.approx(
            at(pb, "formation_volume_factor_rb_stb"), rel=1e-9)


def test_new_window_marks_each_correlation():
    state = fluids.oil(black_oil(320, 56.5, 1.6, 2100), pressure_psia=1000,
                       volume_factor_correlation=None)
    named = {reason.split(" = ")[0] for reason in state.outside_data_reasons}
    assert {"standing_1947: gas_specific_gravity", "standing_1947: solution_gor_scf_stb",
            "al_marhoun_1992: temperature_f", "al_marhoun_1992: stock_tank_api"} - named == {
                "standing_1947: solution_gor_scf_stb"}   # Rs at 1000 psia is inside
    assert "extrapolated_bubblepoint" in state.diagnostics
    assert "extrapolated_bubblepoint" not in fluids.oil(OIL, pressure_psia=4000).diagnostics
    above = fluids.oil(black_oil(150, 30, 1.6, 2100), pressure_psia=6000)
    assert any("vazquez_beggs_1980_compressibility: gas_specific_gravity" in reason
               for reason in above.outside_data_reasons)
    assert above.viscosity_cp is None and above.viscosity_unavailable_reason


@pytest.mark.parametrize("field, values", [
    ("stock_tank_api", (16.4, 57.1)), ("gas_specific_gravity", (0.58, 1.71)),
    ("solution_gor_at_bubblepoint_scf_stb", (19, 2201))])
def test_limits_of_the_window(field, values):
    base = dict(temperature_f=150, stock_tank_api=35, gas_specific_gravity=.75,
                solution_gor_at_bubblepoint_scf_stb=600)
    for value in values:
        rejected("invalid_domain", field, fluids.BlackOil(**dict(base, **{field: value})),
                 pressure_psia=3000)


def test_bubblepoint_number_keeps_its_former_limits_and_oil_does_not():
    for fluid in (black_oil(150, 45, 0.75, 600), black_oil(150, 50, 0.75, 600),
                  black_oil(150, 35, 0.96, 600), black_oil(150, 35, 0.75, 1426)):
        with pytest.raises(WellkitError) as error:
            fluids.oil_bubblepoint(fluid)
        assert error.value.code == "invalid_domain"
        assert fluids.oil(fluid, pressure_psia=7000).bubblepoint_pressure_psia > 130


def test_new_oil_without_a_volume_factor_above_one_asks_for_compressibility():
    # Hot, light and with little gas, the integrated Vazquez-Beggs co takes Bo below 1.
    fluid = black_oil(325, 50, 0.59, 20)
    rejected("missing_compressibility", "above_bubblepoint_compressibility_per_psi",
             fluid, pressure_psia=7000)
    given = fluids.oil(fluid, pressure_psia=7000, above_bubblepoint_compressibility_per_psi=1e-5)
    assert given.formation_volume_factor_rb_stb > 1


def test_volume_factor_option_through_call():
    rejected("invalid_option", "volume_factor_correlation", pressure_psia=1000,
             volume_factor_correlation="vasquez_beggs")
    rejected("invalid_option", "volume_factor_correlation", pressure_psia=1000,
             volume_factor_correlation=["standing_1947"])
    request = {"fluid": json.loads(dumps(OIL)), "pressure_psia": 4000,
               "volume_factor_correlation": "al_marhoun_1992"}
    reply = json.loads(json.dumps(call("fluids.oil", request)))
    assert reply["ok"] and reply["operation"]["contract"] == 3
    state = from_dict(reply["result"])
    assert state == fluids.oil(OIL, pressure_psia=4000, volume_factor_correlation="al_marhoun_1992")
    assert loads(dumps(state)) == state


INSTALLED = """
import json, warnings
from wellkit import call, dumps, from_dict, loads
warnings.simplefilter("error", UserWarning)
from wellkit import fluids
oil = fluids.BlackOil(temperature_f=200, stock_tank_api=35, gas_specific_gravity=.75,
                      solution_gor_at_bubblepoint_scf_stb=600)
pb = fluids.oil_bubblepoint(oil)
state = fluids.oil(oil, pressure_psia=1000)
for value in (oil, state):
    assert loads(dumps(value)) == value
assert json.loads(dumps(state))["data"]["density_lbm_ft3"] == state.density_lbm_ft3 > 40
response = json.loads(json.dumps(call("fluids.oil", {"fluid": json.loads(dumps(oil)), "pressure_psia": 1000})))
assert response["ok"] and from_dict(response["result"]) == state, response
response = call("fluids.oil_bubblepoint", {"fluid": json.loads(dumps(oil))})
assert response["ok"] and from_dict(response["result"]) == pb, response
"""


def test_runs_directly_through_call_and_json_without_experimental_warnings():
    subprocess.run([sys.executable, "-I", "-c", INSTALLED], check=True)


@pytest.mark.parametrize("value", ["1", True, 10**400, -1e308, []])
def test_absurd_input_is_a_coded_rejection(value):
    for name in ("pressure_psia", "gas_volume_factor", "above_bubblepoint_compressibility_per_psi"):
        arguments = {"fluid": OIL, "pressure_psia": 4000, name: value}
        with pytest.raises(WellkitError) as error:
            fluids.oil(**arguments)
        assert error.value.code == error.value.code.lower()
        response = call("fluids.oil", dict(arguments, fluid=json.loads(dumps(OIL))))
        assert not response["ok"] and response["error"]["code"]
    for name in ("temperature_f", "stock_tank_api", "gas_specific_gravity",
                 "solution_gor_at_bubblepoint_scf_stb"):
        values = dict(temperature_f=150, stock_tank_api=35, gas_specific_gravity=.75,
                      solution_gor_at_bubblepoint_scf_stb=600)
        with pytest.raises(WellkitError):
            fluids.oil_bubblepoint(fluids.BlackOil(**dict(values, **{name: value})))


def test_bubblepoint_float_stops_at_standing_data_and_oil_does_not():
    base = dict(stock_tank_api=35, gas_specific_gravity=.75, solution_gor_at_bubblepoint_scf_stb=600)
    edge = fluids.BlackOil(temperature_f=258, **base)
    state = fluids.oil(edge, pressure_psia=1000)
    assert fluids.oil_bubblepoint(edge) == state.bubblepoint_pressure_psia
    assert not any("temperature_f" in reason for reason in state.outside_data_reasons)

    for temperature in (99.5, 258.5, 300):
        fluid = fluids.BlackOil(temperature_f=temperature, **base)
        with pytest.raises(WellkitError) as caught:
            fluids.oil_bubblepoint(fluid)
        error = caught.value
        assert (error.code, error.field, error.value, error.unit) == (
            "invalid_domain", "temperature_f", temperature, "°F")
        assert "from 100 to 258 °F" in str(error)
        assert ("oil() gives" in str(error)) == (temperature > 258)
        response = call("fluids.oil_bubblepoint", {"fluid": json.loads(dumps(fluid))})
        assert not response["ok"]
        assert response["error"] == error.to_dict()

    # What the message advises works with the fluid and a pressure only.
    hot = fluids.BlackOil(temperature_f=300, **base)
    for pressure in (500, 5000):
        state = fluids.oil(hot, pressure_psia=pressure)
        assert state.bubblepoint_pressure_psia == pytest.approx(3174.4175743169862, rel=1e-12)
        assert any("temperature_f = 300" in reason for reason in state.outside_data_reasons)
