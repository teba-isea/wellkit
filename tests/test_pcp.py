"""Published worked cases and limits of ``wellkit.pcp``."""

import json
from math import pi
from pathlib import Path

import pytest

from wellkit import WellkitError, pcp


CASES = json.loads((Path(__file__).resolve().parents[1] / "specs/cases/pcp-performance.json")
                   .read_text(encoding="utf-8"))
M3_PER_BBL = 0.158987294928
BENCH = CASES["bench"]
BENCH_DISPLACEMENT = BENCH["displacement_bbl_per_d_per_rpm"]
# The sources round 0.0897 for V dP / 2 pi and 1.7e-5 for hp per bbl/d psi.
TORQUE_ROUNDING = 0.0897 - 0.0893576
HYDRAULIC_ROUNDING = 1.70139e-5 - 1.7e-5


def _printed(expected):
    value, tolerance = expected
    return pytest.approx(value, abs=tolerance, rel=0)


def _bench_curve(viscosity=None, scale=1.0):
    return pcp.PumpCurve(viscosity or BENCH["test_viscosity_cp"], tuple(
        pcp.CurvePoint(row["speed_rpm"], row["differential_pressure_psi"],
                       row["rate_bbl_per_d"] * scale) for row in BENCH["points"]))


def _rate(curves, speed=100, pressure=500, viscosity=1):
    return pcp.curve_rate(curves, displacement_bbl_per_d_per_rpm=BENCH_DISPLACEMENT,
                          speed_rpm=speed, differential_pressure_psi=pressure,
                          viscosity_cp=viscosity)


def _load(displacement, speed, rate, intake, discharge, friction):
    return pcp.pump_load(
        displacement_bbl_per_d_per_rpm=displacement, speed_rpm=speed,
        pumped_rate_bbl_per_d=rate, intake_pressure_psia=intake,
        discharge_pressure_psia=discharge, friction_torque_lbf_ft=friction)


@pytest.mark.parametrize("case", CASES["geometry"], ids=lambda case: case["id"])
def test_published_geometry(case):
    result = pcp.displacement_from_geometry(**{key: case[key] for key in (
        "eccentricity_mm", "rotor_diameter_mm", "stator_pitch_mm", "radial_clearance_mm")})
    if "volume_per_revolution_cm3" in case:
        assert result.volume_per_revolution_cm3 == _printed(case["volume_per_revolution_cm3"])
        assert result.displacement_bbl_per_d_per_rpm * M3_PER_BBL == _printed(
            case["displacement_m3_per_d_per_rpm"])
    else:
        theoretical = result.displacement_bbl_per_d_per_rpm * case["speed_rpm"]
        assert 100 * case["rate_bbl_per_d"] / theoretical == _printed(case["efficiency_percent"])


@pytest.mark.parametrize("row", BENCH["points"], ids=lambda row: (
    f"{row['speed_rpm']}rpm-{row['differential_pressure_psi']}psi"))
def test_published_bench_table(row):
    curve = _rate((_bench_curve(),), row["speed_rpm"], row["differential_pressure_psi"])
    assert curve.rate_low_bbl_per_d == curve.rate_high_bbl_per_d == row["rate_bbl_per_d"]
    assert curve.slip_low_bbl_per_d == pytest.approx(row["slip_bbl_per_d"], abs=0.005)
    efficiency = 100 * curve.rate_low_bbl_per_d / curve.theoretical_rate_bbl_per_d
    assert efficiency == pytest.approx(row["efficiency_percent"],
                                       abs=row.get("efficiency_tolerance", 0.0051))
    load = _load(BENCH["torque_displacement_bbl_per_d_per_rpm"], row["speed_rpm"],
                 row["rate_bbl_per_d"], 0, row["differential_pressure_psi"],
                 BENCH["friction_torque_lbf_ft"])
    assert load.hydraulic_power_hp == pytest.approx(
        row["hydraulic_power_hp"],
        abs=0.005 + row["rate_bbl_per_d"] * row["differential_pressure_psi"] * HYDRAULIC_ROUNDING)


@pytest.mark.parametrize("row", [r for r in BENCH["points"] if r["speed_rpm"] == 100],
                         ids=lambda row: str(row["differential_pressure_psi"]))
