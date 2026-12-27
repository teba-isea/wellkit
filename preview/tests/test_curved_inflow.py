"""The unfavourable reading holds for curved (Vogel) inflow unless a straight line is declared."""

import pytest

from wellkit import WellkitError
from wellkit_preview import pcp


def _run(efficiency=0.85, ratio=1.2, **kwargs):
    test = pcp.SpeedTest(150, 300.0, 450.0, efficiency, 0.0, "above_pump")
    kwargs.setdefault("intake_pressure_limit_psia", 215.0)
    return pcp.speed_change(test, new_speed_rpm=150 * ratio, reservoir_pressure_psia=1100.0,
                            **kwargs)


def _vogel(pressure, reservoir=1100.0):
    x = pressure / reservoir
    return 1 - 0.2 * x - 0.8 * x * x


def _solve(balance, low=1e-9, high=1100.0):
    for _ in range(200):
        middle = (low + high) / 2
        low, high = (middle, high) if balance(middle) < 0 else (low, middle)
    return low


def test_not_declared_takes_the_lowest_of_the_four_and_says_which():
    result = _run()
    assert result.intake_pressure_psia == pytest.approx(351, abs=1)
    assert result.slip_intake_pressure_psia == pytest.approx(297, abs=1)
    # constant slip: the pump lifts 300 / 0.85 * (1.2 - 0.15) STB/d
    lifted = 300 / 0.85 * 1.05
    slip = _solve(lambda p: lifted - 300 * _vogel(p) / _vogel(450))
    assert result.slip_vogel_intake_pressure_psia == pytest.approx(slip, abs=1e-6)
    assert slip == pytest.approx(119, abs=1)
    gas_load = 450 * 0.15 / 0.85
    gas = _solve(lambda p: 1.2 * 300 * (450 + gas_load) / 450 * p / (p + gas_load)
                 - 300 * _vogel(p) / _vogel(450))
    assert result.gas_vogel_intake_pressure_psia == pytest.approx(gas, abs=1e-6)
    assert result.unfavourable_intake_pressure_psia == result.slip_vogel_intake_pressure_psia
    assert result.unfavourable_reading == "slip_vogel"
    assert result.limit.statement == "depends"
    assert "limit_depends_on_inflow" in result.diagnostics


def test_a_declared_straight_line_keeps_the_two_straight_readings():
    result = _run(inflow="straight_line")
    assert result.unfavourable_intake_pressure_psia == result.slip_intake_pressure_psia
    assert result.unfavourable_reading == "slip_straight_line"
    assert result.gas_vogel_intake_pressure_psia is None
    assert result.limit.statement == "above"


def test_declared_vogel_with_its_window():
    pure = _run(inflow="vogel", bubblepoint_pressure_psia=1100.0)
    assert pure.unfavourable_reading == "slip_vogel"
    assert pure.intake_pressure_psia == _run(inflow="straight_line").intake_pressure_psia
    # Below every pressure reached, the composite curve is the straight line.
    straight = _run(inflow="vogel", bubblepoint_pressure_psia=0.0)
    assert straight.slip_vogel_intake_pressure_psia is None
    assert straight.unfavourable_intake_pressure_psia == straight.slip_intake_pressure_psia


@pytest.mark.parametrize("kwargs", [dict(inflow="vogel"),
                                    dict(inflow="straight_line", bubblepoint_pressure_psia=500.0),
                                    dict(inflow="darcy")])
def test_the_window_goes_with_vogel_only(kwargs):
    with pytest.raises(WellkitError) as error:
        _run(**kwargs)
    assert error.value.code == "invalid_option"
