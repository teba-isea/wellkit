import json
from pathlib import Path

import pytest

from wellkit import WellkitError, call, pcp, pump_choice as choice, rods, to_dict

CASES = json.loads((Path(__file__).parents[1] / "specs/cases/pump-choice.json").read_text())
SYNTHETIC, BOOK = CASES["synthetic"], CASES["handbook"]
BBL_PER_M3, PSI_PER_KPA = 1 / 0.158987294928, 1 / 6.894757293168361
NM_PER_LBF_FT, FT_PER_M, IN_PER_MM = 1.3558179483314004, 1 / 0.3048, 1 / 25.4

PUMP = choice.PumpOption("a", 4, 2000, 250, 900)
DUTY = dict(SYNTHETIC["duty"])
ROD = rods.RodSection(3000, 1.25, 3.958, 1200, 0.97)


def check(options=(PUMP,), **changes):
    return choice.check_pumps(options, **(DUTY | changes))


def test_synthetic_case():
    result = check([choice.PumpOption(**row["option"]) for row in SYNTHETIC["pumps"]])
    assert result.differential_pressure_psi == 1200
    assert [fit.name for fit in result.pumps] == ["small", "medium", "large"]
    for fit, row in zip(result.pumps, SYNTHETIC["pumps"]):
        for name, expected in row["expected"].items():
            found = getattr(fit, name)
            if isinstance(expected, list):
                assert found == tuple(expected), (fit.name, name)
            elif expected is None:
                assert found is None
            else:
                assert found == pytest.approx(expected, rel=CASES["tolerance_relative"])
    assert "not_a_recommendation" in result.diagnostics


def book_sections():
    viscosity, tubing = BOOK["viscosity_cp"], BOOK["tubing_inner_diameter_mm"] * IN_PER_MM
    gravity = BOOK["density_kg_per_m3"] / 999.016
    return tuple(
        rods.RodSection(BOOK[length] * FT_PER_M, BOOK[diameter] * IN_PER_MM, tubing,
                        viscosity, gravity)
        for length, diameter in (("rod_body_length_m", "rod_diameter_mm"),
                                 ("coupling_length_m", "coupling_diameter_mm")))


def test_handbook_design_example():
    options = [choice.PumpOption(
        row["pump"], row["displacement_m3_per_d_per_rpm"] * BBL_PER_M3,
        row["rated_pressure_kpa"] * PSI_PER_KPA, BOOK["maximum_speed_rpm"], None)
        for row in BOOK["pumps"]]
    result = choice.check_pumps(
        options, intake_rate_with_diluent_bbl_day=BOOK["rate_m3_per_d"] * BBL_PER_M3,
        intake_pressure_psia=BOOK["intake_pressure_kpa"] * PSI_PER_KPA,
        discharge_pressure_psia=BOOK["discharge_pressure_kpa"] * PSI_PER_KPA,
        efficiency_range=(BOOK["efficiency"], BOOK["efficiency"]),
        friction_share_of_rated_torque=BOOK["friction_share"], rod_sections=book_sections())
    for fit, row in zip(result.pumps, BOOK["pumps"]):
        assert set(fit.violates) == set(BOOK["expected_violates"][row["pump"]])
        if "total_torque_nm" not in row:
            continue
        # The source rounds its constant to 0.111 and prints whole or one-decimal values.
        nm = NM_PER_LBF_FT
        assert fit.pump_friction_torque_lbf_ft * nm == pytest.approx(row["friction_torque_nm"], rel=0.006)
        assert fit.hydraulic_torque_lbf_ft * nm == pytest.approx(row["hydraulic_torque_nm"], rel=0.005)
        assert fit.surface_torque_low_lbf_ft * nm == pytest.approx(row["total_torque_nm"], rel=0.005)
        drag = (fit.surface_torque_low_lbf_ft - fit.pump_torque_lbf_ft) * nm
        assert drag == pytest.approx(row["rod_drag_torque_nm"], abs=0.4)


