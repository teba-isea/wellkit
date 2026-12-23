"""The decline comparator: errors on reserved months, failures, routes and leaks."""

import json
import warnings
import subprocess
import sys
from dataclasses import replace
from datetime import date, timedelta
from math import exp, sqrt

import pytest

from wellkit import ExperimentalWarning, WellkitError, call, decline, dumps, from_dict, loads, to_dict
from wellkit._kernels.decline import monthly_rate
from wellkit.production_clock import MonthlyReport

MONTHS = tuple(date(2025, month, 1) for month in range(1, 13))
TEST = MONTHS[6:9]
OPTIONS = decline.RateTimeOptions(method="ordinary", rate_bounds_bbl_day=(1, 1000),
                                  decline_bounds_per_day=(0, 1e-9))


def _reports(rates):
    return [MonthlyReport(month, following, following, rate * (following - month).days,
                          (following - month).days)
            for month, following, rate in zip(MONTHS, MONTHS[1:], rates)]


def _candidate(label="flat", **changes):
    return decline.ArpsRateCandidate(**(dict(label=label, b=0, options=OPTIONS) | changes))


def _compare(rates, **options):
    request = dict(history_start=MONTHS[0], test_start=MONTHS[6], test_stop=MONTHS[9],
                   candidates=(_candidate(),))
    return decline.compare_monthly_rate_curves(_reports(rates), **(request | options))


# A constant 100 bbl/d history, with decline held at almost zero, predicts 100 bbl/d.
RATES = (100,) * 6 + (90, 110, 100)


def test_hand_worked_errors_and_weights():
    errors, = _compare(RATES).outcomes[0].errors
    assert (errors.quantity, errors.unit, errors.months) == ("active_rate", "bbl/d", 3)
    assert (errors.rmse, errors.mae, errors.mean_error) == pytest.approx(
        (sqrt(200 / 3), 20 / 3, 0), abs=1e-3)
    weighted, = _compare(RATES, test_weights=zip(TEST, (3, 1, 0))).outcomes[0].errors
    assert (weighted.rmse, weighted.mae, weighted.mean_error) == pytest.approx((10, 10, 5), abs=1e-3)


def test_single_month_and_zero_rate():
    outcome = _compare((100,) * 6 + (0,), test_stop=MONTHS[7]).outcomes[0]
    assert outcome.test_months == TEST[:1]
    assert outcome.errors[0].rmse == outcome.errors[0].mae == pytest.approx(100, abs=1e-3)


def test_test_months_never_reach_a_fit():
    base, changed = _compare(RATES), _compare((100,) * 6 + (900, 800, 700))
    assert base.outcomes[0].fit == changed.outcomes[0].fit
    assert base.outcomes[0].errors != changed.outcomes[0].errors


def test_free_b_without_a_model_keeps_its_status_and_gets_no_number():
    free = decline.ArpsRateCandidate(label="free", b_bounds=(0, 1), options=OPTIONS)
    failed, flat = _compare(RATES, candidates=(free, _candidate())).outcomes
    assert failed.status == "failed" and failed.fit.model is None
    assert (failed.failure.stage, failed.failure.code) == ("fit", failed.fit.status)
    assert failed.failure.code in ("bound_limited", "b_unidentified")
    assert failed.errors == failed.predictions == failed.test_months == ()
    assert flat == _compare(RATES).outcomes[0]


@pytest.mark.parametrize("code", ["insufficient_data", "fit_failed", "numeric_range", "invalid_origin",
                                  "invalid_window", "invalid_weights", "invalid_b", "missing_dependency"])
def test_candidate_error_boundary(monkeypatch, code):
    failure = WellkitError("synthetic", code=code, context={"b": [1, 2], "a": None})
    fit = monthly_rate.fit_monthly

    def stub(*args, **kwargs):
        if kwargs["b"] == 1:
            raise failure
        return fit(*args, **kwargs)

    monkeypatch.setattr(monthly_rate, "fit_monthly", stub)
    candidates = (_candidate(), _candidate("bad", b=1))
    if code in ("insufficient_data", "fit_failed", "numeric_range", "invalid_origin"):
        flat, failed = _compare(RATES, candidates=candidates).outcomes
        assert flat.errors and failed.fit is None and failed.errors == ()
        assert (failed.failure.stage, failed.failure.code) == ("fit", code)
        assert failed.failure.context == (("a", "null"), ("b", "[1,2]"))
    else:
        with pytest.raises(WellkitError) as raised:
            _compare(RATES, candidates=candidates)
        assert raised.value is failure


def test_fits_are_the_public_ones():
    weights = tuple((month, 2.0 if month.month > 3 else 1.0) for month in MONTHS[1:6])
    outcome = _compare(RATES, start=MONTHS[1], weights=iter(weights)).outcomes[0]
    assert outcome.fit == decline.fit_monthly_rate_window(
        _reports(RATES), history_start=MONTHS[0], cutoff=MONTHS[6], options=OPTIONS, b=0,
        start=MONTHS[1], weights=weights)
    assert outcome.fit_months == MONTHS[1:6]


