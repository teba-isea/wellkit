from dataclasses import FrozenInstanceError
from datetime import date, datetime
from decimal import Decimal
from fractions import Fraction
from math import copysign, inf, nan, nextafter
from sys import float_info

import pytest

from wellkit import WellkitError, call, decline, production, to_dict


JAN = date(2024, 1, 1)
FEB = date(2024, 2, 1)
MAR = date(2024, 3, 1)
APR = date(2024, 4, 1)
CUTOFF = date(2024, 4, 30)
UNITS = {"volume_basis": "surface", "volume_unit": "bbl"}


def report(month=MAR, volume=31, hours=None, complete=True):
    return production.AvailabilityVolume(decline.MonthlyVolume(month, volume, complete), hours)


def audit(history, **kwargs):
    return production.audit_monthly_history(history, **({"as_of": CUTOFF} | UNITS | kwargs))


class SinglePass:
    def __init__(self, rows):
        self.rows = iter(rows)
        self.entered = False

    def __iter__(self):
        assert not self.entered
        self.entered = True
        return self

    def __next__(self):
        return next(self.rows)


def test_frozen_ledger_preserves_originals_and_distinguishes_all_gap_counts():
    first = report(FEB, 145, 348)
    latest = report(APR, 300, None)
    result = audit(SinglePass([latest, first]), start=JAN, as_of=date(2024, 5, 31))
    assert result.last_observed is latest.observation
    assert result.rows[1].volume_bbl is first.observation.volume_bbl
    assert result.rows[1].on_stream_hours is first.on_stream_hours
    assert result.rows[1].review_reasons == ("limited_hours",)
    assert result.rows[3].used_for_persistence
    assert result.rows[3].availability_omission_reason == "unknown_hours"
    assert result.rows[3].review_reasons == ()
    assert (result.leading_missing, result.internal_missing, result.trailing_missing) == (1, 1, 1)
    assert result.months_since_last_observation == 1
    assert result.review_required
    with pytest.raises(FrozenInstanceError):
        result.review_required = False
    with pytest.raises(FrozenInstanceError):
        result.rows[1].volume_bbl = 0


@pytest.mark.parametrize("year, days", [(1900, 28), (2000, 29), (2100, 28)])
def test_gregorian_century_february(year, days):
    result = audit([report(date(year, 2, 1), days, 24 * days)], as_of=date(year, 2, days))
    row, = result.rows
    assert row.calendar_days == days
    assert row.calendar_rate_bbl_day == row.producing_rate_bbl_day == 1
    assert row.equivalent_bbl == days
    assert not result.review_required


def test_last_representable_cutoff_allows_later_excluded_label():
    month = date(9999, 11, 1)
    excluded = date(9999, 12, 1)
    result = audit([report(excluded, nan), report(month)], as_of=date(9999, 11, 30))
    assert result.effective_start == month
    assert result.excluded_after == (excluded,)


def test_unknown_hours_do_not_force_review_or_assign_an_operating_event():
    result = audit([report(JAN, 3100, 744), report(FEB, 1, None), report(MAR, 3100, 744)],
                   as_of=date(2024, 3, 31))
    assert not result.review_required
    assert result.effective_start == JAN
    assert tuple(row.exposure for row in result.rows) == ("active", "unknown", "active")
    assert not any(row.review_reasons for row in result.rows)


def test_unknown_hours_with_signed_zero_keeps_report_and_requires_review():
    entry = report(APR, -0.0)
    result = audit([report(MAR), entry])
    row = result.rows[-1]
    assert copysign(1, row.volume_bbl) == -1
    assert result.last_observed is entry.observation
    assert row.exposure == "unknown"
    assert row.measured_zero is True
    assert row.review_reasons == ("measured_zero",)
    assert row.used_for_persistence is True
    assert result.review_required