def test_speed_returns_the_declared_efficiency():
    fit = check(efficiency_range=(0.55, 0.55)).pumps[0]
    back = pcp.volumetric_efficiency(
        displacement_bbl_day_per_rpm=4, speed_rpm=fit.speed_low_rpm, oil_rate_stb_day=600,
        water_rate_stb_day=0,
        fluid=pcp.IntakeFluid(300, oil_fvf_rb_per_stb=1, water_fvf_rb_per_stb=1,
                              free_gas_bbl_per_stb_oil=0))
    assert back.intake_liquid_efficiency == pytest.approx(0.55)


def test_twice_the_displacement_halves_speed_and_doubles_torque():
    one, two = check((PUMP, choice.PumpOption("b", 8, 2000, 250, 900))).pumps
    assert two.speed_high_rpm == pytest.approx(one.speed_high_rpm / 2)
    assert two.hydraulic_torque_lbf_ft == pytest.approx(2 * one.hydraulic_torque_lbf_ft)


def test_limit_equal_to_need_is_not_broken():
    first = check().pumps[0]
    exact = choice.PumpOption("a", 4, 1200, first.speed_high_rpm, None)
    fit = check((exact,)).pumps[0]
    assert fit.violates == fit.violates_in_part == ()


def test_unknown_limits_are_named_and_not_assumed():
    bare = choice.PumpOption("a", 4, None, None, None)
    result = check((bare,), rod_sections=(ROD,), surface_torque_limit_lbf_ft=1500)
    fit = result.pumps[0]
    assert fit.unknown == ("rated_differential_pressure", "maximum_speed", "pump_torque_limit",
                           "surface_torque_limit")
    assert fit.violates == () and fit.pump_torque_lbf_ft is None
    assert fit.pump_friction_torque_lbf_ft is None and fit.surface_torque_high_lbf_ft is None


def test_zero_friction_is_flagged_and_needs_no_rated_pressure():
    result = check((choice.PumpOption("a", 4, None, None, 900),), friction_share_of_rated_torque=0)
    assert result.pumps[0].pump_torque_lbf_ft == result.pumps[0].hydraulic_torque_lbf_ft
    assert "pump_friction_declared_zero" in result.diagnostics


def test_surface_torque_matches_rods_and_splits_over_the_range():
    fit = check(rod_sections=(ROD,)).pumps[0]
    for found, speed in ((fit.surface_torque_low_lbf_ft, fit.speed_low_rpm),
                         (fit.surface_torque_high_lbf_ft, fit.speed_high_rpm)):
        expected = rods.rod_torque((ROD,), hydraulic_torque_lbf_ft=fit.hydraulic_torque_lbf_ft,
                                   pump_friction_torque_lbf_ft=fit.pump_friction_torque_lbf_ft,
                                   speed_rpm=speed)
        assert found == expected.surface_torque_lbf_ft
    middle = (fit.surface_torque_low_lbf_ft + fit.surface_torque_high_lbf_ft) / 2
    part = check(rod_sections=(ROD,), surface_torque_limit_lbf_ft=middle).pumps[0]
    assert part.violates_in_part[-1] == "surface_torque_limit"
    below = check(rod_sections=(ROD,), surface_torque_limit_lbf_ft=1).pumps[0]
    assert "surface_torque_limit" in below.violates


def test_drag_outside_laminar_flow_is_unknown_not_refused():
    thin = rods.RodSection(3000, 1.25, 3.958, 1, 1.0)
    fit = check(rod_sections=(thin,), surface_torque_limit_lbf_ft=1e6).pumps[0]
    assert fit.surface_torque_high_lbf_ft is None and "surface_torque_limit" in fit.unknown


@pytest.mark.parametrize("changes, code", [
    ({"efficiency_range": None}, "invalid_efficiency_range"),
    ({"efficiency_range": (0.5,)}, "invalid_efficiency_range"),
    ({"efficiency_range": (0.5, 1.2)}, "invalid_efficiency_range"),
    ({"efficiency_range": (0.8, 0.5)}, "invalid_efficiency_range"),
    ({"friction_share_of_rated_torque": None}, "invalid_friction_share"),
    ({"friction_share_of_rated_torque": -0.1}, "invalid_friction_share"),
    ({"intake_rate_with_diluent_bbl_day": 0}, "invalid_rate"),
    ({"intake_rate_with_diluent_bbl_day": 1e308, "efficiency_range": (1e-10, 1)}, "numeric_range"),
    ({"discharge_pressure_psia": 100}, "invalid_pressure"),
    ({"rod_sections": ()}, "invalid_sections"),
    ({"surface_torque_limit_lbf_ft": 0, "rod_sections": (ROD,)}, "invalid_torque_limit"),
    ({"surface_torque_limit_lbf_ft": 900}, "incomplete_surface_torque_inputs"),
])
def test_refusals(changes, code):
    with pytest.raises(WellkitError) as error:
        check(**changes)
    assert error.value.code == code


