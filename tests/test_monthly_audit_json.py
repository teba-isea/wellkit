"""The opt-in audit describes the strict monthly fit through its JSON boundary."""

import json
from datetime import date

import pytest

from wellkit import call, decline, dumps, from_dict, loads, to_dict

OPERATION = "decline.fit_monthly"


def observation(month, volume, complete=True):
    return to_dict(decline.MonthlyVolume(date(2024, month, 1), volume, complete))


def request_for(history, spec=None, **bounds):
    return {"history": history, "spec": to_dict(spec or decline.Exponential()), **bounds}


def wire(value):
    return json.dumps(value, allow_nan=False, separators=(",", ":"))


def rejected_audit(request, code):
    ordinary = call(OPERATION, request)
    assert wire(call(OPERATION, dict(request, diagnostics=False))) == wire(ordinary)
    reply = json.loads(wire(call(OPERATION, dict(request, diagnostics=True))))
    assert not reply["ok"]
    assert reply["error"]["code"] == code
    context = reply["error"]["context"]
    audit = context.pop("monthly_audit")
    if not context:
        del reply["error"]["context"]
    assert wire(reply) == wire(ordinary)
    assert audit["code"] == code
    assert audit["message"] == ordinary["error"]["message"]
    assert audit["target"] == "measured_production"
    assert audit["fit"] is None
    return audit


@pytest.mark.parametrize("spec", [
    decline.Exponential(), decline.Hyperbolic(b=0.5),
    decline.WeightedExponential(half_life_months=3),
])
def test_audit_keeps_the_native_fit_and_calendar_decisions(spec):
    request = request_for(
        [observation(5, 290), observation(1, 310), observation(3, 305), observation(8, 0)],
        spec, start="2024-01-01", stop="2024-07-01",
    )
    ordinary = call(OPERATION, request)
    assert ordinary["ok"]
    assert wire(call(OPERATION, dict(request, diagnostics=False))) == wire(ordinary)
    reply = json.loads(wire(call(OPERATION, dict(request, diagnostics=True))))
    assert reply["ok"]
    result = reply["result"]
    audit = result["data"]
    assert audit["status"] == "fitted"
    assert audit["target"] == "measured_production"
    assert wire(audit["fit"]) == wire(ordinary["result"])
    assert audit["requested_start"] == audit["anchor"] == "2024-01-01"
    assert audit["requested_stop"] == audit["stop"] == "2024-07-01"

    rows = audit["rows"]
    assert [(row["month"], row["input_index"], row["original_volume_bbl"],
             row["action"], row["reason"], row["effective_volume_bbl"]) for row in rows] == [
        ("2024-01-01", 1, 310, "fit_input", "complete_positive", 310),
        ("2024-02-01", None, None, "excluded", "missing", None),
        ("2024-03-01", 2, 305, "fit_input", "complete_positive", 305),
        ("2024-04-01", None, None, "excluded", "missing", None),
        ("2024-05-01", 0, 290, "fit_input", "complete_positive", 290),
        ("2024-06-01", None, None, "excluded", "missing", None),
        ("2024-08-01", 3, 0, "excluded", "outside_window", None),
    ]
    assert (rows[1]["elapsed_start_days"], rows[1]["elapsed_stop_days"]) == (31, 60)
    assert rows[-1]["elapsed_start_days"] is rows[-1]["elapsed_stop_days"] is None
    used = [rows[index] for index in (0, 2, 4)]
    if isinstance(spec, decline.WeightedExponential):
        assert [r["root_weight"] for r in used] == pytest.approx([2**(-2/3), 2**(-1/3), 1])
    else:
        assert [r["weight"] for r in used] == [1, 1, 1]

    restored = from_dict(result)
    assert isinstance(restored, dict)
    assert restored["fit"] == from_dict(ordinary["result"])
    assert to_dict(loads(dumps(restored))) == result


@pytest.mark.parametrize("month, volume, complete, code, reason, position", [
    (2, 0, True, "measured_zero", "unreviewed_zero", "interior"),
    (6, 0, True, "measured_zero", "unreviewed_zero", "trailing"),
    (6, -1, False, "partial_month", "partial_month", None),
    (6, True, True, "invalid_volume", "invalid_volume", None),
    (6, None, True, "invalid_volume", "invalid_volume", None),
])
def test_rejections_retain_originals_and_withhold_usable_rows(month, volume, complete,
                                                              code, reason, position):
    history = [observation(1, 310), observation(3, 305), observation(5, 290),
               observation(month, volume, complete)]
    audit = rejected_audit(request_for(history), code)
    assert audit["status"] == "rejected"
    assert audit["stop"] == f"2024-{max(5, month) + 1:02d}-01"
    row = next(row for row in audit["rows"] if row["input_index"] == 3)
    assert row["month"] == f"2024-{month:02d}-01"
    assert row["original_volume_bbl"] == volume
    assert type(row["original_volume_bbl"]) is type(volume)
    assert row["original_complete"] is complete
    assert (row["action"], row["reason"], row["zero_position"]) == ("excluded", reason, position)
    assert row["effective_volume_bbl"] is None
    assert all(row["action"] == "withheld" and row["effective_volume_bbl"] is None
               for row in audit["rows"] if row["status"] == "positive")


def test_duplicate_keeps_both_originals_in_input_order():
    history = [observation(3, 305), observation(1, 310), observation(3, 304)]
    audit = rejected_audit(request_for(history), "duplicate_month")
    assert [(row["month"], row["input_index"], row["original_volume_bbl"], row["reason"])
            for row in audit["rows"]] == [
        ("2024-01-01", 1, 310, "fit_not_attempted"),
        ("2024-02-01", None, None, "missing"),
        ("2024-03-01", 0, 305, "duplicate_month"),
        ("2024-03-01", 2, 304, "duplicate_month"),
    ]


