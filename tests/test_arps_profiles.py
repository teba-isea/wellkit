from datetime import date, datetime
from math import exp, inf, nextafter

import pytest

from wellkit import WellkitError, to_dict
from wellkit.decline import Arps, ArpsProfile, forecast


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
    (lambda c: c.time_at_rate(0), "invalid_rate"),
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


def test_experimental_arps_records_have_no_versioned_envelope():
    curve = ArpsProfile(ANCHOR, 50, 0.02, 2)
    for record in (curve, curve.diagnostics_at_days(0)):
        with pytest.raises(WellkitError) as caught:
            to_dict(record)
        assert caught.value.code == "unsupported_serialization"
