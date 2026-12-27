"""Intake pressure after a speed change under both readings of the efficiency shortfall."""

import pytest

from wellkit_preview import pcp


def _test(efficiency, pressure=300.0, diluent=0.0, injection="above_pump"):
    return pcp.SpeedTest(speed_rpm=100.0, liquid_without_diluent_stb_day=200.0,
                         intake_pressure_psia=pressure, volumetric_efficiency=efficiency,
                         diluent_rate_stb_day=diluent, diluent_injection=injection)


def _run(efficiency, ratio=1.2, limit=None, **kwargs):
    return pcp.speed_change(_test(efficiency, **kwargs), new_speed_rpm=100.0 * ratio,
                            reservoir_pressure_psia=1100.0, intake_pressure_limit_psia=limit,
                            inflow="straight_line")


def test_slip_reading_is_the_constant_slip_balance():
    # E = 0.4: the pump sweeps 200 / 0.4 = 500 bbl/d and slips 300. At 1.2 the speed it lifts
    # 600 - 300 = 300 bbl/d, and the straight line J = 200 / 800 gives 1100 - 300 / J = -100.
    # At 1.1 the speed: 550 - 300 = 250 bbl/d and 1100 - 1000 = 100 psia.
    result = _run(0.4, ratio=1.1)
    assert result.slip_liquid_without_diluent_stb_day == pytest.approx(250.0)
    assert result.slip_intake_pressure_psia == pytest.approx(100.0)
    assert result.unfavourable_intake_pressure_psia == pytest.approx(100.0)
    assert result.intake_pressure_psia > 100.0
    assert "low_efficiency" in result.diagnostics


def test_slip_reading_stops_at_an_empty_intake():
    result = _run(0.4)
    assert result.slip_intake_pressure_psia == 0.0
    assert result.slip_liquid_without_diluent_stb_day == pytest.approx(200.0 * 1100 / 800)
    assert "near_pumped_off" in result.diagnostics


def test_slip_reading_counts_diluent_below_the_pump():
    # 200 + 50 through the pump at E = 0.5: sweep 500, slip 250; at 1.1 it lifts 550 - 250 = 300,
    # 250 of it from the formation: 1100 - 250 * 4 = 100 psia.
    result = _run(0.5, ratio=1.1, diluent=50.0, injection="below_pump")
    assert result.slip_intake_pressure_psia == pytest.approx(100.0)


def test_limit_statements_use_the_unfavourable_reading():
    gas_only = _run(0.4, ratio=1.1).intake_pressure_psia
    limit = (100.0 + gas_only) / 2
    result = _run(0.4, ratio=1.1, limit=limit)
    assert result.limit.statement == "depends"
    assert "limit_depends_on_shortfall_reading" in result.diagnostics


def test_decrease_keeps_the_gas_reading_as_the_unfavourable_one():
    result = _run(0.5, ratio=0.9)
    assert result.slip_intake_pressure_psia > result.intake_pressure_psia
    assert result.unfavourable_intake_pressure_psia == result.intake_pressure_psia


def test_decrease_that_lifts_nothing_under_slip_has_no_slip_rate():
    result = _run(0.4, ratio=0.5)
    assert result.slip_liquid_without_diluent_stb_day == 0.0
    assert result.slip_intake_pressure_psia == 1100.0


def test_a_full_pump_has_one_reading_and_no_warning():
    result = _run(1.0)
    assert result.slip_intake_pressure_psia == pytest.approx(result.intake_pressure_psia)
    assert "low_efficiency" not in result.diagnostics
