"""The codes and JSON form of the monthly forecast with fallback."""

import json
import pickle
import warnings
from calendar import monthrange
from datetime import date
from pathlib import Path
from runpy import run_path

import pytest

from wellkit import WellkitError, call, decline, dumps, from_dict, loads, production, to_dict

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "specs/cases/monthly-fallback-diagnostics.json").read_text())["cases"]
EVAL = run_path(str(ROOT / "evaluation/evaluate_monthly_starting_rate.py"))
THM = run_path(str(ROOT / "evaluation/evaluate_segmented_thm.py"))
OPERATION = "production.forecast_monthly_with_fallback"
METHODS = ("recommended", "lease_scaled")


def month_end(month):
    return date(2024, month, monthrange(2024, month)[1])


def volumes(rates):
    return [decline.MonthlyVolume(date(2024, month, 1), rate * monthrange(2024, month)[1])
            for month, rate in enumerate(rates, 1) if rate is not None]


def of_well(method="lease_scaled"):
    history, _ = EVAL["reference"](1000)
    return production.forecast_monthly_with_fallback(history, as_of=EVAL["AS_OF"], months=6, method=method)


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("case", CASES, ids=lambda case: case["id"])
def test_codes_of_the_history_and_the_request(case, method):
    last, old = len(case["rates"]), case.get("months_after_last_report", 0)
    result = production.forecast_monthly_with_fallback(
        volumes(case["rates"]), as_of=month_end(last + old), months=case.get("months", 1), method=method
    )
    if method == "lease_scaled":
        assert result.diagnostics == tuple(case["codes"])
    else:  # The same codes of the history. blended_decline was tested to 24 months and adds its own.
        added = ("recent_level_used", "short_history", "recent_start_assumed")
        former = [code for code in case["codes"] if code != "beyond_tested_horizon"]
        assert [code for code in result.diagnostics if code not in added] == former
    assert result.last_observed.month == date(2024, last, 1)
    assert result.months_since_last_observation == old


def test_row_order_and_later_months_do_not_change_the_codes():
    rows = volumes([90] * 7 + [59, 900])
    result = production.forecast_monthly_with_fallback(reversed(rows), as_of=month_end(8), months=1,
                                                       method="lease_scaled")
    assert result.diagnostics == ("last_month_low",)
    assert result.last_observed == rows[7]


def test_kept_fixed_fit_only_when_the_second_solve_fails():
    assert "kept_fixed_fit" not in of_well().diagnostics
    with THM["refused_second_solve"]():
        kept = of_well()
    assert kept.diagnostics == ("kept_fixed_fit",)
    assert kept._kept_fixed_fit_reason == "fit_failed"
    assert kept.curve_parameters != of_well().curve_parameters


def test_parameters_at_a_limit():
    """An exponential decline has b = 0, under the fitted range of 0.5 to 1.5. The other curve has b = 1."""
    limited = of_well()
    assert ("final_b", "lower") in limited.parameters_at_bound
    assert dict(limited.curve_parameters)["final_b"] == pytest.approx(0.5, abs=1e-6)
    history, _ = EVAL["segmented_reference"](EVAL["CASE"]["very_large"]["q0_bbl_day"])
    inside = production.forecast_monthly_with_fallback(history, as_of=EVAL["AS_OF"], months=6)
    assert inside.parameters_at_bound == ()
    assert dict(inside.curve_parameters)["final_b"] == pytest.approx(1, abs=0.01)


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("rates", [
    [75, 105, 105, 89, 86, 78, 81, 73, 68, 63, 65, 59], [10, 20, 100, None, 70], [20, 10],
], ids=["fit", "assumed_decline", "last_rate"])
def test_json_round_trip(rates, method):
    result = production.forecast_monthly_with_fallback(
        volumes(rates), as_of=month_end(len(rates)), months=3, method=method
    )
    loaded = loads(dumps(result))
    assert loaded == result
    assert dumps(loaded) == dumps(result)
    assert loaded._kept_fixed_fit_reason is None
    assert not hasattr(loaded, "kept_fixed_fit_reason")


def test_pickle_refuses_the_former_record():
    result = of_well()
    restored = pickle.loads(pickle.dumps(result))
    assert restored == result
    former = object.__new__(production.MonthlyFallbackForecast)
    with pytest.raises(WellkitError) as caught:
        former.__setstate__({"source": "fit", "forecast": (), "fit_failure_code": None,
                             "fit_failure_message": None, "detail": None, "kept_fixed_fit_reason": None})
    assert caught.value.code == "unsupported_serialization"


@pytest.mark.parametrize("rates", [
    [75, 105, 105, 89, 86, 78, 81, 73, 68, 63, 65, 59], [10, 20, 100, None, 70], [20, 10],
], ids=["fit", "assumed_decline", "last_rate"])
@pytest.mark.parametrize("options", [{}, {"method": "recommended"}, {"method": "lease_scaled"}])
def test_call_gives_the_python_result_through_json(rates, options):
    history, as_of = volumes(rates), month_end(len(rates))
    request = {"history": [to_dict(row) for row in history], "as_of": as_of.isoformat(), "months": 3, **options}
    reply = json.loads(json.dumps(call(OPERATION, request), allow_nan=False))
    assert reply["ok"], reply
    assert reply["operation"] == {"id": OPERATION, "contract": 2}
    result = from_dict(reply["result"])
    assert result == production.forecast_monthly_with_fallback(history, as_of=as_of, months=3, **options)
    assert result.method == ("lease_scaled" if options.get("method") == "lease_scaled" else "blended_decline")


@pytest.mark.parametrize("method", ["best", ["fixed"], {"fixed": 1}, None, 1])
def test_call_refuses_an_unknown_method(method):
    reply = call(OPERATION, {"history": [to_dict(row) for row in volumes([20, 10])],
                             "as_of": "2024-02-29", "months": 1, "method": method})
    assert (reply["error"]["code"], reply["error"]["field"]) == ("invalid_method", "method")


@pytest.mark.parametrize("rates", [
    [75, 105, 105, 89, 86, 78, 81, 73, 68, 63, 65, 59], [10, 20, 100, None, 70], [20, 10],
], ids=["fit", "assumed_decline", "last_rate"])
@pytest.mark.parametrize("method", ["recommended", "lease_scaled"])
def test_no_method_warns_and_volumes_are_the_same_when_warnings_are_errors(rates, method):
    request = {"as_of": month_end(len(rates)), "months": 3, "method": method}
    expected = production.forecast_monthly_with_fallback(volumes(rates), **request)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        strict = production.forecast_monthly_with_fallback(volumes(rates), **request)
        assert loads(dumps(strict)) == strict == expected
