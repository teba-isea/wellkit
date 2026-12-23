"""Stable water and gas correlations: published values and independent checks.

Expected numbers are copied from the pages cited beside them, or computed here
from the printed equations. None comes from the code under test.
"""
import json
import subprocess
import sys
from math import log, nextafter

import pytest

from wellkit import WellkitError, call, dumps, fluids, from_dict, loads
from wellkit._kernels.pvt.gas_transport import density_from_z, viscosity_lee1966
from wellkit._kernels.pvt.water import (
    compressibility_above_bubble_point_osif, compressibility_below_bubble_point_mccain,
)

# USGS unit and field unit of density.
G_CM3 = 0.45359237 / 0.3048**3 / 1000
AIR = 28.9647

WATER = dict(temperature_f=220.0, pressure_psia=3500.0, salinity_weight_percent=10.0,
             bubblepoint_pressure_psia=2500.0)
GAS = dict(gas_specific_gravity=0.75, pressure_psia=2000.0, temperature_f=180.0)


def slope(function, x, step):
    """Five-point numerical derivative."""
    return (function(x - 2 * step) - 8 * function(x - step) + 8 * function(x + step)
            - function(x + 2 * step)) / (12 * step)


def viscosity_and_density(molar_mass, temperature_f, pressure_psia):
    state = fluids.gas_from_gravity(
        gas_specific_gravity=molar_mass / AIR, pressure_psia=pressure_psia,
        temperature_f=temperature_f)
    return state.viscosity_cp, state.density_lbm_ft3 * G_CM3


# Blasingame, Texas A&M PVT notes (1988), p. A-6, example A-3: gravity 0.605.
def test_sutton_published_example():
    critical = fluids.gas_pseudocritical_mccain(gas_specific_gravity=0.605)
    assert critical.pseudocritical_pressure_psia == pytest.approx(676.23, abs=0.005)
    assert critical.pseudocritical_temperature_r == pytest.approx(353.56, abs=0.005)


# Kareem et al. (2016), pp. 490-491: gravity 0.7. Their 663.29 uses 131.07, we use 131.0.
def test_kareem_article_example():
    critical = fluids.gas_pseudocritical_mccain(gas_specific_gravity=0.7)
    assert critical.pseudocritical_temperature_r == pytest.approx(377.59, abs=0.005)
    assert critical.pseudocritical_pressure_psia == pytest.approx(663.29, rel=1e-4)
    # Chart reading of their Fig. 10. Their printed 0.8242 does not follow from
    # their own tables and is not used.
    z = fluids.gas_z_kareem(pressure_reduced=3.0153, temperature_reduced=1.6155)
    assert z == pytest.approx(0.83, rel=0.01)


# Blasingame pp. A-27/A-28, example A-7, "Sutton method": M 17.5323, 660 degR
# (his degF + 460), 2000 psia. His Z comes from another method (0.9117), so Z and
# what follows from it are held to 0.5 %.
def test_gas_state_published_example():
    state = fluids.gas_from_gravity(
        gas_specific_gravity=0.605, air_molar_mass_g_mol=28.979, pressure_psia=2000,
        temperature_f=200.33)
    assert state.molar_mass_g_mol == pytest.approx(17.5323, abs=5e-4)
    assert state.z_factor == pytest.approx(0.9117, rel=0.005)
    assert state.density_lbm_ft3 * G_CM3 == pytest.approx(0.08703, rel=0.005)
    assert state.viscosity_cp == pytest.approx(0.01653, rel=0.002)


# The same example through the kernel with his own Z (Kay's method column), where
# our density is 0.03 % and our viscosity 0.07 % above the printed values. The
# cause of the viscosity residual was not found.
def test_gas_density_and_viscosity_with_the_printed_z():
    density = density_from_z(pressure_psia=2000, temperature_rankine=660, z_factor=0.9076,
                             molar_mass_g_mol=17.5323, dry_sweet_hydrocarbon_gas=True)
    # The page converts lbm/ft3 to g/cm3 with 62.37.
    assert density / 62.37 == pytest.approx(0.08743, rel=5e-4)
    viscosity = viscosity_lee1966(
        pressure_psia=2000, temperature_rankine=660, molar_mass_g_mol=17.5323,
        density_g_cm3=0.08743, dry_sweet_hydrocarbon_gas=True)
    assert viscosity == pytest.approx(0.01654, rel=1e-3)


