"""Public behavior of issue-time history, later releases and experimental gap filling."""

from dataclasses import replace
from datetime import date

import pytest

from wellkit import WellkitError
from wellkit.production_clock import MonthlyReport, prepare_monthly_history
from wellkit_preview.production_clock import HistoryInterpolation, interpolate_monthly_history

JAN, FEB, MAR, APR, MAY, JUN, JUL, AUG = (
    date(2024, month, 1) for month in range(1, 9)
)


def fill(reports, policy, **window):
    return interpolate_monthly_history(
        prepare_monthly_history(reports, **window), interpolation=policy,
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
    later = dict(start=APR, cutoff=AUG, as_of=AUG)
    training = fill(reports, HistoryInterpolation(1), start=JAN, cutoff=APR)
    assert fill(iter(changed), HistoryInterpolation(1), start=JAN, cutoff=APR) == training
    validation = prepare_monthly_history(iter(changed), **later)
    apr, may, jun, jul = validation
    assert apr.volume == 200 and apr.productive_age_days == 5
    assert may.missing_volume
    assert jun.available_on == AUG and jun.volume == 450
    assert jun.productive_age_days == 27.5 and jun.restart
    assert jul.volume == 0 and jul.closed and jul.productive_age_days == 35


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
    filled = fill(reports, HistoryInterpolation(3, True), start=JAN, cutoff=MAY)
    jan, feb, mar, apr = (row.observed for row in filled)
    _, feb_fill, mar_fill, _ = filled
    assert [row.calendar_age_days for row in (jan, feb, mar, apr)] == [15.5, 45.5, 75.5, 106]
    assert feb_fill.estimate is None and feb_fill.interpolation_exclusion == "unbracketed"
    assert mar_fill.estimate is None and mar_fill.interpolation_exclusion is None
    assert apr.restart
    expected_age = {0: 56, 10: 66}.get(mar.active_days)
    assert apr.productive_age_days == expected_age


def test_partial_issue_row_is_measured_but_cannot_anchor_interpolation():
    cutoff = date(2024, 3, 11)
    reports = [MonthlyReport(JAN, FEB, FEB, 310, 31),
               MonthlyReport(FEB, MAR, MAR, None, 10),
               MonthlyReport(MAR, cutoff, cutoff, 100, 10)]
    filled = fill(reports, HistoryInterpolation(1), start=JAN, cutoff=cutoff)
    jan, feb, mar = (row.observed for row in filled)
    assert filled[0].estimate is filled[2].estimate is None
    assert filled[1].interpolation_exclusion == "unbracketed"
    assert mar.exclusion is None and mar.restart
    assert not mar.incomplete_coverage and mar.calendar_rate == 10
    assert (mar.calendar_age_days, mar.productive_age_days) == (65, 46)


def test_gap_limit_and_exposure_opt_in():
    reports = [MonthlyReport(JAN, FEB, FEB, 100, 10),
               MonthlyReport(FEB, MAR, MAR, None, 10),
               MonthlyReport(MAR, APR, APR, 200, None),
               MonthlyReport(APR, MAY, MAY, 900, 30)]
    args = dict(start=JAN, cutoff=MAY)
    disabled = prepare_monthly_history(reports, **args)
    volume_only = fill(reports, HistoryInterpolation(2), **args)
    limited = fill(reports, HistoryInterpolation(1, True), **args)
    repaired = fill(reports, HistoryInterpolation(2, True), **args)

    assert volume_only[1].interpolation_exclusion == "unbracketed"
    assert volume_only[2].interpolation_exclusion is None
    assert [row.interpolation_exclusion for row in limited[1:3]] == ["gap_too_long"] * 2
    feb, mar = repaired[1:3]
    assert feb.estimate.volume == pytest.approx(10 * (10 + 20 * 30 / 90.5))
    assert mar.estimate.active_days == pytest.approx(200 / (10 + 20 * 60 / 90.5))
    assert feb.estimate.anchor_months == mar.estimate.anchor_months == (JAN, APR)
    assert repaired[-1].observed.productive_age_days is None and repaired[-1].observed.restart
    assert tuple(row.observed for row in repaired) == disabled


@pytest.mark.parametrize("kwargs, field", [
    ({"as_of": FEB}, "as_of"),
    ({"as_of": "2024-04-01"}, "as_of"),
    ({"cutoff": date(2024, 3, 2), "as_of": APR}, "cutoff"),
    ({"start": date(2024, 1, 2)}, "start"),
    ({"cutoff": JAN}, None),
])
def test_invalid_window(kwargs, field):
    with pytest.raises(WellkitError) as error:
        prepare_monthly_history([], **{"start": JAN, "cutoff": MAR, **kwargs})
    assert (error.value.code, error.value.field) == ("invalid_history", field)


def test_filling_rejects_options_and_rows_that_are_not_a_consecutive_history():
    rows = prepare_monthly_history([], start=JAN, cutoff=APR)
    for bad_rows, policy in ((rows, True), ([rows[0], rows[2]], HistoryInterpolation(1)),
                             ([None], HistoryInterpolation(1)), (None, HistoryInterpolation(1))):
        with pytest.raises(WellkitError) as error:
            interpolate_monthly_history(bad_rows, interpolation=policy)
        assert error.value.code == "invalid_history"


@pytest.mark.parametrize("limit, exposure", [(0, False), (True, False), (1.0, True), (1, 1)])
def test_invalid_interpolation_policy(limit, exposure):
    with pytest.raises(WellkitError) as error:
        HistoryInterpolation(limit, exposure)
    assert error.value.code == "invalid_history"
