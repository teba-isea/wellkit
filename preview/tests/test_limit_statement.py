"""The limit is above, below or depends, and a depending answer names what decides and settles it."""

import pytest

from wellkit_preview import pcp


def _run(limit, **kwargs):
    test = pcp.SpeedTest(150, 300.0, 450.0, 0.85, 0.0, "above_pump")
    return pcp.speed_change(test, new_speed_rpm=180, reservoir_pressure_psia=1100.0,
                            intake_pressure_limit_psia=limit, **kwargs)


# Readings of this case, psia: gas straight 351, slip straight 297, slip on Vogel 119.
def test_above_under_every_reading():
    check = _run(50.0).limit
    assert (check.statement, check.depends_on, check.settled_by) == ("above", (), ())


def test_below_under_every_reading():
    check = _run(400.0).limit
    assert (check.statement, check.depends_on, check.settled_by) == ("below", (), ())


def test_depends_on_the_shape_of_the_inflow():
    check = _run(215.0).limit
    # On the curve the gas reading stays above 215 and the slip one does not: both decide.
    assert check.statement == "depends"
    assert check.depends_on == ("shortfall", "inflow")
    assert check.settled_by == ("test_at_a_second_speed", "bubblepoint_pressure")


def test_the_shape_alone_can_decide():
    check = _run(_run(50.0).gas_vogel_intake_pressure_psia + 1).limit
    assert check.statement == "depends"
    assert "inflow" in check.depends_on


def test_depends_on_gas_or_slip():
    check = _run(320.0, inflow="straight_line").limit
    assert (check.statement, check.depends_on) == ("depends", ("shortfall",))
    assert check.settled_by == ("test_at_a_second_speed",)


def test_a_bubblepoint_below_every_pressure_leaves_vogel_out():
    result = _run(215.0, bubblepoint_pressure_psia=100.0)
    assert result.gas_vogel_intake_pressure_psia is None
    assert result.slip_vogel_intake_pressure_psia is None
    assert result.limit.statement == "above"
    assert result.unfavourable_reading == "slip_straight_line"


def test_a_bubblepoint_above_them_keeps_the_curve_and_a_second_speed_settles_it():
    result = _run(215.0, bubblepoint_pressure_psia=1100.0)
    assert result.slip_vogel_intake_pressure_psia == pytest.approx(119, abs=1)
    assert "inflow" in result.limit.depends_on
    assert result.limit.settled_by == ("test_at_a_second_speed",)


def test_the_central_number_does_not_depend_on_what_is_declared():
    values = {_run(215.0, **kwargs).intake_pressure_psia for kwargs in (
        {}, {"inflow": "straight_line"}, {"bubblepoint_pressure_psia": 100.0},
        {"inflow": "vogel", "bubblepoint_pressure_psia": 700.0})}
    assert len(values) == 1
