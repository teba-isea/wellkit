"""Exercise splice windows and terminal limits."""

import json
import re
from datetime import date
from math import e, exp, inf, log, nextafter
from pathlib import Path
from random import Random

import pytest

from wellkit import WellkitError, decline as d, dumps, loads


CASES = json.loads((Path(__file__).parents[1] / "specs/cases/petbox-decline-options.json").read_text())
ANCHOR = date(2024, 1, 1)
THM = dict(q0_bbl_day=500, final_b=0.75, telf_days=25)


def test_shut_in_and_flat_profile_case():
    case = CASES["arps"]
    curve = d.ArpsProfile(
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
    assert loads(dumps(curve)) == curve


def test_inverse_excludes_left_limit_of_reset_and_keeps_right_hand_knot():
    curve = d.ArpsProfile(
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
    curve = d.ArpsProfile(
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
        d.ArpsProfile(ANCHOR, 100, .01, 1, segments=segments)
    assert error.value.code == "invalid_transition"


def test_timed_tail_preserves_state_and_has_right_hand_exponent():
    telf = 20.125
    at = (e + 1) * telf
    kwargs = dict(q0_bbl_day=420, decline_per_day=.025, final_b=.6, telf_days=telf)
    model = d.SegmentedTHM(**kwargs, terminal=d.THMHyperbolicTerminal(at_days=at, b=.1))
    original = d.SegmentedTHM(**kwargs)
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
        d.SegmentedTHM(**kwargs, terminal=d.THMHyperbolicTerminal(at_days=at, b=.61))
    assert error.value.code == "invalid_terminal"


@pytest.mark.parametrize("terminal, code, field, limit", [
    (d.THMHyperbolicTerminal(at_days=92.9, b=0.2), "invalid_terminal", "terminal.at_days", (e + 1) * 25),
    (d.THMHyperbolicTerminal(at_days=24, b=0.2), "invalid_terminal", "terminal.at_days", (e + 1) * 25),
    (d.THMHyperbolicTerminal(at_days=400, b=0.8), "invalid_terminal", "terminal.b", 0.75),
    (d.THMExponentialTerminal(annual_tangent=0.95), "invalid_terminal_decline", "terminal.annual_tangent",
     0.75072466),
])
def test_a_terminal_that_cannot_start_is_refused_with_its_limit(terminal, code, field, limit):
    with pytest.raises(WellkitError) as caught:
        d.SegmentedTHM(decline_per_day=0.01, terminal=terminal, **THM)
    assert (caught.value.code, caught.value.field) == (code, field)
    assert repr(limit) in str(caught.value)


def test_the_limit_that_a_refusal_prints_is_accepted():
    rng = Random(3)
    for _ in range(400):
        final_b = rng.choice((0, rng.uniform(0, 2)))
        curve = dict(q0_bbl_day=500, decline_per_day=10**rng.uniform(-5, -2), telf_days=rng.uniform(2, 400),
                     final_b=final_b, initial_b=rng.uniform(final_b, 2))
        plain = d.SegmentedTHM(**curve)
        knot = plain.knots_days[-1]
        with pytest.raises(WellkitError) as caught:
            d.SegmentedTHM(**curve, terminal=d.THMExponentialTerminal(annual_tangent=1 - 1e-15))
        limit = float(re.search(r"at most (\S+),", str(caught.value))[1])
        for tangent in (limit, nextafter(limit, 0)):
            tail = d.SegmentedTHM(**curve, terminal=d.THMExponentialTerminal(annual_tangent=tangent))
            assert tail.knots_days[-1] == pytest.approx(knot, rel=1e-9)
            assert tail.D(3 * knot) == pytest.approx(plain.D(knot), rel=1e-9)


def test_a_terminal_on_the_last_knot_is_accepted():
    knot = (e + 1) * 25
    curve = d.SegmentedTHM(decline_per_day=0.01, terminal=d.THMHyperbolicTerminal(at_days=knot, b=0.2), **THM)
    assert (curve.knots_days[-1], curve.b(knot)) == (knot, 0.2)
