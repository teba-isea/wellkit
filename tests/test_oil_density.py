"""McCain-Hill density, Kartoatmodjo-Schmidt viscosity and tuning to measured values.

The expected numbers are the printed equations worked here, apart from the library
(specs/pvt-oil-density.md). Cases are synthetic.
"""
import itertools
from math import exp, log10

import pytest

from wellkit import WellkitError, fluids

FLUID = fluids.BlackOil(temperature_f=180, stock_tank_api=35, gas_specific_gravity=.75,
                        solution_gor_at_bubblepoint_scf_stb=600)
HEAVY = fluids.BlackOil(temperature_f=150, stock_tank_api=18, gas_specific_gravity=.7,
                        solution_gor_at_bubblepoint_scf_stb=150)
MH = dict(volume_factor_correlation="mccain_hill_1995")


def mccain_hill(rs, p, t, api, gas):
    """Density in lbm/ft3, Velarde (1996) eqs. 5.14-5.17 with the 0.0216 term of McCain."""
    oil = 141.5/(131.5 + api)
    po = 52.8 - .01*rs
    for _ in range(400):
        a = (-49.8930 + 85.0149*gas - 3.70373*gas*po + .047981*gas*po**2 + 2.98914*po
             - .035688*po**2)
        po = .5*po + .5*(rs*gas + 4600*oil)/(73.71 + rs*gas/a)
    bs = po + (.167 + 16.181*10**(-.0425*po))*p/1000 - .01*(.299 + 263*10**(-.0603*po))*(p/1000)**2
    return bs - ((.00302 + 1.505*bs**-.951)*(t-60)**.938
                 - (.0216 - .0233*10**(-.0161*bs))*(t-60)**.475)


def mass(rs, api, gas):
    return 62.368*141.5/(131.5 + api) + .01357*rs*gas


def test_volume_factor_and_density_at_the_bubblepoint():
    pb = fluids.oil_bubblepoint(FLUID)
    state = fluids.oil(FLUID, pressure_psia=pb, **MH)
    density = mccain_hill(600, pb, 180, 35, .75)
    print(f"Pb {pb:.1f} psia, density {density:.3f} lbm/ft3, Bo {mass(600, 35, .75)/density:.4f}")
    assert state.density_lbm_ft3 == pytest.approx(density, rel=1e-9)
    assert state.formation_volume_factor_rb_stb == pytest.approx(
        mass(600, 35, .75)/density, rel=1e-9)
    assert state.formation_volume_factor_model == "mccain_hill_1995"
    # The bubblepoint itself stays Standing's.
    assert state.bubblepoint_pressure_psia == pb
    assert state.bubblepoint_model == "standing_1947"


@pytest.mark.parametrize("pressure", [200, 800, 1600, 2400, 3000, 5000])
def test_density_balance_on_both_sides(pressure):
    state = fluids.oil(FLUID, pressure_psia=pressure, **MH)
    assert state.density_lbm_ft3*state.formation_volume_factor_rb_stb == pytest.approx(
        mass(state.solution_gor_scf_stb, 35, .75), rel=1e-12)
    if pressure < state.bubblepoint_pressure_psia:
        assert state.density_lbm_ft3 == pytest.approx(
            mccain_hill(state.solution_gor_scf_stb, pressure, 180, 35, .75), rel=1e-9)


