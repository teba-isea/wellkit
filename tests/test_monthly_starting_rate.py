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
CASE = EVAL["CASE"]
MONTHS = 6


@pytest.mark.parametrize("group", ["small_bbl_day", "large_bbl_day"])
def test_independent_exponential_volumes(group):
    EVAL["check_decline"](CASE[group])


def test_very_large_wells_are_followed_and_scale():
    EVAL["check_very_large"]()


def forecast(history, method="lease_scaled"):
    return production.forecast_monthly_with_fallback(history, as_of=AS_OF, months=MONTHS, method=method)


def is_first_fit(options):
    return options.get("q0_bounds_bbl_day") is None


def change_second_fit(monkeypatch, change):
    """Let the first fit, Recipe P, run and pass the lease-scaled one through ``change``. Return the first."""
    fit, first = production._fit_first_peak, []

    def run(rows, **options):
        if is_first_fit(options):
            first.append(fit(rows, **options))
            return first[-1]
        return change(fit, rows, options)

    monkeypatch.setattr(production, "_fit_first_peak", run)
    return first


def assert_kept_first_fit(result, first, reason):
    """The volumes and the curve of Recipe P, with the code that says why they are here."""
    assert (result.source, result.method, result.diagnostics) == ("fit", "lease_scaled", ("kept_fixed_fit",))
    assert result._kept_fixed_fit_reason == reason
    assert result.fit_failure_code is None
    assert [(row.month_end, row.volume_bbl) for row in result.forecast] == [
        (row.month_end, row.volume_bbl) for row in first.forecast]
    assert (result.curve_parameters, result.parameters_at_bound) == (first.parameters, first.active_bounds)


def test_missing_month_in_a_very_large_well_uses_the_fallback():
    history, _ = EVAL["segmented_reference"](CASE["very_large"]["q0_bbl_day"])
    del history[12]
    result = forecast(history)
    assert (result.source, result.fit_failure_code) == ("assumed_decline", "missing_month")
    assert result.curve_parameters == ()
    assert result._kept_fixed_fit_reason is None


def test_the_starting_rate_range_follows_the_highest_reported_rate(monkeypatch):
    requests = []

    def record(fit, rows, options):
        requests.append(options)
        return fit(rows, **options)

    change_second_fit(monkeypatch, record)
    history, _ = EVAL["reference"](3)
    highest = history[0].volume_bbl / 31
    history.append(decline.MonthlyVolume(date(2025, 1, 1), 31_000))  # After the cutoff.
    forecast(history)
    assert requests == [
        {"as_of": AS_OF, "months": MONTHS, "q0_bounds_bbl_day": (0.01 * highest, 10 * highest)}]


def test_future_volume_does_not_affect_the_fit():
    history, _ = EVAL["reference"](3)
    expected = forecast(history)
    assert forecast([*history, decline.MonthlyVolume(date(2025, 1, 1), 31_000)]) == expected


@pytest.mark.parametrize("choice", ["automatic", "AUTO", None, 10])
def test_invalid_method(choice):
    with pytest.raises(WellkitError) as caught:
        forecast([], method=choice)
    assert (caught.value.code, caught.value.field) == ("invalid_method", "method")


@pytest.mark.parametrize("code", ["insufficient_data", "fit_failed", "numeric_range", "missing_month"])
def test_a_refused_first_fit_uses_the_fallback(monkeypatch, code):
    calls = []

    def refuse(history, **options):
        calls.append(options)
        raise WellkitError("synthetic refusal", code=code)

    monkeypatch.setattr(production, "_fit_first_peak", refuse)
    history = [decline.MonthlyVolume(date(2024, 1, 1), 310), decline.MonthlyVolume(date(2024, 3, 1), 620)]
    result = production.forecast_monthly_with_fallback(history, as_of=date(2024, 3, 31), months=1,
        method="lease_scaled")
    assert len(calls) == 1 and is_first_fit(calls[0])
    assert result.source == "last_rate"
    assert result.forecast == (production.ScenarioVolume(date(2024, 4, 30), 600),)
    assert result.diagnostics == ()
    assert result._kept_fixed_fit_reason is None
    assert result.fit_failure_code == code


@pytest.mark.parametrize("reason", [
    "insufficient_data", "fit_failed", "numeric_range", "missing_month",
    "wellkit_error", "crash_RuntimeError", "invalid_forecast", "wrong_calendar",
])
def test_a_refused_second_fit_keeps_the_first(monkeypatch, reason):
    def refuse(fit, rows, options):
        if reason == "crash_RuntimeError":
            raise RuntimeError("synthetic crash")
        if reason in ("invalid_forecast", "wrong_calendar"):
            result = fit(rows, **options)
            head, *tail = result.forecast
            row = (replace(head, volume_bbl=float("nan")) if reason == "invalid_forecast"
                   else replace(head, month_end=head.month_end - timedelta(days=1)))
            return replace(result, forecast=(row, *tail))
        raise WellkitError("synthetic refusal", code=None if reason == "wellkit_error" else reason)

    first = change_second_fit(monkeypatch, refuse)
    history, _ = EVAL["reference"](3)
    if reason == "wrong_calendar":
        with pytest.raises(WellkitError) as caught:
            forecast(history)
        assert caught.value.code == "invalid_forecast_calendar"
        return
    assert_kept_first_fit(forecast(history), *first, reason)


@pytest.mark.parametrize("volume", [-1, 0], ids=["negative", "zero"])
def test_a_second_fit_with_a_negative_volume_is_not_used(monkeypatch, volume):
    def replace_volume(fit, rows, options):
        result = fit(rows, **options)
        head, *tail = result.forecast
        return replace(result, forecast=(replace(head, volume_bbl=volume), *tail))

    first = change_second_fit(monkeypatch, replace_volume)
    history, _ = EVAL["reference"](3)
    result = forecast(history)
    if volume == -1:
        assert_kept_first_fit(result, *first, "invalid_forecast")
    else:
        assert (result.diagnostics, result._kept_fixed_fit_reason) == ((), None)
        assert result.forecast[0].volume_bbl == 0


def test_a_reported_zero_stays_in_the_fit():
    history, truth = EVAL["reference"](3)
    kept = forecast(history)
    history[12] = replace(history[12], volume_bbl=0)
    result = forecast(history)
    assert result.source == "fit"
    assert result.curve_parameters != kept.curve_parameters
    assert [row.volume_bbl for row in result.forecast] == pytest.approx(
        truth, rel=CASE["reported_zero_relative_truth_tolerance"])


@pytest.mark.parametrize("group", ["small_bbl_day", "large_bbl_day"])
def test_lease_scaled_is_the_lease_scaled_curve(group):
    history, _ = EVAL["reference"](CASE[group])
    default = production.forecast_monthly_with_fallback(history, as_of=AS_OF, months=MONTHS, method="lease_scaled")
    assert default == forecast(history, method="lease_scaled")
    assert (default.source, default.method) == ("fit", "lease_scaled")
