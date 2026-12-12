"""Public opt-in persistence when a monthly Arps fit is unavailable."""

import json
from dataclasses import FrozenInstanceError, asdict
from datetime import date
from pathlib import Path
from sys import float_info

import pytest

from wellkit import WellkitError, decline, production

CASES = Path(__file__).resolve().parents[1] / "specs/cases/monthly-comparison.json"
CONTROLS = json.loads(CASES.read_text(encoding="utf-8"))
EXP = decline.Exponential()
FREE = decline.FreeB(b_bounds=(0.01, 0.95), decline_bounds_per_day=(0, 0.1))
MODELS = [EXP, decline.Hyperbolic(b=0.5), FREE]
MARCH = date(2024, 3, 31)


def history(*volumes):
    return [
        decline.MonthlyVolume(date(2024, m, 1), v) for m, v in enumerate(volumes, 1)
    ]


@pytest.mark.parametrize("model", MODELS)
@pytest.mark.parametrize("case", CONTROLS["persistence_cases"], ids=lambda c: c["id"])
def test_partial_comparison_keeps_only_observed_persistence(case, model):
    obs = [decline.MonthlyVolume(date.fromisoformat(m), v) for m, v in case["history"]]
    as_of = date.fromisoformat(case["as_of"])
    start = date.fromisoformat(case["start"]) if "start" in case else None
    options = {"start": start, "as_of": as_of, "months": case["months"]}
    with pytest.raises(WellkitError) as strict:
        production.compare_monthly(obs, model, **options)
    assert strict.value.code == case["code"]

    result = production.compare_monthly_or_persistence(iter(obs), model, **options)
    assert isinstance(result, production.PersistenceOnly)
    month, volume = case["last"]
    assert result.last_observed == decline.MonthlyVolume(
        date.fromisoformat(month), volume
    )
    assert result.as_of == as_of
    assert result.months_since_last_observation == case["age"]
    assert result.fit_error_code == case["code"]
    assert result.review_required is True
    assert (result.volume_unit, result.volume_basis) == ("bbl", "surface")
    assert isinstance(result.rows, tuple)
    for row, (end, expected) in zip(result.rows, case["rows"], strict=True):
        assert isinstance(row, production.PersistenceRow)
        assert asdict(row) == {
            "month_end": date.fromisoformat(end),
            "persistence_bbl": pytest.approx(expected, rel=1e-12, abs=0),
        }
    for record, name in (
        (result, "review_required"),
        (result.rows[0], "persistence_bbl"),
    ):
        with pytest.raises(FrozenInstanceError):
            setattr(record, name, 0)


def test_success_preserves_the_complete_comparison_and_excluded_months():
    obs = history(0, 290, 310, 300, 0)
    options = {"start": date(2024, 2, 1), "as_of": date(2024, 4, 30), "months": 3}
    actual = production.compare_monthly_or_persistence(reversed(obs), EXP, **options)
    assert actual == production.compare_monthly(obs, EXP, **options)


@pytest.mark.parametrize(
    ("model", "observed", "code"),
    [
        (
            decline.Exponential(max_decline_per_day=0.0001),
            (400, 180, 80),
            "upper_boundary",
        ),
        (
            decline.Hyperbolic(b=0.5, max_decline_per_day=1e-20),
            (400, 180, 80),
            "unidentifiable",
        ),
        (FREE, (310, 290, 310, 300, 310), "weak_curvature"),
        (EXP, (1e170, 2e170, 3e170), "numeric_range"),
    ],
)
def test_valid_measurements_outlive_a_rejected_fit(model, observed, code):
    result = production.compare_monthly_or_persistence(
        history(*observed), model, as_of=date(2024, 5, 31), months=1
    )
    assert isinstance(result, production.PersistenceOnly)
    assert result.fit_error_code == code
    assert result.rows[0].persistence_bbl == pytest.approx(
        observed[-1] * 30 / 31, rel=1e-12
    )


def test_zero_horizon_retains_the_observation_and_its_age():
    result = production.compare_monthly_or_persistence(
        history(100), EXP, as_of=date(2025, 2, 28), months=0
    )
    assert isinstance(result, production.PersistenceOnly)
    assert result.months_since_last_observation == 13
    assert result.rows == ()


@pytest.mark.parametrize(
    ("obs", "model", "code"),
    [
        ([], EXP, "insufficient_data"),
        ([decline.MonthlyVolume(date(2024, 4, 1), 120)], EXP, "insufficient_data"),
        (history(0, -1), EXP, "invalid_volume"),
        (history(0, float("nan")), EXP, "invalid_volume"),
        (history(0, True), EXP, "invalid_volume"),
        (history(0) + history(1), EXP, "duplicate_month"),
        ([decline.MonthlyVolume(date(2024, 1, 1), 0, False)], EXP, "partial_month"),
        (history(0), decline.Exponential(max_decline_per_day=0), "invalid_model"),
        (history(1), decline.Exponential(max_decline_per_day=True), "invalid_model"),
        (history(0), decline.Hyperbolic(b=2), "invalid_model"),
        (history(0), object(), "invalid_model"),
    ],
)
def test_no_reference_for_invalid_requests_or_an_empty_window(obs, model, code):
    with pytest.raises(WellkitError) as caught:
        production.compare_monthly_or_persistence(obs, model, as_of=MARCH, months=1)
    assert caught.value.code == code


def test_unrepresentable_persistence_is_an_error():
    with pytest.raises(WellkitError) as caught:
        production.compare_monthly_or_persistence(
            history(0, float_info.max), EXP, as_of=date(2024, 2, 29), months=1
        )
    assert caught.value.code == "numeric_range"


@pytest.mark.parametrize(
    ("cutoff", "months", "code"),
    [
        (date(2024, 2, 28), 1, "invalid_month"),
        (MARCH, -1, "invalid_horizon"),
        (date(9999, 11, 30), 1, "calendar_domain"),
    ],
)
def test_partial_comparison_rejects_invalid_calendars(cutoff, months, code):
    with pytest.raises(WellkitError) as caught:
        production.compare_monthly_or_persistence(
            history(0), EXP, as_of=cutoff, months=months
        )
    assert caught.value.code == code


def test_failed_normalization_after_a_successful_fit_still_raises():
    case = next(
        c for c in CONTROLS["cases"] if c["id"] == "unrepresentable-last-integral"
    )
    obs = [decline.MonthlyVolume(date.fromisoformat(m), v) for m, v in case["history"]]
    with pytest.raises(WellkitError) as caught:
        production.compare_monthly_or_persistence(
            obs, EXP, as_of=date.fromisoformat(case["as_of"]), months=case["months"]
        )
    assert caught.value.code == "numeric_range"
