"""Independent calendar arithmetic and weighted normal equations through the public API."""

import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from wellkit import WellkitError, decline, production

CASES = json.loads(
    (
        Path(__file__).parents[1] / "specs/cases/monthly-forecast-methods.json"
    ).read_text()
)
REJECTIONS = CASES["rejections"]


def observations(values):
    return [
        decline.MonthlyVolume(date.fromisoformat(month), volume)
        for month, volume in values
    ]


def test_persistence_preserves_observation_age_and_leap_month():
    case = CASES["persistence"]
    history = observations(case["month_volumes"])
    as_of = date.fromisoformat(case["as_of"])
    result = production.persist_monthly(reversed(history), as_of=as_of, months=2)
    assert result.as_of == as_of
    assert result.last_observed == history[0]
    assert result.months_since_last_observation == case["months_since_last_observation"]
    assert [row.month_end for row in result.rows] == [
        date(2024, 2, 29),
        date(2024, 3, 31),
    ]
    assert [row.persistence_bbl for row in result.rows] == case["projected_bbl"]
    history[0] = replace(history[0], volume_bbl=0)
    zero = production.persist_monthly(history, as_of=as_of, months=2)
    assert [row.persistence_bbl for row in zero.rows] == [0, 0]
    assert production.persist_monthly(history, as_of=as_of, months=0).rows == ()
    with pytest.raises(WellkitError) as rejected:
        production.persist_monthly(
            [replace(history[0], complete=False)], as_of=as_of, months=2
        )
    assert rejected.value.code == REJECTIONS["persistence_partial"]


def test_weighted_fit_preserves_calendar_gap_and_excludes_future_observation():
    case = CASES["weighted"]
    history = observations(case["month_volumes"])
    future = decline.MonthlyVolume(date(2024, 8, 1), 0, complete=False)
    model = decline.WeightedExponential(half_life_months=case["half_life_months"])
    comparison = production.compare_monthly_or_persistence(
        [future, *reversed(history)],
        model,
        start=date.fromisoformat(case["start"]),
        as_of=date.fromisoformat(case["as_of"]),
        months=2,
    )
    assert isinstance(comparison, production.MonthlyComparison)
    assert comparison.fitted.excluded_months == (future.month,)
    fit = comparison.fitted.fit
    assert isinstance(fit, decline.WeightedMonthlyFit)
    assert fit.model.anchor == date.fromisoformat(case["start"])
    assert fit.half_life_months == case["half_life_months"]
    assert fit.model.b == 0
    assert not fit.at_zero_boundary
    assert fit.model.q0_bbl_day == pytest.approx(case["q0_bbl_day"], rel=1e-7)
    assert fit.model.decline_per_day == pytest.approx(case["decline_per_day"], rel=1e-7)
    assert fit.weighted_sse_bbl2 == pytest.approx(case["weighted_sse_bbl2"], rel=1e-10)
    assert [row.fitted_bbl for row in comparison.rows] == pytest.approx(
        case["projected_bbl"], rel=1e-7
    )


@pytest.mark.parametrize(
    ("half_life", "zero", "code"),
    [
        (0, False, "weighted_half_life"),
        (True, False, "weighted_half_life"),
        (1e-300, False, "weighted_underflow"),
        (3, True, "weighted_zero"),
    ],
)
def test_weighted_rejections_and_fit_failure_reference(half_life, zero, code):
    history = observations(CASES["weighted"]["month_volumes"])
    if zero:
        history[0] = replace(history[0], volume_bbl=0)
    model = decline.WeightedExponential(half_life_months=half_life)
    with pytest.raises(WellkitError) as rejected:
        decline.fit_monthly(history, model)
    assert rejected.value.code == REJECTIONS[code]
    if code != "weighted_half_life":
        reference = production.compare_monthly_or_persistence(
            history, model, as_of=date(2024, 7, 31), months=1
        )
        assert isinstance(reference, production.PersistenceOnly)
        assert reference.fit_error_code == REJECTIONS[code]


def test_availability_omits_unknown_and_inactive_months_without_closing_gaps():
    case = CASES["availability"]
    history = [
        production.AvailabilityVolume(
            decline.MonthlyVolume(date.fromisoformat(m), v), h
        )
        for m, v, h in case["months"]
    ]
    as_of = date.fromisoformat(case["as_of"])
    result = production.forecast_monthly_with_availability(
        reversed(history),
        as_of=as_of,
        months=2,
        future_fraction=case["future_fraction"],
    )
    assert [month.isoformat() for month in result.omitted_months] == case["omitted"]
    assert result.full_availability.used_months == tuple(
        history[i].observation.month for i in (0, 1, 4)
    )
    assert [
        row.volume_bbl for row in result.full_availability.forecast[1:]
    ] == pytest.approx(case["full_bbl"], rel=1e-12, abs=0)
    assert [row.volume_bbl for row in result.rows] == pytest.approx(
        case["scenario_bbl"], rel=1e-12, abs=0
    )
    zero = production.forecast_monthly_with_availability(
        history, as_of=as_of, months=2, future_fraction=0
    )
    assert [row.volume_bbl for row in zero.rows] == [0, 0]


