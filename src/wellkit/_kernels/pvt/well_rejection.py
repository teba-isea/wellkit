"""One shape for the rejections of the well closures."""
from fractions import Fraction
from math import inf, isfinite

from ..._errors import WellkitError
from ..._validation import shown


class WellRejection(WellkitError):
    """A rejected well input or result: code, message, field, value, unit and limit."""

    def __init__(self, code, message=None, *, field=None, value=None, unit=None, limit=None):
        context = {name: item for name, item in (("value", value), ("unit", unit), ("limit", limit))
                   if item is not None}
        super().__init__(f"{code}: {message}" if message else code, code=code, field=field,
                         context=context or None)


def ratio(value: Fraction) -> float:
    """A positive exact ratio as a float for a rejection, ``inf`` when it is too large."""
    try:
        return float(value)
    except OverflowError:
        return inf


def finite(value):
    """``value`` if a rejection can carry it as JSON, else nothing."""
    return value if type(value) is float and isfinite(value) else None


def number(value, error, name: str, unit: str, *, positive: bool = True) -> float:
    """``value`` as a finite float, or ``invalid_<name>``."""
    code = f"invalid_{name}"
    requirement = "finite and > 0" if positive else "finite"
    limit = 0.0 if positive else None
    if type(value) not in (int, float):
        raise error(code, f"{name} must be {requirement}, got {shown(value)}", field=name,
                    unit=unit, limit=limit)
    try:
        value = float(value)
    except OverflowError as exc:
        raise error(code, f"{name} must be {requirement} in floating-point range", field=name,
                    unit=unit, limit=limit) from exc
    if not isfinite(value) or (positive and value <= 0):
        raise error(code, f"{name} must be {requirement}, got {value}", field=name,
                    value=finite(value), unit=unit, limit=limit)
    return value
