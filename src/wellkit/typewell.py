"""Type-well alignment, monthly percentiles, distributions, event values and P50 forecast."""
from calendar import monthrange
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from math import isfinite
from typing import Literal

from ._kernels.typewell import alignment as _alignment
from ._kernels.typewell import events as _events
from ._kernels.typewell.alignment import AlignedObservation, MonthlyValue
from ._kernels.typewell.events import EventValue, NumericEvent
from ._kernels.typewell.forecast import (
    ForecastError,
    P50Forecast,
    P50History,
    _calendar_month,
    _month,
    forecast_p50,
)
from ._kernels.typewell.statistics import (
    EmpiricalCDF,
    MonthlyPercentiles,
    NormalCDF,
    OffsetValue,
    empirical_cdf,
    fit_normal_cdf,
    monthly_percentiles,
)
from ._boundary import public as _public

__stability__ = "stable"

__all__ = [
    "AlignedObservation",
    "EmpiricalCDF",
    "EventMonth",
    "EventValue",
    "Exact",
    "FirstValid",
    "Linear",
    "MonthlyPercentiles",
    "MonthlyValue",
    "Next",
    "NextThenPrevious",
    "NormalCDF",
    "NumericEvent",
    "OffsetValue",
    "P50Forecast",
    "P50History",
    "Peak",
    "Previous",
    "align",
    "cohort_volumes",
    "empirical_cdf",
    "fill_events",
    "fit_normal_cdf",
    "forecast_p50",
    "monthly_percentiles",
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


def cohort_volumes(observations: Iterable[MonthlyValue], anchor: Anchor, *,
                   base_month: date, preserve: Literal["volume", "daily_rate"]
                   ) -> tuple[OffsetValue, ...]:
    """Align complete monthly volumes on a shared calendar before computing percentiles."""
    _month(base_month)
    if preserve not in ("volume", "daily_rate"):
        raise ForecastError("invalid_basis", "choose volume or daily_rate")
    rows = []
    for row in align(observations, anchor, factors=None):
        target = _calendar_month(base_month, row.offset_months)
        value = row.value
        if value is not None and preserve == "daily_rate":
            source_days = monthrange(row.month.year, row.month.month)[1]
            target_days = monthrange(target.year, target.month)[1]
            value *= target_days / source_days
            if not isfinite(value):
                raise ForecastError("invalid_value", f"rebased volume of {row.month} exceeds float range")
        rows.append(OffsetValue(row.completion_id, row.offset_months, value))
    return tuple(rows)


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


_public(__name__)
