"""Acceptance cases of the monthly forecast with fallback, through the installed Python API.

The expected codes follow the rules in specs/monthly-assumed-decline.md, worked by hand. The
expected volumes are integrated three-segment and exponential declines and a harmonic decline in closed form.

The accuracy of the forecast comes from a sealed test of Wellkit Lab, whose leases are not public:
https://github.com/teba-isea/wellkit-lab/blob/main/research/default-test-results.md (private repository).
"""

import json
from calendar import monthrange
from datetime import date, timedelta
from itertools import pairwise
from math import e, isclose
from pathlib import Path
from runpy import run_path
from unittest.mock import patch

import scipy.optimize

from wellkit import decline, dumps, loads, production

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "specs/cases/monthly-fallback-promotion.json").read_text(encoding="utf-8"))
CURVES = run_path(str(ROOT / "evaluation/evaluate_monthly_starting_rate.py"))
THM = run_path(str(ROOT / "evaluation/evaluate_segmented_thm.py"))
METHODS = ("recommended", "lease_scaled")
STABLE_FIELDS = ("as_of", "method", "source", "last_observed", "months_since_last_observation",
                 "forecast", "fit_failure_code", "fit_failure_message", "diagnostics",
                 "curve_parameters", "parameters_at_bound")


def month_end(year, month):
    return date(year, month, monthrange(year, month)[1])


def fail_second_solve():
    """Let the first fit solve and refuse the lease-scaled one."""
    solve, calls = scipy.optimize.least_squares, []

    def least_squares(*args, **options):
        calls.append(None)
        if len(calls) == 2:
            raise ValueError("synthetic solver refusal")
        return solve(*args, **options)

    return patch("scipy.optimize.least_squares", least_squares)


def forecast(history, **request):
    """The result, after checking that JSON gives every stable field back."""
    result = production.forecast_monthly_with_fallback(history, **request)
    loaded = loads(dumps(result))
    assert loaded == result
    assert all(getattr(loaded, name) == getattr(result, name) for name in STABLE_FIELDS)
    assert result.method == "lease_scaled"
    return result


def check_codes():
    """Each code has a case that raises it and a nearby one that differs in one input."""
    for case in CASES["code_pairs"]:
        for expected, side in ((True, "raises"), (False, "does_not")):
            inputs = case["shared"] | case[side]
            rates = inputs["rates"]
            history = [decline.MonthlyVolume(date(2024, month, 1), rate * monthrange(2024, month)[1])
                       for month, rate in enumerate(rates, 1)]
            for method in METHODS:
                request = {"as_of": month_end(2024, inputs["as_of_month"]), "months": inputs["months"],
                           "method": method}
                if inputs.get("second_solve") == "refused":
                    with fail_second_solve():
                        result = forecast(history, **request)
                else:
                    result = forecast(history, **request)
                assert (case["code"] in result.diagnostics) is expected, (case["code"], side, result.diagnostics)
                assert len(result.forecast) == inputs["months"]
    assert [case["code"] for case in CASES["code_pairs"]] == [
        "last_report_zero", "last_month_low", "last_report_old", "beyond_tested_horizon", "kept_fixed_fit"]


def check_recovered_curve():
    """Rates taken from a known three-segment decline give back its integrated volumes.

    The fit places each average rate at the middle of its month, so the true parameters leave no
    residual. The reference rate and its quadrature are outside the library.
    """
    case = CASES["recovered_curve"]
    d0, final_b, telf = case["decline_per_day"], case["final_b"], case["telf_days"]
    knots = ((e - 1) * telf, (e + 1) * telf)
    starts = [CURVES["add_months"](date.fromisoformat(case["start"]), index)
              for index in range(case["history_months"] + case["forecast_months"] + 1)]
    days = [(after - month).days for month, after in pairwise(starts)]
    ages = [(month - starts[0]).days - days[0] / 2 for month in starts]
    count = case["history_months"]
    for q0 in case["rates_bbl_day"]:
        def rate(age):
            return THM["reference_rate"](age, q0, d0, final_b, telf)

        history = [decline.MonthlyVolume(starts[index], rate(ages[index] + days[index] / 2) * days[index])
                   for index in range(count)]
        truth = [THM["quadrature"](rate, ages[index], ages[index + 1], knots) for index in range(count, len(days))]
        for method in METHODS:
            result = forecast(history, as_of=starts[count] - timedelta(days=1), months=len(truth), method=method)
            assert (result.source, result.diagnostics) == ("fit", ())
            errors = [abs(row.volume_bbl / expected - 1)
                      for row, expected in zip(result.forecast, truth, strict=True)]
            assert max(errors) <= case["relative_tolerance"], (q0, method, max(errors))


def check_volumes():
    """A fit follows an integrated decline. A refused fit gives the closed form of its fallback."""
    for q0 in CASES["exponential_rates_bbl_day"]:
        history, truth = CURVES["reference"](q0)
        for method in METHODS:
            result = forecast(history, as_of=CURVES["AS_OF"], months=len(truth), method=method)
            assert (result.source, result.fit_failure_code) == ("fit", None)
            assert result.curve_parameters
            assert all(isclose(row.volume_bbl, expected, rel_tol=CURVES["CASE"]["relative_truth_tolerance"])
                       for row, expected in zip(result.forecast, truth, strict=True))
    for case in CASES["fallback"]:
        history = [decline.MonthlyVolume(date(2024, month, 1), rate * monthrange(2024, month)[1])
                   for month, rate in enumerate(case["rates"], 1) if rate is not None]
        for method in METHODS:
            result = forecast(history, as_of=month_end(2024, len(case["rates"])), months=1, method=method)
            assert (result.source, result.fit_failure_code) == (case["source"], case["failure"])
            assert result.curve_parameters == result.parameters_at_bound == ()
            numerator, denominator = case["volume_bbl"]
            assert isclose(result.forecast[0].volume_bbl, numerator / denominator, rel_tol=2e-12)


def check_saved_file():
    """A file written by hand from the field table loads, field by field."""
    saved = CASES["saved_result"]
    loaded = loads(json.dumps(saved))
    data = saved["data"]
    assert loaded.as_of == date.fromisoformat(data["as_of"])
    assert (loaded.method, loaded.source, loaded.months_since_last_observation) == ("lease_scaled", "fit", 1)
    assert loaded.last_observed == decline.MonthlyVolume(date(2024, 11, 1), 900.0)
    assert loaded.forecast == (production.ScenarioVolume(date(2025, 1, 31), 880.0),)
    assert loaded.fit_failure_code is loaded.fit_failure_message is None
    assert loaded.diagnostics == ("last_month_low",)
    assert loaded.curve_parameters == (("q0_bbl_day", 60.0), ("final_b", 0.5))
    assert loaded.parameters_at_bound == (("final_b", "lower"),)
    assert json.loads(dumps(loaded))["data"].keys() == data.keys() == set(STABLE_FIELDS)


if __name__ == "__main__":
    check_codes()
    check_recovered_curve()
    check_volumes()
    check_saved_file()
    print("Monthly forecast with fallback: five code pairs, a recovered curve, volumes and a saved file passed.")
