"""A refusal about one month of a history names that month."""

from dataclasses import replace
from datetime import date

import pytest

import wellkit
from tests.test_call import REQUESTS
from wellkit import decline, production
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


HISTORY = tuple(decline.MonthlyVolume(date(2024, month, 1), 3000.0 / month) for month in range(1, 8))


@pytest.mark.parametrize("model", [
    decline.Exponential(), decline.WeightedExponential(half_life_months=6), decline.Hyperbolic(b=0.5),
    decline.FreeB(b_bounds=(0.1, 0.9), decline_bounds_per_day=(0, 1)),
])
def test_every_monthly_model_names_the_first_zero_month(model):
    rows = tuple(replace(row, volume_bbl=0) if row.month.month in (4, 6) else row for row in HISTORY)
    with pytest.raises(wellkit.WellkitError, match="2024-04-01") as caught:
        decline.fit_monthly(rows, model)
    assert caught.value.code == "measured_zero"


@pytest.mark.parametrize("hours", [0, -1, 721])
def test_unusable_hours_name_their_month(hours):
    rows = [production.AvailabilityVolume(row, hours if row.month.month == 4 else 600) for row in HISTORY]
    with pytest.raises(wellkit.WellkitError, match="2024-04-01") as caught:
        production.forecast_monthly_with_availability(
            rows, as_of=date(2024, 7, 31), months=1, future_fraction=1)
    assert caught.value.code == "invalid_availability"


def test_pattern_volume_names_its_month():
    from wellkit.patterns import CompletionVolume

    with pytest.raises(wellkit.WellkitError, match=str(MONTH)) as caught:
        CompletionVolume(MONTH, "A", -1, None)
    assert (caught.value.code, caught.value.field) == ("invalid_number", "production")
