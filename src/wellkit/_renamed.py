"""Former names that keep working for one version."""

from functools import wraps
from typing import Any, Callable, ParamSpec, TypeVar
from sys import _getframe
from warnings import warn


_P = ParamSpec("_P")
_R = TypeVar("_R")


def _caller_level() -> int:
    """The ``stacklevel`` with which a helper called by the current function names the user's line.

    It is the first line outside Wellkit, however deep the call came from.
    """
    level, frame = 2, _getframe(1)
    # The globals name the module also for the __init__ that dataclass writes, which has no file.
    while frame is not None and frame.f_globals.get("__name__", "").partition(".")[0] == "wellkit":
        level, frame = level + 1, frame.f_back
    return level

# A new name in another unit says how to convert, so the old number is not reused.
_UNIT_CHANGES = {
    "temperature_rankine": "degF = degR - 459.67",
    "standard_temperature_rankine": "degF = degR - 459.67",
    "density_g_cm3": "lbm/ft3 = 62.42796 * g/cm3",
}


def _deprecated(old: str, new: str, stacklevel: int | None = None) -> None:
    """Without ``stacklevel`` the warning names the user's line."""
    # PseudocriticalProperties.temperature_rankine stays in degR, so it needs no note.
    changes = old in _UNIT_CHANGES and not new.endswith("_r")
    note = f" ({_UNIT_CHANGES[old]})" if changes else ""
    warn(f"{old} is deprecated and will be removed in the next minor release; use {new}{note}",
         DeprecationWarning, stacklevel=_caller_level() - 1 if stacklevel is None else stacklevel)


def _renamed_arguments(**names: tuple[str, Callable[[Any], Any] | None],
                       ) -> Callable[[Callable[_P, _R]], Callable[_P, _R]]:
    """Accept ``old=(new, convert)`` keywords. The visible signature has only new names."""
    def decorate(function: Callable[_P, _R]) -> Callable[_P, _R]:
        @wraps(function)
        def wrapped(*args: _P.args, **kwargs: _P.kwargs) -> _R:
            for old, (new, convert) in names.items():
                if old not in kwargs:
                    continue
                if new in kwargs:
                    raise TypeError(f"{function.__name__}() got both {new} and its old name {old}")
                _deprecated(old, new)
                value = kwargs.pop(old)
                kwargs[new] = value if convert is None else convert(value)
            return function(*args, **kwargs)
        return wrapped
    return decorate


def _renamed_attribute(old: str, new: str, convert: Callable[[Any], Any] | None = None) -> property:
    def read(record):
        _deprecated(old, new)
        value = getattr(record, new)
        return value if convert is None else convert(value)
    return property(read, doc=f"Deprecated name of {new}.")
