"""Public behavior of issue-time history and later releases."""

from dataclasses import replace
from datetime import date

import pytest

from wellkit import WellkitError
from wellkit.production_clock import MonthlyReport, prepare_monthly_history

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
    later = dict(start=APR, cutoff=AUG, as_of=AUG)
    training = prepare_monthly_history(reports, start=JAN, cutoff=APR)
    assert prepare_monthly_history(iter(changed), start=JAN, cutoff=APR) == training
    validation = prepare_monthly_history(iter(changed), **later)
    apr, may, jun, jul = validation
    assert apr.volume == 200 and apr.productive_age_days == 5
    assert may.missing_volume
    assert jun.available_on == AUG and jun.volume == 450
    assert jun.productive_age_days == 27.5 and jun.restart
    assert jul.volume == 0 and jul.closed and jul.productive_age_days == 35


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