# Ahmed and McKinney (2005), chapter 1, Example 1.4: gravity 0.72, 2000 psi, 140 degF.
# They use Standing pseudocriticals and a chart Z of 0.78.
def test_known_viscosity_difference_from_a_textbook_example():
    state = fluids.gas_from_gravity(
        gas_specific_gravity=0.72, pressure_psia=2000, temperature_f=140)
    assert state.viscosity_cp == pytest.approx(0.0173, rel=0.02)


# Lee, Gonzalez and Eakin, API Research Project 65 monograph (1970), the values in
# parentheses of sample 1 (M 16.60, pp. 19-20) and sample 8 (M 22.31, pp. 61-62), in
# micropoise. The tables do not label them; they are read as the measured points. Its fit of these gases states a maximum
# deviation of 8.99 %.
@pytest.mark.parametrize("molar_mass, temperature_f, pressure_psia, micropoise", [
    (16.60, 340, 400, 166.5), (16.60, 340, 2000, 180.6), (16.60, 340, 5000, 231.3),
    (22.31, 100, 3000, 269.3), (22.31, 100, 8000, 509.9), (22.31, 340, 1000, 165.9),
])
def test_measured_viscosity_at_both_ends_of_the_molar_mass_range(
        molar_mass, temperature_f, pressure_psia, micropoise):
    viscosity, _ = viscosity_and_density(molar_mass, temperature_f, pressure_psia)
    assert viscosity * 1e4 == pytest.approx(micropoise, rel=0.0899)


def rejected(function, field, code="invalid_domain", **arguments):
    with pytest.raises(WellkitError) as error:
        function(**arguments)
    assert (error.value.code, error.value.field) == (code, field), str(error.value)
    return str(error.value)


def test_gravity_limits_are_the_published_data():
    for gravity in (0.57, 1.68):
        fluids.gas_pseudocritical_mccain(gas_specific_gravity=gravity)
    for gravity in (nextafter(0.57, 0), nextafter(1.68, 2)):
        for function, arguments in ((fluids.gas_pseudocritical_mccain, {}),
                                    (fluids.gas_from_gravity, GAS)):
            message = rejected(function, "gas_specific_gravity",
                               **dict(arguments, gas_specific_gravity=gravity))
            assert "from 0.57 to 1.68" in message


@pytest.mark.parametrize("gravity, has_viscosity", [
    (0.6, True), (0.76, True), (0.78, False), (0.9, False), (1.2, False)])
def test_heavy_gases_keep_everything_but_viscosity(gravity, has_viscosity):
    state = fluids.gas_from_gravity(**dict(GAS, gas_specific_gravity=gravity))
    for value in (state.z_factor, state.formation_volume_factor_rb_scf,
                  state.density_lbm_ft3, state.compressibility_per_psi):
        assert value > 0
    assert (state.viscosity_cp is not None) is has_viscosity
    if has_viscosity:
        assert state.viscosity_unavailable_reason is None
    else:
        reason = state.viscosity_unavailable_reason
        assert f"molar_mass_g_mol = {state.molar_mass_g_mol!r}"[:30] in reason
        assert "g/mol is outside 16.6 to 22.31 g/mol" in reason


@pytest.mark.parametrize("field, inside, outside, unit", [
    ("temperature_f", 100.0, 99.99, "degF"),
    ("temperature_f", 340.0, 340.01, "degF"),
    ("pressure_psia", 8000.0, nextafter(8000, 9000), "psia"),
    ("gas_specific_gravity", 16.61 / AIR, 16.59 / AIR, "g/mol"),
    ("gas_specific_gravity", 22.30 / AIR, 22.32 / AIR, "g/mol"),
])
def test_both_sides_of_each_viscosity_limit(field, inside, outside, unit):
    state = fluids.gas_from_gravity(**dict(GAS, **{field: inside}))
    assert state.viscosity_cp > 0 and state.viscosity_unavailable_reason is None
    state = fluids.gas_from_gravity(**dict(GAS, **{field: outside}))
    assert state.viscosity_cp is None and state.z_factor > 0
    assert state.viscosity_model == "lee_gonzalez_eakin_1966"
    name = "molar_mass_g_mol" if unit == "g/mol" else field
    assert state.viscosity_unavailable_reason.startswith(f"lee_gonzalez_eakin_1966: {name} = ")
    assert f" {unit} is outside " in state.viscosity_unavailable_reason


