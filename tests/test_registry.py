"""The operation registry is complete and old files are still read or refused with the reason."""

import importlib.util
import inspect
import json
import math
from dataclasses import is_dataclass, replace
from importlib import import_module
from pathlib import Path
from typing import get_args, get_type_hints

import pytest

from wellkit import WellkitError, __version__, _removed, call, dumps, loads
from wellkit._removed import MODULES as REMOVED_MODULES
from wellkit._call import _binding, _opened
from wellkit._registry import OPERATIONS, TABLE_FUNCTIONS, _full, records
from wellkit.serialize import _export

from .saved_files import RANSAC, REFUSED, REMOVED_SINCE, _candidate, envelope, refused_requests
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
STABLE = sorted(OPERATIONS)
RANSAC_REQUESTS = {
    "decline.compare_monthly_rate_curves": {"candidates": _candidate(options=RANSAC)},
    "decline.fit_interval_rate": {"options": RANSAC},
    "decline.fit_monthly_rate_window": {"options": RANSAC},
}
# Public names of wellkit that are now in wellkit-preview.
MOVED = {name.removeprefix("wellkit.") for name in _removed.MOVED}

# Refusals of 0.7.0 that changed since, by position in REFUSED, with the error code and field of
# today. None means that the request now runs: "soft_l1" with a declared b became stable.
CHANGED_SINCE = {
    3: None, 5: None, 9: ("invalid_options", "options"), 12: None,
    **{index: ("removed_api", field) for index, field in {
        0: "start_rule", 2: "b_grid", 4: "options.method", 6: "options", 7: "b", 8: "options.method",
        10: "start_rule", 11: "b_grid", 13: "options.method", 14: "spec", 15: "options.method",
        16: "primary", 17: "primary"}.items()},
    30: ("removed_api", "prior"),
    # reservoir.Horizontal*: the three former wells, in fit, forecast and productivity.
    **dict.fromkeys((19, 20, 21, 23, 24, 25, 27, 28, 29), ("removed_api", "well")),
    1: ("removed_api", "candidates"), 31: ("removed_api", "permeability"),
    32: ("removed_api", "permeability"),
}


def test_every_public_function_and_record_has_an_entry():
    public = {path.stem for path in (ROOT / "src" / "wellkit").glob("*.py")
              if not path.stem.startswith("_") and path.stem not in ("serialize", *REMOVED_MODULES)}
    tables = {name.partition(".")[0] for name in TABLE_FUNCTIONS}
    assert set(MODULES) | tables == public
    assert {f"{module}.{name}" for module in tables
            for name in import_module(f"wellkit.{module}").__all__
            if inspect.isfunction(getattr(import_module(f"wellkit.{module}"), name))
            } == set(TABLE_FUNCTIONS)
    assert {name for name, value in EXPORTS.items() if inspect.isfunction(value)} == set(OPERATIONS)
    assert records() == set(RECORDS.values())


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
    reached = set()
    for annotation in _binding(name)[1].values():
        _reachable(annotation, reached)
    request = _wire(REQUESTS[name], tagged_dates=name == "series.pearson")
    seen = {RECORDS[record] for record in reached if record in RECORDS}
    seen |= (_types(request) | _types(call(name, request))) & set(RECORDS.values())
    assert seen - accepted == set()