def test_published_bench_torque_and_shaft_power(row):
    displacement = BENCH["torque_displacement_bbl_per_d_per_rpm"]
    load = _load(displacement, 100, row["rate_bbl_per_d"], 0, row["differential_pressure_psi"],
                 BENCH["friction_torque_lbf_ft"])
    rounding = TORQUE_ROUNDING * displacement * row["differential_pressure_psi"]
    assert load.ideal_total_torque_lbf_ft == pytest.approx(row["torque_lbf_ft"],
                                                           abs=0.005 + rounding)
    assert load.ideal_shaft_power_hp == pytest.approx(row["shaft_power_hp"],
                                                abs=0.005 + rounding * 100 / 5252)


@pytest.mark.parametrize("case", CASES["pump_torque"], ids=lambda case: case["id"])
def test_published_pump_torque(case):
    load = _load(case["displacement_bbl_per_d_per_rpm"], case["speed_rpm"],
                 case["rate_bbl_per_d"], case["intake_pressure_psia"],
                 case["discharge_pressure_psia"], case["friction_torque_lbf_ft"])
    value, tolerance = case["total_torque_lbf_ft"]
    rounding = (TORQUE_ROUNDING * case["displacement_bbl_per_d_per_rpm"]
                * load.differential_pressure_psi)
    assert load.ideal_total_torque_lbf_ft == pytest.approx(value, abs=tolerance + rounding)
    efficiency = 100 * case["rate_bbl_per_d"] / load.theoretical_rate_bbl_per_d
    assert efficiency == _printed(case["efficiency_percent"])


def test_published_differential_pressure():
    case = CASES["differential_pressure"]
    load = _load(1, 100, 50, case["intake_pressure_psia"], case["discharge_pressure_psia"], 0)
    assert load.differential_pressure_psi == _printed(case["differential_pressure_psi"])


def test_torque_times_speed_is_the_shaft_power_and_matches_the_hydraulic_power():
    load = _load(4, 250, 1000, 100, 1600, 0)
    assert load.ideal_overall_efficiency == pytest.approx(1.0, rel=1e-12)
    assert _load(4, 250, 1000, 100, 100, 0).ideal_overall_efficiency is None


def test_every_load_says_its_torque_is_not_verified():
    assert _load(4, 250, 1000, 100, 1600, 50).diagnostics == (
        "ideal_torque_not_verified_against_bench",)


def test_clearance_is_the_gap_on_one_side():
    # Gamboa Eq. 1: w = (d_r - d_st) / 2 = -0.370 mm, so the stator is 0.740 mm wider.
    rotor, stator, e, pitch = 39.878, 39.878 + 2 * 0.370, 4.039, 119.990
    free = (4 * e * stator + pi * (stator**2 - rotor**2) / 4) * pitch
    result = pcp.displacement_from_geometry(
        eccentricity_mm=e, rotor_diameter_mm=rotor, stator_pitch_mm=pitch,
        radial_clearance_mm=0.370)
    assert result.volume_per_revolution_cm3 == pytest.approx(free / 1000, rel=1e-12)


def test_a_balance_that_overflows_is_refused():
    huge = pcp.PumpCurve(1, tuple(
        pcp.CurvePoint(n, dp, 1e300) for n in (100, 300) for dp in (0, 2000)))
    with pytest.raises(WellkitError) as caught:
        _check(curves=(huge,), viscosity_cp=1, discharge_pressure_psia=1500,
               oil_rate_stb_per_d=1e-10, water_rate_stb_per_d=0)
    assert caught.value.code == "numeric_range"
    assert caught.value.field.startswith("rate_change_to_close")


def test_published_intake_volumes():
    case = CASES["intake_volumes"]
    fluid = pcp.IntakeFluid(
        case["intake_pressure_psia"], case["oil_fvf_rb_per_stb"], case["water_fvf_rb_per_stb"],
        case["free_gas_bbl_per_d"] / case["oil_rate_stb_per_d"])
    result = pcp.volumetric_efficiency(
        displacement_bbl_per_d_per_rpm=10, speed_rpm=400,
        oil_rate_stb_per_d=case["oil_rate_stb_per_d"],
        water_rate_stb_per_d=case["water_rate_stb_per_d"], fluid=fluid)
    assert result.intake_oil_bbl_per_d == _printed(case["intake_oil_bbl_per_d"])
    assert result.intake_total_bbl_per_d == _printed(case["intake_total_bbl_per_d"])
    assert 100 * result.intake_gas_fraction == _printed(case["gas_percent"])
    assert result.surface_efficiency == pytest.approx(3500 / 4000)
    assert result.intake_liquid_efficiency > result.surface_efficiency
    assert result.intake_efficiency > result.intake_liquid_efficiency


@pytest.mark.parametrize("case", CASES["interpolation"]["cases"],
                         ids=lambda case: f"{case['speed_rpm']}rpm")