def test_every_limit_that_is_out_is_named():
    reason = fluids.gas_from_gravity(
        gas_specific_gravity=0.9, pressure_psia=9000,
        temperature_f=90).viscosity_unavailable_reason
    for name in ("pressure_psia = 9000 psia", "temperature_f = 90 degF", "molar_mass_g_mol"):
        assert name in reason


def test_lower_pressure_edge_of_the_viscosity_data():
    # Ppr >= 0.2 needs more than 100 psia at every Sutton gravity, so the public
    # function refuses first and this edge is only visible on the private kernel.
    arguments = dict(temperature_rankine=660, molar_mass_g_mol=20, density_g_cm3=0.005,
                     dry_sweet_hydrocarbon_gas=True)
    assert viscosity_lee1966(pressure_psia=100, **arguments) > 0
    with pytest.raises(WellkitError):
        viscosity_lee1966(pressure_psia=nextafter(100, 0), **arguments)
    for gravity in (0.57, 1.68):
        message = rejected(fluids.gas_from_gravity, "pressure_reduced",
                           gas_specific_gravity=gravity, pressure_psia=100, temperature_f=200)
        assert "the pressure 100 over the pseudocritical pressure" in message
        assert "psia" not in message


def test_gas_state_without_viscosity_survives_routes_and_serves_as_volume_factor():
    request = dict(gas_specific_gravity=0.9, pressure_psia=3500.0, temperature_f=220.0)
    gas = fluids.gas_from_gravity(**request)
    assert loads(dumps(gas)) == gas
    response = json.loads(json.dumps(call("fluids.gas_from_gravity", request)))
    assert from_dict(response["result"]) == gas
    water = fluids.water(**dict(WATER, pressure_psia=3500.0, bubblepoint_pressure_psia=4000.0),
                         gas_volume_factor=gas)
    assert water.compressibility_per_psi > 0


def test_water_viscosity_is_dropped_above_the_kestin_pressure():
    limit = 30 / (0.45359237 * 9.80665 / 0.0254**2 / 1e6)
    at = fluids.water(**dict(WATER, pressure_psia=limit))
    assert at.viscosity_cp > 0 and at.viscosity_unavailable_reason is None
    for pressure in (nextafter(limit, 1e4), 6000.0, 10000.0):
        state = fluids.water(**dict(WATER, pressure_psia=pressure))
        assert state.viscosity_cp is None
        assert state.equilibrium.formation_volume_factor_rb_stb > 0
        assert state.compressibility_per_psi > 0
        reason = state.viscosity_unavailable_reason
        assert "kestin" in reason and "psia is above" in reason and "30 MPa" in reason
        assert loads(dumps(state)) == state
    request = dict(WATER, pressure_psia=6000.0)
    response = json.loads(json.dumps(call("fluids.water", request)))
    assert from_dict(response["result"]) == fluids.water(**request)
    # Pb between 30 MPa and 5000 psia, with the state below 30 MPa.
    gas = fluids.gas_from_gravity(gas_specific_gravity=0.65, pressure_psia=3000,
                                  temperature_f=220)
    state = fluids.water(**dict(WATER, pressure_psia=3000.0, bubblepoint_pressure_psia=5000.0),
                         gas_volume_factor=gas)
    assert state.viscosity_cp > 0
    for field, value in (("pressure_psia", 10001.0), ("bubblepoint_pressure_psia", 5001.0)):
        rejected(fluids.water, field, **dict(WATER, **{"pressure_psia": 6000.0, field: value}))


def test_densities_of_the_data_are_no_longer_refused():
    # 150 psia at 340 degF is below the old 0.01 g/cm3 floor, and 8000 psia at
    # 100 degF is above the old 0.30 ceiling (the monograph tabulates 0.3660).
    assert viscosity_and_density(17.0, 340, 150)[1] < 0.01
    assert viscosity_and_density(22.31, 100, 8000)[1] > 0.30


