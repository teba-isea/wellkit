"""Discount numeric flows at explicit times using one effective rate per period."""
from ..._validation import _iterable, point_out
from ._error import SeriesError, refused
from dataclasses import dataclass
from math import copysign, exp, isfinite, log, log1p
from typing import Iterable


def _label(value, code):
    if type(value) is not str or not value.strip():
        raise SeriesError(code)
    return value


def _number(value, code):
    if type(value) not in (int, float):
        raise refused(code, value, "a finite int or float")
    try:
        value = float(value)
    except OverflowError as exc:
        raise refused(code, value, "a finite int or float") from exc
    if not isfinite(value):
        raise refused(code, value, "a finite int or float")
    return value


@dataclass(frozen=True)
class CashFlow:
    time: float
    amount: float | None


@dataclass(frozen=True)
class DiscountedFlow:
    time: float
    amount: float | None
    present_value: float | None


@dataclass(frozen=True)
class DiscountedSeries:
    flows: tuple[DiscountedFlow, ...]
    effective_rate: float
    period_unit: str
    value_unit: str


def discount_flows(flows: Iterable[CashFlow], *, effective_rate: float,
                   period_unit: str, value_unit: str) -> DiscountedSeries:
    """PV = amount * (1 + effective_rate)**(-time), at time origin zero.

    Rate is a fraction per named period, strictly greater than -1. Time is an
    explicit finite nonnegative number of those periods, never a date/index.
    Null propagates; signed amounts and measured zeros are retained. Repeated
    times are separate flows. No total or financial recommendation is computed.
    """
    _label(period_unit, "invalid_period_unit")
    _label(value_unit, "invalid_unit")
    rate = _number(effective_rate, "invalid_rate")
    if rate <= -1:
        raise SeriesError("invalid_rate")
    log_rate = log1p(rate)
    result = []
    for flow in _iterable(flows, "flows", code="invalid_iterable"):
        if not isinstance(flow, CashFlow):
            raise SeriesError("invalid_flow")
        try:
            time = _number(flow.time, "invalid_time")
            if time < 0:
                raise refused("invalid_time", time, "0 or more periods")
            amount = None if flow.amount is None else _number(flow.amount, "invalid_amount")
        except SeriesError as error:
            point_out(error, f"flows[{len(result)}]")
            raise
        if amount is None or amount == 0 or time == 0 or rate == 0:
            present = amount
        else:
            # Work on the final magnitude: a factor alone may under/overflow
            # while its product with the supplied amount remains representable.
            exponent = log(abs(amount)) - time * log_rate
            try:
                present = copysign(exp(exponent), amount)
            except OverflowError as exc:
                raise SeriesError("result_out_of_range") from exc
            if not isfinite(present) or present == 0:
                raise SeriesError("result_out_of_range")
        result.append(DiscountedFlow(time, amount, present))
    return DiscountedSeries(tuple(result), rate, period_unit, value_unit)
