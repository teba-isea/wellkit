"""The operating check on a synthetic well: reading errors, the balance and limits."""

import json
from pathlib import Path

import pytest

from wellkit import WellkitError, pcp
from wellkit_preview.pcp import operating_check

CASES = json.loads((Path(__file__).resolve().parents[2] / "specs/cases/pcp-performance.json")
                   .read_text(encoding="utf-8"))
M3_PER_BBL = 0.158987294928
BENCH = CASES["bench"]
BENCH_DISPLACEMENT = BENCH["displacement_bbl_day_per_rpm"]


def _bench_curve(viscosity=None, scale=1.0):
    return pcp.PumpCurve(viscosity or BENCH["test_viscosity_cp"], tuple(
        pcp.CurvePoint(row["speed_rpm"], row["differential_pressure_psi"],
                       row["rate_bbl_day"] * scale) for row in BENCH["points"]))


def _rate(curves, speed=100, pressure=500, viscosity=1):
    return pcp.curve_rate(curves, displacement_bbl_day_per_rpm=BENCH_DISPLACEMENT,
                          speed_rpm=speed, differential_pressure_psi=pressure,
                          viscosity_cp=viscosity)


def _load(displacement, intake, discharge):
    return pcp.pump_load(displacement_bbl_day_per_rpm=displacement, intake_pressure_psia=intake,
                         discharge_pressure_psia=discharge)


def test_a_balance_that_overflows_is_refused():
    huge = pcp.PumpCurve(1, tuple(
        pcp.CurvePoint(n, dp, 1e300) for n in (100, 300) for dp in (0, 2000)))
    with pytest.raises(WellkitError) as caught:
        _check(curves=(huge,), viscosity_cp=1, discharge_pressure_psia=1500,
               oil_rate_stb_day=1e-10, water_rate_stb_day=0)
    assert caught.value.code == "numeric_range"
    assert caught.value.field.startswith("rate_change_to_close")


FLUID = (pcp.IntakeFluid(100, 1.05, 1.0, 0.0), pcp.IntakeFluid(900, 1.15, 1.0, 0.0))
GASSY = (pcp.IntakeFluid(100, 1.05, 1.0, 1.0), pcp.IntakeFluid(900, 1.15, 1.0, 0.2))


def _check(**changes):
    arguments = dict(
        intake_pressure_psia=500, intake_psi_per_ft_of_level=-0.3,
        displacement_bbl_day_per_rpm=BENCH_DISPLACEMENT, speed_rpm=200,
        oil_rate_stb_day=300, water_rate_stb_day=300, fluid=FLUID,
        minimum_intake_pressure_psia=200, maximum_intake_gas_fraction=0.3,
        level_uncertainty_ft=100, speed_uncertainty_rpm=5, rate_uncertainty_fraction=0.1,
        gas_fraction_uncertainty=0.05)
    arguments.update(changes)
    return operating_check(**arguments)


def _effects(result):
    return {effect.source: effect for effect in result.effects}


def test_each_reading_error_moves_only_what_it_can():
    result = _check()
    effects = _effects(result)
    # Intake volume: 300 * 1.10 + 300 at 500 psia; displaced: 3.98 * 200.
    assert result.efficiency.intake_efficiency == pytest.approx(630 / 796)
    assert effects["level"].intake_pressure_low_psia == pytest.approx(470)
    assert effects["level"].intake_efficiency_low == pytest.approx(
        (300 * (1.05 + 0.1 * 370 / 800) + 300) / 796)
    assert effects["level"].surface_efficiency_low == result.efficiency.surface_efficiency
    assert effects["speed"].surface_efficiency_low == pytest.approx(600 / (3.98 * 205))
    assert effects["rate"].surface_efficiency_high == pytest.approx(660 / 796)
    assert effects["gas_fraction"].intake_efficiency_high == pytest.approx(630 / 0.95 / 796)
    assert effects["gas_fraction"].intake_efficiency_low == pytest.approx(630 / 796)
    assert result.intake_pressure_margin_psi == 300
    assert result.worst_intake_pressure_margin_psi == pytest.approx(270)
    assert result.worst_gas_fraction_margin == pytest.approx(0.25)
    assert result.balance is None