@pytest.mark.parametrize("pressure_psia", [150.0, 2000.0, 7900.0])
def test_gas_definitions_against_two_independent_calculations(pressure_psia):
    arguments = dict(GAS, pressure_psia=pressure_psia)
    state = fluids.gas_from_gravity(**arguments)

    def at(p):
        return fluids.gas_from_gravity(**dict(arguments, pressure_psia=p))

    rankine = 180 + 459.67
    by_hand = state.z_factor * rankine * 14.65 / (519.67 * pressure_psia)
    assert state.formation_volume_factor_rcf_scf == pytest.approx(by_hand, rel=1e-12)
    assert state.formation_volume_factor_rb_scf == pytest.approx(by_hand * 96 / 539, rel=1e-12)
    density = pressure_psia * state.molar_mass_g_mol / (state.z_factor * 10.732 * rankine)
    assert state.density_lbm_ft3 == pytest.approx(density, rel=1e-12)
    # cg = -dln(Bg)/dp, and 1/p - dln(Z)/dp with Z from the public Kareem function.
    step = 0.5
    from_volume = -slope(lambda p: log(at(p).formation_volume_factor_rcf_scf),
                         pressure_psia, step)
    from_z = 1 / pressure_psia - slope(lambda p: log(fluids.gas_z_kareem(
        pressure_reduced=p / state.pseudocritical_pressure_psia,
        temperature_reduced=state.temperature_reduced)), pressure_psia, step)
    assert state.compressibility_per_psi == pytest.approx(from_volume, rel=1e-7)
    assert state.compressibility_per_psi == pytest.approx(from_z, rel=1e-7)


# Blasingame pp. A-60 to A-63, example A-10: 200 degF, 2000 psia, 20 wt%.
def test_water_volume_and_solution_gas_published_example():
    volume = fluids.water_saturated_volumetrics_mccain(
        temperature_f=200, pressure_psia=2000, salinity_weight_percent=20)
    assert volume.formation_volume_factor_rb_stb == pytest.approx(1.0361, abs=5e-5)
    for salinity, printed in ((0, 11.137), (20, 4.754)):
        ratio = fluids.water_solution_gas_mccain(
            temperature_f=200, pressure_psia=2000, salinity_weight_percent=salinity,
            bubblepoint_pressure_psia=2620)
        assert ratio == pytest.approx(printed, abs=5e-4)


# The same example takes 20 wt% as 200 000 mg/L. water() converts with the brine
# density (229 960 mg/L), past Osif's data, so its compressibilities are checked
# on the private functions, with the page's Bg = 8.435e-3 rcf/scf and Bw = 1.0361.
def test_water_compressibility_published_example():
    liquid = compressibility_above_bubble_point_osif(
        temperature_f=200, pressure_psia=2000, salinity_mg_l=200000, bubble_point_psia=2000)
    assert liquid == pytest.approx(2.391e-6, abs=5e-10)
    total = compressibility_below_bubble_point_mccain(
        temperature_f=200, pressure_psia=2000, salinity_weight_percent=20,
        bubble_point_psia=2620, bw_rb_stb=1.0361, bg_rb_scf=8.435e-3 / 5.615,
        liquid_compressibility_per_psi=2.391e-6)
    assert total == pytest.approx(4.996e-6, abs=1e-9)
    message = rejected(fluids.water, "converted_salinity_mg_l", temperature_f=200,
                       pressure_psia=2000, salinity_weight_percent=20,
                       bubblepoint_pressure_psia=2000)
    assert "salinity_weight_percent 20" in message and "200000" in message


# USGS Bulletin 1421-C, tables 15, 17 and 19 (pp. C22, C24, C26): gas-free brine
# in g/cm3 at 100 and 200 bar, +-0.005. McCain's brine is gas saturated.
@pytest.mark.parametrize("salinity, celsius, at_100_bar, at_200_bar", [
    (1, 100, 0.978, 0.979), (9, 100, 1.029, 1.034), (5, 50, 1.027, 1.031),
    (5, 75, 1.016, 1.020), (5, 100, 1.003, 1.006), (5, 125, 0.985, 0.989),
])
def test_brine_density_against_usgs_tables(salinity, celsius, at_100_bar, at_200_bar):
    for bar, printed in ((100, at_100_bar), (200, at_200_bar)):
        volume = fluids.water_saturated_volumetrics_mccain(
            temperature_f=celsius * 1.8 + 32, pressure_psia=bar * 14.503774,
            salinity_weight_percent=salinity)
        assert volume.density_lbm_ft3 * G_CM3 == pytest.approx(printed, rel=0.015)


