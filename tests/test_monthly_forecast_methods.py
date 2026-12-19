"""Independent calendar arithmetic and weighted normal equations through the public API."""

import itertools
import json
from calendar import monthrange
from dataclasses import replace
from datetime import date
from math import exp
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
        (5e-324, "availability_normalization_overflow"),
        (1e-305, "availability_normalization_overflow"),
        (-1, "availability_hours"),
        (float("inf"), "availability_hours"),
        (float("nan"), "availability_hours"),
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


def test_availability_recovers_decline_with_varying_hours_and_future_data():
    anchor = date(2024, 1, 1)
    history = []
    for month, fraction in enumerate((0.25, 0.5, 1, 0.25, 0.5, 1), 1):
        month_start = date(2024, month, 1)
        days = monthrange(2024, month)[1]
        elapsed = (month_start - anchor).days
        # Integral of 100 exp(-t/500) bbl/d over the calendar month.
        volume = 50000 * (exp(-elapsed / 500) - exp(-(elapsed + days) / 500))
        hours = None if month in (1, 4) else days * 24 * fraction
        history.append(
            production.AvailabilityVolume(
                decline.MonthlyVolume(month_start, fraction * volume), hours
            )
        )
    cutoff = date(2024, 6, 30)
    result = production.forecast_monthly_with_availability(
        history, as_of=cutoff, months=1, future_fraction=0.5
    )
    future = production.AvailabilityVolume(
        decline.MonthlyVolume(date(2024, 7, 1), 1e6), None
    )
    assert production.forecast_monthly_with_availability(
        [*history, future], as_of=cutoff, months=1, future_fraction=0.5
    ) == result
    assert result.omitted_months == (anchor, date(2024, 4, 1))
    assert result.full_availability.fit.model.anchor == date(2024, 2, 1)
    assert result.full_availability.fit.model.decline_per_day == pytest.approx(0.002)
    july = 50000 * (exp(-182 / 500) - exp(-213 / 500))
    assert result.full_availability.forecast[-1].volume_bbl == pytest.approx(july)
    assert result.rows[0].volume_bbl == pytest.approx(july / 2)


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


def test_recent_rates_keep_representable_volume_after_tiny_exposure():
    prior_bbl = 2.0**-1022
    previous = decline.MonthlyVolume(date(2024, 1, 1), prior_bbl)
    latest = decline.MonthlyVolume(date(2024, 2, 1), 0)
    rows = production.project_monthly_from_recent_rates(
        previous,
        latest,
        last_on_stream_fraction=2.0**-100,
        coefficients=[(0, 2.0**100, 0)],
    )
    # The fraction cancels the coefficient and both months have 31 days.
    assert rows == (production.ScenarioVolume(date(2024, 3, 31), prior_bbl),)


def test_recent_rates_reject_a_positive_volume_below_the_output_range():
    previous = decline.MonthlyVolume(date(2024, 1, 1), 0)
    latest = decline.MonthlyVolume(date(2024, 2, 1), 2.0**-1074)
    with pytest.raises(WellkitError) as rejected:
        production.project_monthly_from_recent_rates(
            previous, latest, last_on_stream_fraction=1, coefficients=[(0.125, 0, 0)]
        )
    assert rejected.value.code == "numeric_range"


@pytest.mark.parametrize("decline_per_day", ["0.999999995", "1"])
def test_weighted_fit_distinguishes_a_resolved_fit_from_the_upper_bound(
    decline_per_day,
):
    from decimal import Decimal, localcontext

    anchor = date(2024, 1, 1)
    with localcontext() as context:
        context.prec = 75
        d = Decimal(decline_per_day)
        ends = [
            (-d * (date(2024, month, 1) - anchor).days).exp() for month in range(1, 7)
        ]
        volumes = [
            float(80 / d * (first - second))
            for first, second in itertools.pairwise(ends)
        ]
    history = [
        decline.MonthlyVolume(date(2024, month, 1), v)
        for month, v in enumerate(volumes, 1)
    ]
    model = decline.WeightedExponential(half_life_months=12)
    if decline_per_day == "1":
        with pytest.raises(WellkitError) as rejected:
            decline.fit_monthly(history, model)
        assert rejected.value.code == "upper_boundary"
    else:
        fitted = decline.fit_monthly(history, model)
        assert fitted.model.decline_per_day == pytest.approx(
            float(decline_per_day), rel=1e-11, abs=0
        )


