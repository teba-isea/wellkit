"""Independent checks of the three public calendar-volume projections."""

import json
from dataclasses import FrozenInstanceError
from datetime import date
from fractions import Fraction
from math import exp, log, ulp
from pathlib import Path

import pytest

from wellkit import WellkitError, decline, production

CASES = Path(__file__).resolve().parents[1] / "specs/cases/monthly-comparison.json"
CONTROLS = json.loads(CASES.read_text(encoding="utf-8"))["cases"]


@pytest.mark.parametrize("case", CONTROLS, ids=lambda case: case["id"])
def test_comparison(case):
    history = [
        decline.MonthlyVolume(date.fromisoformat(month), volume)
        for month, volume in case["history"]
    ]
    params = {"as_of": date.fromisoformat(case["as_of"]), "months": case["months"]}
    model = decline.Exponential()
    if "code" in case:
        if case["code"] == "numeric_range":
            # The existing forecast remains usable without normalizing the curve.
            original = production.forecast_monthly(history, model, **params)
            assert original.forecast[0].rate_bbl_day == 0
        with pytest.raises(WellkitError) as caught:
            production.compare_monthly(history, model, **params)
        assert caught.value.code == case["code"]
        return

    result = production.compare_monthly(reversed(history), model, **params)
    assert result.fitted == production.forecast_monthly(history, model, **params)
    assert result.last_observed == history[-1]
    expected = case["expected"]
    assert result.fitted.fit.model.decline_per_day == pytest.approx(
        expected["decline_per_day"], rel=case["rel_tol"], abs=0
    )
    for key in ("last_fitted_bbl", "last_residual_bbl", "scale_factor"):
        assert getattr(result, key) == pytest.approx(
            expected[key], rel=case["rel_tol"], abs=0
        )
    assert isinstance(result.rows, tuple)
    for row, fitted, values in zip(
        result.rows, result.fitted.forecast[1:], expected["rows"], strict=True
    ):
        end, raw, rescaled, persistence = values
        assert row.month_end == fitted.month_end == date.fromisoformat(end)
        assert row.fitted_bbl == fitted.volume_bbl
        assert row.fitted_bbl == pytest.approx(raw, rel=case["rel_tol"], abs=0)
        assert row.rescaled_bbl == pytest.approx(rescaled, rel=case["rel_tol"], abs=0)
        assert row.persistence_bbl == pytest.approx(persistence, rel=1e-12, abs=0)


def test_cutoff_and_start_exclude_values_from_every_scenario():
    last = decline.MonthlyVolume(date(2024, 4, 1), 260)
    data = [
        decline.MonthlyVolume(date(2024, 1, 1), 310),
        decline.MonthlyVolume(date(2024, 2, 1), 290),
        last,
    ]
    params = {
        "start": date(2023, 12, 1),
        "as_of": date(2024, 5, 31),
        "months": 2,
        "model": decline.Exponential(),
    }
    before = decline.MonthlyVolume(date(2023, 11, 1), 0, complete=False)
    future = decline.MonthlyVolume(date(2024, 6, 1), float("nan"))
    result = production.compare_monthly(iter([future, *data, before]), **params)
    reference = production.compare_monthly(data, **params)
    assert result.last_observed == last
    assert result.fitted.excluded_months == (before.month, future.month)
    assert result.fitted.fit == reference.fitted.fit
    assert result.rows == reference.rows
    assert result.last_residual_bbl < 0
    assert result.rows[0].persistence_bbl == 260
    for record, name in ((result, "scale_factor"), (result.rows[0], "rescaled_bbl")):
        with pytest.raises(FrozenInstanceError):
            setattr(record, name, 0)


@pytest.mark.parametrize(
    "model",
    [
        decline.Hyperbolic(b=1),
        decline.FreeB(b_bounds=(0.05, 0.95), decline_bounds_per_day=(0, 0.1)),
    ],
)
def test_non_exponential_shape_keeps_elapsed_time(model):
    # Integral from day zero to day t for two independent analytical curves.
    anchor = date(2024, 1, 1)

    def cumulative(t):
        if isinstance(model, decline.Hyperbolic):
            return 10_000 * log(1 + t / 100)
        return 100_000 * t / (1_000 + t)  # b = 1/2

    def total(month):
        start = (date(2024, month, 1) - anchor).days
        stop = (date(2024, month + 1, 1) - anchor).days
        return cumulative(stop) - cumulative(start)

    history = [
        decline.MonthlyVolume(date(2024, m, 1), total(m)) for m in (1, 2, 4, 5, 6, 8, 9)
    ]
    result = production.compare_monthly(
        history, model, as_of=date(2024, 10, 31), months=1
    )
    (row,) = result.rows
    assert result.scale_factor == pytest.approx(1.0, rel=2e-10)
    assert row.fitted_bbl == pytest.approx(total(11), rel=2e-10)
    assert row.rescaled_bbl == pytest.approx(total(11), rel=2e-10)
    assert row.persistence_bbl == pytest.approx(total(9), rel=1e-12)


