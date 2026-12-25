"""The interpolation checks of 5AB against synthetic calendar arithmetic."""

from datetime import date
from math import isclose

from wellkit import production_clock as clock
from wellkit_preview.production_clock import HistoryInterpolation, interpolate_monthly_history


JAN, FEB, MAR, APR, MAY, JUN, JUL, AUG, SEP, OCT = (
    date(2024, month, 1) for month in range(1, 11)
)


def reports():
    return (
        clock.MonthlyReport(JAN, FEB, FEB, 1200, 10),
        clock.MonthlyReport(FEB, MAR, MAR, None, 15),
        clock.MonthlyReport(MAR, APR, APR, 1200, 20),
        clock.MonthlyReport(APR, MAY, MAY, 0, 0),
        clock.MonthlyReport(MAY, JUN, JUN, 0, 10),
        clock.MonthlyReport(JUN, JUL, JUL, 450, 10),
        clock.MonthlyReport(JUL, AUG, AUG, None, 10),
        clock.MonthlyReport(AUG, SEP, OCT, 300, 10),
        clock.MonthlyReport(JAN, FEB, SEP, 9600, 10),
    )


def check_candidate():
    policy = HistoryInterpolation(1, estimate_exposure=True)
    training = clock.prepare_monthly_history(iter(reports()), start=JAN, cutoff=AUG)
    filled = interpolate_monthly_history(training, interpolation=policy)
    jan, feb, mar, apr, may, jun, jul = training
    _, feb_fill, _, apr_fill, may_fill, _, jul_fill = filled
    (aug,) = clock.prepare_monthly_history(reports(), start=AUG, cutoff=SEP, as_of=OCT)
    assert tuple(row.observed for row in filled) == training

    # Leap February midpoint is precisely halfway from January to March.
    assert (jan.calendar_age_days, feb.calendar_age_days, mar.calendar_age_days) == (15.5, 45.5, 75.5)
    assert (feb.productive_age_days, apr.productive_age_days, jun.productive_age_days) == (17.5, 45, 60)
    estimate = feb_fill.estimate
    assert estimate.anchor_months == (JAN, MAR)
    assert estimate.active_days is None and estimate.active_rate == 90 and estimate.volume == 1350
    assert isclose(estimate.calendar_rate * 29, 1350, rel_tol=1e-14)
    assert feb.missing_volume and feb.exclusion == "missing_volume" and mar.restart
    assert apr.closed and apr_fill.estimate is None and apr.exclusion == "closed"
    assert may.measured_zero and may_fill.estimate is None and may.exclusion == "measured_zero"
    assert jun.restart and jun.active_rate == 45
    assert jul_fill.estimate is None and jul_fill.interpolation_exclusion == "unbracketed"

    (unreleased,) = clock.prepare_monthly_history(reports(), start=AUG, cutoff=SEP)
    assert unreleased.exclusion == "missing_report"
    assert aug.volume == 300 and aug.calendar_age_days == 15.5
    assert aug.productive_age_days == 5
    assert sum(row.volume or 0 for row in training) == 2850

    # The bracket has a constant active rate of 20. A positive measured volume
    # of 300 needs 15 days, while 600 needs 30 and exceeds leap February.
    for volume, expected in ((300, 15), (600, None)):
        measured = clock.prepare_monthly_history(
            (clock.MonthlyReport(JAN, FEB, FEB, 100, 5),
             clock.MonthlyReport(FEB, MAR, MAR, volume, None),
             clock.MonthlyReport(MAR, APR, APR, 100, 5)),
            start=JAN, cutoff=APR,
        )
        rows = interpolate_monthly_history(measured, interpolation=policy)
        assert measured[1].active_days is None
        assert measured[2].cumulative_active_days is None
        assert measured[1].productive_age_days is measured[2].productive_age_days is None
        if expected is None:
            assert rows[1].estimate is None
            assert rows[1].interpolation_exclusion == "exposure_out_of_bounds"
        else:
            estimate = rows[1].estimate
            assert estimate.active_days == expected and estimate.volume is None
            assert estimate.active_rate * expected == volume


if __name__ == "__main__":
    check_candidate()
    print("Issue and later release, clock, interpolation and volume checks passed.")
