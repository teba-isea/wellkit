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
    """The forecast follows a well far above 10,000 bbl/d, and a well scaled by ten scales the forecast."""
    case = CASE["very_large"]
    volumes = []
    for factor in (1, case["scale_factor"]):
        history, truth = segmented_reference(factor * case["q0_bbl_day"])
        result = production.forecast_monthly_with_fallback(iter(history), as_of=AS_OF, months=len(truth),
                                                          method="lease_scaled")
        assert result.source == "fit"
        assert "kept_fixed_fit" not in result.diagnostics
        assert all(isclose(row.volume_bbl, expected, rel_tol=case["relative_truth_tolerance"])
                   for row, expected in zip(result.forecast, truth, strict=True))
        volumes.append([row.volume_bbl for row in result.forecast])
    assert all(isclose(large, case["scale_factor"] * small, rel_tol=case["relative_scale_tolerance"])
               for small, large in zip(*volumes, strict=True))


def check_decline(q0):
    history, truth = reference(q0)
    result = production.forecast_monthly_with_fallback(iter(history), as_of=AS_OF, months=len(truth),
                                                          method="lease_scaled")
    assert (result.source, result.method) == ("fit", "lease_scaled")
    assert "kept_fixed_fit" not in result.diagnostics
    peak = history[0].volume_bbl / 31
    assert 0.01 * peak <= dict(result.curve_parameters)["q0_bbl_day"] <= 10 * peak
    if q0 == CASE["small_bbl_day"]:
        # A starting rate from 10 bbl/d cannot follow this well.
        assert dict(result.curve_parameters)["q0_bbl_day"] < 4
    assert all(isclose(row.volume_bbl, expected, rel_tol=CASE["relative_truth_tolerance"])
               for row, expected in zip(result.forecast, truth, strict=True))


if __name__ == "__main__":
    for rate in (CASE["small_bbl_day"], CASE["large_bbl_day"]):
        check_decline(rate)
    check_very_large()
    print("Starting-rate range: four independent decline references passed.")