@pytest.mark.parametrize("options", [
    MH,
    dict(bubblepoint_pressure_psia=2900),
    dict(bubblepoint_pressure_psia=2900, **MH),
    dict(bubblepoint_formation_volume_factor_rb_stb=1.36),
    dict(bubblepoint_pressure_psia=2900, bubblepoint_formation_volume_factor_rb_stb=1.30, **MH),
])
def test_continuity_monotony_and_compressibility(options):
    def state(p, bg=None):
        return fluids.oil(FLUID, pressure_psia=p, gas_volume_factor=bg, dead_oil_viscosity_cp=3, **options)

    pb = state(1000).bubblepoint_pressure_psia
    below, at, above = state(pb*(1 - 1e-9)), state(pb), state(pb*(1 + 1e-9))
    for name in ("solution_gor_scf_stb", "formation_volume_factor_rb_stb", "density_lbm_ft3",
                 "viscosity_cp"):
        assert getattr(below, name) == pytest.approx(getattr(at, name), rel=1e-7)
        assert getattr(above, name) == pytest.approx(getattr(at, name), rel=1e-7)
    previous = None
    for p in [150 + i*(pb - 150)/40 for i in range(40)]:
        bg = fluids.gas_from_gravity(gas_specific_gravity=.75, pressure_psia=p, temperature_f=180)
        now = state(p, bg)
        assert now.compressibility_per_psi > 0
        h = p*1e-4
        low, high = state(p - h), state(p + h)
        for name, slope in (
                ("solution_gor_scf_stb", now.solution_gor_derivative_scf_stb_per_psi),
                ("formation_volume_factor_rb_stb",
                 now.formation_volume_factor_derivative_rb_stb_per_psi)):
            assert slope == pytest.approx(
                (getattr(high, name) - getattr(low, name))/(2*h), rel=1e-5)
        if previous:
            assert now.solution_gor_scf_stb > previous.solution_gor_scf_stb
            assert now.formation_volume_factor_rb_stb > previous.formation_volume_factor_rb_stb
        previous = now
    assert state(pb + 500).formation_volume_factor_rb_stb < at.formation_volume_factor_rb_stb


def test_measured_values_are_reproduced():
    state = fluids.oil(FLUID, pressure_psia=2900, bubblepoint_pressure_psia=2900,
                       bubblepoint_formation_volume_factor_rb_stb=1.36)
    assert state.phase == "bubblepoint"
    assert state.solution_gor_scf_stb == 600
    assert state.formation_volume_factor_rb_stb == pytest.approx(1.36, rel=1e-12)
    assert state.formation_volume_factor_model == "standing_eq4_5_tuned"
    assert state.bubblepoint_model == "caller_supplied_pb_velarde_1997_rs"
    assert set(state.data_ranges) >= {"standing_1947", "velarde_1997"}


def test_velarde_solution_gas_below_a_measured_bubblepoint():
    # Velarde (1996), table 5.1 and eqs. 5.4-5.7, gauge pressures.
    pb = 2900 - 14.7
    a1 = 9.73e-7 * .75**1.672608 * 35**.929870 * 180**.247235 * pb**1.056052
    a2 = .022339 * .75**-1.004750 * 35**.337711 * 180**.132795 * pb**.302065
    a3 = .725167 * .75**-1.485480 * 35**-.164741 * 180**-.091330 * pb**.047094
    reduced = (1500 - 14.7)/pb
    expected = 600*(a1*reduced**a2 + (1 - a1)*reduced**a3)
    state = fluids.oil(FLUID, pressure_psia=1500, bubblepoint_pressure_psia=2900)
    print(f"Rs at 1500 psia: {expected:.1f} scf/STB")
    assert state.solution_gor_scf_stb == pytest.approx(expected, rel=1e-10)


def test_kartoatmodjo_schmidt_viscosity_from_a_measured_dead_oil():
    state = fluids.oil(HEAVY, pressure_psia=fluids.oil_bubblepoint(HEAVY), dead_oil_viscosity_cp=60,
                       live_viscosity_correlation="kartoatmodjo_schmidt_1991")
    f = (.2001 + .8428*10**(-.000845*150)) * 60**(.43 + .5165*10**(-.00081*150))
    expected = -.06821 + .9824*f + .0004034*f*f
    print(f"live viscosity {expected:.2f} cP")
    assert state.viscosity_cp == pytest.approx(expected, rel=1e-10)
    assert state.bubblepoint_viscosity_cp == state.viscosity_cp
    assert state.viscosity_model == (
        "caller_supplied_dead_kartoatmodjo_schmidt_vazquez_beggs_eq15_19")
    assert state.diagnostics == ()
    assert "kartoatmodjo_schmidt_1991" in state.data_ranges
    assert "beggs_robinson_1975" not in state.data_ranges


def test_the_defaults_name_only_what_they_used():
    state = fluids.oil(HEAVY, pressure_psia=500)
    assert set(state.data_ranges) == {
        "standing_1947", "ng_egbogah_1983", "beggs_robinson_1975",
        "vazquez_beggs_1980_viscosity", "vazquez_beggs_1980_compressibility"}