def test_interval_clips_to_nonnegative_support_before_float_conversion():
    records = [
        production.VolumeCalibration(2, 0, 1),
        production.VolumeCalibration(1, 0, 1),
        production.VolumeCalibration(1, 1, 1),
    ]
    result = production.volume_prediction_interval(
        records, forecast_bbl=1e308, scale_bbl=1e308, coverage=0.5
    )
    assert result == production.VolumeInterval(0, 1e308, 0.5, 3, 1)


@pytest.mark.parametrize("fraction", [1.0, 0.011900481159124137])
def test_availability_keeps_late_exponential_volume_in_range(fraction):
    from decimal import Decimal, localcontext

    anchor = date(2024, 1, 1)
    with localcontext() as context:
        context.prec = 75

        def integrate(begin, end, scale=Decimal(1)):
            elapsed = Decimal((begin - anchor).days)
            duration = Decimal((end - begin).days)
            return float(
                scale * 200 * (-elapsed / 2).exp() * (1 - (-duration / 2).exp())
            )

        expected = integrate(date(2028, 2, 1), date(2028, 3, 1), Decimal(fraction))
        history = []
        for month in range(1, 4):
            begin, end = date(2024, month, 1), date(2024, month + 1, 1)
            history.append(
                production.AvailabilityVolume(
                    decline.MonthlyVolume(begin, integrate(begin, end)),
                    24 * (end - begin).days,
                )
            )
    assert expected > 0
    scenario = production.forecast_monthly_with_availability(
        history, as_of=date(2028, 1, 31), months=1, future_fraction=fraction
    )
    assert scenario.rows[0].volume_bbl > 0
    assert abs(scenario.rows[0].volume_bbl - expected) <= 2.0**-1074


def test_availability_recovers_a_finite_ratio_from_subnormal_totals():
    tiny = 2.0**-1074
    history = [
        production.AvailabilityVolume(
            decline.MonthlyVolume(date(2024, month, 1), tiny), tiny
        )
        for month in range(1, 4)
    ]
    result = production.forecast_monthly_with_availability(
        history, as_of=date(2024, 3, 31), months=1, future_fraction=1
    )
    assert result.rows[0].volume_bbl == pytest.approx(24 * 30, rel=1e-12, abs=0)


def test_existing_exponential_accepts_an_exact_rational_rate_below_binary64():
    from fractions import Fraction
    from typing import cast

    tiny = cast(float, Fraction(1, 10**400))
    curve = decline.Arps(date(2024, 1, 1), tiny, 0, 0)
    rows = decline.forecast(curve, as_of=date(2024, 1, 31), months=1)
    assert [row.volume_bbl for row in rows] == [0, 0]


def test_positive_controls_that_round_to_zero_are_rejected():
    from fractions import Fraction
    from typing import cast

    tiny = cast(float, Fraction(1, 10**400))
    history = observations(CASES["weighted"]["month_volumes"])
    with pytest.raises(WellkitError) as weighted:
        decline.fit_monthly(history, decline.WeightedExponential(half_life_months=tiny))
    assert weighted.value.code == "invalid_model"
    with pytest.raises(WellkitError) as interval:
        production.volume_prediction_interval(
            [production.VolumeCalibration(1, 0, tiny)],
            forecast_bbl=1,
            scale_bbl=1,
            coverage=0.5,
        )
    assert interval.value.code == "invalid_scale"


