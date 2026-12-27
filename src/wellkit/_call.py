"""JSON request boundary for the stable public operations."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import fields
from datetime import date, datetime
from functools import cache
from inspect import Parameter, signature
from math import isfinite
from types import NoneType, UnionType
from typing import Literal, Union, cast, get_args, get_origin, get_type_hints

from . import __version__, decline, production_clock, series
from ._errors import WellkitError
from ._kernels.decline.arps_monthly_audit import _ledger
from ._registry import ADDED_LATER, OPERATIONS, TABLE_FUNCTIONS
from ._removed import refuse_removed_name, without_removed_arguments
from ._units import unit_of
from .serialize import (_ENVELOPE_KEYS, _NAMES, _RECORDS, _REQUEST, _VALUE_TYPES, _decode, _export,
                        _may_omit, _record_fields, _say_where, to_dict)

# Provide wire hints for parameters whose Python signatures predate annotations.
# The function still performs domain validation after conversion.
_NUMBER = float | None
_OBSERVATIONS = Iterable[tuple[date, _NUMBER]]
_KEYED_VALUES = Iterable[tuple[str | int | date, _NUMBER]]
_WIRE_HINTS = {
    "quality.check_series": {"observations": _OBSERVATIONS},
    "quality.find_level_shifts": {"observations": _OBSERVATIONS,
                                  "declared": tuple[tuple[date, str], ...]},
    "quality.find_outliers": {"observations": _OBSERVATIONS, "breaks": Iterable[date]},
    "quality.find_stops": {"observations": _OBSERVATIONS},
    "quality.review_series": {"observations": _OBSERVATIONS,
                              "declared": tuple[tuple[date, str], ...]},
    "decline.compare_monthly_rate_curves": {
        "reports": Iterable[production_clock.MonthlyReport],
        "candidates": Iterable[decline.ArpsRateCandidate | decline.DeclineRateCandidate],
        "weights": tuple[tuple[date, float], ...] | None,
        "test_weights": tuple[tuple[date, float], ...] | None},
    "decline.fit_interval_rate": {"reports": Iterable[production_clock.IntervalReport],
                                  "periods": Iterable[series.Period],
                                  "weights": tuple[tuple[date, float], ...] | None},
    "decline.fit_monthly_rate_window": {"reports": Iterable[production_clock.MonthlyReport],
                                        "weights": tuple[tuple[date, float], ...] | None},
    "decline.fit_cumulative_time": {"points": Iterable[decline.CumulativeTimePoint]},
    "ratio_fit.compare_monthly_ratio_fits": {"test_weights": tuple[tuple[date, float], ...] | None},
    "decline.fit_fetkovich": {"points": Iterable[decline.RatePoint], "origin": date,
                              "cumulative": tuple[tuple[date, float], ...] | None},
    "decline.fit_late": {"points": Iterable[decline.RatePoint]},
    "decline.fit_monthly": {"history": Iterable[decline.MonthlyVolume]},
    "decline.fit_rate_time": {"points": Iterable[decline.RatePoint],
                              "weights": tuple[tuple[date, float], ...] | None},
    "decline.fit_rate_cumulative": {"points": Iterable[decline.CumulativePoint]},
    "decline.late_from_match": dict.fromkeys(("origin", "bdf_since", "at"), date),
    "series.group_observations": {"observations": Iterable[tuple[date, object]]},
    "series.pearson": {"left": _KEYED_VALUES, "right": _KEYED_VALUES},
    "series.select_dates": {"observations": _OBSERVATIONS, "dates": Iterable[date]},
    "series.select_positions": {"observations": _OBSERVATIONS},
}


@cache
def _binding(operation_id):
    function = _export(operation_id)
    return signature(function), get_type_hints(function) | _WIRE_HINTS.get(operation_id, {})


def _validate_json(value, field):
    kind = type(value)
    if kind is dict and all(type(key) is str for key in value):
        for key, item in value.items():
            _validate_json(item, f"{field}.{key}")
    elif kind is list:
        for index, item in enumerate(value):
            _validate_json(item, f"{field}[{index}]")
    elif kind is float and not isfinite(value):
        raise WellkitError("request contains a non-finite number", code="non_finite_value",
                           field=field)
    elif kind not in (type(None), bool, int, float, str):
        raise WellkitError("request values must be JSON-safe", code="invalid_request",
                           field=field)


def _argument(value, hint, field):
    if get_origin(hint) is Iterable:
        hint = tuple[get_args(hint)[0], ...]
    try:
        return _decode(value, hint)
    except WellkitError as exc:
        _say_where(exc, field)
        if exc.field is None:
            exc.field = field
        raise


def _json_snapshot(value):
    """Keep the JSON-safe portion of a request without aliasing its containers."""
    try:
        _validate_json(value, "value")
    except (WellkitError, RecursionError):
        return None
    if type(value) not in (list, dict):
        return value
    root = value.copy()
    pending = [root]
    while pending:
        container = pending.pop()
        keys = container if type(container) is dict else range(len(container))
        for key in keys:
            child = container[key]
            if type(child) in (dict, list):
                container[key] = child.copy()
                pending.append(container[key])
    return root


def _early_monthly_audit(request, error):
    audit = {
        "schema_version": 1, "target": "measured_production", "clock": "calendar_days",
        "stage": "before_monthly_decisions", "status": "rejected", "fit": None,
        "code": error.code, "message": str(error), "anchor": None, "stop": None,
        "requested_start": _json_snapshot(request.get("start")),
        "requested_stop": _json_snapshot(request.get("stop")),
        "rows": [],
    }
    if "history" not in request:
        return audit
    history = request["history"]
    if (type(history) is dict and history.keys() == {"wellkit", "type", "data"}
            and history["type"] in ("list", "tuple")):
        history = history["data"]
    if type(history) is not list:
        audit["original_history"] = _json_snapshot(request["history"])
        return audit
    for index, item in enumerate(history):
        data = item.get("data") if type(item) is dict and item.get("type") == "decline.MonthlyVolume" else None
        if type(data) is not dict:
            data = {}
        audit["rows"].append({
            "month": _json_snapshot(data.get("month")),
            "input_index": index,
            "original_volume_bbl": _json_snapshot(data.get("volume_bbl")),
            "original_complete": _json_snapshot(data.get("complete")),
            "original_observation": _json_snapshot(item),
            "action": "withheld",
            "reason": error.code,
            "effective_volume_bbl": None,
        })
    return audit


def _opened(value):
    """The request as the codec will read it, with plain values taken out of their envelopes.

    ``{"type": "str", "data": "ransac", ...}`` decodes to ``"ransac"``, so an option has to be
    looked for after opening it.
    """
    if type(value) is list:
        return [_opened(item) for item in value]
    if type(value) is not dict:
        return value
    if value.keys() == _ENVELOPE_KEYS and type(value["type"]) is str and value["type"] in _VALUE_TYPES:
        return _opened(value["data"])
    return {key: _opened(item) for key, item in value.items()}


def _lacks_neighbor_count(method):
    """Whether an interpolation method envelope omits ``max_neighbors`` entirely."""
    if type(method) is not dict or method.get("type") not in ("spatial.IDW", "spatial.ThinPlate",
                                                            "spatial.Kriging"):
        return False
    return type(method.get("data")) is dict and "max_neighbors" not in method["data"]


_SCALAR_TYPES = {float: "number", int: "integer", str: "string", bool: "boolean",
                 date: "date YYYY-MM-DD", datetime: "datetime ISO 8601"}


def _type_text(hint):
    """A request type in a few words."""
    if hint in _SCALAR_TYPES:
        return _SCALAR_TYPES[hint]
    if hint in _NAMES:
        return f"record {_NAMES[hint]}"
    args = [item for item in get_args(hint) if item not in (NoneType, Ellipsis)]
    if get_origin(hint) is Literal:
        return "one of " + ", ".join(map(repr, args))
    if get_origin(hint) in (Union, UnionType):
        return " or ".join(map(_type_text, args))
    if get_origin(hint) in _MAPPINGS and len(args) == 2:
        return f"object of names to {_type_text(args[1])}"
    if get_origin(hint) in _SEQUENCES and len(args) == 1:
        return f"list of {_type_text(args[0])}"
    if get_origin(hint) is tuple:
        return f"[{', '.join(map(_type_text, args))}]"
    return "not annotated" if hint is None else "value"


def _need(path, owner, name, hint):
    return {"name": path, "type": _type_text(hint), "unit": unit_of(owner, name)}


_SEQUENCES = (list, tuple, Iterable, Sequence)
_MAPPINGS = (dict, Mapping)


def _members(hint):
    return get_args(hint) if get_origin(hint) in (Union, UnionType) else (hint,)


def _item_hint(hint):
    """The element hint of a homogeneous sequence, or None."""
    for member in _members(hint):
        args = get_args(member)
        if get_origin(member) in _SEQUENCES and (len(args) == 1 or len(args) == 2 and args[1] is Ellipsis):
            return args[0]
    return None


def _position_hints(hint):
    """The hints of a fixed-length tuple such as ``tuple[A, B]``, or None."""
    for member in _members(hint):
        args = get_args(member)
        if get_origin(member) is tuple and args and Ellipsis not in args:
            return args
    return None


def _value_hint(hint):
    """The value hint of a mapping, or None."""
    for member in _members(hint):
        if get_origin(member) in _MAPPINGS and len(get_args(member)) == 2:
            return get_args(member)[1]
    return None


def _absent_fields(value, hint, path, missing):
    """Add every required field that a record envelope inside ``value`` does not have."""
    if type(value) is list:
        item, positions = _item_hint(hint), _position_hints(hint)
        for index, entry in enumerate(value):
            if positions is not None:
                item = positions[index] if index < len(positions) else None
            _absent_fields(entry, item, f"{path}[{index}]", missing)
        return
    if type(value) is not dict:
        return
    if value.keys() != _ENVELOPE_KEYS or type(value["type"]) is not str:
        entry_hint = _value_hint(hint)
        if entry_hint is not None:
            for key, entry in value.items():
                _absent_fields(entry, entry_hint, f"{path}.{key}", missing)
        return
    data, written_by = value["data"], value["wellkit"]
    record = _RECORDS.get(value["type"])
    if record is None:
        if value["type"] in ("list", "tuple", "dict"):
            _absent_fields(data, hint, path, missing)
        return
    if type(data) is not dict or type(written_by) is not str:
        return
    hints = _record_fields(record)
    # Fields added after a release are the codec's to judge, and computed ones are not inputs.
    declared = {item.name: item for item in fields(record)
                if item.init and not item.metadata.get(ADDED_LATER)}
    for name, sub in hints.items():
        if name in data:
            _absent_fields(data[name], sub, f"{path}.{name}", missing)
        elif name in declared or name in ("fit_start", "fit_observations"):
            if name not in declared or not _may_omit(declared[name], written_by):
                missing.append(_need(f"{path}.{name}", value["type"], name, sub)
                               | {"record": value["type"]})


def _refuse_missing(name, request, parameters, hints):
    """Name every missing argument and record field at once."""
    absent, inside = [], []
    for key, parameter in parameters.parameters.items():
        if key in request:
            found = len(inside)
            _absent_fields(request[key], hints.get(key), key, inside)
            for item in inside[found:]:
                item["argument"] = key
        elif parameter.default is Parameter.empty:
            absent.append(_need(key, name, key, hints.get(key)))
    # A name that is not an argument is the caller's first mistake: ``bind`` reports it as before.
    if not (absent or inside) or request.keys() - parameters.parameters.keys():
        return
    if absent:
        code, field, first = "invalid_request", None, f"missing a required argument: {absent[0]['name']!r}"
    else:
        argument = inside[0]["argument"]
        record, names = inside[0]["record"], [
            item["name"].rpartition(".")[2] for item in inside if item["name"].rpartition(".")[0] ==
            inside[0]["name"].rpartition(".")[0]]
        code, field = "invalid_envelope", argument
        first = f"missing fields for {record}: {', '.join(map(repr, names))}"
    missing = [{key: item[key] for key in ("name", "type", "unit")} for item in absent + inside]
    listed = "; ".join(f"{item['name']} ({item['type']}"
                       f"{', ' + item['unit'] if item['unit'] else ''})" for item in missing)
    raise WellkitError(f"{first}. All missing input: {listed}", code=code, field=field,
                       context={"missing": missing})


def call(operation_id: str, request: dict) -> dict:
    """Run a stable operation with JSON values keyed by Python parameter name."""
    name = operation_id if type(operation_id) is str else None
    operation = OPERATIONS.get(name)
    response = {"operation": {"id": name, "contract": operation.contract if operation else None},
                "wellkit": __version__}
    if operation is None:
        error = WellkitError("unknown stable operation", code="unknown_operation", field="operation_id")
        try:
            refuse_removed_name(name)
        except WellkitError as gone:
            gone.field, error = "operation_id", gone
        if name in TABLE_FUNCTIONS:
            error = WellkitError(f"{name} takes tables, not JSON values: call it from Python",
                                 code="table_function", field="operation_id")
        return {"ok": False, "error": error.to_dict(), **response}

    monthly_call = name == "decline.fit_monthly" and type(request) is dict
    diagnostics = monthly_call and request.get("diagnostics") is True
    window = None
    fit_inputs = {}
    try:
        if type(request) is not dict:
            raise WellkitError("request must be a JSON object", code="invalid_request", field="request")
        _validate_json(request, "request")
        request_args = request
        if monthly_call and "diagnostics" in request:
            request_args = request.copy()
            if type(request_args.pop("diagnostics")) is not bool:
                raise WellkitError("diagnostics must be a boolean", code="invalid_request",
                                   field="diagnostics")
        request_args = without_removed_arguments(name, request_args, _opened)
        # The codec would only say "unexpected fields"; name the missing one.
        if (name in ("spatial.interpolate", "spatial.kriging_variance")
                and _lacks_neighbor_count(request_args.get("method"))):
            raise WellkitError("invalid_options: method.max_neighbors is missing. Expected the number "
                               "of nearest samples to use, for example 8",
                               code="invalid_options", field="max_neighbors")
        parameters, hints = _binding(name)
        _refuse_missing(name, request_args, parameters, hints)
        bound = parameters.bind(**request_args)
        reading = _REQUEST.set(True)
        try:
            arguments = {key: _argument(value, hints.get(key), key)
                         for key, value in bound.arguments.items()}
        finally:
            _REQUEST.reset(reading)
        if diagnostics and type(arguments.get("spec")) is decline.FreeB:
            raise WellkitError("diagnostics is not available with decline.FreeB",
                               code="invalid_request", field="diagnostics")
        if diagnostics:
            window = {key: arguments.get(key) for key in ("history", "start", "stop")}

            def record_fit_inputs(rows, root_weights):
                months = (row.month for row in rows)
                fit_inputs.update(dict.fromkeys(months) if root_weights is None else
                                  zip(months, root_weights, strict=True))

            fitted = decline._fit_stable_monthly(
                **arguments, _on_fit_inputs=record_fit_inputs,
            )
            result = to_dict(_ledger(**window, fit_inputs=fit_inputs, fitted=fitted))
        else:
            result = to_dict(_export(name)(**arguments))
    except WellkitError as exc:
        error = exc
    except (TypeError, ValueError, AttributeError, ArithmeticError, RecursionError) as exc:
        error = WellkitError(str(exc), code="invalid_request")
    else:
        return {"ok": True, "result": result, **response}

    details = error.to_dict()
    if diagnostics:
        audit = None
        if window is not None:
            try:
                audit = to_dict(_ledger(**window, fit_inputs=fit_inputs, error=error))["data"]
            except (WellkitError, RecursionError):
                pass
        if audit is None:
            audit = _early_monthly_audit(request, error)
        context = cast(dict, details.setdefault("context", {}))
        context["monthly_audit"] = audit
    return {"ok": False, "error": details, **response}