@pytest.mark.parametrize("name", RANSAC_REQUESTS)
def test_every_rate_fit_refuses_ransac_as_removed(name):
    reply = call(name, _wire(REQUESTS[name] | RANSAC_REQUESTS[name]))
    assert reply["error"]["code"] == "removed_api"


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
def test_call_answers_the_former_experimental_options(index):
    name, request = refused_requests()[index]
    saved = SAVED["refused"][index]
    assert saved["operation"] == name
    # The reply was saved by an earlier version. Only the version it names may differ.
    saved = saved | {"reply": saved["reply"] | {"wellkit": __version__}}
    reply = call(name, request)
    assert reply == call(name, saved["request"])
    if index in CHANGED_SINCE:
        error = reply.get("error")
        assert (error and (error["code"], error.get("field"))) == CHANGED_SINCE[index], reply
        if error is None or error["code"] != "removed_api":
            return
        assert " was removed. Use " in error["message"] or " moved to " in error["message"]
        saved = saved | {"reply": reply}
    if name in RAISED:
        saved = saved | {"reply": saved["reply"] | {"operation": {"id": name, "contract": RAISED[name]}}}
    if REFUSED[index][1].get("well", {}).get("type") == "reservoir.FracturedRectangle":
        # The record is stable now. This request lacks its fields, so only the message changes, and the
        # refusal lists them all.
        assert reply["error"].pop("message") != saved["reply"]["error"]["message"]
        assert reply["error"].pop("context")["missing"]
        saved = saved | {"reply": saved["reply"] | {"error": {
            key: value for key, value in saved["reply"]["error"].items() if key != "message"}}}
    assert reply == saved["reply"]
    # Main accepted several of these: an envelope hid the option from its checks.
    wrapped = request | {key: _enveloped(request[key]) for key in REFUSED[index][1] if key != "points"
                         and key != "origin"}
    reply = call(name, wrapped)
    assert (reply["error"]["code"], reply["error"]["field"]) == (
        saved["reply"]["error"]["code"], saved["reply"]["error"]["field"])


@pytest.mark.parametrize("name, changes", REMOVED_SINCE)
def test_call_refuses_the_removed_options_that_the_files_do_not_hold(name, changes):
    (field, value), = changes.items()
    for sent in (value, _enveloped(value)):
        reply = call(name, _wire(REQUESTS[name]) | {field: sent})
        assert (reply["error"]["code"], reply["error"]["field"]) == ("removed_api", field)
        assert reply["operation"] == {"id": name, "contract": OPERATIONS[name].contract}


@pytest.mark.parametrize("name, option, others", [
    ("decline.compare_monthly_rate_curves", "start_rule", {}),
    ("decline.fit_monthly_rate_window", "start_rule", {}),
    ("decline.fit_monthly_rate_window", "b_grid", {}),
    ("decline.fit_rate_time", "b_bounds", {**SOFT_POINTS, "b": .5}),
    ("production.forecast_monthly_with_fallback", "starting_rate_range", {}),
])
def test_a_removed_option_given_as_null_asks_for_nothing(name, option, others):
    without = _wire(REQUESTS[name] | others)
    without.pop(option, None)
    expected = call(name, without)
    assert expected["ok"] is True, expected
    for null in (None, NULL):
        assert call(name, without | {option: null}) == expected


# Fields and contracts newer than the saved files: name -> (fields of the result, contract).
ADDED = {"fluids.OilState": {"diagnostics": None, "bubblepoint_model": "standing_1947"},
         "fluids.oil": {"diagnostics": [], "bubblepoint_model": "standing_1947"},
         "well.annulus_pressure": {}}
RAISED = {"fluids.oil": 5, "well.annulus_pressure": 2,
          # "recommended" became blended_decline.
          "production.forecast_monthly_with_fallback": 2, **dict.fromkeys((
    # Their fits find an optimum just inside a search limit.
    "decline.fit_monthly", "production.compare_monthly", "production.compare_monthly_or_persistence",
    "production.forecast_monthly", "production.forecast_monthly_with_availability",
    "reservoir.fit", "typewell.forecast_p50",
    # Their results lost the fields of REMOVED_FIELDS.
    "decline.eur_sensitivity", "decline.fit_cumulative_time", "decline.fit_interval_rate"), 2),
          **dict.fromkeys(("decline.compare_monthly_rate_curves", "decline.fit_monthly_rate_window",
                           "decline.fit_rate_time"), 3)}
