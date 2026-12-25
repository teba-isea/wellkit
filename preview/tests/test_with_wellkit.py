"""Preview results used by stable Wellkit operations. Synthetic data unless a source is named."""

from datetime import date

from wellkit import diluent, fluids
from wellkit.well import WellTest, calibrate_inflow
from wellkit_preview.fluids import heavy_oil

GOOD_TESTS = (WellTest(date(2025, 6, 10), 220.0, 0.09, 504.15),
              WellTest(date(2025, 9, 15), 240.0, 0.125, 552.86))
BAD_TEST = WellTest(date(2025, 11, 1), 90.0, 0.11, 324.19)


def inflow(tests=GOOD_TESTS, *, bubblepoint=300.0, errors=(100.0, 50.0, 0.1)):
    return calibrate_inflow(
        tests, reservoir_pressure_psia=1400.0, bubblepoint_pressure_psia=bubblepoint,
        reservoir_pressure_uncertainty_psi=errors[0],
        bottomhole_pressure_uncertainty_psi=errors[1], rate_uncertainty_fraction=errors[2])


def test_blend_viscosity_goes_into_heavy_oil():
    # Heavy oil WC-HO-S1 and condensate at 75 C, 2.5 MPa (Motahhari, Tables E.4 and E.6).
    blend = diluent.blend_density(fraction_basis="volume", volume_method="ideal", crude_api=10.4, diluent_api=69.8, diluent_fraction=0.08)
    dead = diluent.blend_viscosity(rule="shu", temperature_f=167, crude_viscosity_cp=197, diluent_viscosity_cp=0.22,
                     crude_density_lbm_ft3=59.84, diluent_density_lbm_ft3=40.53,
                     diluent_mass_fraction=blend.diluent_mass_fraction).viscosity_cp
    fluid = fluids.BlackOil(temperature_f=167, stock_tank_api=blend.blend_api,
                            gas_specific_gravity=0.8, solution_gor_at_bubblepoint_scf_stb=80)
    state = heavy_oil(fluid, pressure_psia=500, dead_oil_viscosity_cp=dead,
                             correlation_set="de_ghetto_1995_heavy")
    assert state.dead_oil_viscosity_cp == dead
    assert 0 < state.bubblepoint_viscosity_cp < state.viscosity_cp < dead


def test_documented_check_of_a_declared_bubblepoint():
    oil = fluids.BlackOil(temperature_f=140, stock_tank_api=12.5, gas_specific_gravity=0.8,
                   solution_gor_at_bubblepoint_scf_stb=60)
    estimate = heavy_oil(oil, pressure_psia=600,
                         correlation_set="de_ghetto_1995_heavy").bubblepoint_pressure_psia
    assert round(estimate) == 659
    assert round(inflow(bubblepoint=estimate).max_liquid_rate_stb_day) == 296
