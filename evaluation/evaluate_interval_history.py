"""Check a declared partial month through the installed public history API."""

from datetime import date

from wellkit.production_clock import IntervalReport, prepare_interval_history
from wellkit.series import Period


def main():
    start, stop = date(2024, 1, 17), date(2024, 2, 1)
    period = Period(start, stop)
    row, = prepare_interval_history([IntervalReport(start, stop, stop, 1500, 15)],
                                    periods=[period], start=start, cutoff=stop)
    assert row.period == period and row.exclusion is None
    assert row.active_rate == 100 and row.calendar_age_days == 7.5
    print(f"Partial month: {row.active_rate:g} bbl/day at {row.calendar_age_days:g} days")


if __name__ == "__main__":
    main()
