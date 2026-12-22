"""Hand-worked expectations for the assumed-decline fallback through the public API."""

import json
from calendar import monthrange
from datetime import date
from fractions import Fraction
from pathlib import Path

import pytest

from wellkit import WellkitError, call, decline, production

CASES = json.loads(
    (Path(__file__).resolve().parents[1] / "specs/cases/monthly-assumed-decline.json").read_text()
)
TOLERANCE = CASES["relative_tolerance"]


def forecast(case, **changes):
    history = [
        decline.MonthlyVolume(date.fromisoformat(month), volume) for month, volume in case["history"]
    ]
    request = {"as_of": date.fromisoformat(case["as_of"]), "months": case["months"],
               **case["options"], **changes}
    return production.forecast_monthly_assumed_decline(history, **request)


def named(name):
    return next(case for case in CASES["cases"] if case["id"] == name)


@pytest.mark.parametrize("case", CASES["cases"], ids=lambda case: case["id"])
def test_reproduces_the_hand_worked_case(case):
    result, expected = forecast(case), case["expected"]
    assert result.status == expected["status"]
    assert result.reason == expected["reason"]
    assert result.peak_month.isoformat() == expected["peak_month"]
    assert result.base_rate_bbl_day == pytest.approx(expected["base_rate_bbl_day"], rel=TOLERANCE)
    assert [month.isoformat() for month in result.base_used_months] == expected["base_used_months"]
    assert result.excess_rate_bbl_day == pytest.approx(expected["excess_rate_bbl_day"], rel=TOLERANCE)
    assert len(result.forecast) == case["months"]
    volumes = {row.month_end.isoformat(): row.volume_bbl for row in result.forecast}
    for row in expected["rows"]:
        assert volumes[row["month_end"]] == pytest.approx(
            float(Fraction(row["volume_bbl"])), rel=TOLERANCE
        )


@pytest.mark.parametrize("case", CASES["rejections"], ids=lambda case: case["id"])
def test_rejects_the_request(case):
    with pytest.raises(WellkitError) as caught:
        forecast(case)
    assert caught.value.code == case["code"]


def test_well_that_starts_at_the_peak_loses_65_percent_in_one_year():
    def curve(days):
        return 1000 / (1 + 0.65 / 0.35 * days / 365.25)

    history = [
        decline.MonthlyVolume(date(2023, 1, 1), 31 * curve(0)),
        decline.MonthlyVolume(date(2023, 2, 1), 28 * curve(29.5)),
        decline.MonthlyVolume(date(2023, 3, 1), 31 * curve(59)),
    ]
    result = production.forecast_monthly_assumed_decline(history, as_of=date(2023, 3, 31), months=46)
    rates = {row.month_end: row.volume_bbl / row.month_end.day for row in result.forecast}
    # The two midpoints are 365 days apart, a quarter of a day short of the year.
    assert rates[date(2024, 1, 31)] == pytest.approx(350, abs=0.2)
    assert rates[date(2024, 1, 31)] > 350
    # Four years are exactly 1461 days: 1 / (1 + 4 * 13/7) = 7/59.
    assert rates[date(2027, 1, 31)] == pytest.approx(1000 * 7 / 59, rel=TOLERANCE)


def test_result_states_what_it_is_and_what_it_used():
    result = forecast(named("unpublished_months"))
    assert result.fitted is False
    assert "not a fitted curve" in result.notice
    assert "cause of the jump is not verified" in result.notice
    assert "new well" not in repr(result).lower()
    assert (result.first_year_loss, result.b, result.base_months) == (0.65, 1, 12)
    assert result.last_observed.month == date(2023, 2, 1)
    assert result.months_since_last_observation == 2
    assert result.peak_rate_bbl_day == 100
    assert (result.volume_unit, result.rate_unit, result.volume_basis) == ("bbl", "bbl/d", "surface")


def test_repeated_rate_equals_the_persistence_method():
    case = named("last_rate_below_base")
    history = [decline.MonthlyVolume(date.fromisoformat(m), v) for m, v in case["history"]]
    reference = production.persist_monthly(history, as_of=date(2023, 2, 28), months=2)
    assert [(row.month_end, row.volume_bbl) for row in forecast(case).forecast] == [
        (row.month_end, row.persistence_bbl) for row in reference.rows
    ]


def test_order_and_months_after_the_cutoff_do_not_change_the_forecast():
    case = named("full_base")
    later = {**case, "history": [["2023-03-01", 1e6], *reversed(case["history"])]}
    assert forecast(later) == forecast(case)


def test_zero_horizon_keeps_the_description_without_rows():
    result = forecast(named("full_base"), months=0)
    assert result.forecast == ()
    assert result.status == "assumed_decline"


def test_unrepresentable_rate_is_rejected():
    history = [decline.MonthlyVolume(date(2023, month, 1), 5e-324) for month in (1, 2, 3)]
    with pytest.raises(WellkitError) as caught:
        production.forecast_monthly_assumed_decline(history, as_of=date(2023, 3, 31), months=1)
    assert caught.value.code == "numeric_range"


def test_forecast_is_experimental_and_python_only():
    assert production.forecast_monthly_assumed_decline.__stability__ == "experimental"
    assert production.AssumedDeclineForecast.__stability__ == "experimental"
    assert call("production.forecast_monthly_assumed_decline", {})["error"]["code"] in (
        "unknown_operation", "experimental_operation",
    )


def test_recipe_fallback_still_repeats_the_last_rate():
    """The library never substitutes the assumed decline on its own."""
    rates = (10,) * 12 + (100, 80, 70)
    history = [
        decline.MonthlyVolume(month, rate * monthrange(month.year, month.month)[1])
        for month, rate in zip(
            [date(2022 + index // 12, index % 12 + 1, 1) for index in range(15)], rates, strict=True
        )
    ]
    recipe = production.THMRecipeP(seed=20261220, perturbation_stddev=1e-6)
    request = {"as_of": date(2023, 3, 31), "months": 3}
    with pytest.raises(WellkitError) as caught:
        production.forecast_monthly_modular(history, recipe, **request)
    assert caught.value.code == "insufficient_data"
    kept = production.forecast_monthly_modular(history, recipe, fallback="persistence", **request)
    assert [row.volume_bbl for row in kept.forecast] == pytest.approx([70 * 30, 70 * 31, 70 * 30])
    assumed = production.forecast_monthly_assumed_decline(history, **request)
    assert all(
        10 * low.month_end.day < low.volume_bbl < high.volume_bbl
        for low, high in zip(assumed.forecast, kept.forecast, strict=True)
    )