def test_interpolation_inside_the_bench_range(case):
    result = _rate((_bench_curve(),), case["speed_rpm"], case["differential_pressure_psi"])
    assert result.rate_low_bbl_per_d == pytest.approx(case["rate_bbl_per_d"], rel=1e-12)


def test_between_tested_viscosities_the_two_readings_bracket_the_answer():
    curves = (_bench_curve(1000, 1.02), _bench_curve(1))
    between = _rate(curves, viscosity=200)
    assert (between.lower_viscosity_cp, between.upper_viscosity_cp) == (1, 1000)
    assert between.rate_low_bbl_per_d == 377.15
    assert between.rate_high_bbl_per_d == pytest.approx(377.15 * 1.02)
    assert between.slip_low_bbl_per_d < between.slip_high_bbl_per_d
    exact = _rate(curves, viscosity=1000)
    assert exact.rate_low_bbl_per_d == exact.rate_high_bbl_per_d


@pytest.mark.parametrize(("changes", "code"), [
    ({"speed": 90}, "speed_outside_curve"),
    ({"speed": 301}, "speed_outside_curve"),
    ({"pressure": 2001}, "pressure_outside_curve"),
    ({"viscosity": 2}, "viscosity_outside_curve"),
])
def test_curve_is_not_extrapolated(changes, code):
    with pytest.raises(WellkitError) as caught:
        _rate((_bench_curve(),), **changes)
    assert caught.value.code == code
    assert caught.value.context["limit"] is not None


FLUID = (pcp.IntakeFluid(100, 1.05, 1.0, 0.0), pcp.IntakeFluid(900, 1.15, 1.0, 0.0))
GASSY = (pcp.IntakeFluid(100, 1.05, 1.0, 1.0), pcp.IntakeFluid(900, 1.15, 1.0, 0.2))


def _check(**changes):
    arguments = dict(
        intake_pressure_psia=500, intake_psi_per_ft_of_level=-0.3,
        displacement_bbl_per_d_per_rpm=BENCH_DISPLACEMENT, speed_rpm=200,
        oil_rate_stb_per_d=300, water_rate_stb_per_d=300, fluid=FLUID,
        minimum_intake_pressure_psia=200, maximum_intake_gas_fraction=0.3,
        level_uncertainty_ft=100, speed_uncertainty_rpm=5, rate_uncertainty_fraction=0.1,
        gas_fraction_uncertainty=0.05)
    arguments.update(changes)
    return pcp.operating_check(**arguments)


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
    assert result.efficiency.intake_free_gas_bbl_per_d == pytest.approx(300 * 0.6)


@pytest.mark.parametrize(("oil", "error", "status", "closes"), [
    # The curve reads 687.28 bbl/d at 200 rpm and 1000 psi; water is 300 STB/d and Bo 1.1.
    # At 350 STB/d of oil the shortfall of 2.28 bbl/d is inside an error of 1 %.
    (300, 0.01, "open_after_reading_errors", ()),
    (300, 0.05, "closed_by_reading_errors_together", ()),
    (300, 0.1, "closed_by_one_reading_error", ("rate", "gas_fraction")),
    (350, 0.01, "closed_by_one_reading_error", ("rate", "gas_fraction")),
])
def test_balance_says_which_errors_could_explain_the_shortfall(oil, error, status, closes):
    result = _check(oil_rate_stb_per_d=oil, curves=(_bench_curve(),), viscosity_cp=1,
                    discharge_pressure_psia=1500, level_uncertainty_ft=0,
                    speed_uncertainty_rpm=0, rate_uncertainty_fraction=error,
                    gas_fraction_uncertainty=error)
    balance = result.balance
    assert balance.status == status
    assert balance.closes_alone == closes
    intake = oil * 1.1 + 300
    assert balance.unexplained_low_bbl_per_d == pytest.approx(687.28 - intake)
    assert balance.rate_change_to_close_low == pytest.approx(687.28 / intake - 1)
    assert balance.gas_fraction_to_close_low == pytest.approx(
        1 - intake / 687.28) if intake <= 687.28 else balance.gas_fraction_to_close_low is None


def test_agrees_when_the_two_viscosity_curves_enclose_the_intake_volume():
    result = _check(curves=(_bench_curve(1, 0.9), _bench_curve(1000, 1.0)), viscosity_cp=100,
                    discharge_pressure_psia=1500)
    assert result.balance.unexplained_low_bbl_per_d == pytest.approx(0.9 * 687.28 - 630)
    assert result.balance.status == "agrees_with_curve"
    assert result.balance.closes_alone == ()
    result = _check(curves=(_bench_curve(1, 0.9), _bench_curve(1000, 1.0)), viscosity_cp=100,
                    discharge_pressure_psia=1500, oil_rate_stb_per_d=200,
                    speed_uncertainty_rpm=0)
    assert result.balance.status == "open_after_reading_errors"