# NIST Chemistry WebBook, water isobars, lbm/ft3, read 2026-12-23. The documented
# errors of pure water over each whole range are 0.9 % and 0.7 %.
@pytest.mark.parametrize("temperature_f, pressure_psia, nist", [
    (120, 1000, 61.895888), (260, 1000, 58.745785), (120, 4000, 62.438952),
    (200, 3000, 60.697538), (250, 4000, 59.643147),
])
def test_pure_water_density_against_nist(temperature_f, pressure_psia, nist):
    volume = fluids.water_saturated_volumetrics_mccain(
        temperature_f=temperature_f, pressure_psia=pressure_psia, salinity_weight_percent=0)
    assert volume.density_lbm_ft3 == pytest.approx(nist, rel=0.009)
    if 200 <= temperature_f <= 250:
        state = fluids.water(
            temperature_f=temperature_f, pressure_psia=pressure_psia, salinity_weight_percent=0,
            bubblepoint_pressure_psia=1000)
        assert state.equilibrium.density_lbm_ft3 == pytest.approx(nist, rel=0.007)


def test_water_states_its_viscosity_correlation_and_range():
    state = fluids.water(**WATER)
    assert state.viscosity_model == "kestin_khalifa_correia_1981"
    ranges = (state.viscosity_temperature_range_c, state.viscosity_pressure_range_mpa,
              state.viscosity_molality_range_mol_kg)
    assert ranges == ((20, 150), (1, 30), (0, 5.4))
    assert state.viscosity_cp == fluids.water_viscosity_kestin(
        temperature_c=(220 - 32) * 5 / 9, pressure_mpa=3500 * 0.006894757293168361,
        nacl_molality=state.nacl_molality)
    # The reported ranges are those in which water() applies the correlation. The
    # public one takes them, and needs its keyword above the pressure and molality.
    inside = dict(temperature_c=60.0, pressure_mpa=10.0, nacl_molality=1.0)
    for name, (low, high) in zip(inside, ranges):
        for edge in (low, high):
            fluids.water_viscosity_kestin(**dict(inside, **{name: edge}))
        above = dict(inside, **{name: nextafter(high, 1e3)})
        code = "invalid_domain" if name == "temperature_c" else "extrapolation_required"
        rejected(fluids.water_viscosity_kestin, name, code, **above)


def test_water_definitions_above_the_bubblepoint():
    state = fluids.water(**WATER)
    equilibrium = state.equilibrium

    def at(p):
        return fluids.water(**dict(WATER, pressure_psia=p)).equilibrium

    assert equilibrium.density_lbm_ft3 == pytest.approx(
        equilibrium.stock_tank_density_lbm_ft3 / equilibrium.formation_volume_factor_rb_stb,
        rel=1e-12)
    stock = 62.368 + 0.438603 * 10 + 0.00160074 * 100
    assert equilibrium.stock_tank_density_lbm_ft3 == pytest.approx(stock, rel=1e-12)
    milligrams = stock * G_CM3 * 10 * 10000
    osif = 1 / (7.033 * 3500 + 0.5415 * milligrams - 537 * 220 + 403300)
    assert state.compressibility_per_psi == pytest.approx(osif, rel=1e-12)
    numerical = -slope(lambda p: log(at(p).formation_volume_factor_rb_stb), 3500, 1.0)
    assert state.compressibility_per_psi == pytest.approx(numerical, rel=1e-7)


def test_water_definitions_below_the_bubblepoint():
    arguments = dict(WATER, pressure_psia=2000.0)
    gas = fluids.gas_from_gravity(gas_specific_gravity=0.63, pressure_psia=2000, temperature_f=220)
    state = fluids.water(**arguments, gas_volume_factor=gas)

    def ratio(p):
        return fluids.water_solution_gas_mccain(**dict(arguments, pressure_psia=p))

    bw = state.equilibrium.formation_volume_factor_rb_stb
    total = (state.liquid_compressibility_per_psi
             + gas.formation_volume_factor_rb_scf / bw * slope(ratio, 2000.0, 1.0))
    assert state.compressibility_per_psi == pytest.approx(total, rel=1e-7)
    # McCain eqs. 49-52 written out.
    t, p = 220.0, 2000.0
    thermal = -0.010001 + 0.000133391 * t + 0.000000550654 * t * t
    pressure = (-1.95301e-9 * p * t - 1.72834e-13 * p * p * t - 3.58922e-7 * p
                - 2.25341e-10 * p * p)
    assert bw == pytest.approx((1 + thermal) * (1 + pressure), rel=1e-12)


