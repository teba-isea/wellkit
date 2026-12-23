from datetime import date, datetime
from math import exp, inf, nextafter
from sys import float_info

import pytest

from wellkit import WellkitError, dumps, loads
from wellkit.decline import Arps, ArpsProfile, ArpsSegment, forecast


ANCHOR = date(2024, 2, 1)


def test_extended_model_keeps_the_stable_arps_domain_and_calendar_behavior():
    with pytest.raises(WellkitError, match="between|in"):
        Arps(ANCHOR, 50, 0.02, 1.2)
    stable = Arps(ANCHOR, 50, 0.02, 0.5)
    extended = ArpsProfile(ANCHOR, 50, 0.02, 0.5)
    for old, new in zip(forecast(stable, as_of=date(2024, 1, 31), months=2),
                        forecast(extended, as_of=date(2024, 1, 31), months=2)):
        assert old.month_end == new.month_end
        assert old.rate_bbl_day == pytest.approx(new.rate_bbl_day)
        assert old.volume_bbl == pytest.approx(new.volume_bbl)


@pytest.mark.parametrize("b", [0, 5e-324, nextafter(1, 0), 1, nextafter(1, 2), 2.5])
def test_degenerations_and_local_integration(b):
    curve = ArpsProfile(ANCHOR, 60, 0.02, b)
    assert curve.time_at_rate(60) == 0
    assert curve.volume_between_days(9, 9) == 0
    assert curve.cumulative_at_days(0) == 0
    assert curve.diagnostics_at_days(0).beta == 0
    stop = nextafter(40.0, inf)
    assert curve.volume_between_days(40, stop) == pytest.approx(
        (stop - 40) * curve.rate_at_days(40), rel=2e-13, abs=0)
    assert curve.time_at_rate(curve.rate_at_days(9.25)) == pytest.approx(9.25)
    if 0 < b < 1e-300:
        assert curve.rate_at_days(9.25) == pytest.approx(60 * exp(-0.02 * 9.25))


def test_large_rate_preserves_representable_exponential_tail():
    curve = ArpsProfile(ANCHOR, 1e300, 1, 0)
    assert curve.rate_at_days(750) == pytest.approx(exp(-59.22447210178632), rel=1e-12, abs=0)
    assert curve.volume_between_days(750, 751) == pytest.approx(
        curve.rate_at_days(750) * (1 - exp(-1)), rel=1e-12, abs=0)


@pytest.mark.parametrize("operation, code", [
    (lambda c: c.rate_at_days(-1), "invalid_time"),
    (lambda c: c.volume_between_days(2, 1), "invalid_interval"),
    (lambda c: c.rate_at_days(True), "invalid_time"),
    (lambda c: c.diagnostics_at_days(inf), "invalid_time"),
    (lambda c: c.rate(datetime(2024, 2, 1)), "invalid_date"),
    (lambda c: c.rate(date(2024, 1, 31)), "before_anchor"),
    (lambda c: c.time_at_rate(-1), "invalid_rate"),
    (lambda c: c.time_at_rate(0), "unreachable_rate"),
    (lambda c: c.time_at_rate(61), "unreachable_rate"),
])
def test_profile_rejections(operation, code):
    with pytest.raises(WellkitError) as caught:
        operation(ArpsProfile(ANCHOR, 60, 0.02, 2))
    assert caught.value.code == code


def test_extreme_nonrepresentable_values_raise_typed_errors():
    curve = ArpsProfile(ANCHOR, 1, 1e308, 2)
    with pytest.raises(WellkitError) as caught:
        curve.rate_at_days(2)
    assert caught.value.code == "numeric_range"
    with pytest.raises(WellkitError) as caught:
        ArpsProfile(ANCHOR, 1e308, 0, 1).cumulative_at_days(2)
    assert caught.value.code == "numeric_range"


def test_arps_records_round_trip_through_json():
    curve = ArpsProfile(ANCHOR, 50, 0.02, 2, segments=(ArpsSegment(3, q0_bbl_day=0),))
    for record in (curve, curve.diagnostics_at_days(0)):
        assert loads(dumps(record)) == record


def test_hyperbolic_and_terminal_knots_inherit_rate_and_decline():
    initial = ArpsProfile(ANCHOR, 125, 0.1, 2)
    switched = ArpsProfile(ANCHOR, 125, 0.1, 2, segments=(ArpsSegment(5, b=0.5),),
                           terminal_decline_per_day=0.025)
    assert switched.knots_days == (0, 5, 45)
    assert switched.rate_at_days(5) == initial.rate_at_days(5)
    assert switched.diagnostics_at_days(5).decline_per_day == 0.05
    assert switched.diagnostics_at_days(45).decline_per_day == 0.025
    assert switched.diagnostics_at_days(45).b == 0
    assert switched.rate_at_days(45) == pytest.approx(initial.rate_at_days(5) / 4)
    for knot in switched.knots_days[1:]:
        below, above = nextafter(knot, 0), nextafter(knot, inf)
        assert switched.rate_at_days(below) == pytest.approx(switched.rate_at_days(above))
        assert switched.time_at_rate(switched.rate_at_days(knot)) == knot
        assert switched.cumulative_at_days(below) == pytest.approx(switched.cumulative_at_days(above))
    volumes = [switched.volume_between_days(a, z) for a, z in [(1, 5), (5, 45), (45, 60)]]
    assert switched.volume_between_days(1, 60) == pytest.approx(sum(volumes))


