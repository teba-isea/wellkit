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
BENCH_DISPLACEMENT = BENCH["displacement_bbl_day_per_rpm"]
# The sources round 0.0897 for V dP / 2 pi.
TORQUE_ROUNDING = 0.0897 - 0.0893576


def _printed(expected):
    value, tolerance = expected
    return pytest.approx(value, abs=tolerance, rel=0)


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


@pytest.mark.parametrize("case", CASES["geometry"], ids=lambda case: case["id"])
def test_published_geometry(case):
    result = pcp.displacement_from_geometry(**{key: case[key] for key in (
        "eccentricity_mm", "rotor_diameter_mm", "stator_pitch_mm", "radial_clearance_mm")})
    if "volume_per_revolution_cm3" in case:
        assert result.volume_per_revolution_cm3 == _printed(case["volume_per_revolution_cm3"])
        assert result.displacement_bbl_day_per_rpm * M3_PER_BBL == _printed(
            case["displacement_m3_per_d_per_rpm"])
    else:
        theoretical = result.displacement_bbl_day_per_rpm * case["speed_rpm"]
        assert 100 * case["rate_bbl_day"] / theoretical == _printed(case["efficiency_percent"])


@pytest.mark.parametrize("row", BENCH["points"], ids=lambda row: (
    f"{row['speed_rpm']}rpm-{row['differential_pressure_psi']}psi"))
def test_published_bench_table(row):
    curve = _rate((_bench_curve(),), row["speed_rpm"], row["differential_pressure_psi"])
    assert curve.rate_low_bbl_day == curve.rate_high_bbl_day == row["rate_bbl_day"]
    assert curve.slip_low_bbl_day == pytest.approx(row["slip_bbl_day"], abs=0.005)
    efficiency = 100 * curve.rate_low_bbl_day / curve.theoretical_rate_bbl_day
    assert efficiency == pytest.approx(row["efficiency_percent"],
                                       abs=row.get("efficiency_tolerance", 0.0051))


@pytest.mark.parametrize("row", [r for r in BENCH["points"] if r["speed_rpm"] == 100],
                         ids=lambda row: str(row["differential_pressure_psi"]))
def test_published_bench_torque_without_its_friction(row):
    displacement, pressure = (BENCH["torque_displacement_bbl_day_per_rpm"],
                              row["differential_pressure_psi"])
    assert _load(displacement, 0, pressure).hydraulic_torque_not_shaft_lbf_ft == pytest.approx(
        row["torque_lbf_ft"] - BENCH["friction_torque_lbf_ft"],
        abs=0.01 + TORQUE_ROUNDING * displacement * pressure)


def test_published_differential_pressure():
    case = CASES["differential_pressure"]
    load = _load(1, case["intake_pressure_psia"], case["discharge_pressure_psia"])
    assert load.differential_pressure_psi == _printed(case["differential_pressure_psi"])


def test_every_load_says_it_is_not_shaft_torque():
    for discharge in (100, 1600):
        assert _load(4, 100, discharge).diagnostics == ("not_shaft_torque", "not_for_sizing_alone")
    assert _load(4, 100, 100).hydraulic_torque_not_shaft_lbf_ft == 0


def test_clearance_is_the_gap_on_one_side():
    # Gamboa Eq. 1: w = (d_r - d_st) / 2 = -0.370 mm, so the stator is 0.740 mm wider.
    rotor, stator, e, pitch = 39.878, 39.878 + 2 * 0.370, 4.039, 119.990
    free = (4 * e * stator + pi * (stator**2 - rotor**2) / 4) * pitch
    result = pcp.displacement_from_geometry(
        eccentricity_mm=e, rotor_diameter_mm=rotor, stator_pitch_mm=pitch,
        radial_clearance_mm=0.370)
    assert result.volume_per_revolution_cm3 == pytest.approx(free / 1000, rel=1e-12)


def test_published_intake_volumes():
    case = CASES["intake_volumes"]
    fluid = pcp.IntakeFluid(
        case["intake_pressure_psia"], case["oil_fvf_rb_per_stb"], case["water_fvf_rb_per_stb"],
        case["free_gas_bbl_day"] / case["oil_rate_stb_day"])
    result = pcp.volumetric_efficiency(
        displacement_bbl_day_per_rpm=10, speed_rpm=400,
        oil_rate_stb_day=case["oil_rate_stb_day"],
        water_rate_stb_day=case["water_rate_stb_day"], fluid=fluid)
    assert result.intake_oil_bbl_day == _printed(case["intake_oil_bbl_day"])
    assert result.intake_total_bbl_day == _printed(case["intake_total_bbl_day"])
    assert 100 * result.intake_gas_fraction == _printed(case["gas_percent"])
    assert result.surface_efficiency == pytest.approx(3500 / 4000)
    assert result.intake_liquid_efficiency > result.surface_efficiency
    assert result.intake_efficiency > result.intake_liquid_efficiency


