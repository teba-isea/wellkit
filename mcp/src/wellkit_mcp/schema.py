"""Describe, wrap and check request values from Wellkit's own type hints and unit table.

Nothing here supplies a value. ``wrap`` only writes the record envelope that the JSON codec asks for;
``wellkit.call`` decides which absent fields take their Python default.

It reads private helpers of Wellkit (``_binding``, ``_argument``, ``_REQUEST``, ``_units``), so that
what the server says about a request is what ``wellkit.call`` will do with it.
"""

import dataclasses
from datetime import date, datetime
from inspect import Parameter, getdoc
from types import NoneType, UnionType
from typing import Literal, Union, get_args, get_origin

from wellkit import __version__
from wellkit._call import _argument, _binding, _item_hint, _position_hints, _value_hint
from wellkit._errors import WellkitError
from wellkit._units import unit_of
from wellkit.serialize import _NAMES, _REQUEST, _record_fields

_SCALARS = {float: "number", int: "integer", str: "string", bool: "boolean", date: "date YYYY-MM-DD",
            datetime: "datetime ISO 8601", NoneType: "null"}
_ENVELOPE = {"wellkit", "type", "data"}


def parameters(operation):
    """(name, hint, required, default) for each JSON parameter of an operation."""
    signature, hints = _binding(operation)
    return [(name, hints.get(name), item.default is Parameter.empty,
             None if item.default is Parameter.empty else item.default)
            for name, item in signature.parameters.items()]


def members(hint):
    return list(get_args(hint)) if get_origin(hint) in (Union, UnionType) else [hint]


def record_fields(record, every=False):
    """(name, hint, required) for the fields a caller writes, or ``every`` field of a result."""
    hints = _record_fields(record)
    declared = {item.name: item for item in dataclasses.fields(record)}
    result = []
    for name, hint in hints.items():
        item = declared.get(name)
        if every or item is None or item.init:
            required = item is None or (item.default is dataclasses.MISSING
                                        and item.default_factory is dataclasses.MISSING)
            result.append((name, hint, required))
    return result


def defaults_taken(value, path):
    """{path: default} for record fields of a wrapped request that the library fills."""
    found = {}
    if type(value) is dict and value.keys() != _ENVELOPE:
        for key, item in value.items():
            found |= defaults_taken(item, f"{path}.{key}")
    elif type(value) is list:
        for index, item in enumerate(value):
            found |= defaults_taken(item, f"{path}[{index}]")
    elif type(value) is dict and value.keys() == _ENVELOPE:
        record = next((kind for kind, label in _NAMES.items() if label == value["type"]), None)
        data = value["data"]
        if record is None:
            return defaults_taken(data, path)
        if type(data) is not dict:
            return found
        for item in dataclasses.fields(record):
            if item.name in data:
                found |= defaults_taken(data[item.name], f"{path}.{item.name}")
            elif item.init and item.default is not dataclasses.MISSING:
                found[f"{path}.{item.name}"] = item.default
    return found


def with_unit(text, owner, name):
    unit = unit_of(owner, name)
    return f"{text} [{unit}]" if unit else text


def type_text(hint, owner="", name="", records=None, output=False):
    """A compact description of a type. Records are collected in ``records`` once each."""
    records = {} if records is None else records
    if hint in _SCALARS:
        return with_unit(_SCALARS[hint], owner, name) if hint in (float, int) else _SCALARS[hint]
    if hint in _NAMES:
        label = _NAMES[hint]
        if label not in records:
            records[label] = None
            about = (getdoc(hint) or "").split("\n\n")[0].replace("\n", " ")
            records[label] = {
                "about": None if about.startswith(hint.__name__ + "(") else about or None,
                "fields": {field: type_text(sub, label, field, records, output)
                           + ("" if required or output else " (optional)")
                           for field, sub, required in record_fields(hint, output)}}
        return f"record {label}"
    if get_origin(hint) is Literal:
        return "one of " + ", ".join(repr(value) for value in get_args(hint))
    if get_origin(hint) in (Union, UnionType):
        return " | ".join(type_text(member, owner, name, records, output) for member in get_args(hint))
    if (item := _value_hint(hint)) is not None:
        return f"object of names to {type_text(item, owner, name, records, output)}"
    if (item := _item_hint(hint)) is not None:
        return f"list of {type_text(item, owner, name, records, output)}"
    if get_origin(hint) is tuple:
        return "[" + ", ".join(type_text(sub, owner, name, records, output)
                               for sub in get_args(hint)) + "]"
    return "see description" if hint is None else str(hint).replace("typing.", "")


def wrap(value, hint):
    """Write record envelopes around plain objects whose record type the signature fixes."""
    options = [member for member in members(hint) if member is not NoneType]
    named = {_NAMES[member]: member for member in options if member in _NAMES}
    if type(value) is dict:
        if "data" in value and "type" in value and value.keys() <= _ENVELOPE:
            record = named.get(value["type"]) if type(value["type"]) is str else None
            if record is None or type(value["data"]) is not dict:
                return value
        elif len(named) == 1 and len(options) == 1:
            record = next(iter(named.values()))
            value = {"data": value}
        else:
            return _wrap_entries(value, options)
        subs = {field: sub for field, sub, _ in record_fields(record)}
        data = {key: wrap(item, subs.get(key)) for key, item in value["data"].items()}
        return {"wellkit": value.get("wellkit", __version__), "type": _NAMES[record], "data": data}
    if type(value) is list and (positions := _fixed(options, len(value))):
        return [wrap(entry, item) for entry, item in zip(value, positions)]
    if type(value) is list and (items := _items(options)):
        return [wrap(entry, _entry_hint(entry, items)) for entry in value]
    return value


