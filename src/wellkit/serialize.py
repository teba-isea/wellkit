"""JSON envelopes for public stable records and plain values."""

import json
from dataclasses import MISSING, fields, is_dataclass
from contextvars import ContextVar
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from functools import cache
from importlib import import_module
from math import isfinite
from types import UnionType
from typing import Union, get_args, get_origin, get_type_hints

from . import __version__, decline, typewell
from ._boundary import plain_number
from ._errors import WellkitError
from ._fractions import _fraction_text
from ._kernels.decline.arps_monthly import Prepared
from ._registry import ADDED_LATER, records, release_number
from ._removed import refuse_removed_name as _refuse_removed_name
from ._removed import refuse_removed_record as _refuse_removed_record
from ._removed import without_removed_arguments as _without_removed_arguments
from ._validation import shown

__all__ = ["to_dict", "from_dict", "dumps", "loads"]


def _export(name):
    """A public function or record by its registry name, without the warning of its module."""
    module, _, export = name.partition(".")
    return vars(import_module(f"{__package__}.{module}"))[export]


_RECORDS = {name: _export(name) for name in sorted(records())}
_NAMES = {record: name for name, record in _RECORDS.items()}
_ATOMS = {date: date.fromisoformat, datetime: datetime.fromisoformat,
          Decimal: Decimal, Fraction: Fraction}
_BUILTINS = (bool, int, float, str, type(None), list, tuple, dict, *_ATOMS)
_VALUE_TYPES = {kind.__name__: kind for kind in _BUILTINS}
_ENVELOPE_KEYS = {"wellkit", "type", "data"}

# ``wellkit.call`` reads requests people write by hand, so a field with a Python default may be left
# out of them. ``from_dict`` reads stored files, where it may not. An envelope stamped with a release
# older than the first one that allows this is read as a stored file.
_REQUEST = ContextVar("wellkit_request", default=False)
_DEFAULTS_SINCE = release_number("0.9")


def _envelope(name, data):
    return {"data": data, "type": name, "wellkit": __version__}


def _mismatch(message):
    return WellkitError(message, code="invalid_envelope")


def _inside(error, step):
    """Remember that a refusal came from one item or field. Only the message will change."""
    error._where = f"{step}{getattr(error, '_where', '')}"


def _say_where(error, root=""):
    where = f"{root}{error.__dict__.pop('_where', '')}".removeprefix(".")
    if where != root and error.args:
        error.args = (f"{error.args[0]} (at {where})", *error.args[1:])


def _checked_fields(name, record, payload, written_by):
    """The fields of a stored record, completed with the ones added after it was written."""
    expected = _record_fields(record).keys()
    if type(payload) is not dict:
        raise _mismatch(f"{name} needs an object with its fields")
    if unknown := sorted(payload.keys() - expected, key=str):
        raise _mismatch(f"unexpected fields for {name}: {', '.join(map(repr, unknown))}. Wellkit {written_by} "
                        f"wrote them and this is {__version__}. Update Wellkit if that version is newer")
    added = {field.name: field.metadata[ADDED_LATER] for field in fields(record)
             if ADDED_LATER in field.metadata}
    computed = {field.name for field in fields(record) if not field.init}
    release = release_number(written_by)
    # The fields of one release come together: unreleased work writes them under the previous number,
    # so a payload with only some of them is incomplete, not old.
    present = {since for key, (since, _) in added.items() if key in payload}
    old, missing = {}, []
    declared = {field.name: field for field in fields(record)}
    for key in sorted(expected - payload.keys()):
        since, meaning = added.get(key, (None, None))
        if since is not None and since not in present and release is not None and release < since:
            if key not in computed:
                old[key] = meaning
        elif not (_REQUEST.get() and _may_omit(declared[key], written_by)):
            missing.append(key)
    if missing:
        raise _mismatch(f"missing fields for {name}: {', '.join(map(repr, missing))}")
    return old


def _may_omit(field, written_by):
    """Whether a request envelope may leave out ``field``: it has a default and the envelope is current."""
    release = release_number(written_by)
    return ((field.default is not MISSING or field.default_factory is not MISSING)
            and release is not None and release >= _DEFAULTS_SINCE)