@pytest.mark.parametrize("kwargs, code, field", [
    ({"as_of": datetime(2024, 4, 30)}, "invalid_month", "as_of"),
    ({"as_of": APR}, "invalid_month", "as_of"),
    ({"as_of": date.max}, "calendar_domain", "as_of"),
    ({"start": datetime(2024, 1, 1)}, "invalid_month", "start"),
    ({"start": date(2024, 1, 2)}, "invalid_month", "start"),
    ({"start": date(2024, 5, 1)}, "invalid_window", "start"),
    ({"as_of": APR, "volume_unit": "m3"}, "invalid_unit", "volume_unit"),
    ({"volume_basis": "reservoir", "volume_unit": "m3"}, "invalid_unit", "volume_basis"),
])
def test_controls_are_checked_before_history(kwargs, code, field):
    with pytest.raises(WellkitError) as caught:
        audit(None, **kwargs)
    assert (caught.value.code, caught.value.field) == (code, field)
    assert caught.value.context is None


@pytest.mark.parametrize("history, code, field, index", [
    (None, "invalid_observation", "history", None),
    ([report().observation], "invalid_observation", "history", 0),
    ([production.AvailabilityVolume(None, None)], "invalid_observation", "observation", 0),
    ([report(datetime(2024, 5, 1))], "invalid_month", "month", 0),
    ([report(complete=1, volume=-1, hours=-1)], "partial_month", "complete", 0),
    ([report(volume=-1, hours=-1)], "invalid_volume", "volume_bbl", 0),
    ([report(hours=-1), report(volume=-1)], "invalid_availability", "on_stream_hours", 0),
    ([report(), report(complete=False)], "duplicate_month", "month", 1),
    ([report(date(2024, 5, 1), nan, nan, False)], "insufficient_data", "history", None),
])
def test_request_and_row_error_order(history, code, field, index):
    with pytest.raises(WellkitError) as caught:
        audit(history)
    assert (caught.value.code, caught.value.field) == (code, field)
    assert caught.value.context == ({"index": index} if index is not None else None)


@pytest.mark.parametrize("value", [True, nan, inf, -inf, 10**400, "1", Fraction(1), Decimal("1")])
@pytest.mark.parametrize("field, code", [("volume", "invalid_volume"), ("hours", "invalid_availability")])
def test_invalid_numeric_input(value, field, code):
    with pytest.raises(WellkitError) as caught:
        audit([report(**{field: value})])
    assert caught.value.code == code
    assert caught.value.context == {"index": 0}


def test_full_hours_tiny_hours_and_maximum_volume_stay_finite_when_defined():
    # Multiplying the maximum float by 24 or by 744 first would overflow.
    result = audit([report(MAR, float_info.max, 744), report(APR, 0, nextafter(0, 1))])
    assert result.rows[0].equivalent_bbl == float_info.max
    assert result.rows[0].producing_rate_bbl_day == result.rows[0].calendar_rate_bbl_day
    assert result.rows[1].producing_rate_bbl_day == result.rows[1].equivalent_bbl == 0


def test_subnormal_calendar_rounding_ties_to_even():
    smallest = nextafter(0, 1)
    # April's 30-day denominator puts 45 subnormal units exactly at the tie.
    row, = audit([report(APR, 45 * smallest, 720)]).rows
    assert row.calendar_rate_bbl_day == row.producing_rate_bbl_day == 2 * smallest
    assert row.equivalent_bbl == 45 * smallest
    with pytest.raises(WellkitError) as caught:
        audit([report(APR, 15 * smallest, 720)])
    assert (caught.value.code, caught.value.field) == ("numeric_range", "calendar_rate_bbl_day")


def test_binary64_calculation_preserves_original_integer():
    volume = 2**53 + 1
    row, = audit([report(APR, volume, 720)]).rows
    assert type(row.volume_bbl) is int and row.volume_bbl == volume
    assert row.equivalent_bbl == float(2**53)


def test_audit_stays_outside_the_json_contract():
    result = audit([report(APR)])
    assert call("production.audit_monthly_history", {})["error"]["code"] == "unknown_operation"
    for record in (result, result.rows[0]):
        with pytest.raises(WellkitError) as caught:
            to_dict(record)
        assert caught.value.code == "unsupported_serialization"