@pytest.mark.parametrize("daily_decline", ["0.95", "1.02"])
def test_weighted_fit_resolves_gapped_steep_decline_without_squaring_away_residuals(
    daily_decline,
):
    from calendar import monthrange
    from decimal import Decimal, localcontext

    anchor = date(2020, 1, 1)
    dates = (anchor, date(2021, 3, 1), date(2021, 4, 1))
    history = []
    with localcontext() as context:
        context.prec = 75
        d = Decimal(daily_decline)
        for begin in dates:
            offset = (begin - anchor).days
            duration = monthrange(begin.year, begin.month)[1]
            volume = 80 / d * (-d * offset).exp() * (1 - (-d * duration).exp())
            history.append(decline.MonthlyVolume(begin, float(volume)))
    model = decline.WeightedExponential(half_life_months=24)
    if daily_decline == "1.02":
        with pytest.raises(WellkitError) as rejected:
            decline.fit_monthly(history, model)
        assert rejected.value.code == "upper_boundary"
    else:
        fitted = decline.fit_monthly(history, model)
        assert fitted.model.decline_per_day == pytest.approx(
            float(daily_decline), rel=1e-9, abs=0
        )
        assert fitted.model.q0_bbl_day == pytest.approx(80, rel=1e-9, abs=0)


def test_interval_rejects_a_positive_limit_below_the_output_range():
    records = [production.VolumeCalibration(0, 2.0**-1074, 1e308)] * 3
    with pytest.raises(WellkitError) as rejected:
        production.volume_prediction_interval(
            records, forecast_bbl=0, scale_bbl=1, coverage=0.5
        )
    assert rejected.value.code == "numeric_range"


def test_weighted_fit_rejects_a_positive_observation_lost_in_normalization():
    history = observations(
        [["2024-01-01", 1e300], ["2024-02-01", 1e-300], ["2024-03-01", 1e-300]]
    )
    with pytest.raises(WellkitError) as rejected:
        decline.fit_monthly(history, decline.WeightedExponential(half_life_months=12))
    assert rejected.value.code == "numeric_range"


@pytest.mark.parametrize(
    ("initial_rate", "expected"),
    [("0x1.1ccf385ebc8a0p-52", 0.0), ("0x1.1ccf385ebc8a1p-52", 2.0**-1074)],
)
def test_exponential_distinguishes_the_half_quantum_from_the_next_value(
    initial_rate, expected
):
    from fractions import Fraction

    anchor = date(2024, 1, 1)
    q0 = float.fromhex(initial_rate)
    daily_decline = 1e308
    # exp(-D) is negligible at the rounding threshold for these exact inputs.
    assert float(Fraction(q0) / Fraction(daily_decline)) == expected
    curve = decline.Arps(anchor, q0, daily_decline, 0)
    assert curve.volume(anchor, date(2024, 1, 2)) == expected


@pytest.mark.parametrize(
    ("rate", "cutoff", "fraction", "expected"),
    [
        (0.5, date(2024, 4, 30), 3 * 2.0**-1074, 46 * 2.0**-1074),
        (1 / 60, date(2024, 3, 31), 2.0**-1074, 0),
    ],
)
def test_constant_availability_obeys_round_to_nearest_even(
    rate, cutoff, fraction, expected
):
    history = [
        production.AvailabilityVolume(
            decline.MonthlyVolume(date(2024, m, 1), rate * days), 24 * days
        )
        for m, days in enumerate((31, 29, 31), 1)
    ]
    if expected == 0:
        with pytest.raises(WellkitError) as rejected:
            production.forecast_monthly_with_availability(
                history, as_of=cutoff, months=1, future_fraction=fraction
            )
        assert rejected.value.code == "numeric_range"
    else:
        result = production.forecast_monthly_with_availability(
            history, as_of=cutoff, months=1, future_fraction=fraction
        )
        assert result.rows[0].volume_bbl == expected


def test_exponential_integrates_a_rational_rate_that_rounds_below_binary64():
    from fractions import Fraction
    from typing import cast

    rate = Fraction(1, 2**1076)
    curve = decline.Arps(date(2024, 1, 1), cast(float, rate), 0, 0)
    result = decline.forecast(curve, as_of=date(2024, 1, 31), months=1)
    assert result[0].rate_bbl_day == 0
    assert result[1].volume_bbl == float(29 * rate)
    assert result[1].volume_bbl > 0
