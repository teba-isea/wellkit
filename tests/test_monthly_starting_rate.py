"""Acceptance checks for the lease-scaled starting-rate range."""

from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from runpy import run_path

import pytest

from wellkit import WellkitError, decline, production

EVAL = run_path(
    str(Path(__file__).resolve().parents[1] / "evaluation/evaluate_monthly_starting_rate.py")
)
AS_OF = EVAL["AS_OF"]
MONTHS = 6


@pytest.mark.parametrize("group", ["small_bbl_day", "large_bbl_day"])
def test_independent_exponential_volumes(group):
    EVAL["check_decline"](EVAL["CASE"][group])


def test_explicit_fixed_equals_the_default():
    history, _ = EVAL["reference"](3)
    default = production.forecast_monthly_with_fallback(history, as_of=AS_OF, months=MONTHS)
    assert default == production.forecast_monthly_with_fallback(
        history, as_of=AS_OF, months=MONTHS, starting_rate_range="fixed"
    )


@pytest.mark.parametrize("choice", ["auto", None, 10])
def test_invalid_starting_rate_choice(choice):
    with pytest.raises(WellkitError) as caught:
        production.forecast_monthly_with_fallback(
            [], as_of=AS_OF, months=MONTHS, starting_rate_range=choice
        )
    assert caught.value.code == "invalid_starting_rate_range"


@pytest.mark.parametrize("code", ["insufficient_data", "fit_failed", "numeric_range", "missing_month"])
def test_fixed_refusal_keeps_existing_fallback(monkeypatch, code):
    calls = []

    def refuse(history, model, **request):
        calls.append(model)
        raise WellkitError("synthetic fixed refusal", code=code)

    monkeypatch.setattr(production, "forecast_monthly_modular", refuse)
    history = [
        decline.MonthlyVolume(date(2024, 1, 1), 310),
        decline.MonthlyVolume(date(2024, 3, 1), 620),
    ]
    result = production.forecast_monthly_with_fallback(
        history, as_of=date(2024, 3, 31), months=1, starting_rate_range="lease_scaled"
    )
    assert len(calls) == 1 and isinstance(calls[0], production.THMRecipeP)
    assert result.source == "last_rate"
    assert result.forecast == (production.ScenarioVolume(date(2024, 4, 30), 600),)
    assert result.starting_rate_range is None
    assert result.kept_fixed_fit_reason is None
    assert result.fit_failure_code == code


@pytest.mark.parametrize("reason", [
    "insufficient_data", "fit_failed", "numeric_range", "missing_month",
    "wellkit_error", "crash_RuntimeError", "invalid_forecast", "wrong_calendar",
])
def test_candidate_refusal_keeps_the_fixed_fit(monkeypatch, reason):
    history, _ = EVAL["reference"](3)
    request = {"as_of": AS_OF, "months": MONTHS}
    fixed = production.forecast_monthly_with_fallback(history, **request)
    modular = production.forecast_monthly_modular

    def try_fit(rows, model, **options):
        if isinstance(model, production.THMRecipeP):
            return modular(rows, model, **options)
        if reason == "crash_RuntimeError":
            raise RuntimeError("synthetic candidate crash")
        if reason in ("invalid_forecast", "wrong_calendar"):
            head, *tail = fixed.detail.forecast
            row = (replace(head, volume_bbl=float("nan")) if reason == "invalid_forecast"
                   else replace(head, month_end=head.month_end - timedelta(days=1)))
            return replace(fixed.detail, forecast=(row, *tail))
        raise WellkitError("synthetic candidate refusal", code=None if reason == "wellkit_error" else reason)

    monkeypatch.setattr(production, "forecast_monthly_modular", try_fit)
    if reason == "wrong_calendar":
        with pytest.raises(WellkitError) as caught:
            production.forecast_monthly_with_fallback(history, starting_rate_range="lease_scaled", **request)
        assert caught.value.code == "invalid_forecast_calendar"
        return

    kept = production.forecast_monthly_with_fallback(history, starting_rate_range="lease_scaled", **request)
    assert kept == replace(fixed, kept_fixed_fit_reason=reason)
    assert kept.starting_rate_range == "fixed"
    assert kept.fit_failure_code is None


def test_reported_zero_remains_in_the_fit_window():
    history, _ = EVAL["reference"](3)
    zero_month = history[12].month
    history[12] = replace(history[12], volume_bbl=0)
    result = production.forecast_monthly_with_fallback(
        history, as_of=AS_OF, months=MONTHS, starting_rate_range="lease_scaled"
    )
    assert result.starting_rate_range == "lease_scaled"
    assert result.detail.zero_months == (zero_month,)
    assert all(row.volume_bbl > 0 for row in result.forecast)
