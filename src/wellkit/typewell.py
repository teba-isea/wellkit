"""Type-well alignment, monthly percentiles, distributions, event values and P50 forecast."""
from dataclasses import dataclass
from datetime import date
from typing import Iterable, Literal

from ._kernels.typewell import alignment as _alignment
from ._kernels.typewell import events as _events
from ._kernels.typewell.alignment import AlignedObservation, MonthlyValue
from ._kernels.typewell.events import EventValue, NumericEvent
from ._kernels.typewell.forecast import P50Forecast, P50History, forecast_p50
from ._kernels.typewell.statistics import (
    EmpiricalCDF, MonthlyPercentiles, NormalCDF, OffsetValue, empirical_cdf,
    fit_normal_cdf, monthly_percentiles,
)

__all__ = [
    "FirstValid", "Peak", "EventMonth", "MonthlyValue", "AlignedObservation", "align",
    "OffsetValue", "MonthlyPercentiles", "monthly_percentiles",
    "EmpiricalCDF", "empirical_cdf", "NormalCDF", "fit_normal_cdf",
    "Exact", "Previous", "Next", "NextThenPrevious", "Linear",
    "NumericEvent", "EventValue", "fill_events",
    "P50History", "P50Forecast", "forecast_p50",
]


@dataclass(frozen=True, kw_only=True)
class FirstValid:
    """Offset zero is each completion's earliest non-null month; a measured zero counts."""


@dataclass(frozen=True, kw_only=True)
class Peak:
    """Offset zero is each completion's earliest month with the maximum value."""


@dataclass(frozen=True, kw_only=True)
class EventMonth:
    """Offset zero is a supplied month start per completion, which may lie outside its history."""
    months: dict[str, date]


Anchor = FirstValid | Peak | EventMonth


def align(observations: Iterable[MonthlyValue], anchor: Anchor, *,
          factors: dict[str, float] | None) -> tuple[AlignedObservation, ...]:
    """Give each month a signed offset from its completion's anchor and divide by its factor."""
    if isinstance(anchor, FirstValid):
        return _alignment.align(observations, mode="first_valid", factors=factors)
    if isinstance(anchor, Peak):
        return _alignment.align(observations, mode="peak", factors=factors)
    if isinstance(anchor, EventMonth):
        return _alignment.align(observations, mode="event", events=anchor.months,
                                factors=factors)
    raise _alignment.AlignmentError("invalid_mode", "anchor must be FirstValid, Peak or EventMonth")


@dataclass(frozen=True, kw_only=True)
class Exact:
    """Only an event at the query's midnight gives a value."""


@dataclass(frozen=True, kw_only=True)
class Previous:
    """Carry the latest available event at or before the query forward."""


@dataclass(frozen=True, kw_only=True)
class Next:
    """Take the earliest available event at or after the query."""


@dataclass(frozen=True, kw_only=True)
class NextThenPrevious:
    """Take the next available event; use the previous one only when none follows."""


@dataclass(frozen=True, kw_only=True)
class Linear:
    """Interpolate in time between bracketing events; ``fallback`` covers a null neighbour."""
    fallback: Literal["none", "next", "previous", "next_then_previous"]


FillMethod = Exact | Previous | Next | NextThenPrevious | Linear

_FILL_MODES = {Exact: "none", Previous: "forward", Next: "backward",
               NextThenPrevious: "next_then_previous", Linear: "linear"}


def fill_events(events: Iterable[NumericEvent], method: FillMethod, *,
                queries: Iterable[date], completion_ids: Iterable[str]) -> tuple[EventValue, ...]:
    """Value of each completion at midnight of each query date, filled by ``method``."""
    mode = _FILL_MODES.get(type(method))
    if mode is None:
        raise _events.EventError(
            "invalid_mode", "method must be Exact, Previous, Next, NextThenPrevious or Linear")
    fallback = method.fallback if isinstance(method, Linear) else "none"
    return _events.fill_events(events, queries, completion_ids=completion_ids, mode=mode,
                               linear_fallback=fallback)
