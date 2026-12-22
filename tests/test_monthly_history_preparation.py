"""Public behavior of issue-time and validation history windows."""

from dataclasses import replace
from datetime import date

import pytest

from wellkit import WellkitError
from wellkit.production_clock import HistoryInterpolation, MonthlyReport, prepare_monthly_windows

JAN, FEB, MAR, APR, MAY, JUN, JUL, AUG = (
    date(2024, month, 1) for month in range(1, 9)
)


def test_split_selects_versions_before_normalizing_and_preserves_holdout():
    jan = MonthlyReport(JAN, FEB, FEB, 310, 31)
    mar = MonthlyReport(MAR, APR, APR, 150, 15)
    reports = [
        replace(jan, through=JAN, volume=-1, available_on=JAN),
        jan,
        MonthlyReport(FEB, MAR, MAR, None, 10),
        mar,
        MonthlyReport(APR, MAY, MAY, 200, 10),
        MonthlyReport(MAY, JUN, JUN, None, 10),
        MonthlyReport(JUN, JUL, JUL, 300, 15),
        MonthlyReport(JUL, AUG, AUG, 0, 0),
    ]
    changed = [
        replace(jan, volume=-50, available_on=MAY),
        replace(mar, volume=500, available_on=JUN),
        MonthlyReport(JUN, JUL, AUG, 450, 15),
        *reversed(reports),
    ]
    args = dict(start=JAN, cutoff=APR, validation_end=AUG, validation_as_of=AUG,
                interpolation=HistoryInterpolation(1))
    original = prepare_monthly_windows(reports, **args)
    revised = prepare_monthly_windows(iter(changed), **args)
    assert revised.training == original.training
    assert (revised.training.start, revised.training.stop, revised.training.as_of) == (JAN, APR, APR)
    assert (revised.validation.start, revised.validation.stop, revised.validation.as_of) == (APR, AUG, AUG)
    apr, may, jun, jul = revised.validation.rows
    assert apr.observed.volume == 200 and apr.productive_age_days == 5
    assert may.observed.missing_volume and may.estimate is None
    assert may.interpolation_exclusion is None
    assert jun.observed.available_on == AUG and jun.observed.volume == 450
    assert jun.productive_age_days == 27.5 and jun.restart
    assert jul.observed.volume == 0 and jul.observed.closed and jul.productive_age_days == 35


@pytest.mark.parametrize("blocker", [
    MonthlyReport(MAR, APR, APR, 0, 0),
    MonthlyReport(MAR, APR, APR, 0, 10),
    MonthlyReport(MAR, APR, APR, None, None),
    MonthlyReport(MAR, date(2024, 3, 15), APR, 140, 14),
    None,
])
def test_ineligible_rows_block_interpolation_and_preserve_calendar_offsets(blocker):
    reports = [
        MonthlyReport(JAN, FEB, FEB, 310, 31),
        MonthlyReport(FEB, MAR, MAR, None, 10),
        MonthlyReport(APR, MAY, MAY, 300, 30),
    ]
    if blocker is not None:
        reports.append(blocker)
    jan, feb, mar, apr = prepare_monthly_windows(
        reports, start=JAN, cutoff=MAY, interpolation=HistoryInterpolation(3, True),
    ).training.rows
    assert [row.calendar_age_days for row in (jan, feb, mar, apr)] == [15.5, 45.5, 75.5, 106]
    assert feb.estimate is None and feb.interpolation_exclusion == "unbracketed"
    assert mar.estimate is None and mar.interpolation_exclusion is None
    assert apr.restart
    expected_age = {0: 56, 10: 66}.get(mar.observed.active_days)
    assert apr.productive_age_days == expected_age


def test_partial_issue_row_is_measured_but_cannot_anchor_interpolation():
    cutoff = date(2024, 3, 11)
    reports = [MonthlyReport(JAN, FEB, FEB, 310, 31),
               MonthlyReport(FEB, MAR, MAR, None, 10),
               MonthlyReport(MAR, cutoff, cutoff, 100, 10)]
    result = prepare_monthly_windows(
        reports, start=JAN, cutoff=cutoff, interpolation=HistoryInterpolation(1),
    )
    jan, feb, mar = result.training.rows
    assert result.validation is None
    assert jan.estimate is mar.estimate is None
    assert feb.interpolation_exclusion == "unbracketed"
    assert mar.exclusion is None and mar.restart
    assert not mar.observed.incomplete_coverage and mar.observed.calendar_rate == 10
    assert (mar.calendar_age_days, mar.productive_age_days) == (65, 46)


def test_gap_limit_and_exposure_opt_in():
    reports = [MonthlyReport(JAN, FEB, FEB, 100, 10),
               MonthlyReport(FEB, MAR, MAR, None, 10),
               MonthlyReport(MAR, APR, APR, 200, None),
               MonthlyReport(APR, MAY, MAY, 900, 30)]
    args = dict(start=JAN, cutoff=MAY)
    disabled = prepare_monthly_windows(reports, **args).training.rows
    volume_only = prepare_monthly_windows(
        reports, **args, interpolation=HistoryInterpolation(2),
    ).training.rows
    limited = prepare_monthly_windows(
        reports, **args, interpolation=HistoryInterpolation(1, True),
    ).training.rows
    repaired = prepare_monthly_windows(
        reports, **args, interpolation=HistoryInterpolation(2, True),
    ).training.rows

    assert all(row.estimate is None for row in disabled)
    assert volume_only[1].interpolation_exclusion == "unbracketed"
    assert volume_only[2].interpolation_exclusion is None
    assert [row.interpolation_exclusion for row in limited[1:3]] == ["gap_too_long"] * 2
    feb, mar = repaired[1:3]
    assert feb.estimate.volume == pytest.approx(10 * (10 + 20 * 30 / 90.5))
    assert mar.estimate.active_days == pytest.approx(200 / (10 + 20 * 60 / 90.5))
    assert feb.estimate.anchor_months == mar.estimate.anchor_months == (JAN, APR)
    assert repaired[-1].productive_age_days is None and repaired[-1].restart
    assert [row.observed for row in repaired] == [row.observed for row in disabled]


@pytest.mark.parametrize("kwargs", [
    {"validation_end": APR},
    {"validation_as_of": APR},
    {"validation_end": APR, "validation_as_of": MAR},
    {"validation_end": FEB, "validation_as_of": APR},
    {"validation_end": date(2024, 3, 2), "validation_as_of": APR},
    {"interpolation": True},
])
def test_invalid_window_and_options(kwargs):
    with pytest.raises(WellkitError) as error:
        prepare_monthly_windows([], start=JAN, cutoff=MAR, **kwargs)
    assert error.value.code == "invalid_history"


@pytest.mark.parametrize("limit, exposure", [(0, False), (True, False), (1.0, True), (1, 1)])
def test_invalid_interpolation_policy(limit, exposure):
    with pytest.raises(WellkitError) as error:
        HistoryInterpolation(limit, exposure)
    assert error.value.code == "invalid_history"