@pytest.mark.parametrize(
    ("hours", "code"),
    [
        (800, "availability_hours"),
        (True, "availability_hours"),
        (0, "availability_zero_hours"),
        (1e-308, "availability_normalization_overflow"),
    ],
)
def test_availability_rejects_incompatible_hours(hours, code):
    record = production.AvailabilityVolume(
        decline.MonthlyVolume(date(2024, 1, 1), 300), hours
    )
    with pytest.raises(WellkitError) as rejected:
        production.forecast_monthly_with_availability(
            [record], as_of=date(2024, 1, 31), months=1, future_fraction=0.5
        )
    assert rejected.value.code == REJECTIONS[code]


def test_recent_rates_matches_each_weight_and_leap_month():
    case = CASES["recent_rates"]
    history = observations(case["month_volumes"])
    rows = production.project_monthly_from_recent_rates(
        *history,
        last_on_stream_fraction=case["last_on_stream_fraction"],
        coefficients=case["coefficients"],
    )
    assert [row.month_end for row in rows] == [
        date(2024, 3, 31),
        date(2024, 4, 30),
        date(2024, 5, 31),
    ]
    assert [row.volume_bbl for row in rows] == case["projected_bbl"]


@pytest.mark.parametrize(
    ("months", "weights", "code"),
    [
        ([1, 3], [(1, 0, 0)], "recent_gap"),
        ([1, 2], [(True, 0, 0)], "recent_coefficients"),
        ([1, 2], [(1, -1, 0)], "recent_coefficients"),
        ([1, 2], [(1e308, 0, 0)], "recent_range"),
    ],
)
def test_recent_rates_rejects_invalid_inputs(months, weights, code):
    rows = [decline.MonthlyVolume(date(2024, m, 1), 310) for m in months]
    with pytest.raises(WellkitError) as rejected:
        production.project_monthly_from_recent_rates(
            *rows, last_on_stream_fraction=0.5, coefficients=weights
        )
    assert rejected.value.code == REJECTIONS[code]


def test_calibrated_interval_uses_signed_ranks_and_support():
    case = CASES["interval"]
    records = [
        production.VolumeCalibration(50, 50 + residual * 5, 5)
        for residual in reversed(case["signed_residuals"])
    ]
    result = production.volume_prediction_interval(
        records,
        forecast_bbl=case["forecast_bbl"],
        scale_bbl=case["scale_bbl"],
        coverage=case["coverage"],
    )
    assert [result.lower_bbl, result.upper_bbl] == case["bounds_bbl"]
    assert result.nominal_coverage == 0.8
    assert result.observations == 9
    assert result.tail_rank == 1
    with pytest.raises(WellkitError) as rejected:
        production.volume_prediction_interval(
            records[:-1], forecast_bbl=20, scale_bbl=10, coverage=0.8
        )
    assert rejected.value.code == REJECTIONS["interval_rank"]


@pytest.mark.parametrize(
    ("scale", "coverage", "code"),
    [(0, 0.8, "interval_scale"), (1, True, "interval_coverage")],
)
def test_interval_rejects_invalid_scale_or_coverage(scale, coverage, code):
    with pytest.raises(WellkitError) as rejected:
        production.volume_prediction_interval(
            [], forecast_bbl=20, scale_bbl=scale, coverage=coverage
        )
    assert rejected.value.code == REJECTIONS[code]


def test_weighted_fit_resolves_an_interior_minimum_in_the_last_grid_interval():
    case = CASES["weighted_boundary"]
    model = decline.WeightedExponential(half_life_months=case["half_life_months"])
    fit = decline.fit_monthly(observations(case["inside_month_volumes"]), model)
    assert isinstance(fit, decline.WeightedMonthlyFit)
    assert fit.model.q0_bbl_day == pytest.approx(case["q0_bbl_day"], rel=1e-7)
    assert fit.model.decline_per_day == pytest.approx(case["decline_per_day"], rel=1e-7)
    with pytest.raises(WellkitError) as rejected:
        decline.fit_monthly(observations(case["outside_month_volumes"]), model)
    assert rejected.value.code == case["outside_code"]


def test_interval_uses_inner_ranks_and_can_exclude_the_original_forecast():
    case = CASES["interval_inner_ranks"]
    records = [
        production.VolumeCalibration(50, 50 + error * 5, 5)
        for error in case["signed_residuals"]
    ]
    result = production.volume_prediction_interval(
        records,
        forecast_bbl=case["forecast_bbl"],
        scale_bbl=case["scale_bbl"],
        coverage=case["coverage"],
    )
    assert result.tail_rank == case["tail_rank"]
    assert [result.lower_bbl, result.upper_bbl] == case["bounds_bbl"]
