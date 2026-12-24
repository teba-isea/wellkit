"""Acceptance checks for the lease-scaled starting-rate range."""

from calendar import monthrange
from dataclasses import replace
from datetime import date, timedelta
from math import inf, nextafter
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


@pytest.mark.parametrize("group", ["small_bbl_day", "large_bbl_day"])
def test_average_of_two_independent_declines(group):
    EVAL["check_average"](CASE[group])


def test_very_large_wells_are_followed_and_scale():
    EVAL["check_very_large"]()


def forecast(history, starting_rate_range="auto"):
    return production.forecast_monthly_with_fallback(
        history, as_of=AS_OF, months=MONTHS, starting_rate_range=starting_rate_range
    )


def recipe_p(history):
    return production.forecast_monthly_modular(
        history, production.THMRecipeP(seed=20261220, perturbation_stddev=1e-6),
        as_of=AS_OF, months=MONTHS, max_nfev=400,
    )


def with_highest_rate(rate):
    """A decline scaled so that its first month averages exactly this rate."""
    history, _ = EVAL["reference"](3)
    scale = rate * 31 / history[0].volume_bbl
    return [replace(history[0], volume_bbl=rate * 31),
            *(replace(row, volume_bbl=row.volume_bbl * scale) for row in history[1:])]


@pytest.mark.parametrize("rate", [3, 1000, CASE["automatic_limit_bbl_day"]])
def test_auto_is_the_fixed_fit_up_to_the_limit(rate):
    history = with_highest_rate(rate)
    auto = forecast(history)
    assert auto == forecast(history, starting_rate_range="fixed")
    assert auto.detail == recipe_p(history)
    assert auto.starting_rate_range == "fixed"
    assert auto.kept_fixed_fit_reason is None


def test_auto_is_the_lease_scaled_fit_just_over_the_limit():
    history = with_highest_rate(nextafter(CASE["automatic_limit_bbl_day"], inf))
    auto = forecast(history)
    assert auto.starting_rate_range == "lease_scaled"
    assert auto == forecast(history, starting_rate_range="lease_scaled")


@pytest.mark.parametrize("month", [date(2021, 2, 1), date(2021, 4, 1), date(2021, 5, 1), date(2024, 2, 1)])
def test_limit_divides_by_the_days_of_each_month(month):
    limit = CASE["automatic_limit_bbl_day"] * monthrange(month.year, month.month)[1]
    for volume, expected in ((limit, "fixed"), (limit + 1, "lease_scaled")):
        history = [replace(row, volume_bbl=volume) if row.month == month else row
                   for row in with_highest_rate(5000)]
        assert forecast(history).starting_rate_range == expected


def test_explicit_fixed_keeps_recipe_p_for_a_very_large_well():
    history, _ = EVAL["segmented_reference"](CASE["very_large"]["q0_bbl_day"])
    result = forecast(history, starting_rate_range="fixed")
    assert result.detail == recipe_p(history)
    assert result.starting_rate_range == "fixed"
    assert result.kept_fixed_fit_reason is None


def test_months_after_the_cutoff_do_not_choose_the_range():
    history = with_highest_rate(1000)
    expected = forecast(history)
    history.append(decline.MonthlyVolume(date(2025, 1, 1), 31 * 50_000))
    assert forecast(history) == expected


def test_reported_zeros_stay_in_a_very_large_well():
    history, _ = EVAL["segmented_reference"](CASE["very_large"]["q0_bbl_day"])
    history[12] = replace(history[12], volume_bbl=0)
    result = forecast(history)
    assert result.starting_rate_range == "lease_scaled"
    assert result.detail.zero_months == (history[12].month,)