@pytest.mark.parametrize("case", CASES["interpolation"]["cases"],
                         ids=lambda case: f"{case['speed_rpm']}rpm")
def test_interpolation_inside_the_bench_range(case):
    result = _rate((_bench_curve(),), case["speed_rpm"], case["differential_pressure_psi"])
    assert result.rate_low_bbl_day == pytest.approx(case["rate_bbl_day"], rel=1e-12)


def test_between_tested_viscosities_the_two_readings_bracket_the_answer():
    curves = (_bench_curve(1000, 1.02), _bench_curve(1))
    between = _rate(curves, viscosity=200)
    assert (between.lower_viscosity_cp, between.upper_viscosity_cp) == (1, 1000)
    assert between.rate_low_bbl_day == 377.15
    assert between.rate_high_bbl_day == pytest.approx(377.15 * 1.02)
    assert between.slip_low_bbl_day < between.slip_high_bbl_day
    exact = _rate(curves, viscosity=1000)
    assert exact.rate_low_bbl_day == exact.rate_high_bbl_day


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


@pytest.mark.parametrize("curve", CASES["measured_bench"]["curves"],
                         ids=lambda curve: f"{curve['viscosity_cp']}cP")
def test_measured_bench_efficiencies(curve):
    fluid = pcp.IntakeFluid(100, 1.0, 1.0, 0.0)
    for reading in curve["readings"]:
        result = pcp.volumetric_efficiency(
            displacement_bbl_day_per_rpm=(
                CASES["measured_bench"]["displacement_bbl_day_per_rpm"]),
            speed_rpm=reading["speed_rpm"], oil_rate_stb_day=reading["rate_bbl_day"],
            water_rate_stb_day=0, fluid=fluid)
        assert result.surface_efficiency == pytest.approx(reading["efficiency"], abs=0.0051)


FLUID = (pcp.IntakeFluid(100, 1.05, 1.0, 0.0), pcp.IntakeFluid(900, 1.15, 1.0, 0.0))


@pytest.mark.parametrize(("call", "code"), [
    (lambda: pcp.displacement_from_geometry(
        eccentricity_mm=10, rotor_diameter_mm=40, stator_pitch_mm=300,
        radial_clearance_mm=-0.1), "invalid_geometry"),
    (lambda: _load(4, 900, 800), "invalid_pressure"),
    (lambda: _load(0, 0, 800), "invalid_displacement"),
    (lambda: _load(1e308, 0, 800), "numeric_range"),
    (lambda: _rate((_bench_curve(),), speed=0), "invalid_speed"),
    (lambda: pcp.volumetric_efficiency(
        displacement_bbl_day_per_rpm=1e-200, speed_rpm=1e-200, oil_rate_stb_day=1,
        water_rate_stb_day=0, fluid=FLUID[0]), "numeric_range"),
    (lambda: pcp.PumpCurve(1, ()), "invalid_curve"),
    (lambda: pcp.PumpCurve(1, (pcp.CurvePoint(100, 0, 1),) * 2), "invalid_curve"),
    (lambda: _rate((_bench_curve(), _bench_curve())), "invalid_curve"),
    (lambda: pcp.IntakeFluid(100, 0, 1, 0), "invalid_fluid"),
])
def test_rejections(call, code):
    with pytest.raises(WellkitError) as caught:
        call()
    assert caught.value.code == code


SURFACE = CASES["surface_efficiency"]


@pytest.mark.parametrize("case", SURFACE["cases"], ids=lambda case: case["diluent_injection"])
def test_surface_efficiency_takes_the_diluent_off_only_above_the_pump(case):
    result = pcp.surface_efficiency(**SURFACE["inputs"],
                                    diluent_injection=case["diluent_injection"])
    assert result.theoretical_rate_bbl_day == 600
    assert result.pumped_liquid_stb_day == case["pumped_liquid_stb_day"]
    assert result.surface_efficiency == pytest.approx(case["surface_efficiency"], rel=1e-12)
    assert result.diagnostics == ()


def test_surface_efficiency_marks_more_than_the_pump_displaces():
    result = pcp.surface_efficiency(**{**SURFACE["inputs"], "liquid_with_diluent_stb_day": 750},
                                    diluent_injection="above_pump")
    assert result.surface_efficiency == pytest.approx(1.1, rel=1e-12)
    assert result.diagnostics == ("above_displacement",)


@pytest.mark.parametrize("change, code", [
    ({"diluent_rate_stb_day": 391}, "invalid_rate"),
    ({"diluent_rate_stb_day": -1}, "invalid_rate"),
    ({"liquid_with_diluent_stb_day": 0}, "invalid_rate"),
    ({"diluent_injection": "surface"}, "invalid_option"),
])
def test_surface_efficiency_refusals(change, code):
    request = {**SURFACE["inputs"], "diluent_injection": "above_pump", **change}
    with pytest.raises(WellkitError) as caught:
        pcp.surface_efficiency(**request)
    assert caught.value.code == code
