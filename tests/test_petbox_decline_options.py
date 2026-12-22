"""Exercise splice windows, terminal limits and opt-in gap handling."""

import json
from datetime import date
from math import e, exp, inf, log, nextafter
from pathlib import Path

import pytest

from wellkit import WellkitError, decline as d, production as p, to_dict


CASES = json.loads((Path(__file__).parents[1] / "specs/cases/petbox-decline-options.json").read_text())
ANCHOR = date(2024, 1, 1)


def test_shut_in_and_flat_profile_case():
    case = CASES["arps"]
    curve = d.GeneralArpsProfile(
        ANCHOR, case["q0_bbl_day"], 0, 0, end_days=case["end_days"],
        segments=(d.ArpsSegment(case["shut_in_days"], q0_bbl_day=0),
                  d.ArpsSegment(case["restart_days"], q0_bbl_day=case["restart_rate_bbl_day"],
                                decline_per_day=0)),
    )
    assert curve.rate_at_days(case["shut_in_days"]) == 0
    assert curve.rate_at_days(nextafter(case["shut_in_days"], 0)) == case["q0_bbl_day"]
    assert curve.rate_at_days(case["restart_days"]) == case["restart_rate_bbl_day"]
    assert curve.cumulative_at_days(case["end_days"]) == case["cumulative_bbl"]
    for target, code in ((0, "flat_rate"), (case["unreachable_rate_bbl_day"], "unreachable_rate")):
        with pytest.raises(WellkitError) as error:
            curve.time_at_rate(target)
        assert error.value.code == code
    with pytest.raises(WellkitError):
        to_dict(curve)


def test_inverse_excludes_left_limit_of_reset_and_keeps_right_hand_knot():
    curve = d.GeneralArpsProfile(
        ANCHOR, 200, log(2), 0, end_days=2.5,
        segments=(d.ArpsSegment(1, q0_bbl_day=90, decline_per_day=.125, b=0),),
    )
    with pytest.raises(WellkitError) as error:
        curve.time_at_rate(100)
    assert error.value.code == "unreachable_rate"
    assert curve.time_at_rate(90) == 1
    assert curve.time_at_rate(curve.rate_at_days(2.5)) == 2.5
    assert curve.time_at_rate(120) == pytest.approx(log(200 / 120) / log(2))


def test_general_segments_inherit_local_decline_and_allow_exponential_growth():
    curve = d.GeneralArpsProfile(
        ANCHOR, 50, -.02, 0,
        segments=(d.ArpsSegment(12.5, b=-1),
                  d.ArpsSegment(23.5, q0_bbl_day=200, decline_per_day=.03, b=1.5)),
    )
    assert curve.rate_at_days(12.5) == pytest.approx(50 * exp(.25))
    assert curve.diagnostics_at_days(17.5).decline_per_day == pytest.approx(-.02 / 1.1)
    assert curve.diagnostics_at_days(23.5).b == 1.5
    forecast = d.forecast(curve, as_of=date(2024, 1, 31), months=1)
    assert forecast[1].volume_bbl == curve.volume_between_days(31, 60)


@pytest.mark.parametrize("segments", [
    (d.ArpsSegment(1, q0_bbl_day=0, b=1),),
    (d.ArpsSegment(1, q0_bbl_day=0), d.ArpsSegment(2, q0_bbl_day=100)),
    (d.ArpsSegment(1, decline_per_day=-.1),),
    (d.ArpsSegment(1), d.ArpsSegment(1)),
])
def test_invalid_splice(segments):
    with pytest.raises(WellkitError) as error:
        d.GeneralArpsProfile(ANCHOR, 100, .01, 1, segments=segments)
    assert error.value.code == "invalid_transition"


def test_smooth_equal_floor_and_zero_exponent_conversion():
    case = CASES["thm_equal_floor"]
    terminal = d.THMExponentialTerminal(annual_tangent=case["annual_tangent"])
    curve = d.SmoothTHM.from_annual_secant(
        q0_bbl_day=case["q0_bbl_day"], annual_secant=case["annual_tangent"],
        telf_days=30, initial_b=0, final_b=0, terminal=terminal,
    )
    assert curve.terminal_start_days == 0
    assert curve.D(0) == pytest.approx(case["decline_per_day"])
    assert curve.rate(case["elapsed_days"]) == pytest.approx(case["rate_bbl_day"])
    assert curve.b(0) == 0


def test_smooth_rejects_a_floor_above_initial_d():
    with pytest.raises(WellkitError) as error:
        d.SmoothTHM(q0_bbl_day=100, decline_per_day=.001, final_b=.6, telf_days=30,
                    terminal=d.THMExponentialTerminal(annual_tangent=.9))
    assert error.value.code == "invalid_terminal_decline"


@pytest.mark.parametrize("curve_type", [d.SegmentedTHM, d.SmoothTHM])
def test_timed_tail_preserves_state_and_has_right_hand_exponent(curve_type):
    telf = 20.125
    at = (e + 1) * telf
    kwargs = dict(q0_bbl_day=420, decline_per_day=.025, final_b=.6, telf_days=telf)
    model = curve_type(**kwargs, terminal=d.THMHyperbolicTerminal(at_days=at, b=.1))
    original = curve_type(**kwargs)
    if curve_type is d.SegmentedTHM:
        assert model.knots_days == (0, (e-1) * telf, at)
    assert model.b(nextafter(at, 0)) > .1
    assert model.b(at) == .1
    for method in ("rate", "cumulative", "D", "beta"):
        assert getattr(model, method)(at) == pytest.approx(getattr(original, method)(at))
    assert model.D(nextafter(at, inf)) == pytest.approx(model.D(at))
    assert model.volume(at - 1, at + 1) == pytest.approx(
        model.volume(at - 1, at) + model.volume(at, at + 1)
    )
    with pytest.raises(WellkitError) as error:
        curve_type(**kwargs, terminal=d.THMHyperbolicTerminal(at_days=at, b=.61))
    assert error.value.code == "invalid_terminal"


def test_manual_gap_keeps_measured_zero_and_calendar_clock():
    bounds = dict(q0_bounds_bbl_day=(10., 300.), annual_secant_bounds=(.2, .85),
                  final_b_bounds=(.5, 1.5), telf_bounds_days=(5., 50.))
    rows = tuple(d.MonthlyVolume(date(2024, month, 1), volume) for month, volume in
                 ((2, 3000), (4, 1500), (5, 0), (7, 1000)))
    kwargs = dict(as_of=date(2024, 8, 31), months=1, fallback="persistence",
                  window=p.MonthlyWindow(mode="manual", start=ANCHOR, stop=date(2024, 9, 1)))
    with pytest.raises(WellkitError) as missing:
        p.forecast_monthly_modular(rows, p.MonthlyTHM(**bounds), **kwargs)
    assert missing.value.code == "missing_month"
    model = p.MonthlyTHM(**bounds, gaps="skip")
    result = p.forecast_monthly_modular(rows, model, **kwargs)
    assert result.used_months == tuple(row.month for row in rows)
    assert result.midpoint_days == (0, 60.5, 91., 152.)
    assert result.zero_months == (date(2024, 5, 1),)
    with pytest.raises(WellkitError) as measured:
        p.forecast_monthly_modular(rows, model, **kwargs, zeros="reject")
    assert measured.value.code == "measured_zero"