def test_missing_month_in_a_very_large_well_uses_the_fallback():
    history, _ = EVAL["segmented_reference"](CASE["very_large"]["q0_bbl_day"])
    del history[12]
    results = [forecast(history, starting_rate_range=choice) for choice in ("average", "auto", "fixed", "lease_scaled")]
    assert results[0] == results[1] == results[2] == results[3]
    assert results[0].source == "assumed_decline"
    assert results[0].fit_failure_code == "missing_month"
    assert results[0].starting_rate_range is None
    assert results[0].kept_fixed_fit_reason is None


def test_auto_reports_a_refused_second_fit(monkeypatch):
    history, _ = EVAL["segmented_reference"](CASE["very_large"]["q0_bbl_day"])
    fixed = forecast(history, starting_rate_range="fixed")
    modular = production.forecast_monthly_modular

    def refuse_scaled(rows, model, **options):
        if isinstance(model, production.THMRecipeP):
            return modular(rows, model, **options)
        raise WellkitError("synthetic candidate refusal", code="fit_failed")

    monkeypatch.setattr(production, "forecast_monthly_modular", refuse_scaled)
    kept = forecast(history)
    assert kept == replace(fixed, kept_fixed_fit_reason="fit_failed")
    assert kept.starting_rate_range == "fixed"


def test_candidate_settings(monkeypatch):
    calls = []
    modular = production.forecast_monthly_modular

    def record_fit(rows, model, **options):
        if isinstance(model, production.MonthlyTHM):
            calls.append((model, options))
        return modular(rows, model, **options)

    monkeypatch.setattr(production, "forecast_monthly_modular", record_fit)
    history, _ = EVAL["reference"](3)
    production.forecast_monthly_with_fallback(
        history, as_of=AS_OF, months=MONTHS, starting_rate_range="lease_scaled"
    )
    (model, options), = calls
    assert model.annual_secant_bounds == (1e-6, 0.8)
    assert model.final_b_bounds == (0.5, 1.5)
    assert model.telf_bounds_days == (5, 50)
    assert options["window"] == production.MonthlyWindow(mode="first_peak")
    assert options["objective"] == production.MonthlyObjective(
        residual="log", loss="soft_l1", scale=0.35, log_offset_bbl_day=1e-6
    )
    assert options["zeros"] == "retain"
    assert options["fallback"] == "raise"
    assert options["max_nfev"] == 400


def test_future_volume_does_not_affect_the_lease_scaled_fit():
    history, truth = EVAL["reference"](3)
    request = {"as_of": AS_OF, "months": MONTHS, "starting_rate_range": "lease_scaled"}
    forecast = production.forecast_monthly_with_fallback(history, **request)
    history.append(decline.MonthlyVolume(date(2025, 1, 1), 31_000))
    result = production.forecast_monthly_with_fallback(history, **request)
    assert result.starting_rate_range == "lease_scaled"
    assert result.detail.model.q0_bounds_bbl_day == forecast.detail.model.q0_bounds_bbl_day
    assert result.forecast == forecast.forecast
    assert [row.volume_bbl for row in result.forecast] == pytest.approx(
        truth, rel=EVAL["CASE"]["relative_truth_tolerance"]
    )


@pytest.mark.parametrize("choice", ["automatic", "AUTO", None, 10])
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
    fixed = production.forecast_monthly_with_fallback(history, starting_rate_range="fixed", **request)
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

    average = production.forecast_monthly_with_fallback(history, starting_rate_range="average", **request)
    assert average.source == "average"
    assert average.detail.fit == kept


