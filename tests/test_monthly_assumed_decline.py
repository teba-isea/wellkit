"""Hand-worked expectations for the assumed-decline fallback through the public API."""

import json
from calendar import monthrange
from datetime import date
from fractions import Fraction
from pathlib import Path

import pytest

from wellkit import WellkitError, call, decline, production

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads(
    (ROOT / "specs/cases/monthly-assumed-decline.json").read_text()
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


def documented_block():
    page = (ROOT / "docs/python-api/production.md").read_text(encoding="utf-8")
    section = page.split("## Forecast after a recent jump", 1)[1]
    return section.split("```python\n", 1)[1].split("```", 1)[0]


def run_documented(rates, container):
    """Run the documented code on January to the cutoff in 2024. None is a missing month."""
    history = [
        decline.MonthlyVolume(date(2024, month, 1), rate * monthrange(2024, month)[1])
        for month, rate in enumerate(rates, 1) if rate is not None
    ]
    namespace = {}
    exec(documented_block(), namespace)
    as_of = date(2024, len(rates), monthrange(2024, len(rates))[1])
    return namespace["forecast"](container(history), as_of=as_of, months=1)


@pytest.mark.parametrize("container", [list, iter])
class TestDocumentedCombination:
    def test_enough_months_are_fitted(self, container):
        result = run_documented((100, 93, 87, 82, 77, 73), container)
        assert result.status == "fitted"
        assert isinstance(result.model, production.THMRecipeP)

    def test_gapped_history_with_enough_months_is_fitted(self, container):
        result = run_documented((100, 93, None, 82, 77, 73), container)
        assert result.status == "fitted"
        assert [month.month for month in result.used_months] == [1, 2, 4, 5, 6]
        # The rates fall about 6 % per month, so July stays between 60 and 73 bbl/d.
        assert 60 * 31 < result.forecast[0].volume_bbl < 73 * 31

    @pytest.mark.parametrize("rates, base, elapsed", [
        # Midpoint days from the March peak to the last report and to June.
        ((10, 20, 100, 80, 70), 15, (61, 91.5)),
        ((10, 20, 100, None, 70), 15, (61, 91.5)),
    ])
    def test_too_few_months_use_the_assumed_decline(self, container, rates, base, elapsed):
        result = run_documented(rates, container)
        assert result.status == "assumed_decline"
        last, june = (1 + Fraction(13, 7) * Fraction(days) * 4 / 1461 for days in elapsed)
        expected = 30 * (base + (70 - base) * last / june)
        assert result.forecast[0].volume_bbl == pytest.approx(float(expected), rel=TOLERANCE)

    @pytest.mark.parametrize("rates", [(0, 0, 0, 100, 80), (0, 0, 100, None, 80)])
    def test_under_three_positive_months_repeat_the_last_rate(self, container, rates):
        result = run_documented(rates, container)
        assert isinstance(result, production.PersistenceForecast)
        assert result.rows[0].persistence_bbl == pytest.approx(80 * 30)

    def test_invalid_history_is_still_an_error(self, container):
        with pytest.raises(WellkitError) as caught:
            run_documented((100, 93, -1, 82, 77), container)
        assert caught.value.code == "invalid_volume"


def test_example_runs_the_documented_combination():
    example = (ROOT / "examples/recent_jump_forecast.py").read_text(encoding="utf-8")
    assert documented_block().split("\n\n", 1)[1].strip() in example