@cache
def _record_fields(record):
    hints = get_type_hints(record)
    result = {field.name: hints[field.name] for field in fields(record)
              if not field.name.startswith("_")}
    if record is typewell.P50Forecast:
        del result["fit_data"]
        result.update(fit_start=date, fit_observations=tuple[decline.MonthlyVolume, ...])
    return dict(sorted(result.items()))


def _shape(hint, kind):
    if get_origin(hint) in (Union, UnionType):
        return next((member for member in get_args(hint)
                     if (get_origin(member) or member) is kind), None)
    return hint if (get_origin(hint) or hint) is kind else None


def _item_hints(shape, length):
    args = get_args(shape)
    if not args:
        return (None,) * length
    if len(args) == 2 and args[-1] is Ellipsis:
        return (args[0],) * length
    if len(args) != length:
        raise _mismatch("wrong tuple length")
    return args


def _atom_text(value):
    kind = type(value)
    if kind in (date, datetime):
        return value.isoformat()
    if kind is Fraction:
        return _fraction_text(value)
    return str(value)


def _finite(value):
    if (type(value) is float and not isfinite(value)
            or type(value) is Decimal and not value.is_finite()):
        raise WellkitError("non-finite values cannot be serialized", code="non_finite_value")
    return value


def _encode(value, hint=None):
    kind = type(value)
    if kind in (bool, int, float, str, type(None)):
        return _finite(value)
    if kind in _ATOMS:
        text = _atom_text(_finite(value))
        return text if _shape(hint, kind) is not None else _envelope(kind.__name__, text)
    if kind in _NAMES:
        hints = _record_fields(kind)
        if kind is typewell.P50Forecast:
            values = {"history": value.history, "fit_result": value.fit_result,
                      "projection": value.projection, "fit_start": value.fit_data.anchor,
                      "fit_observations": value.fit_data.observations}
        else:
            values = {key: getattr(value, key) for key in hints}
        return _envelope(_NAMES[kind], {key: _encode(values[key], hints[key]) for key in hints})
    if kind is tuple:
        shape = _shape(hint, tuple)
        items = [_encode(item, item_hint)
                 for item, item_hint in zip(value, _item_hints(shape, len(value)))]
        return items if shape is not None else _envelope("tuple", items)
    if kind is list:
        args = get_args(_shape(hint, list))
        items = [_encode(item, args[0] if args else None) for item in value]
        return _envelope("list", items) if _shape(hint, tuple) is not None else items
    if kind is dict:
        if any(type(key) is not str for key in value):
            raise WellkitError("dictionary keys must be strings", code="unsupported_serialization")
        wrapped = value.keys() == _ENVELOPE_KEYS
        args = () if wrapped else get_args(_shape(hint, dict))
        items = {key: _encode(value[key], args[1] if args else None) for key in sorted(value)}
        return _envelope("dict", items) if wrapped else items
    if isinstance(value, WellkitError):
        return _envelope("WellkitError", value.to_dict())
    if (number := plain_number(value)) is not value:
        return _finite(number)
    raise WellkitError(f"unsupported value type: {kind.__name__}", code="unsupported_serialization")


def _read_atom(kind, value):
    if type(value) is not str:
        raise _mismatch(f"expected a string for {kind.__name__}, got {shown(value)}")
    try:
        return _finite(_ATOMS[kind](value))
    except (InvalidOperation, ValueError, ZeroDivisionError) as exc:
        if isinstance(exc, WellkitError):
            raise
        raise _mismatch(f"invalid {kind.__name__}, got {shown(value)}") from exc


def _decoded_items(items, hints):
    result = []
    try:
        for item, hint in zip(items, hints):
            result.append(_decode(item, hint))
    except WellkitError as error:
        _inside(error, f"[{len(result)}]")
        raise
    return result


def _decoded_fields(data, hints):
    result = {}
    key = None
    try:
        for key, hint in hints.items():
            if key in data:
                result[key] = _decode(data[key], hint)
    except WellkitError as error:
        _inside(error, f".{key}")
        raise
    return result


