"""Independent exponential-volume references for the starting-rate choice."""

import json
from datetime import date
from math import e, exp, isclose
from pathlib import Path
from runpy import run_path

from wellkit import decline, production

CASE = json.loads(
    (Path(__file__).resolve().parents[1] / "specs/cases/monthly-fallback-starting-rate.json")
    .read_text()
)
AS_OF = date.fromisoformat(CASE["as_of"])


def add_months(first, count):
    year, month = divmod(first.year * 12 + first.month - 1 + count, 12)
    return date(year, month + 1, 1)


def monthly_volumes(area):
    """History and true forecast volumes from area(start, stop), in bbl between two ages in days."""
    first = date.fromisoformat(CASE["start"])

    def barrels(begin):
        return area((begin - first).days, (add_months(begin, 1) - first).days)

    months = [add_months(first, i) for i in range(CASE["history_months"])]
    history = [decline.MonthlyVolume(month, barrels(month)) for month in months]
    truth = [barrels(add_months(AS_OF, offset)) for offset in range(1, CASE["forecast_months"] + 1)]
    return history, truth


def reference(q0):
    decay = CASE["decline_per_day"]
    return monthly_volumes(lambda start, stop: q0 / decay * (exp(-decay * start) - exp(-decay * stop)))


def segmented_reference(q0):
    """The same months on a three-segment decline, integrated without the library's curve."""
    case = CASE["very_large"]
    curve = run_path(str(Path(__file__).with_name("evaluate_segmented_thm.py")))
    d0, bf, telf = case["decline_per_day"], case["final_b"], case["telf_days"]
    knots = ((e - 1) * telf, (e + 1) * telf)
    return monthly_volumes(lambda start, stop: curve["quadrature"](
        lambda t: curve["reference_rate"](t, q0, d0, bf, telf), start, stop, knots
    ))


def check_very_large():
    """auto follows a well above the fixed range, and a well scaled by ten scales the forecast."""
    case = CASE["very_large"]
    volumes = []
    for factor in (1, case["scale_factor"]):
        history, truth = segmented_reference(factor * case["q0_bbl_day"])
        request = {"as_of": AS_OF, "months": len(truth)}
        result = production.forecast_monthly_with_fallback(iter(history), starting_rate_range="auto", **request)
        assert result.source == "fit"
        assert result.starting_rate_range == "lease_scaled"
        assert result.kept_fixed_fit_reason is None
        assert result == production.forecast_monthly_with_fallback(
            history, starting_rate_range="lease_scaled", **request
        )
        assert all(isclose(row.volume_bbl, expected, rel_tol=case["relative_truth_tolerance"])
                   for row, expected in zip(result.forecast, truth, strict=True))
        fixed = production.forecast_monthly_with_fallback(history, starting_rate_range="fixed", **request)
        assert fixed.starting_rate_range == "fixed"
        error = sum(abs(row.volume_bbl - expected) for row, expected in zip(fixed.forecast, truth, strict=True))
        assert error / sum(truth) > case["fixed_relative_error_minimum"]
        volumes.append([row.volume_bbl for row in result.forecast])
    assert all(isclose(large, case["scale_factor"] * small, rel_tol=case["relative_scale_tolerance"])
               for small, large in zip(*volumes, strict=True))


def check_decline(q0):
    history, truth = reference(q0)
    request = {"as_of": AS_OF, "months": len(truth)}
    fixed = production.forecast_monthly_with_fallback(history, starting_rate_range="auto", **request)
    scaled = production.forecast_monthly_with_fallback(iter(history), **request)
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


def check_average(q0):
    """average is the mean of the exponential truth and a harmonic decline from the first month.

    That month is the peak and has nothing before it, so the base is zero. A 65 % first-year
    loss with b = 1 gives a nominal decline of 13/7 per 365.25 days.
    """
    history, truth = reference(q0)
    months = [add_months(AS_OF, offset) for offset in range(1, len(truth) + 1)]

    def middle(month):
        return month.toordinal() + (add_months(month, 1) - month).days / 2

    def growth(month):
        return 1 + 13 / 7 * (middle(month) - middle(history[0].month)) / 365.25

    last = history[-1]
    rate = last.volume_bbl / (add_months(last.month, 1) - last.month).days * growth(last.month)
    assumed = [rate / growth(month) * (add_months(month, 1) - month).days for month in months]
    result = production.forecast_monthly_with_fallback(
        iter(history), as_of=AS_OF, months=len(truth), starting_rate_range="average"
    )
    assert (result.source, result.detail.fallback.source) == ("average", "assumed_decline")
    assert all(isclose(row.volume_bbl, (curve + other) / 2, rel_tol=CASE["relative_truth_tolerance"])
               for row, curve, other in zip(result.forecast, truth, assumed, strict=True))


if __name__ == "__main__":
    for rate in (CASE["small_bbl_day"], CASE["large_bbl_day"]):
        check_decline(rate)
        check_average(rate)
    check_very_large()
    print("Starting-rate range: six independent decline references passed.")
