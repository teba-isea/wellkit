"""The operation registry is complete, refuses what it declares and still reads old files."""

import importlib.util
import inspect
import json
import math
from dataclasses import is_dataclass, replace
from importlib import import_module
from pathlib import Path
from typing import get_args, get_type_hints

import pytest

from wellkit import call, dumps, loads
from wellkit._call import _binding, _opened
from wellkit._registry import OPERATIONS, STABLE_RECORDS, _full, records_of, tier_of
from wellkit.serialize import _export

from .saved_files import RANSAC, REFUSED, REFUSED_SINCE, _candidate, envelope, refused_requests
from .test_call import REQUESTS, _wire

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = [json.loads((ROOT / "tests" / "fixtures" / name).read_text(encoding="utf-8"))
            for name in ("saved-by-0.7.0.json", "saved-by-main-cafe6a2.json")]
SAVED = {"refused": FIXTURES[0]["refused"],
         **{part: {**FIXTURES[0][part], **FIXTURES[1][part]} for part in ("calls", "records")}}
MODULES = {name: import_module(f"wellkit.{name}")
           for name in dict.fromkeys(operation.partition(".")[0] for operation in OPERATIONS)}
EXPORTS = {f"{module}.{export}": vars(namespace)[export]
           for module, namespace in MODULES.items() for export in namespace.__all__}
RECORDS = {value: name for name, value in EXPORTS.items() if inspect.isclass(value) and is_dataclass(value)}
STABLE = sorted(name for name, entry in OPERATIONS.items() if entry.tier == "stable")
# RateTimeOptions carries RansacControls into these fits, which refuse the method themselves.
RANSAC_REFUSED_BY_THE_FIT = {
    "decline.compare_monthly_rate_curves": {"candidates": _candidate(options=RANSAC)},
    "decline.fit_interval_rate": {"options": RANSAC},
    "decline.fit_monthly_rate_window": {"options": RANSAC},
}
# Refusals of 0.7.0 that changed when "soft_l1" with a declared b became stable, by position in
# REFUSED, with the error code of today. None means that the request now runs.
CHANGED_SINCE = {3: None, 5: None, 6: "experimental_operation", 9: "invalid_options", 12: None}


def test_every_public_function_and_record_has_an_entry():
    public = {path.stem for path in (ROOT / "src" / "wellkit").glob("*.py")
              if not path.stem.startswith("_") and path.stem != "serialize"}
    assert set(MODULES) == public
    assert {name for name, value in EXPORTS.items() if inspect.isfunction(value)} == set(OPERATIONS)
    assert [name for name in RECORDS.values() if tier_of(name) is None] == []
    named = {record for name, entry in OPERATIONS.items()
             for record in _full(name, entry.records).union(*(option.records for option in entry.refuses))}
    assert named == set(RECORDS.values())
    assert not records_of("stable").intersection(STABLE_RECORDS)


def test_every_operation_with_a_saved_reply_is_still_stable():
    assert set(SAVED["calls"]) <= set(STABLE)
    assert not FIXTURES[0]["calls"].keys() & FIXTURES[1]["calls"].keys()


def test_contract_numbers_are_positive_integers():
    assert all(type(entry.contract) is int and entry.contract >= 1 for entry in OPERATIONS.values())