def test_abstention_retains_actual_objective_inputs():
    history = [observation(1, 510), observation(2, 310), observation(3, 110)]
    request = request_for(history, decline.Exponential(max_decline_per_day=0.00001))
    audit = rejected_audit(request, "upper_boundary")
    assert audit["status"] == "abstained"
    assert [row["effective_volume_bbl"] for row in audit["rows"]] == [510, 310, 110]
    assert {row["action"] for row in audit["rows"]} == {"fit_input"}

    audit = rejected_audit(dict(request, history=history[:2]), "insufficient_data")
    assert audit["status"] == "rejected"
    assert {row["action"] for row in audit["rows"]} == {"withheld"}


def test_recency_fit_still_uses_a_month_when_its_observed_multiplier_underflows():
    early = to_dict(decline.MonthlyVolume(date(2022, 1, 1), 1000))
    history = [early, observation(3, 310), observation(4, 300), observation(5, 310)]
    request = request_for(history, decline.WeightedExponential(half_life_months=0.01))
    reply = call(OPERATION, dict(request, diagnostics=True))
    assert reply["ok"]
    row = reply["result"]["data"]["rows"][0]
    assert row["root_weight"] == 0
    assert row["action"] == "fit_input"
    assert row["effective_volume_bbl"] == 1000
    assert wire(reply["result"]["data"]["fit"]) == wire(call(OPERATION, request)["result"])


@pytest.mark.parametrize("failure, code", [
    ("missing_spec", "invalid_request"),
    ("bad_date", "invalid_envelope"),
    ("reversed_window", "invalid_window"),
    ("nonfinite", "non_finite_value"),
])
def test_early_errors_return_strict_json_and_preserve_submitted_rows(failure, code):
    history = [observation(1, 310), observation(3, 305)]
    request = request_for(history, start="2024-01-01", stop="2024-07-01")
    if failure == "missing_spec":
        del request["spec"]
    elif failure == "bad_date":
        history[1]["data"]["month"] = "2024-02-30"
    elif failure == "reversed_window":
        request["stop"] = "2023-12-01"
    else:
        history[1]["data"]["volume_bbl"] = float("inf")
    audit = rejected_audit(request, code)
    assert audit["stage"] == "before_monthly_decisions"
    assert audit["anchor"] is audit["stop"] is None
    assert audit["requested_start"] == request["start"]
    assert audit["requested_stop"] == request["stop"]
    assert [row["input_index"] for row in audit["rows"]] == [0, 1]
    assert all(row["action"] == "withheld" and row["effective_volume_bbl"] is None
               for row in audit["rows"])
    expected = history if failure != "nonfinite" else [history[0], None]
    assert [row["original_observation"] for row in audit["rows"]] == expected
    if failure == "bad_date":
        assert audit["rows"][1]["month"] == "2024-02-30"


def test_free_b_refuses_the_audit_and_says_so():
    request = request_for([observation(1, 310)])
    request["spec"] = to_dict(decline.FreeB(b_bounds=(0.1, 0.9), decline_bounds_per_day=(0, 1)))
    reply = call(OPERATION, dict(request, diagnostics=True))
    assert (reply["error"]["code"], reply["error"]["field"]) == ("invalid_request", "diagnostics")
    assert reply["error"]["context"]["monthly_audit"]["stage"] == "before_monthly_decisions"


def test_diagnostics_is_a_boolean_only_on_the_monthly_json_call():
    reply = call(OPERATION, dict(request_for([]), diagnostics=1))
    assert reply["error"]["code"] == "invalid_request"
    assert reply["error"]["field"] == "diagnostics"
    reply = call("series.shift_date", {"at": "2024-01-01", "months": 1, "diagnostics": True})
    assert reply["error"]["code"] == "invalid_request"
    assert "context" not in reply["error"]


def test_strict_audit_keeps_missing_months_and_ignores_outside_validation():
    history = [observation(1, -1, False), observation(3, 300),
               observation(6, 0), observation(6, 0)]
    request = request_for(history, start="2024-02-01", stop="2024-06-01")
    audit = rejected_audit(request, "insufficient_data")
    assert [(row["month"], row["reason"], row["elapsed_start_days"], row["elapsed_stop_days"])
            for row in audit["rows"]] == [
        ("2024-01-01", "outside_window", None, None),
        ("2024-02-01", "missing", 0, 29),
        ("2024-03-01", "fit_not_attempted", 29, 60),
        ("2024-04-01", "missing", 60, 90),
        ("2024-05-01", "missing", 90, 121),
        ("2024-06-01", "outside_window", None, None),
        ("2024-06-01", "outside_window", None, None),
    ]


def test_calendar_domain_error_keeps_the_last_representable_month():
    history = [
        to_dict(decline.MonthlyVolume(date(9999, month, 1), volume))
        for month, volume in [(9, 310), (11, 300), (12, 290)]
    ]
    audit = rejected_audit(request_for(history), "calendar_domain")
    assert audit["stop"] is None
    assert [(row["month"], row["reason"], row["elapsed_start_days"], row["elapsed_stop_days"])
            for row in audit["rows"]] == [
        ("9999-09-01", "fit_not_attempted", 0, 30),
        ("9999-10-01", "missing", 30, 61),
        ("9999-11-01", "fit_not_attempted", 61, 91),
        ("9999-12-01", "fit_not_attempted", 91, 122),
    ]
