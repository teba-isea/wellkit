"""Hand-worked expectations for the assumed decline, through the forecast that falls back on it."""

import json
from datetime import date
from fractions import Fraction
from pathlib import Path

import pytest

from wellkit import WellkitError, decline, production

CASES = json.loads(
    (Path(__file__).resolve().parents[1] / "specs/cases/monthly-assumed-decline.json").read_text()
)
TOLERANCE = CASES["relative_tolerance"]


@pytest.fixture(autouse=True)
def no_curve(monkeypatch):
    """Refuse every fit, so that each history reaches the fallback."""
    def refuse(*args, **kwargs):
        raise ValueError("synthetic solver refusal")

    monkeypatch.setattr("scipy.optimize.least_squares", refuse)


def forecast(case):
    history = [decline.MonthlyVolume(date.fromisoformat(month), volume) for month, volume in case["history"]]
    return production.forecast_monthly_with_fallback(
        history, as_of=date.fromisoformat(case["as_of"]), months=case["months"],
        method="lease_scaled")


@pytest.mark.parametrize("case", CASES["cases"], ids=lambda case: case["id"])
def test_reproduces_the_hand_worked_case(case):
    result = forecast(case)
    assert result.source == case["expected"]["source"]
    assert len(result.forecast) == case["months"]
    volumes = {row.month_end.isoformat(): row.volume_bbl for row in result.forecast}
    for row in case["expected"]["rows"]:
        assert volumes[row["month_end"]] == pytest.approx(float(Fraction(row["volume_bbl"])), rel=TOLERANCE)


@pytest.mark.parametrize("case", CASES["rejections"], ids=lambda case: case["id"])
def test_rejects_the_request(case):
    with pytest.raises(WellkitError) as caught:
        forecast(case)
    assert caught.value.code == case["code"]


def test_well_that_starts_at_the_peak_loses_65_percent_in_one_year():
    def curve(days):
        return 1000 / (1 + 0.65 / 0.35 * days / 365.25)

    result = forecast({"as_of": "2023-03-31", "months": 46, "history": [
        ("2023-01-01", 31 * curve(0)), ("2023-02-01", 28 * curve(29.5)), ("2023-03-01", 31 * curve(59))]})
    rates = {row.month_end: row.volume_bbl / row.month_end.day for row in result.forecast}
    # The two midpoints are 365 days apart, a quarter of a day short of the year.
    assert rates[date(2024, 1, 31)] == pytest.approx(350, abs=0.2)
    assert rates[date(2024, 1, 31)] > 350
    # Four years are exactly 1461 days: 1 / (1 + 4 * 13/7) = 7/59.
    assert rates[date(2027, 1, 31)] == pytest.approx(1000 * 7 / 59, rel=TOLERANCE)


def test_order_and_months_after_the_cutoff_do_not_change_the_forecast():
    case = next(case for case in CASES["cases"] if case["id"] == "full_base")
    later = {**case, "history": [["2023-03-01", 1e6], *reversed(case["history"])]}
    assert forecast(later) == forecast(case)
