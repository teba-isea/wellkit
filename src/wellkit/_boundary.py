"""Where the public API turns the NumPy numbers of an input into the equal Python numbers.

``_mark_tiers`` puts it on every stable function and on every record that checks its own fields, so
the rest of the library only sees plain numbers. An input without NumPy values passes unchanged, as
the same object. Text, ``Decimal`` and arrays are not numbers here: each function judges them as before.
A masked array is not converted: what a mask means is not declared, so Wellkit does not guess it.
"""

from collections.abc import Callable, Mapping, Sized
from copy import copy
from dataclasses import fields, is_dataclass
from datetime import date, datetime
from decimal import Decimal
from fractions import Fraction
from functools import cache, wraps
from itertools import chain
from operator import attrgetter
from sys import modules
from types import FunctionType, UnionType
from typing import Literal, Union, get_args, get_origin, get_type_hints

from ._errors import WellkitError
from ._registry import OPERATIONS
from ._validation import point_out

# Types with nothing to convert. Records join it when their fields hold no number, or when they
# convert them as they are built.
_PLAIN: set[type] = {bool, int, float, str, bytes, type(None), date, datetime, Decimal, Fraction}


# Returns the values it is given without reading them, so an array has to come back as it was.
_OPAQUE = {"wellkit.series.group_observations"}

_MASKED = "a masked array is not read: pass None for a missing value, or fill the array"


def plain_number(value):
    """A NumPy boolean or real number as the equal Python value; anything else unchanged.

    NumPy is not imported: without it there is no NumPy number to convert.
    """
    if type(value) in _PLAIN:
        return value
    numpy = modules.get("numpy")
    if (numpy is not None and isinstance(value, (numpy.bool_, numpy.integer, numpy.floating))
            and not isinstance(value, numpy.timedelta64)):
        number = value.item()
        if type(number) in (bool, int, float):
            return number
    return value


def _may_hold_numbers(hint):
    if get_origin(hint) is Literal:
        return False
    parts = get_args(hint)
    if parts:
        return any(map(_may_hold_numbers, parts))
    return hint in (bool, int, float) or hint is not Ellipsis and hint not in _PLAIN


@cache
def _number_fields(record):
    """The public fields of a Wellkit record that can hold a number, or None for any other type."""
    if not is_dataclass(record) or not any(base.__module__.startswith("wellkit") for base in record.__mro__):
        return None
    hints = get_type_hints(record)
    names = tuple(field.name for field in fields(record)
                  if not field.name.startswith("_") and _may_hold_numbers(hints[field.name]))
    if not names:
        _PLAIN.add(record)
    return names


@cache
def _single_numbers(record):
    """The fields that take one number. An array given there reaches the record as it was given."""
    hints = get_type_hints(record)
    return frozenset(
        name for name in _number_fields(record) or ()
        if get_origin(hints[name]) in (None, Union, UnionType)
        and set(get_args(hints[name]) or (hints[name],)) <= {bool, int, float, type(None)})


def _field(given, single):
    numpy = modules.get("numpy")
    if single and numpy is not None and isinstance(given, numpy.ndarray):
        return given
    return plain(given)


def _all_plain(values):
    """Whether a list or tuple holds nothing to convert, without a Python step for each row."""
    kinds = set(map(type, values))
    if kinds <= _PLAIN:
        return True
    if kinds <= {tuple, list}:
        return _PLAIN.issuperset(map(type, chain.from_iterable(values)))
    if len(kinds) != 1 or not (names := _number_fields(*kinds)):
        return kinds <= _PLAIN
    columns = map(attrgetter(*names), values)
    return _PLAIN.issuperset(map(type, columns if len(names) == 1 else chain.from_iterable(columns)))


def _record(value, names):
    changed = {}
    singles = _single_numbers(type(value))
    for name in names:
        given = getattr(value, name)
        if type(given) not in _PLAIN and (converted := _field(given, name in singles)) is not given:
            changed[name] = converted
    if not changed:
        return value
    # Not replace(): it refuses the fields that a record computes and drops its private ones.
    result = copy(value)
    for name, converted in changed.items():
        object.__setattr__(result, name, converted)
    return result