_CONSENSUS = {"consensus_indices": None, "trials_attempted": 0, "hypotheses_solved": 0}
# Record -> {removed field: the value it has in a file whose sample did not select a removed option}.
REMOVED_FIELDS = {
    "decline.ArpsRateCandidate": {"b_grid": None}, "decline.CumulativeTimeFit": {"free_b": None},
    "decline.MonthlyRateFit": {"b_grid": None, "proposed_start": None},
    "decline.RateTimeOptions": {"ransac": None}, "decline.RateTimeResidualFit": _CONSENSUS,
    "decline.TransformedRateTrial": {"tied": False}, "decline.WindowedRateTimeFit": _CONSENSUS,
}
# Saved records whose sample selects method="ransac", and the options that they can hold today.
SAVED_WITH_RANSAC = {"decline.EURScenario", "decline.EURSensitivity", "decline.RateTimeOptions",
                     "decline.WindowedRateTimeFit"}


def _without_removed_fields(value, selected=False):
    """The value without REMOVED_FIELDS, which are empty unless the sample selected ransac."""
    if type(value) is list:
        return [_without_removed_fields(item, selected) for item in value]
    if type(value) is not dict:
        return value
    if gone := REMOVED_FIELDS.get(value.get("type")):
        held = {key: value["data"][key] for key in gone}
        assert held != gone if selected else held == gone
        data = {key: item for key, item in value["data"].items() if key not in gone}
        if selected and value["type"] == "decline.RateTimeOptions":
            data["method"] = "ordinary"
        value = value | {"data": data}
    return {key: _without_removed_fields(item, selected) for key, item in value.items()}


@pytest.mark.parametrize("name", [*sorted(SAVED_WITH_RANSAC), "decline.RansacControls"])
def test_a_saved_record_with_a_removed_option_is_refused_with_its_replacement(name):
    with pytest.raises(WellkitError, match="was removed. Use method='soft_l1' with a declared b") as error:
        loads(SAVED["records"][name])
    assert error.value.code == "removed_api"


@pytest.mark.parametrize("name", ["HorizontalAnisotropic", "HorizontalIsotropic", "HorizontalPartial"])
def test_a_former_horizontal_well_is_refused_with_its_replacement(name):
    message = f"wellkit.reservoir.{name} was removed. Use reservoir.HorizontalWell"
    reservoir = import_module("wellkit.reservoir")
    with pytest.raises(ImportError) as error:
        getattr(reservoir, name)
    assert str(error.value) == message
    with pytest.raises(ImportError) as error:
        exec(f"from wellkit.reservoir import {name}")
    assert str(error.value) == message
    saved = {"wellkit": "0.7.0", "type": f"reservoir.{name}", "data": {}}
    with pytest.raises(WellkitError, match="was removed. Use reservoir.HorizontalWell") as error:
        loads(json.dumps(saved))
    assert error.value.code == "removed_api"
    reply = call("reservoir.productivity", _wire(REQUESTS["reservoir.productivity"]) | {"well": saved})
    assert (reply["error"]["code"], reply["error"]["field"]) == ("removed_api", "well")
    assert "Use reservoir.HorizontalWell" in reply["error"]["message"]


@pytest.mark.parametrize("name", sorted(SAVED["records"].keys() & MOVED))
def test_a_saved_record_that_moved_says_where_it_went(name):
    with pytest.raises(WellkitError, match="moved to wellkit_preview") as error:
        loads(SAVED["records"][name])
    assert error.value.code == "removed_api"


@pytest.mark.parametrize("name", sorted(SAVED["records"].keys() - {"decline.RansacControls"} - MOVED))
def test_records_saved_before_the_registry_load_and_save_the_same(name):
    record = json.loads(SAVED["records"][name])
    today = _without_removed_fields(record, name in SAVED_WITH_RANSAC)
    value = loads(json.dumps(today))
    if name not in SAVED_WITH_RANSAC:
        assert loads(SAVED["records"][name]) == value
    assert type(value) is _export(name)
    # The envelope carries the installed version; everything else is the same text.
    old = json.loads(json.dumps(today), object_hook=_without_version)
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
    reply["operation"]["contract"] = RAISED.get(name, 1)
    if name in ADDED:
        reply["result"]["data"].update(ADDED[name])
    if name == "decline.compare_monthly_rate_curves":
        reply["result"]["data"]["families_not_requested"].extend(("sepd", "ple"))
    _same(call(name, saved["request"]), _without_removed_fields(reply))