def test_published_tables_come_from_the_registry():
    spec = importlib.util.spec_from_file_location("render_stability", ROOT / "docs" / "render_stability.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    stale = [path.name for path, text in script.rendered() if path.read_text(encoding="utf-8") != text]
    assert stale == [], "run python docs/render_stability.py"


def _reachable(annotation, found):
    if inspect.isclass(annotation) and is_dataclass(annotation) and annotation not in found:
        found.add(annotation)
        for hint in get_type_hints(annotation).values():
            _reachable(hint, found)
    for argument in get_args(annotation):
        _reachable(argument, found)
    return found


def _types(value):
    """Record types named in a JSON value."""
    if type(value) is list:
        return set().union(*map(_types, value))
    if type(value) is not dict:
        return set()
    own = {value["type"]} if value.keys() == {"data", "type", "wellkit"} else set()
    return own.union(*map(_types, value.values()))


@pytest.mark.parametrize("name", STABLE)
def test_every_record_that_reaches_a_stable_operation_is_declared(name):
    entry = OPERATIONS[name]
    accepted = _full(name, entry.records)
    assert {record for record in accepted if tier_of(record) != "stable"} == set()
    reached = set()
    for annotation in _binding(name)[1].values():
        _reachable(annotation, reached)
    request = _wire(REQUESTS[name], tagged_dates=name == "series.pearson")
    seen = {RECORDS[record] for record in reached if record in RECORDS}
    seen |= (_types(request) | _types(call(name, request))) & set(RECORDS.values())
    refused = set().union(*(option.records for option in entry.refuses))
    if name in RANSAC_REFUSED_BY_THE_FIT:
        refused.add("decline.RansacControls")
    assert seen - accepted - refused == set()


@pytest.mark.parametrize("name", RANSAC_REFUSED_BY_THE_FIT)
def test_the_other_rate_fits_refuse_ransac_themselves(name):
    reply = call(name, _wire(REQUESTS[name] | RANSAC_REFUSED_BY_THE_FIT[name]))
    assert reply["error"]["code"] == "invalid_options"


@pytest.mark.parametrize("name", sorted(set(OPERATIONS) - set(STABLE)))
def test_call_does_not_know_a_trial_operation(name):
    reply = call(name, {})
    assert (reply["error"]["code"], reply["operation"]["contract"]) == ("unknown_operation", None)


NULL = envelope("NoneType", None)
SOFT_POINTS = {key: value for case in REFUSED if case[0] == "decline.fit_rate_time" and "b_bounds" in case[1]
               for key, value in case[1].items()}


def _enveloped(value):
    """The same value with every string, null, list and plain dictionary in its own envelope."""
    if type(value) is dict and value.keys() == {"data", "type", "wellkit"}:
        return value | {"data": {key: _enveloped(item) for key, item in value["data"].items()}}
    if type(value) is list:
        return envelope("list", [_enveloped(item) for item in value])
    return envelope(type(value).__name__, value) if type(value) in (str, type(None)) else value


@pytest.mark.parametrize("index", range(len(REFUSED)))
def test_call_refuses_every_experimental_option(index):
    name, request = refused_requests()[index]
    saved = SAVED["refused"][index]
    assert saved["operation"] == name
    reply = call(name, request)
    assert reply == call(name, saved["request"])
    if index in CHANGED_SINCE:
        assert reply.get("error", {}).get("code") == CHANGED_SINCE[index], reply
        return
    if REFUSED[index][1].get("well", {}).get("type") == "reservoir.FracturedRectangle":
        # The record is stable now. This request lacks its fields, so only the message changes.
        assert reply["error"].pop("message") != saved["reply"]["error"]["message"]
        saved = saved | {"reply": saved["reply"] | {"error": {
            key: value for key, value in saved["reply"]["error"].items() if key != "message"}}}
    assert reply == saved["reply"]
    # Main accepted several of these: an envelope hid the option from its checks.
    wrapped = request | {key: _enveloped(request[key]) for key in REFUSED[index][1] if key != "points"
                         and key != "origin"}
    reply = call(name, wrapped)
    assert (reply["error"]["code"], reply["error"]["field"]) == (
        saved["reply"]["error"]["code"], saved["reply"]["error"]["field"])


@pytest.mark.parametrize("name, changes", REFUSED_SINCE)
def test_call_refuses_the_options_of_later_promotions(name, changes):
    (field, value), = changes.items()
    for sent in (value, _enveloped(value)):
        reply = call(name, _wire(REQUESTS[name]) | {field: sent})
        assert (reply["error"]["code"], reply["error"]["field"]) == ("experimental_operation", field)
        assert reply["operation"] == {"id": name, "contract": OPERATIONS[name].contract}


@pytest.mark.parametrize("name, changes, field", [
    ("decline.compare_monthly_rate_curves", {"start_rule": NULL}, "start_rule"),
    ("decline.fit_monthly_rate_window", {"start_rule": NULL}, "start_rule"),
    ("decline.fit_monthly_rate_window", {"b_grid": NULL}, "b_grid"),
    ("decline.fit_rate_time", {**SOFT_POINTS, "b": .5, "b_bounds": NULL}, "spec.method"),
])
def test_an_option_given_as_an_enveloped_null_is_refused_as_before(name, changes, field):
    reply = call(name, _wire(REQUESTS[name] | changes))
    assert (reply["error"]["code"], reply["error"]["field"]) == ("experimental_operation", field)


def test_every_declared_option_has_a_refused_request():
    requests = refused_requests(REFUSED + REFUSED_SINCE)
    untested = [(name, option.scope) for name, entry in OPERATIONS.items() for option in entry.refuses
                if option.find is not None
                and not any(option.find(_opened(request)) for operation, request in requests if operation == name)]
    assert untested == []


@pytest.mark.parametrize("name, changes", [
    case for index, case in enumerate(REFUSED) if CHANGED_SINCE.get(index, "") is not None and case[0] in (
        "decline.fit_monthly_rate_window", "decline.fit_cumulative_time", "sweep.trace")])
def test_a_forgotten_declaration_is_still_refused(name, changes, monkeypatch):
    monkeypatch.setitem(OPERATIONS, name, replace(OPERATIONS[name], refuses=()))
    reply = call(name, _wire(REQUESTS[name] | changes))
    assert reply["error"]["code"] == "experimental_operation", reply


# Fields and contracts newer than the saved files: name -> (fields of the result, contract).
ADDED = {"fluids.OilState": {"diagnostics": None}, "fluids.oil": {"diagnostics": []}}
RAISED = {"fluids.oil": 2}


@pytest.mark.parametrize("name", sorted(SAVED["records"]))
def test_records_saved_before_the_registry_load_and_save_the_same(name):
    text = SAVED["records"][name]
    value = loads(text)
    assert type(value) is _export(name)
    # The envelope carries the installed version; everything else is the same text.
    old = json.loads(text, object_hook=_without_version)
    if name in ADDED:
        old["data"].update(ADDED[name])
    assert json.loads(dumps(value), object_hook=_without_version) == old


def _without_version(value):
    return {key: item for key, item in value.items() if key != "wellkit"}


def _same(new, old, path=""):
    """Equal, with room for the last digits of a fit on another processor or SciPy version."""
    if type(old) is dict:
        assert new.keys() == old.keys(), path
        for key in old.keys() - {"wellkit", "evaluations"}:
            _same(new[key], old[key], f"{path}.{key}")
    elif type(old) is list:
        assert len(new) == len(old), path
        for index, pair in enumerate(zip(new, old)):
            _same(*pair, f"{path}[{index}]")
    elif type(old) is float:
        assert type(new) is float and math.isclose(new, old, rel_tol=1e-6, abs_tol=1e-9), (path, new, old)
    else:
        assert type(new) is type(old) and new == old, (path, new, old)


@pytest.mark.parametrize("name", sorted(SAVED["calls"]))
def test_requests_saved_before_the_registry_give_the_same_reply(name):
    saved = SAVED["calls"][name]
    reply = json.loads(json.dumps(saved["reply"]))
    if name in ADDED:
        reply["result"]["data"].update(ADDED[name])
        reply["operation"]["contract"] = RAISED[name]
    _same(call(name, saved["request"]), reply)
