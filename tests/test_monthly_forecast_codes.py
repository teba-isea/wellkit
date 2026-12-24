"""The codes, JSON form and former names of the monthly forecast with fallback."""

import json
import pickle
import warnings
from calendar import monthrange
from datetime import date
from pathlib import Path
from runpy import run_path
from unittest.mock import patch

import pytest

from wellkit import WellkitError, call, decline, dumps, from_dict, loads, production, to_dict

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "specs/cases/monthly-fallback-diagnostics.json").read_text())["cases"]
EVAL = run_path(str(ROOT / "evaluation/evaluate_monthly_starting_rate.py"))
OPERATION = "production.forecast_monthly_with_fallback"
METHODS = ("recommended", "lease_scaled", "average", "auto", "fixed")


def month_end(month):
    return date(2024, month, monthrange(2024, month)[1])


def volumes(rates):
    return [decline.MonthlyVolume(date(2024, month, 1), rate * monthrange(2024, month)[1])
            for month, rate in enumerate(rates, 1) if rate is not None]


def of_well(method="recommended"):
    history, _ = EVAL["reference"](1000)
    return production.forecast_monthly_with_fallback(history, as_of=EVAL["AS_OF"], months=6, method=method)


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("case", CASES, ids=lambda case: case["id"])
def test_codes_of_the_history_and_the_request(case, method):
    last, old = len(case["rates"]), case.get("months_after_last_report", 0)
    result = production.forecast_monthly_with_fallback(
        volumes(case["rates"]), as_of=month_end(last + old), months=case.get("months", 1), method=method
    )
    assert result.diagnostics == tuple(case["codes"])
    assert result.last_observed.month == date(2024, last, 1)
    assert result.months_since_last_observation == old


def test_row_order_and_later_months_do_not_change_the_codes():
    rows = volumes([90] * 7 + [59, 900])
    result = production.forecast_monthly_with_fallback(reversed(rows), as_of=month_end(8), months=1)
    assert result.diagnostics == ("last_month_low",)
    assert result.last_observed == rows[7]


@pytest.mark.parametrize("method", ["recommended", "average"])
def test_kept_fixed_fit_only_when_the_second_solve_fails(method):
    import scipy.optimize

    solve, calls = scipy.optimize.least_squares, []

    def fail_second(*args, **options):
        calls.append(args)
        if len(calls) == 2:
            raise ValueError("synthetic solver refusal")
        return solve(*args, **options)

    assert "kept_fixed_fit" not in of_well(method).diagnostics
    with patch("scipy.optimize.least_squares", fail_second):
        kept = of_well(method)
    assert kept.diagnostics == ("kept_fixed_fit",)
    assert kept.kept_fixed_fit_reason == "fit_failed"
    assert kept.curve_parameters == of_well("fixed").curve_parameters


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
    assert "detail" not in dumps(result)
    assert result.detail is not None
    assert loaded.detail is loaded.kept_fixed_fit_reason is None


def test_pickle_keeps_the_detail_and_refuses_the_former_record():
    result = of_well()
    restored = pickle.loads(pickle.dumps(result))
    assert (restored, restored.detail) == (result, result.detail)
    former = object.__new__(production.MonthlyFallbackForecast)
    with pytest.raises(WellkitError) as caught:
        former.__setstate__({"source": "fit", "forecast": (), "fit_failure_code": None,
                             "fit_failure_message": None, "detail": None, "kept_fixed_fit_reason": None})
    assert caught.value.code == "unsupported_serialization"


@pytest.mark.parametrize("choice", METHODS[1:])
def test_former_option_warns_and_gives_the_same_result(choice):
    history, _ = EVAL["reference"](1000)
    request = {"as_of": EVAL["AS_OF"], "months": 6}
    with pytest.warns(DeprecationWarning, match="use method") as caught:
        former = production.forecast_monthly_with_fallback(history, starting_rate_range=choice, **request)
    assert [item.filename for item in caught] == [__file__]
    assert type(former.method) is str
    named = of_well(choice)
    assert (former, former.detail) == (named, named.detail)


def test_former_option_accepts_only_its_former_values():
    request = {"as_of": EVAL["AS_OF"], "months": 6}
    with pytest.warns(DeprecationWarning), pytest.raises(WellkitError) as caught:
        production.forecast_monthly_with_fallback([], starting_rate_range="recommended", **request)
    assert caught.value.code == "invalid_starting_rate_range"
    with pytest.raises(TypeError, match="both method and its old name"):
        production.forecast_monthly_with_fallback([], starting_rate_range="auto", method="auto", **request)