@pytest.mark.parametrize(("options", "code", "field"), [
    (dict(candidates=()), "invalid_options", "candidates"),
    (dict(candidates=(_candidate(), _candidate())), "invalid_options", "candidates[1].label"),
    (dict(candidates=(_candidate(options=None),)), "invalid_options", "candidates[0].options"),
    (dict(test_start=MONTHS[0]), "invalid_window", "test_start"),
    (dict(test_stop=date(2025, 7, 2)), "invalid_window", "test_stop"),
])
def test_rejections(options, code, field):
    with pytest.raises(WellkitError) as caught:
        _compare(RATES, **options)
    assert (caught.value.code, caught.value.field) == (code, field)


def _request(candidates, **extra):
    return dict(reports=[to_dict(row) for row in _reports(RATES)], history_start="2025-01-01",
                test_start="2025-07-01", test_stop="2025-10-01",
                candidates=[to_dict(candidate) for candidate in candidates], **extra)


def test_stable_through_call_and_json():
    transformed = _candidate("transformed", options=decline.TransformedRateOptions(
        method="ordinary", rate_bounds_bbl_day=(1, 1000), decline_bounds_per_day=(0, 0.03)))
    candidates = (_candidate(), transformed)
    weights = tuple(zip(TEST, (1.0, 1.0, 2.0)))
    with warnings.catch_warnings():
        warnings.simplefilter("error", ExperimentalWarning)
        expected = _compare(RATES, candidates=candidates, test_weights=weights)
        assert loads(dumps(expected)) == expected
        request = _request(candidates, test_weights=[[m.isoformat(), w] for m, w in weights])
        response = call("decline.compare_monthly_rate_curves", json.loads(json.dumps(request)))
    assert response["ok"], response
    assert from_dict(response["result"]) == expected


DUONG = decline.DuongRateOptions(
    origin=date(2024, 12, 1), anchor=MONTHS[0], rate_bounds_bbl_day=(1, 4000),
    a_bounds=(0.05, 15), m_bounds=(1.01, 3), method="ordinary")
_GRID = decline.TransformedRateOptions(
    method="soft_l1", loss_scale_bbl_day=5, rate_bounds_bbl_day=(1, 1000),
    decline_bounds_per_day=(0, 0.03))


@pytest.mark.parametrize(("changes", "field"), [
    (dict(b=None, b_grid=(0, 1)), "candidates[0].b_grid"),
    (dict(options=_GRID), "candidates[0].options.method"),
    (dict(b=None, b_bounds=(0, 1), options=replace(OPTIONS, method="soft_l1", loss_scale_bbl_day=5)),
     "candidates[0].options.method"),
])
def test_call_refuses_experimental_candidate_options(changes, field):
    response = call("decline.compare_monthly_rate_curves", _request((_candidate(**changes),)))
    assert (response["error"]["code"], response["error"]["field"]) == ("experimental_operation", field)


def test_call_refuses_duong_and_start_rule():
    duong = {"type": "decline.DuongRateCandidate", "wellkit": "0.6.0", "data": {}}
    for request, field in ((_request((_candidate(),)) | {"candidates": [duong]}, "candidates[0]"),
                           (_request((_candidate(),), start_rule="latest_peak"), "start_rule")):
        error = call("decline.compare_monthly_rate_curves", request)["error"]
        assert (error["code"], error["field"]) == ("experimental_operation", field)


def test_duong_candidate_warns_on_direct_use():
    code = """
import warnings
from datetime import date
from wellkit import ExperimentalWarning, WellkitError, decline
warnings.simplefilter("error", ExperimentalWarning)
options = decline.DuongRateOptions(
    origin=date(2024, 12, 1), anchor=date(2025, 1, 1), rate_bounds_bbl_day=(1, 4000),
    a_bounds=(0.05, 15), m_bounds=(1.01, 3), method="ordinary")
candidate = decline.DuongRateCandidate(label="duong", options=options)
try:
    decline.compare_monthly_rate_curves([], history_start=date(2025, 1, 1),
        test_start=date(2025, 2, 1), test_stop=date(2025, 3, 1), candidates=[candidate])
except ExperimentalWarning as warning:
    assert "DuongRateCandidate" in str(warning)
else:
    raise AssertionError("no warning")
"""
    subprocess.run([sys.executable, "-I", "-c", code], check=True)


def test_thirty_day_reporting_delay_and_shared_sample():
    reports = [replace(row, available_on=row.through + timedelta(days=30)) for row in _reports(RATES)]
    result = decline.compare_monthly_rate_curves(
        reports, history_start=MONTHS[0], test_start=MONTHS[6], test_stop=MONTHS[9],
        candidates=(_candidate(), _candidate("harmonic", b=1)))
    assert result.history_rows[-1].exclusion == result.test_rows[-1].exclusion == "missing_report"
    assert result.scored_months == 2
    assert {outcome.fit_months for outcome in result.outcomes} == {MONTHS[:5]}


def test_result_has_no_order():
    result = _compare(RATES)
    assert not any(hasattr(result, name) for name in ("order_status", "required_months"))
    assert not any(hasattr(result.outcomes[0], name) for name in ("rank", "tied", "refit"))
    with pytest.raises(WellkitError) as caught:
        _compare(RATES, test_weights=[(TEST[0], 1)])
    assert caught.value.code == "invalid_weights"
