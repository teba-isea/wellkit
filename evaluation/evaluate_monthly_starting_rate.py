"""Independent exponential-volume references for the starting-rate choice."""

import json
from datetime import date
from math import exp, isclose
from pathlib import Path

from wellkit import decline, production

CASE = json.loads(
    (Path(__file__).resolve().parents[1] / "specs/cases/monthly-fallback-starting-rate.json")
    .read_text()
)
AS_OF = date.fromisoformat(CASE["as_of"])


def add_months(first, count):
    year, month = divmod(first.year * 12 + first.month - 1 + count, 12)
    return date(year, month + 1, 1)


def reference(q0):
    first = date.fromisoformat(CASE["start"])
    decay = CASE["decline_per_day"]

    def barrels(begin):
        end = add_months(begin, 1)
        return q0 / decay * (exp(-decay * (begin - first).days) - exp(-decay * (end - first).days))

    months = [add_months(first, i) for i in range(CASE["history_months"])]
    history = [decline.MonthlyVolume(month, barrels(month)) for month in months]
    truth = [barrels(add_months(AS_OF, offset)) for offset in range(1, CASE["forecast_months"] + 1)]
    return history, truth


def check_decline(q0):
    history, truth = reference(q0)
    request = {"as_of": AS_OF, "months": len(truth)}
    fixed = production.forecast_monthly_with_fallback(history, **request)
    scaled = production.forecast_monthly_with_fallback(
        iter(history), starting_rate_range="lease_scaled", **request
    )
    assert fixed.source == scaled.source == "fit"
    assert fixed.starting_rate_range == "fixed"
    assert scaled.starting_rate_range == "lease_scaled"
    assert scaled.kept_fixed_fit_reason is None
    peak = history[0].volume_bbl / 31
    assert scaled.detail.model.q0_bounds_bbl_day == (0.01 * peak, 10 * peak)
    assert all(isclose(row.volume_bbl, expected, rel_tol=CASE["relative_truth_tolerance"])
               for row, expected in zip(scaled.forecast, truth, strict=True))
    if q0 == CASE["small_bbl_day"]:
        assert fixed.detail.fit.parameters[0][1] >= 10
        assert scaled.detail.fit.parameters[0][1] < 4
        assert abs(fixed.forecast[0].volume_bbl - truth[0]) > abs(scaled.forecast[0].volume_bbl - truth[0])
    else:
        assert all(isclose(a.volume_bbl, b.volume_bbl, rel_tol=CASE["large_relative_change_limit"])
                   for a, b in zip(fixed.forecast, scaled.forecast, strict=True))


if __name__ == "__main__":
    for rate in (CASE["small_bbl_day"], CASE["large_bbl_day"]):
        check_decline(rate)
    print("Starting-rate range: two independent decline references passed.")
