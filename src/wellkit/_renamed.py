"""Former names that keep working for one version."""

from functools import wraps
from typing import Any, Callable, ParamSpec, TypeVar
from warnings import warn

from ._warnings import _caller_level

_P = ParamSpec("_P")
_R = TypeVar("_R")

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
