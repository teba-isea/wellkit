"""Check the fallback policy and known synthetic volumes through the installed API."""

import json
from calendar import monthrange
from contextlib import nullcontext
from datetime import date
from fractions import Fraction
from math import isclose
from pathlib import Path
from runpy import run_path
from unittest.mock import patch

from wellkit import decline, production

CASES = json.loads(
    (Path(__file__).resolve().parents[1] / "specs/cases/monthly-fallback-forecast.json").read_text()
)["cases"]
REFUSED_SECOND_SOLVE = run_path(str(Path(__file__).with_name("evaluate_segmented_thm.py")))["refused_second_solve"]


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
    default = production.forecast_monthly_with_fallback(iter(history), **request)
    assert default == production.forecast_monthly_with_fallback(history, method="lease_scaled", **request)
    if case["failure"] == "fit_failed":
        solver = patch("scipy.optimize.least_squares", side_effect=ValueError("synthetic solver refusal"))
    elif case["source"] == "fit":
        solver = REFUSED_SECOND_SOLVE()  # The known volumes are those of the first fit.
    else:
        solver = nullcontext()
    with solver:
        result = production.forecast_monthly_with_fallback(iter(history), **request)

    assert result.source == case["source"]
    assert result.fit_failure_code == case["failure"]
    assert (result.fit_failure_message is None) is (case["failure"] is None)
    assert bool(result.curve_parameters) is (result.source == "fit")
    for row, (known_end, known_volume) in zip(result.forecast, case["forecast"], strict=True):
        assert row.month_end.isoformat() == known_end
        assert isclose(row.volume_bbl, float(Fraction(known_volume)),
                       rel_tol=case.get("relative_tolerance", 2e-12))


if __name__ == "__main__":
    for synthetic in CASES:
        check_case(synthetic)
    print(f"Monthly fallback forecast: {len(CASES)} cases passed.")
