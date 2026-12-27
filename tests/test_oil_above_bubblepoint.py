import math

import pytest

from wellkit import WellkitError, fluids

HEAVY = dict(temperature_f=150.0, stock_tank_api=18.0, gas_specific_gravity=0.7,
             solution_gor_at_bubblepoint_scf_stb=120.0)


def oil(pressure_above, **changes):
    fluid = fluids.BlackOil(**{**HEAVY, **changes.pop("fluid", {})})
    pb = fluids.oil(fluid, pressure_psia=3000.0, **changes).bubblepoint_pressure_psia
    return fluids.oil(fluid, pressure_psia=pb + pressure_above, **changes)


def test_bergman_matches_the_printed_equation():
    found = oil(2500.0, above_bubblepoint_viscosity_correlation="bergman_2004")
    at_pb = found.bubblepoint_viscosity_cp
    x = math.log(at_pb)
    alpha = 6.5698e-7 * x ** 2 - 1.48211e-5 * x + 2.27877e-4
    beta = 2.24623e-2 * x + 0.873204
    assert found.viscosity_cp == pytest.approx(at_pb * math.exp(alpha * 2500.0 ** beta), rel=1e-9)
    assert "bergman_2004" in found.viscosity_model
    assert "undersaturated_viscosity_may_read_high" not in found.diagnostics


def test_the_default_keeps_its_value_and_warns_far_above_the_bubblepoint():
    default = oil(2500.0)
    named = oil(2500.0, above_bubblepoint_viscosity_correlation="vazquez_beggs_1980")
    assert default.viscosity_cp == named.viscosity_cp
    assert "vazquez_beggs" in default.viscosity_model
    assert "undersaturated_viscosity_may_read_high" in default.diagnostics
    assert "undersaturated_viscosity_may_read_high" not in oil(1500.0).diagnostics
    light = oil(2500.0, fluid=dict(stock_tank_api=35.0))
    assert "undersaturated_viscosity_may_read_high" not in light.diagnostics


def test_bergman_is_not_answered_for_an_oil_it_was_not_tried_on():
    light = oil(2500.0, fluid=dict(stock_tank_api=35.0),
                above_bubblepoint_viscosity_correlation="bergman_2004")
    assert light.viscosity_cp is None
    assert "bergman_2004" in light.viscosity_unavailable_reason
    with pytest.raises(WellkitError):
        oil(100.0, above_bubblepoint_viscosity_correlation="khan_1987")
