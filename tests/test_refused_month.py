"""A refusal about one month of a history names that month."""

from dataclasses import replace
from datetime import date

import pytest

import wellkit
from tests.test_call import REQUESTS
from wellkit.serialize import _export

MONTH = date(2024, 2, 1)
CASES = [
    ("production.forecast_monthly", "history", {"volume_bbl": 0}, "measured_zero"),
    ("production.forecast_monthly", "history", {"volume_bbl": -1}, "invalid_volume"),
    ("production.forecast_monthly", "history", {"complete": False}, "partial_month"),
    ("production.persist_monthly", "history", {"volume_bbl": float("nan")}, "invalid_volume"),
    ("decline.fit_monthly", "history", {"volume_bbl": 0}, "measured_zero"),
    ("decline.fit_monthly_rate_window", "reports", {"volume": -1}, "invalid_history"),
    ("decline.fit_monthly_rate_window", "reports", {"active_days": 0}, "conflicting_history"),
    ("decline.compare_monthly_rate_curves", "reports", {"active_days": 1e308}, "conflicting_history"),
    ("production_clock.prepare_monthly_history", "reports", {"volume": 5e-324}, "numeric_range"),
    ("production_clock.prepare_interval_history", "reports", {"volume": -1}, "invalid_history"),
    ("multiphase.forecast_oil", "primary", {"volume_bbl": -1}, "invalid_primary"),
    ("multiphase.forecast_gas", "primary", {"volume_scf": 5e-324}, "numeric_range"),
    ("ratio_fit.derive_monthly_ratios", "primary", {"volume_scf": 0}, "zero_primary"),
    ("ratio_fit.derive_monthly_ratios", "associated", {"complete": False}, "invalid_associated"),
    ("typewell.align", "observations", {"value": -1}, "invalid_value"),
    ("typewell.cohort_volumes", "observations", {"value": "x"}, "invalid_value"),
]


@pytest.mark.parametrize("operation, argument, change, code", CASES)
def test_refusal_names_the_month(operation, argument, change, code):
    request = REQUESTS[operation]
    rows = list(request[argument])
    row = rows[len(rows) // 2]
    month = getattr(row, "month", None) or row.start
    rows[len(rows) // 2] = replace(row, **change)
    with pytest.raises(wellkit.WellkitError) as caught:
        _export(operation)(**{**request, argument: tuple(rows)})
    assert caught.value.code == code
    assert str(month) in str(caught.value)


@pytest.mark.parametrize("operation", ["production.forecast_monthly", "typewell.align"])
def test_duplicate_month_is_named(operation):
    argument = "history" if operation.startswith("production") else "observations"
    rows = tuple(REQUESTS[operation][argument])
    with pytest.raises(wellkit.WellkitError) as caught:
        _export(operation)(**{**REQUESTS[operation], argument: (*rows, rows[1])})
    assert caught.value.code == "duplicate_month"
    assert str(rows[1].month) in str(caught.value)


def test_pattern_volume_names_its_month():
    from wellkit.patterns import CompletionVolume

    with pytest.raises(wellkit.WellkitError, match=str(MONTH)) as caught:
        CompletionVolume(MONTH, "A", -1, None)
    assert (caught.value.code, caught.value.field) == ("invalid_number", "production")