@pytest.mark.parametrize("options, field", [
    (dict(live_viscosity_correlation="chew_connally"), "live_viscosity_correlation"),
    (dict(bubblepoint_pressure_psia=100), "bubblepoint_pressure_psia"),
    (dict(bubblepoint_formation_volume_factor_rb_stb=.99),
     "bubblepoint_formation_volume_factor_rb_stb"),
])
def test_rejections(options, field):
    with pytest.raises(WellkitError) as raised:
        fluids.oil(FLUID, pressure_psia=1000, **options)
    assert raised.value.field == field


def test_physical_over_the_window():
    """Bo and density stay positive and Bo rises with pressure below Pb."""
    grid = itertools.product((100, 200, 325), (16.5, 22.3, 35, 57), (.59, .9, 1.7),
                             (20, 300, 1200, 2200))
    checked = 0
    for t, api, gas, rsb in grid:
        fluid = fluids.BlackOil(temperature_f=t, stock_tank_api=api, gas_specific_gravity=gas,
                                solution_gor_at_bubblepoint_scf_stb=rsb)
        for options in (MH, dict(bubblepoint_pressure_psia=4000)):
            try:
                pb = fluids.oil(fluid, pressure_psia=130, **options).bubblepoint_pressure_psia
                states = [fluids.oil(fluid, pressure_psia=130 + i*(pb - 130)/12, **options)
                          for i in range(13)]
            except WellkitError as error:
                assert error.code in ("invalid_domain", "numeric_range", "missing_compressibility")
                continue
            checked += 1
            bo = [s.formation_volume_factor_rb_stb for s in states]
            rs = [s.solution_gor_scf_stb for s in states]
            assert rs == sorted(rs), (t, api, gas, rsb, options)
            assert bo == sorted(bo), (t, api, gas, rsb, options)
            assert all(20 < s.density_lbm_ft3 < 65 for s in states)
    print(f"{checked} fluid and method combinations")
    assert checked > 150


KS = dict(live_viscosity_correlation="kartoatmodjo_schmidt_1991")


def test_gas_never_raises_the_viscosity():
    # Review case: the f**2 term of Kartoatmodjo-Schmidt gave 5885 cP from a 5000 cP dead oil.
    fluid = fluids.BlackOil(temperature_f=100, stock_tank_api=16.5, gas_specific_gravity=.7,
                            solution_gor_at_bubblepoint_scf_stb=20)
    for pressure in (500, 600):
        state = fluids.oil(fluid, pressure_psia=pressure, bubblepoint_pressure_psia=600,
                           dead_oil_viscosity_cp=5000, **KS)
        assert state.viscosity_cp is None and state.bubblepoint_viscosity_cp is None
        assert "kartoatmodjo_schmidt_1991" in state.viscosity_unavailable_reason
        assert "dead oil" in state.viscosity_unavailable_reason


def test_a_viscosity_that_is_not_positive_leaves_the_rest_of_the_state():
    fluid = fluids.BlackOil(temperature_f=170, stock_tank_api=45, gas_specific_gravity=.8,
                            solution_gor_at_bubblepoint_scf_stb=2000)
    state = fluids.oil(fluid, pressure_psia=fluids.oil(fluid, pressure_psia=200)
                       .bubblepoint_pressure_psia, dead_oil_viscosity_cp=.05, **KS)
    assert state.viscosity_cp is None and state.formation_volume_factor_rb_stb > 1
    assert "kartoatmodjo_schmidt_1991" in state.viscosity_unavailable_reason


@pytest.mark.parametrize("correlation", ["standing_1947", "al_marhoun_1992", "mccain_hill_1995"])
def test_a_measured_volume_factor_that_would_fall_with_pressure_is_refused(correlation):
    # Review case: Bob = 1.0 gave Bo 1.044 at 1000 psia, above the value at the bubblepoint.
    fluid = fluids.BlackOil(temperature_f=200, stock_tank_api=20, gas_specific_gravity=.7,
                            solution_gor_at_bubblepoint_scf_stb=1000)
    for pressure in (1000, 6440.584, 6800):
        with pytest.raises(WellkitError) as raised:
            fluids.oil(fluid, pressure_psia=pressure, bubblepoint_pressure_psia=6440.584,
                       bubblepoint_formation_volume_factor_rb_stb=1.0,
                       volume_factor_correlation=correlation)
        assert raised.value.field == "bubblepoint_formation_volume_factor_rb_stb"
