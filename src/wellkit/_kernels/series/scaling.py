"""Explicit series scaling and declared multiplicative unit conversions."""
from ..._validation import _iterable
from ._error import SeriesError
from dataclasses import dataclass
from math import isfinite
from typing import Iterable


def _label(value):
    if type(value) is not str or not value.strip():
        raise SeriesError("invalid_unit")
    return value


def _number(value):
    if type(value) not in (int, float):
        raise SeriesError("invalid_number")
    try:
        value = float(value)
    except OverflowError as exc:
        raise SeriesError("invalid_number") from exc
    if not isfinite(value):
        raise SeriesError("invalid_number")
    return value


@dataclass(frozen=True)
class UnitConversion:
    """Caller-declared target = source * factor; no unit registry or offsets."""
    source_unit: str
    target_unit: str
    factor: float

    def __post_init__(self):
        _label(self.source_unit)
        _label(self.target_unit)
        factor = _number(self.factor)
        if factor <= 0:
            raise SeriesError("invalid_conversion_factor")
        object.__setattr__(self, "factor", factor)


@dataclass(frozen=True)
class ScaledSeries:
    values: tuple[float | None, ...]
    unit: str


def _transform(values, factor, unit):
    result = []
    for value in _iterable(values, "values", code="invalid_iterable"):
        if value is None:
            result.append(None)
            continue
        value = _number(value)
        scaled = value * factor
        if not isfinite(scaled) or (scaled == 0 and value != 0 and factor != 0):
            raise SeriesError("result_out_of_range")
        result.append(scaled)
    return ScaledSeries(tuple(result), unit)


def scale_series(values: Iterable[float | None], *, factor: float, unit: str) -> ScaledSeries:
    """Multiply by a finite dimensionless factor, preserving order/null and unit."""
    _label(unit)
    return _transform(values, _number(factor), unit)


def convert_series(values: Iterable[float | None], *, source_unit: str,
                   conversion: UnitConversion) -> ScaledSeries:
    """Apply a positive declared source-to-target factor with exact label match."""
    _label(source_unit)
    if not isinstance(conversion, UnitConversion):
        raise SeriesError("invalid_conversion")
    if source_unit != conversion.source_unit:
        raise SeriesError("source_unit_mismatch")
    return _transform(values, conversion.factor, conversion.target_unit)
