"""Rod torque and stress against Decimal closed forms, a numerical solution and a published listing."""
import json
from math import pi, sqrt
from pathlib import Path

import pytest

import wellkit
from wellkit import WellkitError, pcp, rods

CASES = json.loads((Path(__file__).parents[1] / "specs/cases/rods.json").read_text())
REL = CASES["relative_tolerance"]
NM = 1.3558179483314004


def _run(case):
    arguments = dict(case["input"])
    if "sections" in arguments:
        arguments["sections"] = [rods.RodSection(**row) for row in arguments["sections"]]
        return rods.rod_torque(arguments.pop("sections"), **arguments)
    return getattr(rods, case["operation"])(**arguments)


@pytest.mark.parametrize("case", CASES["cases"], ids=[case["id"] for case in CASES["cases"]])
def test_case(case):
    if "expected_code" in case:
        with pytest.raises(WellkitError) as caught:
            _run(case)
        assert caught.value.code == case["expected_code"]
        return
    result = _run(case)
    for name, expected in case["expected"].items():
        if name == "top_torques_lbf_ft":
            actual = [row.top_torque_lbf_ft for row in result.sections]
        else:
            actual = getattr(result, name)
        assert actual == pytest.approx(expected, rel=REL), name


def _section(length=1000.0, rod=1.0, tubing=3.0, viscosity=1000.0, gravity=0.97):
    return rods.RodSection(length, rod, tubing, viscosity, gravity)


def _drag(sections, speed=200.0):
    return rods.rod_torque(sections, hydraulic_torque_lbf_ft=0, pump_friction_torque_lbf_ft=0,
                           speed_rpm=speed).rod_drag_torque_lbf_ft


def test_drag_matches_a_numerical_solution_of_the_velocity_profile():
    # Creeping flow between cylinders: d/dr (r^3 dw/dr) = 0 for the angular rate w = v / r, so
    # the torque 2 pi mu r^3 (-dw/dr) is the same at every radius and w(a) - w(b) is its integral.
    a, b, mu, omega = 0.5 * 0.0254, 1.5 * 0.0254, 1.0, 200 * 2 * pi / 60
    n = 4000
    h = (b - a) / n
    integral = h / 3 * sum((1 if i in (0, n) else 4 if i % 2 else 2) / (a + i * h) ** 3
                           for i in range(n + 1))
    expected = 2 * pi * mu * omega / integral * 1000 * 0.3048 / NM
    assert _drag([_section()]) == pytest.approx(expected, rel=1e-9)


def test_drag_matches_the_power_of_mit_problem_6_05():
    # P / (mu w^2 R2^2) = 4 pi / ((R2/R1)^2 - 1) per unit length; torque = P / w.
    r1, r2, mu, omega = 0.5 * 0.0254, 1.5 * 0.0254, 1.0, 200 * 2 * pi / 60
    power = 4 * pi / ((r2 / r1) ** 2 - 1) * mu * omega ** 2 * r2 ** 2
    assert _drag([_section()]) == pytest.approx(power / omega * 1000 * 0.3048 / NM, rel=1e-12)


def test_thin_gap_limit():
    tubing = 3.0
    rod = tubing * (1 - 0.005)
    r, gap = rod / 2 * 0.0254, (tubing - rod) / 2 * 0.0254
    omega = 200 * 2 * pi / 60
    expected = 2 * pi * 1.0 * omega * 1000 * 0.3048 * r ** 3 / gap / NM
    assert _drag([_section(rod=rod)]) == pytest.approx(expected, rel=0.01)


def test_two_halves_equal_one_section():
    assert _drag([_section(500), _section(500)]) == pytest.approx(_drag([_section()]), rel=1e-14)


def test_pure_torque_and_pure_tension():
    torque = rods.rod_stress(rod_diameter_in=1, torque_lbf_ft=500, axial_load_lbf=0,
                             yield_strength_psi=85000)
    assert torque.von_mises_stress_psi == pytest.approx(
        sqrt(3) * torque.torsional_shear_stress_psi, rel=1e-14)
    pull = rods.rod_stress(rod_diameter_in=1, torque_lbf_ft=0, axial_load_lbf=10000,
                           yield_strength_psi=85000)
    assert pull.von_mises_stress_psi == pytest.approx(10000 / (pi / 4), rel=1e-14)


def test_published_design_listings():
    # The listed torque minus V dP / 2 pi is proportional to speed: one effective viscosity, taken
    # at one speed, reproduces the listed torque at the others.
    data = CASES["published_listings"]
    hydraulic = {
        row["speed_rpm"]: pcp.pump_load(
            displacement_bbl_day_per_rpm=data["displacement_bbl_day_per_rpm"],
            intake_pressure_psia=100, discharge_pressure_psia=100 + row["differential_pressure_psi"],
        ).hydraulic_torque_not_shaft_lbf_ft for row in data["rows"]}
    geometry = data["geometry"]
    base = dict(length=geometry["length_ft"], rod=geometry["rod_diameter_in"],
                tubing=geometry["tubing_diameter_in"])
    at = data["calibration_speed_rpm"]
    listed = next(r for r in data["rows"] if r["speed_rpm"] == at)["total_torque_lbf_ft"]
    viscosity = 1000 * (listed - hydraulic[at]) / _drag([_section(**base)], at)
    for row in data["rows"]:
        speed = row["speed_rpm"]
        result = rods.rod_torque([_section(**base, viscosity=viscosity)],
                                 hydraulic_torque_lbf_ft=hydraulic[speed],
                                 pump_friction_torque_lbf_ft=0, speed_rpm=speed)
        assert result.surface_torque_lbf_ft == pytest.approx(
            row["total_torque_lbf_ft"], abs=data["tolerance_lbf_ft"]), speed