def _fixed(options, length):
    """The hints by position, where the signature takes a tuple of that length."""
    return next((args for option in options
                 if (args := _position_hints(option)) is not None and len(args) == length), None)


def _items(options):
    """The element hints of every sequence the signature accepts."""
    return [item for option in options if (item := _item_hint(option)) is not None]


def _entry_hint(entry, items):
    """An entry that names its record may be any of them; a plain one is read as the first."""
    if type(entry) is dict and "type" in entry and "data" in entry and len(items) > 1:
        return Union[tuple(items)]
    return items[0]


def _wrap_entries(value, options):
    """A plain object read as a mapping: wrap each of its values."""
    for option in options:
        if (item := _value_hint(option)) is not None:
            return {key: wrap(entry, item) for key, entry in value.items()}
    return value


def _need(path, hint, owner, name, why):
    entry = {"input": path, "expected": type_text(hint, owner, name), "why": why}
    if unit := unit_of(owner, name):
        entry["unit"] = unit
    return entry


def _shape_of(option):
    """The JSON shape a type needs: "object", "list" or None for anything else."""
    if option in _NAMES or _value_hint(option) is not None:
        return "object"
    if _item_hint(option) is not None or get_origin(option) is tuple:
        return "list"
    return None


def inspect_value(value, hint, path, owner, name, missing, unknown, invalid):
    """Collect every absent required value, unknown field and wrongly shaped container."""
    options = [member for member in members(hint) if member is not NoneType]
    if value is None:
        if NoneType not in members(hint) and hint is not None:
            missing.append(_need(path, hint, owner, name, "null is not a value"))
        return

    def wrong():
        invalid.append({"code": "invalid_request", "field": path,
                        "message": f"{path} must be {type_text(hint, owner, name)}"})

    enveloped = type(value) is dict and "data" in value and "type" in value and value.keys() <= _ENVELOPE
    named = {_NAMES[member]: member for member in options if member in _NAMES}
    if enveloped and value["type"] in ("list", "tuple", "dict"):
        inspect_value(value["data"], hint, path, owner, name, missing, unknown, invalid)
        return
    shapes = {_shape_of(option) for option in options}
    if shapes and None not in shapes:
        if {dict: "object", list: "list"}.get(type(value)) not in shapes:
            wrong()
            return
    if type(value) is list:
        if positions := _fixed(options, len(value)):
            for index, (entry, item) in enumerate(zip(value, positions)):
                inspect_value(entry, item, f"{path}[{index}]", owner, name, missing, unknown, invalid)
        elif any(_position_hints(option) is not None for option in options) and not _items(options):
            wrong()
        elif items := _items(options):
            for index, entry in enumerate(value):
                inspect_value(entry, _entry_hint(entry, items), f"{path}[{index}]", owner, name,
                              missing, unknown, invalid)
        return
    if type(value) is not dict:
        return
    if named:
        if enveloped:
            record, data = named.get(value["type"]) if type(value["type"]) is str else None, value["data"]
        elif len(named) == 1 and len(options) == 1:
            record, data = next(iter(named.values())), value
        elif any(_value_hint(option) is not None for option in options):
            record = None
        else:
            missing.append({"input": f"{path}.type", "expected": "one of " + ", ".join(sorted(named)),
                            "why": 'say which record this is: {"type": ..., "data": {...}}'})
            return
        if record is not None and type(data) is dict:
            fields = record_fields(record)
            label = _NAMES[record]
            for field, sub, required in fields:
                if field in data and (required or data[field] is not None):
                    inspect_value(data[field], sub, f"{path}.{field}", label, field, missing, unknown,
                                  invalid)
                elif required and field not in data:
                    missing.append(_need(f"{path}.{field}", sub, label, field, "required"))
            unknown.extend(f"{path}.{key}" for key in data.keys() - {field for field, _, _ in fields})
            return
        if enveloped:
            wrong()
            return
    for option in options:
        if (item := _value_hint(option)) is not None:
            for key, entry in value.items():
                inspect_value(entry, item, f"{path}.{key}", owner, name, missing, unknown, invalid)
            return


def check(operation, inputs):
    """Structural check of a request. It runs no calculation and applies no domain limit."""
    missing, unknown, invalid = [], [], []
    signature = parameters(operation)
    names = {name for name, *_ in signature}
    unknown.extend(sorted(inputs.keys() - names))
    for name, hint, required, _ in signature:
        if name not in inputs:
            if required:
                missing.append(_need(name, hint, operation, name, "required"))
            continue
        before = len(missing), len(unknown), len(invalid)
        inspect_value(inputs[name], hint, name, operation, name, missing, unknown, invalid)
        if (len(missing), len(unknown), len(invalid)) == before:
            reading = _REQUEST.set(True)
            try:
                _argument(wrap(inputs[name], hint), hint, name)
            except WellkitError as error:
                invalid.append(error.to_dict())
            except (TypeError, ValueError, AttributeError, ArithmeticError, RecursionError) as error:
                invalid.append({"code": "invalid_request", "field": name, "message": str(error)})
            finally:
                _REQUEST.reset(reading)
    return missing, unknown, invalid
