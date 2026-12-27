"""Downtime that a record holds is used or said to be unseen; two refusals name the next step."""

from datetime import date

import pytest

from wellkit import WellkitError, changes, pumped_test as pt, rods

ERRORS = {"liquid_with_diluent_stb_day": 0.05, "water_fraction": 0.05, "speed_rpm": 0.01,
          "diluent_rate_stb_day": 0.05, "displacement_bbl_day_per_rpm": 0.01,
          "uptime_fraction": 0.02}


def _explain(first=None, second=None):
    """The errors always name uptime; a pair without it ignores that entry."""
    tests = tuple(pt.PumpedWellTest(
        well="w", date=date(2024, month, 1), speed_rpm=150, liquid_with_diluent_stb_day=600.0,
        water_rate_stb_day=50.0, oil_rate_stb_day=450.0, diluent_rate_stb_day=100.0, diluent_injection="below_pump",
        displacement_bbl_day_per_rpm=5, uptime_fraction=uptime)
        for month, uptime in ((1, first), (2, second)))
    return changes._explain_latest(
        {"w": tests}, as_of=date(2024, 2, 5), min_days=10, max_days=90, maximum_test_age_days=90,
        balance_tolerance=0.05, relative_errors=ERRORS)[0]


def test_downtime_in_the_record_is_a_cause():
    row = _explain(1.0, 0.5)
    assert row.change.rate_basis == "calendar_day"
    assert row.change.change_stb_day == pytest.approx(-225.0)
    assert row.diagnostics == ()


@pytest.mark.parametrize("uptimes, code", [((None, None), "downtime_not_seen"),
                                           ((None, 0.5), "uptime_in_one_test_only")])
def test_downtime_it_cannot_see_is_said(uptimes, code):
    row = _explain(*uptimes)
    assert row.change.rate_basis == "producing_day"
    assert row.diagnostics == (code,)


def test_laminar_drag_refusal_names_the_next_step():
    section = rods.RodSection(length_ft=3000, rod_diameter_in=1, tubing_inner_diameter_in=3.5,
                              viscosity_cp=1, fluid_specific_gravity=1)
    with pytest.raises(WellkitError, match="check viscosity_cp") as error:
        rods.rod_torque((section,), hydraulic_torque_lbf_ft=100, pump_friction_torque_lbf_ft=50,
                        speed_rpm=300)
    assert error.value.code == "rod_drag_not_laminar"
