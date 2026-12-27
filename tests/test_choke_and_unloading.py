"""Choke and droplet-lifting rates against published measurements and first principles."""
import json
from math import pi
from pathlib import Path

import pytest

from wellkit import WellkitError
from wellkit.tubing import critical_flow_choke, minimum_unloading_rate

CASES = json.loads((Path(__file__).parents[1] / "specs/cases/choke-and-unloading.json").read_text())
CHOKE = dict(correlation="gilbert_1954", choke_size_64ths=32, gas_liquid_ratio_scf_stb=500,
             wellhead_pressure_psia=800)
GAS = dict(model="coleman_1991", pressure_psia=500, temperature_degf=100,
           gas_specific_gravity=0.65, inner_diameter_in=2.441, liquid_density_lb_per_ft3=67,
           surface_tension_dyn_cm=60)


@pytest.mark.parametrize("row", CASES["published_choke_tests"])
def test_published_tests_within_the_stated_error(row):
    flow = critical_flow_choke(
        correlation="ros_1960", choke_size_64ths=row["choke_size_64ths"],
        gas_liquid_ratio_scf_stb=row["gas_liquid_ratio_scf_stb"],
        wellhead_pressure_psia=row["pressure_psia"])
    assert flow.liquid_rate_stb_day == pytest.approx(row["ros_stb_day"], rel=1e-9)
    assert flow.liquid_rate_stb_day == pytest.approx(row["measured_stb_day"],
                                                     rel=flow.nine_in_ten_error_fraction)


def test_gilbert_as_printed():
    # Gilbert's own form: Pwh[psig] = 435 R^0.546 q / S^1.89, with R in Mscf/STB.
    flow = critical_flow_choke(**CHOKE)
    expected = (800 - 14.65) * 32**1.89 / (435 * 0.5**0.546)
    assert flow.liquid_rate_stb_day == pytest.approx(expected, rel=2e-3)
    back = critical_flow_choke(**dict(CHOKE, wellhead_pressure_psia=None,
                                      liquid_rate_stb_day=flow.liquid_rate_stb_day))
    assert back.wellhead_pressure_psia == pytest.approx(800)


def test_velocity_from_the_settling_of_a_drop():
    result = minimum_unloading_rate(**GAS)
    # Drag on a drop of the largest stable size (We = 30, Cd = 0.44), in lbm, ft and s.
    g, sigma, gas = 32.174, 60 * 6.8521766e-5, result.gas_density_lb_per_ft3
    velocity = (4 * g * g * 30 * sigma * (67 - gas) / (3 * 0.44 * gas**2)) ** 0.25
    assert result.critical_velocity_ft_per_s == pytest.approx(velocity, rel=1e-3)
    # The field form q = 3.06 p v A / (T z), MMscf/d.
    field = 3.06 * 500 * result.critical_velocity_ft_per_s * pi * (2.441 / 12) ** 2 / 4 / (
        559.67 * result.z_factor) * 1000
    assert result.gas_rate_mscf_day == pytest.approx(field, rel=3e-3)
    assert result.other_gas_rate_mscf_day == pytest.approx(1.2 * result.gas_rate_mscf_day)


@pytest.mark.parametrize("function, base, changes, field", [
    (critical_flow_choke, CHOKE, {"correlation": "gilbert"}, "correlation"),
    (critical_flow_choke, CHOKE, {"choke_size_64ths": 8}, "choke_size_64ths"),
    (critical_flow_choke, CHOKE, {"liquid_rate_stb_day": 100}, "liquid_rate_stb_day"),
    (critical_flow_choke, CHOKE, {"downstream_pressure_psia": 600}, "downstream_pressure_psia"),
    (critical_flow_choke, CHOKE, {"wellhead_pressure_psia": 40}, "wellhead_pressure_psia"),
    (minimum_unloading_rate, GAS, {"model": "li"}, "model"),
    (minimum_unloading_rate, GAS, {"liquid_density_lb_per_ft3": 1}, "liquid_density_lb_per_ft3")])
def test_refusals(function, base, changes, field):
    with pytest.raises(WellkitError) as error:
        function(**dict(base, **changes))
    assert error.value.field == field


@pytest.mark.parametrize("diameter", [62, 73.0, 1e200, 1e-300, 0.3, 14])
def test_a_diameter_outside_tubing_and_casing_is_refused(diameter):
    with pytest.raises(WellkitError) as error:
        minimum_unloading_rate(**dict(GAS, inner_diameter_in=diameter))
    assert error.value.field == "inner_diameter_in"
    if diameter in (62, 73.0):
        assert "millimetres" in str(error.value)


def test_low_rates_carry_no_error_figure_and_alternatives_outside_are_marked():
    low = critical_flow_choke(**dict(CHOKE, choke_size_64ths=16, wellhead_pressure_psia=600,
                                     gas_liquid_ratio_scf_stb=1000))
    assert low.liquid_rate_stb_day < 1000
    assert (low.mean_absolute_error_fraction, low.nine_in_ten_error_fraction,
            low.median_error_fraction) == (None, None, None)
    high = critical_flow_choke(**dict(CHOKE, choke_size_64ths=64, wellhead_pressure_psia=2000,
                                      gas_liquid_ratio_scf_stb=300))
    assert "alternative_outside_tested_rates" in high.diagnostics


@pytest.mark.parametrize("size, ratio, pressure", [(16, 1000, 4045), (58, 123, 50)])
def test_choke_accepts_back_its_own_rate_at_a_pressure_limit(size, ratio, pressure):
    choke = dict(correlation="gilbert_1954", choke_size_64ths=size, gas_liquid_ratio_scf_stb=ratio)
    forward = critical_flow_choke(**choke, wellhead_pressure_psia=pressure)
    back = critical_flow_choke(**choke, liquid_rate_stb_day=forward.liquid_rate_stb_day)
    assert back.wellhead_pressure_psia == pytest.approx(pressure)
