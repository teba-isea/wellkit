from dataclasses import replace
from datetime import date
from math import log

import pytest

from wellkit.production_clock import MonthlyReport
from wellkit.statistical_batch import Group, MedianPrior, WellInput, forecast_batch
from wellkit.statistical_decline import FitOptions


NOV, DEC, JAN, ISSUE, END = (date(2023, 11, 1), date(2023, 12, 1), date(2024, 1, 1),
                             date(2024, 1, 10), date(2024, 2, 14))


def _well(key, rate):
    reports = tuple(MonthlyReport(start, end, end, rate * (end-start).days, (end-start).days)
                    for start, end in ((NOV, DEC), (DEC, JAN), (JAN, ISSUE)))
    options = FitOptions(prior=None, bounds=((8., 13.), (log(200.),)*2, (0., 0.),
                                             (.2, .2), (0., 0.), (2., 2.)))
    return WellInput(key, NOV, reports, options=options)


def _run(wells, group, *, clock="productive"):
    batch = forecast_batch(wells, (group,), cutoff=ISSUE, horizon=END,
                           clock=clock, time_unit="day", seed=2**64 - 1, simulations=25)
    return batch.groups[0]


def test_median_prior_refits_free_coordinate_within_each_well_bounds():
    low, high = _well("low", 70.), _well("high", 170.)
    group = _run((low, high), Group("field", ("low", "high"), MedianPrior(strength=20.)))
    high_result, low_result = group.wells
    assert group.included_ids == ("high", "low")
    for item in group.wells:
        theta = item.fit.theta[0]
        assert 8. <= theta <= 13.
        assert item.fit.theta[1:] == item.pilot.theta[1:]
    center = group.median_theta[0]
    assert high_result.pilot.theta[0] > high_result.fit.theta[0] > center
    assert low_result.pilot.theta[0] < low_result.fit.theta[0] < center


def test_empty_pooled_group_cannot_supply_a_prior():
    group = _run((), Group("empty", (), MedianPrior(1.)))
    assert group.error_code == "insufficient_pool"
    assert group.wells == group.included_ids == group.months == ()
    assert group.median_theta is None


def test_partial_month_alignment_and_unknown_productive_age():
    a, b = _well("A", 70.), _well("B", 170.)
    b = replace(b, reports=b.reports[:-1])
    group = _run((a, b), Group("field", ("A", "B")))
    assert group.included_ids == ("A",)
    assert group.wells[1].error_code == "unknown_cutoff_age"
    assert group.wells[1].pilot.exclusions == ((JAN, "incomplete_coverage"),)
    assert group.wells[1].pilot.cutoff_age is None
    feb = date(2024, 2, 1)
    assert [(row.month, row.start, row.stop) for row in group.months] == [
        (JAN, ISSUE, feb), (feb, feb, END),
    ]
    calendar = _run((a, b), Group("field", ("A", "B")), clock="calendar")
    assert calendar.included_ids == ("A", "B")
    assert calendar.wells[1].fit.exclusions == ((JAN, "incomplete_coverage"),)
    assert {item.seed for item in calendar.wells} == {2**64 - 1, 0}
    assert calendar.months[1].cumulative.mean == pytest.approx(
        sum(row.monthly.mean for row in calendar.months))