def test_a_table_node_inside_the_level_error_is_not_missed():
    peaked = (pcp.IntakeFluid(100, 1.05, 1.0, 0.0), pcp.IntakeFluid(500, 1.3, 1.0, 0.0),
              pcp.IntakeFluid(900, 1.05, 1.0, 0.0))
    effect = _effects(_check(fluid=peaked, intake_pressure_psia=510))["level"]
    assert effect.intake_efficiency_high == pytest.approx((300 * 1.3 + 300) / 796)


@pytest.mark.parametrize("curve", CASES["measured_bench"]["curves"],
                         ids=lambda curve: f"{curve['viscosity_cp']}cP")
def test_measured_bench_efficiencies(curve):
    fluid = pcp.IntakeFluid(100, 1.0, 1.0, 0.0)
    for reading in curve["readings"]:
        result = pcp.volumetric_efficiency(
            displacement_bbl_per_d_per_rpm=(
                CASES["measured_bench"]["displacement_bbl_per_d_per_rpm"]),
            speed_rpm=reading["speed_rpm"], oil_rate_stb_per_d=reading["rate_bbl_per_d"],
            water_rate_stb_per_d=0, fluid=fluid)
        assert result.surface_efficiency == pytest.approx(reading["efficiency"], abs=0.0051)


def test_level_and_speed_errors_reach_the_curve():
    result = _check(curves=(_bench_curve(),), viscosity_cp=1, discharge_pressure_psia=1500,
                    speed_uncertainty_rpm=50, level_uncertainty_ft=0,
                    rate_uncertainty_fraction=0, gas_fraction_uncertainty=0)
    assert result.balance.closes_alone == ("speed",)


def test_curves_may_be_any_iterable():
    result = _check(curves=iter((_bench_curve(),)), viscosity_cp=1, discharge_pressure_psia=1500)
    assert result.balance.expected.rate_low_bbl_per_d == 687.28


@pytest.mark.parametrize(("changes", "code"), [
    ({"intake_pressure_psia": 110}, "pressure_outside_fluid_table"),
    ({"fluid": FLUID[:1]}, "invalid_fluid"),
    ({"curves": (1,)}, "incomplete_curve_inputs"),
    ({"rate_uncertainty_fraction": 1}, "invalid_uncertainty"),
    ({"speed_uncertainty_rpm": 200}, "invalid_uncertainty"),
    ({"oil_rate_stb_per_d": 0, "water_rate_stb_per_d": 0}, "invalid_rate"),
    ({"maximum_intake_gas_fraction": 1.5}, "invalid_limit"),
])
def test_operating_check_rejections(changes, code):
    with pytest.raises(WellkitError) as caught:
        _check(**changes)
    assert caught.value.code == code


@pytest.mark.parametrize(("call", "code"), [
    (lambda: pcp.displacement_from_geometry(
        eccentricity_mm=10, rotor_diameter_mm=40, stator_pitch_mm=300,
        radial_clearance_mm=-0.1), "invalid_geometry"),
    (lambda: _load(4, 100, 100, 900, 800, 0), "invalid_pressure"),
    (lambda: _load(4, 0, 100, 0, 800, 0), "invalid_speed"),
    (lambda: _load(4, 100, 100, 0, 800, -1), "invalid_torque"),
    (lambda: _load(1e308, 1e308, 100, 0, 800, 0), "numeric_range"),
    (lambda: pcp.volumetric_efficiency(
        displacement_bbl_per_d_per_rpm=1e-200, speed_rpm=1e-200, oil_rate_stb_per_d=1,
        water_rate_stb_per_d=0, fluid=FLUID[0]), "numeric_range"),
    (lambda: pcp.PumpCurve(1, ()), "invalid_curve"),
    (lambda: pcp.PumpCurve(1, (pcp.CurvePoint(100, 0, 1),) * 2), "invalid_curve"),
    (lambda: _rate((_bench_curve(), _bench_curve())), "invalid_curve"),
    (lambda: pcp.IntakeFluid(100, 0, 1, 0), "invalid_fluid"),
])
def test_rejections(call, code):
    with pytest.raises(WellkitError) as caught:
        call()
    assert caught.value.code == code
