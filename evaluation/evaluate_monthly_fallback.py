"""Check the fallback policy and known synthetic volumes through the installed API."""

import json
from calendar import monthrange
from contextlib import nullcontext
from datetime import date
from fractions import Fraction
from math import isclose
from pathlib import Path
from unittest.mock import patch

from wellkit import WellkitError, decline, production

CASES = json.loads(
    (Path(__file__).resolve().parents[1] / "specs/cases/monthly-fallback-forecast.json").read_text()
)["cases"]


def check_case(case):
    year, cutoff_month = case["year"], case["as_of_month"]
    history = [
        decline.MonthlyVolume(
            date(year, month, 1),
            case.get("override_volumes", {}).get(str(month), rate * monthrange(year, month)[1]),
        )
        for month, rate in enumerate(case["rates"], 1)
        if rate is not None
    ]
    request = {
        "as_of": date(year, cutoff_month, monthrange(year, cutoff_month)[1]),
        "months": len(case["forecast"]),
    }
    solver = (
        patch("scipy.optimize.least_squares", side_effect=ValueError("synthetic solver refusal"))
        if case["failure"] == "fit_failed"
        else nullcontext()
    )
    with solver:
        result = production.forecast_monthly_with_fallback(iter(history), starting_rate_range="auto", **request)
        default = production.forecast_monthly_with_fallback(iter(history), **request)
        try:
            reference = production.forecast_monthly_modular(
                history, production.THMRecipeP(seed=20261220, perturbation_stddev=1e-6),
                max_nfev=400, **request,
            )
        except WellkitError as error:
            assert error.code == case["failure"]
            assert result.fit_failure_message == str(error)
        else:
            assert case["failure"] is None
            assert result.fit_failure_message is None

    assert result.source == case["source"]
    assert result.fitted is (case["source"] == "fit")
    assert result.fit_failure_code == case["failure"]
    assert "added wells are not forecast" in result.notice.lower()
    if not result.fitted:
        assert "not a fitted curve" in result.notice
        if case["detail"] == "AssumedDeclineForecast":
            reference = production.forecast_monthly_assumed_decline(
                history, first_year_loss=0.65, b=1.0, base_months=12, **request
            )
        else:
            reference = production.persist_monthly(history, **request)
    assert type(result.detail).__name__ == case["detail"]
    assert result.detail == reference

    actual = [(row.month_end, row.volume_bbl) for row in result.forecast]
    if isinstance(reference, production.PersistenceForecast):
        expected = [(row.month_end, row.persistence_bbl) for row in reference.rows]
    else:
        expected = [(row.month_end, row.volume_bbl) for row in reference.forecast]
    assert actual == expected
    for (end, volume), (known_end, known_volume) in zip(actual, case["forecast"], strict=True):
        assert end.isoformat() == known_end
        assert isclose(volume, float(Fraction(known_volume)),
                       rel_tol=case.get("relative_tolerance", 2e-12))

    assert default.source == result.source
    if not result.fitted:
        assert default == result


if __name__ == "__main__":
    for synthetic in CASES:
        check_case(synthetic)
    print(f"Monthly fallback forecast: {len(CASES)} cases passed.")