@pytest.mark.parametrize(("method", "fitted", "used", "notice"), [
    ("lease_scaled", True, "lease_scaled", "Added wells"),
    ("fixed", True, "fixed", "Added wells"),
    ("average", False, None, "not a decline curve"),
])
def test_former_members_still_answer_after_loading(method, fitted, used, notice):
    loaded = loads(dumps(of_well(method)))
    with pytest.warns(DeprecationWarning) as caught:
        assert (loaded.fitted, loaded.starting_rate_range) == (fitted, used)
        assert notice in loaded.notice
    assert [warning.filename for warning in caught] == [__file__] * 3


@pytest.mark.parametrize("rates", [
    [75, 105, 105, 89, 86, 78, 81, 73, 68, 63, 65, 59], [10, 20, 100, None, 70], [20, 10],
], ids=["fit", "assumed_decline", "last_rate"])
@pytest.mark.parametrize("options", [{}, {"method": "recommended"}, {"method": "lease_scaled"}])
def test_call_gives_the_python_result_through_json(rates, options):
    history, as_of = volumes(rates), month_end(len(rates))
    request = {"history": [to_dict(row) for row in history], "as_of": as_of.isoformat(), "months": 3, **options}
    reply = json.loads(json.dumps(call(OPERATION, request), allow_nan=False))
    assert reply["ok"], reply
    assert reply["operation"] == {"id": OPERATION, "contract": 1}
    result = from_dict(reply["result"])
    assert result == production.forecast_monthly_with_fallback(history, as_of=as_of, months=3, **options)
    assert result.method == "lease_scaled"


@pytest.mark.parametrize("method", ["best", ["average"], {"average": 1}, None, 1])
def test_call_refuses_an_unknown_method(method):
    reply = call(OPERATION, {"history": [to_dict(row) for row in volumes([20, 10])],
                             "as_of": "2024-02-29", "months": 1, "method": method})
    assert (reply["error"]["code"], reply["error"]["field"]) == ("invalid_method", "method")


@pytest.mark.parametrize("rates", [
    [75, 105, 105, 89, 86, 78, 81, 73, 68, 63, 65, 59], [10, 20, 100, None, 70], [20, 10],
], ids=["fit", "assumed_decline", "last_rate"])
@pytest.mark.parametrize("method", ["recommended", "lease_scaled"])
def test_the_methods_that_stay_give_no_warning_and_the_same_volumes_when_warnings_are_errors(rates, method):
    request = {"as_of": month_end(len(rates)), "months": 3, "method": method}
    expected = production.forecast_monthly_with_fallback(volumes(rates), **request)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        strict = production.forecast_monthly_with_fallback(volumes(rates), **request)
        assert loads(dumps(strict)) == strict == expected


def _modular():
    return production.forecast_monthly_modular(
        volumes([90, 80, 72, 66, 61, 57]), production.THMRecipeP(seed=1, perturbation_stddev=1e-6),
        as_of=month_end(6), months=1)


@pytest.mark.parametrize(("use", "old", "new"), [
    (lambda: of_well("average"), "method='average'", "method='lease_scaled'"),
    (lambda: of_well("auto"), "method='auto'", "method='lease_scaled'"),
    (lambda: of_well("fixed"), "method='fixed'", "method='lease_scaled'"),
    (lambda: of_well().detail, "detail", "source, curve_parameters and diagnostics"),
    (_modular, "forecast_monthly_modular", "forecast_monthly_with_fallback"),
    (lambda: production.forecast_monthly_assumed_decline(volumes([10, 20, 100, 70]), as_of=month_end(4), months=1),
     "forecast_monthly_assumed_decline", "forecast_monthly_with_fallback"),
], ids=["average", "auto", "fixed", "detail", "modular", "assumed_decline"])
def test_what_will_be_removed_says_so_once_at_the_line_of_the_caller(use, old, new):
    with pytest.warns(DeprecationWarning) as caught:
        use()
    assert [(str(item.message), item.filename) for item in caught] == [
        (f"{old} is deprecated and will be removed in the next minor release; use {new}", __file__)]