OPERATIONS = {
    "fluids.gas_from_gravity": GAS,
    "fluids.gas_pseudocritical_mccain": {"gas_specific_gravity": 0.65},
    "fluids.gas_z_kareem": {"pressure_reduced": 3.0, "temperature_reduced": 1.6},
    "fluids.water": WATER,
    "fluids.water_saturated_volumetrics_mccain": {
        "temperature_f": 150.0, "pressure_psia": 2000.0, "salinity_weight_percent": 5.0},
    "fluids.water_solution_gas_mccain": {
        "temperature_f": 150.0, "pressure_psia": 2000.0, "salinity_weight_percent": 5.0,
        "bubblepoint_pressure_psia": 2500.0},
}


@pytest.mark.parametrize("operation", OPERATIONS)
def test_route_matches_direct_call(operation):
    request = OPERATIONS[operation]
    direct = getattr(fluids, operation.removeprefix("fluids."))(**request)
    assert loads(dumps(direct)) == direct
    response = json.loads(json.dumps(call(operation, request)))
    assert response["ok"], response
    assert response["operation"] == {"id": operation, "contract": 1}
    assert from_dict(response["result"]) == direct


@pytest.mark.parametrize("record", ["free", "from_z", "from_gravity"])
def test_water_route_below_the_bubblepoint_takes_every_gas_record(record):
    where = dict(pressure_psia=2000.0, temperature_f=220.0)
    gas = {
        "free": lambda: fluids.FreeGasVolumeFactor(formation_volume_factor_rb_scf=0.0012, **where),
        "from_z": lambda: fluids.gas_volume_factor_from_z(z_factor=0.9, **where),
        "from_gravity": lambda: fluids.gas_from_gravity(gas_specific_gravity=0.63, **where),
    }[record]()
    arguments = dict(WATER, pressure_psia=2000.0)
    direct = fluids.water(**arguments, gas_volume_factor=gas)
    request = dict(arguments, gas_volume_factor=json.loads(dumps(gas)))
    response = json.loads(json.dumps(call("fluids.water", request)))
    assert response["ok"], response
    assert from_dict(response["result"]) == direct == loads(dumps(direct))


@pytest.mark.parametrize("operation", OPERATIONS)
def test_absurd_input_is_a_coded_rejection(operation):
    for name in OPERATIONS[operation]:
        for value in (None, "1", True, 10**400, -1e308, []):
            request = dict(OPERATIONS[operation], **{name: value})
            with pytest.raises(WellkitError) as error:
                getattr(fluids, operation.removeprefix("fluids."))(**request)
            assert error.value.code == error.value.code.lower()
            response = call(operation, request)
            assert not response["ok"] and response["error"]["code"]


def test_installed_functions_are_silent_and_neighbours_still_warn(tmp_path):
    code = f"""
import json
import warnings
from wellkit import ExperimentalWarning, call, from_dict, dumps, loads, fluids, reservoir

warnings.simplefilter("error", ExperimentalWarning)
for operation, request in {OPERATIONS!r}.items():
    direct = getattr(fluids, operation.removeprefix("fluids."))(**request)
    assert loads(dumps(direct)) == direct
    response = json.loads(json.dumps(call(operation, request)))
    assert response["ok"], response
    assert from_dict(response["result"]) == direct
for name in ("WaterState", "WaterEquilibrium", "WaterVolumetrics", "GravityGasState",
             "PseudocriticalProperties", "FreeGasVolumeFactor"):
    getattr(fluids, name)
for name in ("FracturedRectangle", "HorizontalPartial"):
    try:
        getattr(reservoir, name)
    except ExperimentalWarning as error:
        assert f"wellkit.reservoir.{{name}}" in str(error)
    else:
        raise AssertionError(f"{{name}} did not warn")
"""
    result = subprocess.run(
        [sys.executable, "-I", "-c", code], cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
