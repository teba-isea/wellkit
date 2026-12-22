from datetime import date, timedelta

import pytest

from wellkit import WellkitError, series
from wellkit import production_clock as clock

START = date(2024, 1, 17)
STOP = date(2024, 2, 1)
PERIOD = series.Period(START, STOP)


def test_partial_month_is_a_complete_declared_period():
    periods = [PERIOD, series.Period(STOP, date(2024, 2, 3))]
    cutoff = periods[-1].stop
    rows = clock.prepare_interval_history(
        [clock.IntervalReport(START, STOP, STOP, 1500, 15)],
        periods=periods, start=START, cutoff=cutoff,
    )
    row, gap = rows
    assert row.period == PERIOD
    assert row.active_rate == row.calendar_rate == 100
    assert row.calendar_age_days == row.productive_age_days == 7.5
    assert row.exclusion is None
    assert gap.period == periods[-1]
    assert gap.exclusion == "missing_report"
    assert gap.productive_age_days is None


@pytest.mark.parametrize(("periods", "message"), [
    ([PERIOD, series.Period(STOP - timedelta(days=1), STOP)], "overlap"),
    ([series.Period(START + timedelta(days=1), STOP)], "undeclared"),
    ([series.Period(START, STOP - timedelta(days=1))], "undeclared"),
    ([series.Period(START, START + timedelta(days=1)),
      series.Period(START + timedelta(days=2), STOP)], "undeclared"),
])
def test_periods_must_partition_the_history(periods, message):
    with pytest.raises(WellkitError, match=message):
        clock.prepare_interval_history([], periods=periods, start=START, cutoff=STOP)


def test_released_report_must_match_a_period_exactly():
    report = clock.IntervalReport(START + timedelta(days=1), STOP, STOP, 1500, 14)
    with pytest.raises(WellkitError, match="match"):
        clock.prepare_interval_history([report], periods=[PERIOD], start=START, cutoff=STOP)


def test_reports_outside_history_and_releases_after_cutoff_are_ignored():
    reports = [
        clock.IntervalReport(START - timedelta(days=1), START, START, 50, 1),
        clock.IntervalReport(START, STOP, STOP + timedelta(days=1), -1, -1),
    ]
    row, = clock.prepare_interval_history(reports, periods=[PERIOD], start=START, cutoff=STOP)
    assert row.exclusion == "missing_report"


def test_duplicate_release_is_ambiguous():
    report = clock.IntervalReport(START, STOP, STOP, 1500, 15)
    with pytest.raises(WellkitError, match="duplicate release"):
        clock.prepare_interval_history([report, report], periods=[PERIOD], start=START, cutoff=STOP)
