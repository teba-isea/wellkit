"""Acceptance checks for the experimental public fallback policy."""

from datetime import date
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


def test_python_only_experimental_api():
    assert production.forecast_monthly_with_fallback.__stability__ == "experimental"
    assert production.MonthlyFallbackForecast.__stability__ == "experimental"
    assert call("production.forecast_monthly_with_fallback", {})["error"]["code"] in (
        "unknown_operation", "experimental_operation",
    )