@pytest.mark.parametrize("volume", [-1, 0], ids=["negative", "zero"])
def test_candidate_volume_validation(monkeypatch, volume):
    history, _ = EVAL["reference"](3)
    request = {"as_of": AS_OF, "months": MONTHS}
    fixed = production.forecast_monthly_with_fallback(history, starting_rate_range="fixed", **request)
    modular = production.forecast_monthly_modular

    def replace_candidate_volume(rows, model, **options):
        fit = modular(rows, model, **options)
        if isinstance(model, production.THMRecipeP):
            return fit
        head, *tail = fit.forecast
        return replace(fit, forecast=(replace(head, volume_bbl=volume), *tail))

    monkeypatch.setattr(production, "forecast_monthly_modular", replace_candidate_volume)
    result = production.forecast_monthly_with_fallback(
        history, starting_rate_range="lease_scaled", **request
    )
    if volume == -1:
        assert result == replace(fixed, kept_fixed_fit_reason="invalid_forecast")
        assert result.starting_rate_range == "fixed"
    else:
        assert result.starting_rate_range == "lease_scaled"
        assert result.kept_fixed_fit_reason is None
        assert result.forecast[0] == production.ScenarioVolume(fixed.forecast[0].month_end, 0)


def test_reported_zero_remains_in_the_fit_window():
    history, truth = EVAL["reference"](3)
    zero_month = history[12].month
    history[12] = replace(history[12], volume_bbl=0)
    result = production.forecast_monthly_with_fallback(
        history, as_of=AS_OF, months=MONTHS, starting_rate_range="lease_scaled"
    )
    assert result.starting_rate_range == "lease_scaled"
    assert result.detail.zero_months == (zero_month,)
    assert [row.volume_bbl for row in result.forecast] == pytest.approx(
        truth, rel=EVAL["CASE"]["reported_zero_relative_truth_tolerance"]
    )


@pytest.mark.parametrize("rate", [3, 1000, 50_000])
def test_default_is_the_lease_scaled_curve(rate):
    history = with_highest_rate(rate)
    default = production.forecast_monthly_with_fallback(history, as_of=AS_OF, months=MONTHS)
    assert default == forecast(history, starting_rate_range="lease_scaled")
    assert default.fitted and default.starting_rate_range == "lease_scaled"


def test_average_keeps_both_parts_and_is_not_a_curve():
    history, _ = EVAL["reference"](3)
    request = {"as_of": AS_OF, "months": MONTHS}
    result = forecast(history, starting_rate_range="average")
    assert result.source == "average"
    assert result.detail.fit == forecast(history, starting_rate_range="lease_scaled")
    assumed = production.forecast_monthly_assumed_decline(history, **request)
    fallback = result.detail.fallback
    assert (fallback.source, fallback.detail, fallback.forecast) == ("assumed_decline", assumed, assumed.forecast)
    assert fallback.fit_failure_code is fallback.fit_failure_message is None
    assert [(row.month_end, row.volume_bbl) for row in result.forecast] == [
        (one.month_end, (one.volume_bbl + other.volume_bbl) / 2)
        for one, other in zip(result.detail.fit.forecast, fallback.forecast, strict=True)
    ]
    assert not result.fitted
    assert result.starting_rate_range is result.kept_fixed_fit_reason is None
    assert result.fit_failure_code is result.fit_failure_message is None
    assert "not a decline curve" in result.notice
    assert "no parameters or ultimate recovery" in result.notice


def test_notice_of_an_average_states_the_tested_horizon():
    history, _ = EVAL["reference"](3)
    notices = {}
    for months in (12, 13):
        result = production.forecast_monthly_with_fallback(
            history, as_of=AS_OF, months=months, starting_rate_range="average"
        )
        notices[months] = result.notice
        assert "six months" not in result.detail.fit.notice
    assert "six months" not in notices[12]
    assert "sealed test covers six months" in notices[13]


def test_average_uses_the_last_rate_when_the_assumed_decline_is_out_of_range(monkeypatch):
    def refuse(*args, **kwargs):
        raise WellkitError("synthetic refusal", code="numeric_range")

    monkeypatch.setattr(production, "forecast_monthly_assumed_decline", refuse)
    history, _ = EVAL["reference"](3)
    result = forecast(history, starting_rate_range="average")
    assert result.source == "average"
    assert result.detail.fallback.source == "last_rate"
    assert result.detail.fallback.detail == production.persist_monthly(history, as_of=AS_OF, months=MONTHS)