def _decode(value, hint=None, *, envelope=True):
    kind = type(value)
    if kind is dict:
        if envelope and value.keys() == _ENVELOPE_KEYS:
            return _read(value)
        if any(type(key) is not str for key in value):
            raise _mismatch("dictionary keys must be strings")
        args = get_args(_shape(hint, dict))
        return _decoded_fields(value, dict.fromkeys(value, args[1] if args else None))
    if kind is list:
        shape = _shape(hint, tuple)
        if shape is not None:
            return tuple(_decoded_items(value, _item_hints(shape, len(value))))
        args = get_args(_shape(hint, list))
        return _decoded_items(value, (args[0] if args else None,) * len(value))
    if kind is str:
        atoms = [atom for atom in _ATOMS if _shape(hint, atom) is not None]
        if len(atoms) == 1 and _shape(hint, str) is None:
            return _read_atom(atoms[0], value)
        return value
    if kind in (bool, int, float, type(None)):
        return _finite(value)
    raise _mismatch("expected a JSON value")


def to_dict(obj: object) -> dict:
    """Encode a supported value as a strict JSON-safe envelope."""
    obj = plain_number(obj)
    encoded = _encode(obj)
    if type(obj) is dict:
        data = encoded["data"] if obj.keys() == _ENVELOPE_KEYS else encoded
        return _envelope("dict", data)
    if type(obj) in (bool, int, float, str, type(None), list):
        return _envelope(type(obj).__name__, encoded)
    return encoded


def _restore_error(data):
    if (type(data) is not dict or not {"code", "message"} <= data.keys()
            or data.keys() - {"code", "message", "field", "context"}
            or type(data["message"]) is not str
            or data["code"] is not None and type(data["code"]) is not str
            or "field" in data and type(data["field"]) is not str
            or "context" in data and type(data["context"]) is not dict):
        raise _mismatch("invalid WellkitError data")
    return WellkitError(data["message"], code=data["code"], field=data.get("field"),
                        context=_decode(data.get("context")))


def from_dict(data: dict) -> object:
    """Read a supported envelope without importing types named by the input."""
    try:
        return _read(data)
    except WellkitError as error:
        _say_where(error)
        raise


def _read(data):
    if (type(data) is not dict or data.keys() != _ENVELOPE_KEYS
            or type(data["wellkit"]) is not str or not data["wellkit"]
            or type(data["type"]) is not str):
        raise _mismatch("expected a wellkit, type and data envelope")
    name, payload = data["type"], data["data"]
    _refuse_removed_name(name)
    if name == "WellkitError":
        return _restore_error(payload)
    if name in _RECORDS:
        record = _RECORDS[name]
        if type(payload) is dict:
            payload = _without_removed_arguments(name, payload, _decode)
        hints = _record_fields(record)
        old = _checked_fields(name, record, payload, data["wellkit"])
        values = _decoded_fields(payload, hints)
        if record is typewell.P50Forecast:
            values["fit_data"] = Prepared(values.pop("fit_observations"), values.pop("fit_start"))
        _refuse_removed_record(name, values)
        derived = {field.name: values.pop(field.name) for field in fields(record)
                   if not field.init and field.name in values}
        result = record(**values, **old)
        if any(type(value) is not type(getattr(result, key)) or value != getattr(result, key)
               for key, value in derived.items()):
            raise _mismatch(f"unexpected computed field for {name}")
        return result
    kind = _VALUE_TYPES.get(name)
    if kind in _ATOMS:
        return _read_atom(kind, payload)
    if kind is tuple and type(payload) is list:
        return tuple(_decoded_items(payload, (None,) * len(payload)))
    if kind is None or type(payload) is not kind:
        raise _mismatch(f"invalid data or unsupported type: {name}")
    return _decode(payload, envelope=False)


def dumps(obj: object) -> str:
    """Write a canonical strict JSON envelope."""
    return json.dumps(to_dict(obj), allow_nan=False, sort_keys=True, separators=(",", ":"))


def loads(payload: str) -> object:
    """Read a JSON envelope written by dumps."""
    try:
        data = json.loads(payload)
    except (TypeError, ValueError) as exc:
        raise _mismatch("invalid JSON") from exc
    return from_dict(data)
