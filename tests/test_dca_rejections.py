"""Rejections at the installed public API, independent of which fit is requested."""

import json
from datetime import date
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
    assert direct.value.code == workflow.value.code == code


@pytest.mark.parametrize("spec", MODELS)
def test_monthly_admission_codes(spec):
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