@pytest.mark.parametrize("b", [0, 0.5, 2])
def test_terminal_at_initial_decline_has_no_duplicate_knot(b):
    curve = ArpsProfile(ANCHOR, 100, 0.05, b, terminal_decline_per_day=0.05)
    assert curve.knots_days == (0,)
    assert curve.diagnostics_at_days(0).b == 0
    assert curve.rate_at_days(20) == pytest.approx(100 * exp(-1))


def test_same_exponent_transition_preserves_the_curve():
    original = ArpsProfile(ANCHOR, 90, 0.08, 3)
    partition = ArpsProfile(ANCHOR, 90, 0.08, 3, segments=(ArpsSegment(7.5, b=3),))
    assert original.rate_at_days(30) == pytest.approx(partition.rate_at_days(30), rel=1e-14)
    assert original.cumulative_at_days(30) == pytest.approx(partition.cumulative_at_days(30), rel=1e-14)


def test_growth_to_plateau_preserves_volume_and_has_right_hand_diagnostics():
    # With b=-1, the signed Arps law is linear and integrates to a trapezoid.
    growing = ArpsProfile(ANCHOR, 100, -0.1, -1, end_days=10)
    curve = ArpsProfile(ANCHOR, 100, -0.1, -1,
                        segments=(ArpsSegment(10, b=0, decline_per_day=0),))
    assert growing.diagnostics_at_days(5).decline_per_day == pytest.approx(-0.1 / 1.5)
    assert growing.diagnostics_at_days(5).beta == pytest.approx(-1 / 3)
    assert growing.diagnostics_at_days(5).b == -1
    assert growing.time_at_rate(150) == pytest.approx(5)
    assert curve.rate_at_days(10) == pytest.approx(200)
    assert curve.diagnostics_at_days(10).b is None
    assert curve.diagnostics_at_days(10).beta == 0
    assert curve.volume_between_days(5, 15) == pytest.approx(1875)
    for rate in (nextafter(growing.rate_at_days(10), inf), 99):
        with pytest.raises(WellkitError) as caught:
            growing.time_at_rate(rate)
        assert caught.value.code == "unreachable_rate"
    assert curve.time_at_rate(150) == pytest.approx(5)
    with pytest.raises(WellkitError) as caught:
        curve.time_at_rate(curve.rate_at_days(10))
    assert caught.value.code == "flat_rate"
    with pytest.raises(WellkitError) as caught:
        growing.volume_between_days(11, 11)
    assert caught.value.code == "outside_profile"


@pytest.mark.parametrize("decline, b, options, code", [
    (-0.1, -1, {}, "invalid_model"),
    (-0.1, 0, {}, "invalid_model"),
    (0.1, -1, {"end_days": 2}, "invalid_model"),
    (0, -1, {"end_days": 2}, "invalid_model"),
    (float("nan"), 1, {}, "invalid_model"),
    (0.1, float("inf"), {}, "invalid_model"),
    (0.1, 1, {"end_days": 0}, "invalid_time"),
    (0.1, 1, {"segments": []}, "invalid_transition"),
    (0.1, 1, {"segments": (object(),)}, "invalid_transition"),
    (-0.1, -1, {"segments": (ArpsSegment(2, b=1),)}, "invalid_transition"),
    (0.1, 1, {"segments": (ArpsSegment(1, b=-1),)}, "invalid_transition"),
    (0.1, 1, {"segments": (ArpsSegment(1, decline_per_day=-0.1),)}, "invalid_transition"),
    (0.1, 1, {"segments": (ArpsSegment(1, b=1), ArpsSegment(1, b=0))}, "invalid_transition"),
    (0.1, 1, {"segments": (ArpsSegment(1, b=0),), "end_days": 1}, "invalid_transition"),
    (0.1, 1, {"terminal_decline_per_day": 0.2}, "invalid_terminal_decline"),
    (0.1, 0, {"terminal_decline_per_day": 0.05}, "invalid_terminal_decline"),
    (0.1, 1, {"terminal_decline_per_day": 0.05, "end_days": 10}, "invalid_terminal_decline"),
    (-0.1, -1, {"terminal_decline_per_day": 0.05, "end_days": 10}, "invalid_terminal_decline"),
    (0.1, 1, {"terminal_decline_per_day": 5e-324}, "numeric_range"),
    (-1, -0.001, {"end_days": 1e10}, "numeric_range"),
])
def test_profile_splice_rejections(decline, b, options, code):
    with pytest.raises(WellkitError) as caught:
        ArpsProfile(ANCHOR, 100, decline, b, **options)
    assert caught.value.code == code


@pytest.mark.parametrize("age, kwargs", [
    (0, {}), (inf, {}), (1, {"b": float("nan")}), (1, {"q0_bbl_day": -1}),
    (1, {"decline_per_day": inf}),
])
def test_invalid_segment_parameters(age, kwargs):
    with pytest.raises(WellkitError) as caught:
        ArpsSegment(age, **kwargs)
    assert caught.value.code == "invalid_transition"
    assert caught.value.field


def test_segment_may_raise_b_and_reset_decline():
    curve = ArpsProfile(ANCHOR, 100, 0.1, 0.5,
                        segments=(ArpsSegment(5, b=2, decline_per_day=0.02),))
    assert curve.diagnostics_at_days(5).b == 2
    assert curve.diagnostics_at_days(5).decline_per_day == 0.02


def test_growth_splice_rejects_an_overflowing_positive_rate():
    with pytest.raises(WellkitError) as caught:
        ArpsProfile(ANCHOR, float_info.max, -1e-14, -1,
                    segments=(ArpsSegment(1, b=1, decline_per_day=0.1),))
    assert caught.value.code == "numeric_range"