def test_rescaling_a_hyperbola_retains_the_local_decline_after_a_gap():
    history = [
        decline.MonthlyVolume(date(2024, m, 1), value)
        for m, value in ((1, 1900), (2, 710), (4, 470), (8, 60))
    ]
    result = production.compare_monthly(
        history,
        decline.Hyperbolic(b=0.5, max_decline_per_day=0.1),
        as_of=date(2024, 9, 30),
        months=1,
    )
    k = result.fitted.fit.model.decline_per_day / 2

    def cumulative(t):
        return t / (1 + k * t)

    # August and October, in elapsed days since January 1 of a leap year.
    august = cumulative(244) - cumulative(213)
    october = cumulative(305) - cumulative(274)
    assert result.scale_factor < 1
    assert result.rows[0].rescaled_bbl == pytest.approx(
        60 * october / august, rel=1e-12
    )


@pytest.mark.parametrize(("units", "months"), [(1, 1), (12, 2)])
def test_round_tiny_observed_totals_after_integration(units, months):
    observed = units * ulp(0.0)
    history = [
        decline.MonthlyVolume(date(2024, m, 1), value)
        for m, value in enumerate((0.1, 0.1, observed), 1)
    ]
    result = production.compare_monthly(
        history, decline.Exponential(), as_of=date(2024, 3, 31), months=months
    )
    # Evaluate the ratios of integrals independently from March 1.
    d = result.fitted.fit.model.decline_per_day
    intervals = ((31, 61), (61, 92))[:months]
    for row, (a, b) in zip(result.rows, intervals, strict=True):
        ratio = (exp(-d * a) - exp(-d * b)) / (1 - exp(-d * 31))
        assert row.rescaled_bbl == observed * ratio
        assert row.persistence_bbl == observed * ((b - a) / 31)


def test_comparison_rejects_a_positive_projection_lost_to_underflow():
    # The original amplitude gives a representable fitted volume, but the
    # comparison's re-anchored unit-volume integral is below binary64 range.
    history = [
        decline.MonthlyVolume(date(2024, m, 1), 2e100 * (exp(-0.5 * a) - exp(-0.5 * b)))
        for m, (a, b) in enumerate(((0, 31), (31, 60), (60, 91)), 1)
    ]
    with pytest.raises(WellkitError) as caught:
        production.compare_monthly(
            history, decline.Exponential(), as_of=date(2028, 3, 31), months=1
        )
    assert caught.value.code == "numeric_range"


def test_comparison_rejects_scale_factor_rounded_to_zero():
    observed = ulp(0.0)
    history = [
        decline.MonthlyVolume(date(2024, month, 1), volume)
        for month, volume in enumerate((310, 290, observed), 1)
    ]
    as_of = date(2024, 3, 31)
    model = decline.Exponential()
    fitted = production.forecast_monthly(history, model, as_of=as_of, months=1)
    assert fitted.forecast[-1].volume_bbl > 0
    # Dividing the smallest positive binary64 value by more than two
    # gives less than half that value and rounds the scale factor to zero.
    assert fitted.fit.model.volume(date(2024, 3, 1), date(2024, 4, 1)) > 2
    persisted = production.persist_monthly(history, as_of=as_of, months=1)
    assert persisted.rows[0].persistence_bbl == observed
    with pytest.raises(WellkitError, match="monthly scale factor") as caught:
        production.compare_monthly(history, model, as_of=as_of, months=1)
    assert caught.value.code == "numeric_range"


def test_persistence_keeps_measured_zero_distinct_from_underflow():
    def project(volume):
        return production.compare_monthly_or_persistence(
            [decline.MonthlyVolume(date(2024, 1, 1), volume)],
            decline.Exponential(),
            as_of=date(2024, 1, 31),
            months=1,
        )

    assert project(0).rows[0].persistence_bbl == 0
    assert project(ulp(0.0)).rows[0].persistence_bbl == ulp(0.0)
    with pytest.raises(WellkitError) as caught:
        project(Fraction(1, 10**400))
    assert caught.value.code == "numeric_range"