def test_laminar_limit():
    # Ta = 2 eta^2 d^4 w^2 / ((1 - eta^2) nu^2) = 1708, solved for the viscosity.
    eta, gap, omega = 1 / 3, 0.0254, 200 * 2 * pi / 60
    nu = sqrt(2 * eta ** 2 / (1 - eta ** 2) / 1708) * gap ** 2 * omega
    limit_cp = nu * 0.97 * 999.016 * 1000
    assert _drag([_section(viscosity=limit_cp * 1.000001)]) > 0
    with pytest.raises(WellkitError) as caught:
        _drag([_section(viscosity=limit_cp * 0.999999)])
    assert caught.value.code == "rod_drag_not_laminar"


def test_flags():
    zero = rods.rod_torque([_section()], hydraulic_torque_lbf_ft=1,
                           pump_friction_torque_lbf_ft=0, speed_rpm=100)
    assert "pump_friction_declared_zero" in zero.diagnostics
    for result in (zero,
                   rods.rod_stress(rod_diameter_in=1, torque_lbf_ft=1, axial_load_lbf=1,
                                   yield_strength_psi=1e5),
                   rods.torque_margin(torque_lbf_ft=1, torque_limit_lbf_ft=2)):
        assert {"concentric_rod_assumed", "not_fatigue"} <= set(result.diagnostics)
    assert "above_limit" in rods.torque_margin(torque_lbf_ft=3, torque_limit_lbf_ft=2).diagnostics
    assert "above_yield" in rods.rod_stress(rod_diameter_in=1, torque_lbf_ft=5000,
                                            axial_load_lbf=0, yield_strength_psi=1e4).diagnostics


def test_pump_friction_has_no_default():
    with pytest.raises(TypeError):
        rods.rod_torque([_section()], hydraulic_torque_lbf_ft=1, speed_rpm=100)
    reply = wellkit.call("rods.rod_torque", {"sections": [], "hydraulic_torque_lbf_ft": 1,
                                            "speed_rpm": 100})
    assert "error" in json.dumps(reply)


@pytest.mark.parametrize("section", [
    {"viscosity": 5e-324}, {"gravity": 1e308}, {"rod": 1e-200, "tubing": 2e-200},
])
def test_absurd_drag_inputs_are_refused_not_divided_by_zero(section):
    with pytest.raises(WellkitError) as error:
        _drag([_section(**section)])
    assert error.value.code == "numeric_range"
    assert error.value.field == "sections"


# Petroleum Engineering Handbook vol. IV, ch. 15, "Progressing Cavity Pumping Systems", design
# example (PetroWiki, archived 2023-12-04): 25.4 mm Grade D rods to 1010 m in 76.0 mm tubing, 131
# couplings of 55.6 mm over 13.3 m, 1000 cP, 100 m3/d at 85 % efficiency. Pumps 8, 12 and 10 m long.
# The rods end at the top of the pump: that length is what reproduces the printed drag.
LBF_PER_N, NM_PER_LBF_FT, MPA_PER_PSI = 1 / 4.4482216152605, 1.3558179483314004, 0.006894757293168


@pytest.mark.parametrize("displacement_m3, pump_m, hydraulic_nm, friction_nm, drag_nm, total_nm", [
    (0.45, 8, 663, 180, 69.4, 912),
    (0.70, 12, 1026, 233, 44.4, 1304),
    (1.00, 10, 1470, 266, 31.2, 1768),
])
def test_published_design_example_torque(displacement_m3, pump_m, hydraulic_nm, friction_nm, drag_nm, total_nm):
    speed = 100 / (0.85 * displacement_m3)
    # The couplings are given as sections of their own diameter.
    string = [rods.RodSection((1010 - pump_m - 13.3) / 0.3048, 1.0, 76.0 / 25.4, 1000.0, 0.984),
              rods.RodSection(13.3 / 0.3048, 55.6 / 25.4, 76.0 / 25.4, 1000.0, 0.984)]
    result = rods.rod_torque(string, hydraulic_torque_lbf_ft=hydraulic_nm / NM_PER_LBF_FT,
                             pump_friction_torque_lbf_ft=friction_nm / NM_PER_LBF_FT,
                             speed_rpm=speed)
    assert result.rod_drag_torque_lbf_ft * NM_PER_LBF_FT == pytest.approx(drag_nm, abs=0.06)
    assert result.surface_torque_lbf_ft * NM_PER_LBF_FT == pytest.approx(total_nm, abs=1.0)


@pytest.mark.parametrize("torque_nm, load_kn, stress_mpa", [
    (912, 77.3, 514), (671, 63.0, 382), (935, 67.5, 520), (1241, 93.0, 693),
])
def test_published_design_example_stress(torque_nm, load_kn, stress_mpa):
    result = rods.rod_stress(rod_diameter_in=1.0, torque_lbf_ft=torque_nm / NM_PER_LBF_FT,
                             axial_load_lbf=load_kn * 1000 * LBF_PER_N, yield_strength_psi=85000)
    assert result.von_mises_stress_psi * MPA_PER_PSI == pytest.approx(stress_mpa, abs=1.0)