@pytest.mark.parametrize("options, code", [
    ((), "invalid_options"), (("a",), "invalid_options"), ((PUMP, PUMP), "repeated_pump_name")])
def test_option_list_refusals(options, code):
    with pytest.raises(WellkitError) as error:
        check(options)
    assert error.value.code == code


@pytest.mark.parametrize("arguments, code", [
    (("", 4, 1, 1, 1), "invalid_name"), (("a", 0, 1, 1, 1), "invalid_displacement"),
    (("a", 4, 0, 1, 1), "invalid_rated_pressure"), (("a", 4, 1, 0, 1), "invalid_speed"),
    (("a", 4, 1, 1, 0), "invalid_torque_limit")])
def test_pump_refusals(arguments, code):
    with pytest.raises(WellkitError) as error:
        choice.PumpOption(*arguments)
    assert error.value.code == code


def test_a_missing_limit_or_share_is_not_defaulted():
    with pytest.raises(TypeError):
        choice.PumpOption("a", 4, 2000, 250)
    reply = call("pump_choice.check_pumps", {"options": [to_dict(PUMP)]})
    assert not reply["ok"]


def reviewed(pump, **changes):
    duty = dict(intake_rate_with_diluent_bbl_day=300, intake_pressure_psia=200, discharge_pressure_psia=2200,
                efficiency_range=(0.5, 0.8), friction_share_of_rated_torque=0.2)
    return choice.check_pumps((pump,), **(duty | changes)).pumps[0]


THIN = rods.RodSection(3000, 1.0, 2.992, 1, 1.0)


def test_hydraulic_torque_alone_breaks_a_limit_when_friction_is_unknown():
    fit = reviewed(choice.PumpOption("a", 2.0, None, 300, 100))
    assert "pump_torque_limit" in fit.violates and "pump_torque_limit" not in fit.unknown
    assert fit.pump_torque_lbf_ft is None and fit.pump_torque_margin_lbf_ft is None


@pytest.mark.parametrize("rated", [3000, None])
def test_torque_above_the_surface_limit_is_broken_even_without_drag(rated):
    fit = reviewed(choice.PumpOption("a", 2.0, rated, 300, None), rod_sections=(THIN,),
                   surface_torque_limit_lbf_ft=50)
    assert "surface_torque_limit" in fit.violates
    assert "surface_torque_limit" not in fit.unknown
    assert fit.surface_torque_high_lbf_ft is None


def test_drag_counts_against_the_surface_limit_when_friction_is_unknown():
    pump = choice.PumpOption("a", 2.0, None, None, None)
    thick = rods.RodSection(3000, 1.0, 2.992, 2000, 1.0)
    bare = reviewed(pump).hydraulic_torque_lbf_ft
    slow, fast = (rods.rod_torque((thick,), hydraulic_torque_lbf_ft=bare,
                                  pump_friction_torque_lbf_ft=0, speed_rpm=speed)
                  .surface_torque_lbf_ft for speed in (300 / (2 * 0.8), 300 / (2 * 0.5)))
    assert bare < slow < fast
    whole = reviewed(pump, rod_sections=(thick,), surface_torque_limit_lbf_ft=(bare + slow) / 2)
    assert "surface_torque_limit" in whole.violates
    part = reviewed(pump, rod_sections=(thick,), surface_torque_limit_lbf_ft=(slow + fast) / 2)
    assert "surface_torque_limit" in part.violates_in_part
    # Unknown friction could still break it at the higher efficiencies too.
    assert "surface_torque_limit" in part.unknown
    assert whole.surface_torque_low_lbf_ft is None
