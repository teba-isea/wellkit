"""Rejections at the installed public API, independent of which fit is requested."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from wellkit import WellkitError, decline, production

CASES = Path(__file__).resolve().parents[1] / "specs/cases"
REJECTIONS = json.loads(
    (CASES / "arps-monthly-rejections.json").read_text(encoding="utf-8")
)
FIXED = (decline.Exponential(), decline.Hyperbolic(b=0.5))
MODELS = (*FIXED, decline.FreeB(b_bounds=(0.05, 0.95), decline_bounds_per_day=(0, 0.1)))
CUTOFF = date(2024, 6, 30)


def history(values):
    return [decline.MonthlyVolume(date(2024, i, 1), v) for i, v in enumerate(values, 1)]


def check_rejected(rows, spec, code):
    with pytest.raises(WellkitError) as direct:
        decline.fit_monthly(rows, spec, stop=date(2024, 7, 1))
    with pytest.raises(WellkitError) as workflow:
        production.forecast_monthly(rows, spec, as_of=CUTOFF, months=1)
    with pytest.raises(WellkitError) as comparison:
        production.compare_monthly(rows, spec, as_of=CUTOFF, months=1)
    assert direct.value.code == workflow.value.code == comparison.value.code == code


@pytest.mark.parametrize("spec", MODELS)
def test_monthly_admission_codes(spec):
    check_rejected(None, spec, "invalid_observation")
    check_rejected([None], spec, "invalid_observation")
    for case in REJECTIONS["cases"]:
        check_rejected(history(case["volumes_bbl"]), spec, case["code"])
    for value in (float("inf"), float("nan"), 10**400):
        check_rejected(history([310, value, 310, 300, 310]), spec, "invalid_volume")
    rows = history([310, 290, 310, 300, 310])
    check_rejected([*rows, rows[0]], spec, "duplicate_month")
    check_rejected(
        [*rows, decline.MonthlyVolume(date(2024, 6, 1), 30, False)],
        spec,
        "partial_month",
    )


@pytest.mark.parametrize("b", [0, 0.5, 1])
def test_arps_rows_cannot_precede_the_anchor(b):
    curve = decline.Arps(date(2024, 8, 1), 10, 0.002, b)
    with pytest.raises(WellkitError) as caught:
        decline.forecast(curve, as_of=CUTOFF, months=1)
    assert caught.value.code == "before_anchor"


@pytest.mark.parametrize("model", [decline.Exponential, decline.Hyperbolic])
def test_fixed_decline_profile_codes(model):
    kwargs = {} if model is decline.Exponential else {"b": 0.5}
    rows = history([400, 180, 80])
    for upper, code in [
        (0.0001, "upper_boundary"),
        (1e-20, "unidentifiable"),
        (True, "invalid_model"),
    ]:
        check_rejected(rows, model(max_decline_per_day=upper, **kwargs), code)


@pytest.mark.parametrize("spec", MODELS)
def test_last_calendar_month_has_no_representable_end(spec):
    rows = [decline.MonthlyVolume(date(9999, m, 1), 100) for m in range(8, 13)]
    with pytest.raises(WellkitError) as caught:
        decline.fit_monthly(rows, spec)
    assert caught.value.code == "calendar_domain"


@pytest.mark.parametrize("cutoff,months", [(date.max, 0), (date(9999, 11, 30), 1)])
def test_projection_calendar_exhaustion(cutoff, months):
    curve = decline.Arps(date(2024, 1, 1), 10, 0, 0)
    with pytest.raises(WellkitError) as direct:
        decline.forecast(curve, as_of=cutoff, months=months)
    with pytest.raises(WellkitError) as workflow:
        production.forecast_monthly(
            history([310, 290, 310]), FIXED[0], as_of=cutoff, months=months
        )
    assert direct.value.code == workflow.value.code == "calendar_domain"


@pytest.mark.parametrize("q0,months", [(1e307, 1), (4e306, 2)])
def test_monthly_or_cumulative_volume_overflow(q0, months):
    # July alone, or two individually representable 31-day integrals, exceed binary64.
    curve = decline.Arps(date(2024, 1, 1), q0, 0, 0)
    with pytest.raises(WellkitError) as caught:
        decline.forecast(curve, as_of=CUTOFF, months=months)
    assert caught.value.code == "numeric_range"


@pytest.mark.parametrize("decline_per_day", [10**308, 1e308])
def test_exponential_limit_preserves_a_finite_integral_after_rate_underflow(
    decline_per_day,
):
    start, stop = date(2024, 1, 1), date(2024, 1, 3)
    curve = decline.Arps(start, 100, decline_per_day, 0)
    assert curve.rate(stop) == 0
    # 100 (1 - exp(-2D)) / D. The tail is smaller than any binary64 value.
    assert curve.volume(start, stop) == pytest.approx(1e-306, rel=1e-14, abs=0)


def test_horizon_may_end_in_november_9999():
    cutoff = date(9999, 10, 31)
    curve = decline.Arps(date(9999, 10, 1), 10, 0, 0)
    rows = decline.forecast(curve, as_of=cutoff, months=1)
    assert rows[1] == decline.ForecastRow(date(9999, 11, 30), 300, 300, 10)


def test_day_before_the_last_calendar_close_is_an_invalid_cutoff():
    curve = decline.Arps(date(2024, 1, 1), 10, 0, 0)
    with pytest.raises(WellkitError) as caught:
        decline.forecast(curve, as_of=date(9999, 12, 30), months=0)
    assert caught.value.code == "invalid_month"


@pytest.mark.parametrize(
    ("start", "months", "code"),
    [
        (date(2024, 1, 15), 1, "invalid_month"),
        (date(2024, 7, 1), 1, "invalid_window"),
        (date(2024, 1, 1), True, "invalid_horizon"),
    ],
)
def test_invalid_requested_window(start, months, code):
    with pytest.raises(WellkitError) as caught:
        production.forecast_monthly(
            history([310, 290, 310]), FIXED[0], start=start, as_of=CUTOFF, months=months
        )
    assert caught.value.code == code


@pytest.mark.parametrize("b", [Decimal(0), Decimal("0.5")])
def test_finite_decimal_exponent_preserves_the_declared_family(b):
    start = date(2024, 1, 1)
    curve = decline.Arps(start, 100, 0.001, b)

    def cumulative(days):
        t = Decimal(days)
        if b == 0:
            return 100000 * (1 - (-t / 1000).exp())
        return 100 * t / (1 + t / 2000)

    july = decline.forecast(curve, as_of=CUTOFF, months=1)[1]
    expected = cumulative(213) - cumulative(182)
    assert july.volume_bbl == pytest.approx(float(expected), rel=3e-13)


@pytest.mark.parametrize("b", [Decimal("1e-500"), Decimal("0.99999999999999999999")])
def test_rounding_cannot_silently_change_an_interior_arps_exponent_to_a_limit(b):
    with pytest.raises(WellkitError) as caught:
        decline.Arps(date(2024, 1, 1), 100, 0.001, b)
    assert caught.value.code == "numeric_range"


@pytest.mark.parametrize(
    "values", [(True, 0, 0), (100, False, 0), (100, 0, True), (100, 0, "0.5")]
)
def test_declared_parameters_must_be_numbers(values):
    with pytest.raises(WellkitError) as caught:
        decline.Arps(date(2024, 1, 1), *values)
    assert caught.value.code == "invalid_model"


@pytest.mark.parametrize("invalid", [None, 1])
def test_malformed_cumulative_bounds_keep_the_public_exception_contract(invalid):
    bounds = decline.RateCumulativeBounds(
        q0_bounds_bbl_day=invalid, minimum_fitted_rate_bbl_day=0.1
    )
    points = [decline.CumulativePoint(n, 100 - n) for n in (0, 1, 2)]
    with pytest.raises(WellkitError) as caught:
        decline.fit_rate_cumulative(
            points, cumulative_origin_bbl=0, b=0.5, bounds=bounds
        )
    assert caught.value.code == "INVALID_CONSTRAINTS"


@pytest.mark.parametrize("limits", [range(1, 200, 198), iter((1, 199))])
def test_cumulative_bounds_still_accept_iterable_pairs(limits):
    def fit(pair):
        return decline.fit_rate_cumulative(
            [decline.CumulativePoint(n, 100 - n) for n in (0, 1, 2)],
            cumulative_origin_bbl=0,
            b=0.5,
            bounds=decline.RateCumulativeBounds(
                q0_bounds_bbl_day=pair, minimum_fitted_rate_bbl_day=0.1
            ),
        )

    assert fit(limits) == fit((1, 199))