def _iterable(value):
    if hasattr(type(value), "__next__"):
        return map(plain, value)
    try:
        items = list(value)
    except TypeError:
        return value
    converted = list(map(plain, items))
    if isinstance(value, Sized) and all(new is old for new, old in zip(converted, items)):
        return value
    return type(value)(converted) if type(value) in (set, frozenset) else converted


def plain(value):
    """The same input with its NumPy numbers, at any depth, as Python numbers."""
    kind = type(value)
    if kind in _PLAIN:
        return value
    if isinstance(value, (tuple, list)):
        if _all_plain(value):
            return value
        converted = list(map(plain, value))
        if all(new is old for new, old in zip(converted, value)):
            return value
        return tuple(converted) if isinstance(value, tuple) else converted
    if (names := _number_fields(kind)) is not None:
        return _record(value, names)
    if isinstance(value, Mapping):
        items = {plain(key): plain(item) for key, item in value.items()}
        same = all(new is old for pair, given in zip(items.items(), value.items()) for new, old in zip(pair, given))
        return value if same and len(items) == len(value) else items
    numpy = modules.get("numpy")
    if numpy is not None:
        if isinstance(value, numpy.ndarray):
            if isinstance(value, numpy.ma.MaskedArray):
                return value
            # An array without dimensions stands where a number should, and is refused there.
            return plain(value.tolist()) if value.ndim and value.dtype.kind in "biufO" else value
        if isinstance(value, numpy.generic):
            return plain_number(value)
    if hasattr(kind, "__iter__") and not isinstance(value, (str, bytes, type)):
        return _iterable(value)
    return value


def _holds_mask(value):
    """Whether a masked array is among the inputs. Read after a refusal, so nothing is consumed."""
    numpy = modules.get("numpy")
    if numpy is None:
        return False
    if isinstance(value, numpy.ndarray):
        return isinstance(value, numpy.ma.MaskedArray)
    if isinstance(value, (tuple, list)):
        return any(map(_holds_mask, value))
    if isinstance(value, dict):
        return any(map(_holds_mask, value.values()))
    return any(_holds_mask(getattr(value, name)) for name in _number_fields(type(value)) or ())


def accepts_numpy(function: Callable, module: str) -> Callable:
    """The function that a public module exports, given its inputs as Python numbers."""
    if f"{module}.{function.__name__}" in _OPAQUE:
        return function

    @wraps(function)
    def public(*args, **kwargs):
        try:
            return function(*map(plain, args), **{name: plain(value) for name, value in kwargs.items()})
        except WellkitError as error:
            if _holds_mask((args, kwargs)):
                point_out(error, _MASKED)
            raise

    # pickle and multiprocessing look a function up by module and name.
    public.__module__ = module
    return public


def convert_when_built(record: type) -> None:
    """Make a record that checks its fields convert them first."""
    check = vars(record).get("__post_init__")
    if check is None or record in _PLAIN:
        return
    names = _number_fields(record) or ()
    singles = _single_numbers(record)

    @wraps(check)
    def __post_init__(self):
        for name in names:
            given = getattr(self, name)
            if type(given) not in _PLAIN and (converted := _field(given, name in singles)) is not given:
                object.__setattr__(self, name, converted)
        try:
            check(self)
        except WellkitError as error:
            if _holds_mask(self):
                point_out(error, _MASKED)
            raise

    record.__post_init__ = __post_init__  # type: ignore[attr-defined]
    _PLAIN.add(record)


def public(module: str) -> None:
    """Finish a public module: its operations and records accept NumPy numbers.

    ``__stability__`` of each export reads ``"stable"``. It does not say that a calculation is
    validated: docs/stability.md lists the experimental ones.
    """
    namespace = vars(modules[module])
    for name in namespace["__all__"]:
        export = namespace[name]
        if not isinstance(export, (type, FunctionType)):
            continue
        if isinstance(export, type):
            convert_when_built(export)
        elif f"{module.rpartition('.')[2]}.{name}" in OPERATIONS:
            export = namespace[name] = accepts_numpy(export, module)
        export.__stability__ = "stable"  # type: ignore[attr-defined]
