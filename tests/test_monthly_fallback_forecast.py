"""Acceptance checks for the experimental public fallback policy."""

from calendar import monthrange
from datetime import date
from fractions import Fraction
from pathlib import Path
from runpy import run_path

import pytest

from wellkit import WellkitError, call, decline, production

EVALUATOR = run_path(
    str(Path(__file__).resolve().parents[1] / "evaluation/evaluate_monthly_fallback.py")
)


@pytest.mark.parametrize("case", EVALUATOR["CASES"], ids=lambda case: case["id"])
def test_fallback_sources_and_volumes(case):
    EVALUATOR["check_case"](case)


def test_fallback_says_how_many_months_are_missing():
    rates = {1: 10, 2: 20, 3: 100, 6: 80, 8: 70}
    history = [decline.MonthlyVolume(date(2024, m, 1), rate * monthrange(2024, m)[1]) for m, rate in rates.items()]
    result = production.forecast_monthly_with_fallback(history, as_of=date(2024, 8, 31), months=2)
    assert result.fit_failure_code == "missing_month"
    assert result.fit_failure_message == (
        "3 months are missing from the fitted period, 2024-03-01 through 2024-08-01. The first is 2024-04-01"
    )
    # Base 15 bbl/d and excess 55, harmonic from the March peak, at calendar midpoints.
    start = 1 + Fraction(13, 7) * 153 * 4 / 1461
    expected = [days * (15 + 55 * start / (1 + Fraction(13, 7) * age * 4 / 1461))
                for days, age in ((30, Fraction(367, 2)), (31, 214))]
    assert [row.volume_bbl for row in result.forecast] == pytest.approx([float(v) for v in expected], rel=2e-12)


@pytest.mark.parametrize(("volume", "as_of", "months", "code"), [
    (-1, date(2024, 1, 31), 1, "invalid_volume"),
    (10, date(2024, 1, 30), 1, "invalid_month"),
    (10, date(2024, 1, 31), -1, "invalid_horizon"),
])
def test_invalid_request_raises(volume, as_of, months, code):
    history = [decline.MonthlyVolume(date(2024, 1, 1), volume)]
    with pytest.raises(WellkitError) as caught:
        production.forecast_monthly_with_fallback(history, as_of=as_of, months=months)
    assert caught.value.code == code


def test_unexpected_optimizer_exception_raises(monkeypatch):
    import scipy.optimize

    error = RuntimeError("unexpected solver exception")

    def crash(*args, **kwargs):
        raise error

    monkeypatch.setattr(scipy.optimize, "least_squares", crash)
    history = [decline.MonthlyVolume(date(2024, m, 1), 1000 - m) for m in range(1, 7)]
    with pytest.raises(RuntimeError) as caught:
        production.forecast_monthly_with_fallback(history, as_of=date(2024, 6, 30), months=1)
    assert caught.value is error


def test_fit_uses_the_studied_evaluation_limit(monkeypatch):
    def refuse(*args, max_nfev, **kwargs):
        assert max_nfev == 400
        raise ValueError("solver refused the synthetic fit")

    monkeypatch.setattr("scipy.optimize.least_squares", refuse)
    history = [decline.MonthlyVolume(date(2024, m, 1), 1000 - m) for m in range(1, 7)]
    result = production.forecast_monthly_with_fallback(history, as_of=date(2024, 6, 30), months=1)
    assert result.fit_failure_code == "fit_failed"


def test_missing_fit_dependency_raises(monkeypatch):
    error = WellkitError("solver dependency unavailable", code="missing_dependency")

    def refuse(*args, **kwargs):
        raise error

    monkeypatch.setattr("wellkit._kernels.decline.monthly_modular.dependencies", refuse)
    history = [decline.MonthlyVolume(date(2024, m, 1), 1000 - m) for m in range(1, 7)]
    with pytest.raises(WellkitError) as caught:
        production.forecast_monthly_with_fallback(history, as_of=date(2024, 6, 30), months=1)
    assert caught.value is error


def test_assumed_decline_error_other_than_numeric_range_raises(monkeypatch):
    error = WellkitError("unexpected assumed decline error", code="invalid_volume")

    def refuse(*args, **kwargs):
        raise error

    monkeypatch.setattr(production, "forecast_monthly_assumed_decline", refuse)
    history = [decline.MonthlyVolume(date(2024, m, 1), 310) for m in range(1, 4)]
    with pytest.raises(WellkitError) as caught:
        production.forecast_monthly_with_fallback(history, as_of=date(2024, 3, 31), months=1)
    assert caught.value is error


def test_python_only_experimental_api():
    assert production.forecast_monthly_with_fallback.__stability__ == "experimental"
    assert production.MonthlyFallbackForecast.__stability__ == "experimental"
    assert call("production.forecast_monthly_with_fallback", {})["error"]["code"] in (
        "unknown_operation", "experimental_operation",
    )
