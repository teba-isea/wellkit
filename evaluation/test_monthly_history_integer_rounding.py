"""Exact integer and binary64 boundary controls through the public audit."""

from datetime import date
from sys import float_info

import pytest

from wellkit import WellkitError, decline, production


def march_row(volume, hours):
    report = production.AvailabilityVolume(
        decline.MonthlyVolume(date(2024, 3, 1), volume), hours
    )
    audit = production.audit_monthly_history(
        [report], as_of=date(2024, 3, 31), volume_basis="surface", volume_unit="bbl"
    )
    return audit.rows[0]


# Nearest binary64 values of the exact rational V/31 around the integer
# spacing boundary. The float in the last case already represents 2**53.
@pytest.mark.parametrize("volume, expected", [
    (2**53 - 1, "0x1.0842108421084p+48"),
    (2**53, "0x1.0842108421084p+48"),
    (2**53 + 1, "0x1.0842108421085p+48"),
    (2**53 + 2, "0x1.0842108421085p+48"),
    (2**53 + 3, "0x1.0842108421086p+48"),
    (float(2**53 + 1), "0x1.0842108421084p+48"),
])
def test_calendar_rate_at_integer_spacing_boundary(volume, expected):
    row = march_row(volume, None)
    assert row.volume_bbl is volume
    assert row.calendar_rate_bbl_day.hex() == expected


@pytest.mark.parametrize("hours", [348, 348.0])
@pytest.mark.parametrize("quantity, expected", [
    ("producing_rate_bbl_day", "0x1.1a7b9611a7b97p+49"),
    ("equivalent_bbl", "0x1.11a7b9611a7bap+54"),
])
def test_active_rate_and_equivalent_use_exact_integer(hours, quantity, expected):
    row = march_row(2**53 + 1, hours)
    assert row.on_stream_hours is hours
    # Rational values are 2*V/29 and 62*V/29. Both rounded outputs differ
    # from the corresponding outputs for V=2**53.
    assert getattr(row, quantity).hex() == expected


def test_integer_validation_at_binary64_overflow_threshold():
    # The midpoint between max binary64 and 2**1024 overflows on conversion.
    midpoint = int(float_info.max) + 2**970
    row = march_row(midpoint - 1, 744)
    assert row.volume_bbl == midpoint - 1
    assert row.equivalent_bbl == float_info.max
    with pytest.raises(WellkitError) as caught:
        march_row(midpoint, 744)
    assert (caught.value.code, caught.value.field) == ("invalid_volume", "volume_bbl")