def test_free_gas_counts_at_the_intake_only():
    result = _check(fluid=GASSY)
    assert result.efficiency.surface_efficiency == pytest.approx(600 / 796)
    assert result.efficiency.intake_free_gas_bbl_day == pytest.approx(300 * 0.6)


@pytest.mark.parametrize(("oil", "error", "status", "closes"), [
    # The curve reads 687.28 bbl/d at 200 rpm and 1000 psi; water is 300 STB/d and Bo 1.1.
    # At 350 STB/d of oil the shortfall of 2.28 bbl/d is inside an error of 1 %.
    (300, 0.01, "open_after_reading_errors", ()),
    (300, 0.05, "closed_by_reading_errors_together", ()),
    (300, 0.1, "closed_by_one_reading_error", ("rate", "gas_fraction")),
    (350, 0.01, "closed_by_one_reading_error", ("rate", "gas_fraction")),
])
def test_balance_says_which_errors_could_explain_the_shortfall(oil, error, status, closes):
    result = _check(oil_rate_stb_day=oil, curves=(_bench_curve(),), viscosity_cp=1,
                    discharge_pressure_psia=1500, level_uncertainty_ft=0,
                    speed_uncertainty_rpm=0, rate_uncertainty_fraction=error,
                    gas_fraction_uncertainty=error)
    balance = result.balance
    assert balance.status == status
    assert balance.closes_alone == closes
    intake = oil * 1.1 + 300
    assert balance.unexplained_low_bbl_day == pytest.approx(687.28 - intake)
    assert balance.rate_change_to_close_low == pytest.approx(687.28 / intake - 1)
    assert balance.gas_fraction_to_close_low == pytest.approx(
        1 - intake / 687.28) if intake <= 687.28 else balance.gas_fraction_to_close_low is None


def test_agrees_when_the_two_viscosity_curves_enclose_the_intake_volume():
    result = _check(curves=(_bench_curve(1, 0.9), _bench_curve(1000, 1.0)), viscosity_cp=100,
                    discharge_pressure_psia=1500)
    assert result.balance.unexplained_low_bbl_day == pytest.approx(0.9 * 687.28 - 630)
    assert result.balance.status == "agrees_with_curve"
    assert result.balance.closes_alone == ()
    result = _check(curves=(_bench_curve(1, 0.9), _bench_curve(1000, 1.0)), viscosity_cp=100,
                    discharge_pressure_psia=1500, oil_rate_stb_day=200,
                    speed_uncertainty_rpm=0)
    assert result.balance.status == "open_after_reading_errors"


def test_a_table_node_inside_the_level_error_is_not_missed():
    peaked = (pcp.IntakeFluid(100, 1.05, 1.0, 0.0), pcp.IntakeFluid(500, 1.3, 1.0, 0.0),
              pcp.IntakeFluid(900, 1.05, 1.0, 0.0))
    effect = _effects(_check(fluid=peaked, intake_pressure_psia=510))["level"]
    assert effect.intake_efficiency_high == pytest.approx((300 * 1.3 + 300) / 796)


def test_level_and_speed_errors_reach_the_curve():
    result = _check(curves=(_bench_curve(),), viscosity_cp=1, discharge_pressure_psia=1500,
                    speed_uncertainty_rpm=50, level_uncertainty_ft=0,
                    rate_uncertainty_fraction=0, gas_fraction_uncertainty=0)
    assert result.balance.closes_alone == ("speed",)


def test_curves_may_be_any_iterable():
    result = _check(curves=iter((_bench_curve(),)), viscosity_cp=1, discharge_pressure_psia=1500)
    assert result.balance.expected.rate_low_bbl_day == 687.28


@pytest.mark.parametrize(("changes", "code"), [
    ({"intake_pressure_psia": 110}, "pressure_outside_fluid_table"),
    ({"fluid": FLUID[:1]}, "invalid_fluid"),
    ({"curves": (1,)}, "incomplete_curve_inputs"),
    ({"rate_uncertainty_fraction": 1}, "invalid_uncertainty"),
    ({"speed_uncertainty_rpm": 200}, "invalid_uncertainty"),
    ({"oil_rate_stb_day": 0, "water_rate_stb_day": 0}, "invalid_rate"),
    ({"maximum_intake_gas_fraction": 1.5}, "invalid_limit"),
])
def test_operating_check_rejections(changes, code):
    with pytest.raises(WellkitError) as caught:
        _check(**changes)
    assert caught.value.code == code
