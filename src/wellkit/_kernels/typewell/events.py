"""Numeric event lookup on explicit calendar query dates, without alignment."""
from ..._validation import _iterable, shown
from ..._errors import WellkitError
from bisect import bisect_left
from dataclasses import dataclass
from datetime import date, datetime, time
from math import isfinite
from typing import Iterable


class EventError(WellkitError):
    """Invalid event contract input, with a stable machine-readable code."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(f"{code}: {message}")


def _fail(code, message):
    raise EventError(code, message)


def _identity(value):
    if type(value) is not str or not value.strip():
        _fail("invalid_completion", "expected nonblank completion ID")
    return value


@dataclass(frozen=True)
class NumericEvent:
    completion_id: str
    at: datetime
    value: float | None


@dataclass(frozen=True)
class EventValue:
    completion_id: str
    date: date
    value: float | None


def fill_events(events: Iterable[NumericEvent], queries: Iterable[date], *,
                completion_ids: Iterable[str], mode: str,
                linear_fallback: str = "none") -> tuple[EventValue, ...]:
    """Evaluate each completion at midnight of each explicitly supplied date.

    Modes: none (exact numeric match), forward, backward, next_then_previous,
    linear (two finite bracketing events, no extrapolation). Null events are
    unavailable candidates; they do not reset a carried value. Zero is available.
    Optional linear_fallback: none, next, previous or next_then_previous.
    Fallback selects a finite neighbor only within the observed timestamp span,
    including null endpoints. Outside that span linear always returns None.
    Reject duplicate timestamps per completion; accept distinct times on one day.
    """
    if mode not in ("none", "forward", "backward", "next_then_previous", "linear"):
        _fail("invalid_mode", "unknown fill mode")
    if linear_fallback not in ("none", "next", "previous", "next_then_previous"):
        _fail("invalid_fallback", "unknown linear fallback policy")
    if mode != "linear" and linear_fallback != "none":
        _fail("unexpected_fallback", "fallback is only accepted in linear mode")
    grouped = {}
    bounds = {}
    for identity in _iterable(completion_ids, "completion_ids", code="invalid_iterable"):
        _identity(identity)
        if identity in grouped:
            _fail("duplicate_completion", "completion_ids must be unique")
        grouped[identity] = []
    if not grouped:
        _fail("empty_completions", "at least one completion ID required")
    dates = set()
    for query in _iterable(queries, "queries", code="invalid_iterable"):
        if type(query) is not date:
            _fail("invalid_query", f"expected datetime.date without time, got {shown(query)}")
        if query in dates:
            _fail("duplicate_query", "query dates must be unique")
        dates.add(query)
    seen = set()
    for index, event in enumerate(_iterable(events, "events", code="invalid_iterable")):
        if not isinstance(event, NumericEvent):
            _fail("invalid_event", f"expected NumericEvent, got {shown(event)} in events[{index}]")
        _identity(event.completion_id)
        if event.completion_id not in grouped:
            _fail("unknown_completion", "event completion not in explicit cohort")
        if type(event.at) is not datetime or event.at.tzinfo is not None:
            _fail("invalid_time", f"expected naive datetime in common calendar, got {shown(event.at)} in events[{index}]")
        key = (event.completion_id, event.at)
        if key in seen:
            _fail("duplicate_event", "duplicate completion/timestamp, including null")
        seen.add(key)
        value = event.value
        if value is not None:
            if type(value) not in (int, float):
                _fail("invalid_value", f"expected finite int/float or None, excluding bool, "
                      f"got {shown(value)} in events[{index}]")
            try:
                finite = isfinite(value)
                value = float(value)
            except OverflowError:
                finite = False
            if not finite:
                _fail("invalid_value", f"event value outside finite float domain, got {shown(event.value)} in events[{index}]")
            grouped[event.completion_id].append((event.at, value))
        first, last = bounds.get(event.completion_id, (event.at, event.at))
        bounds[event.completion_id] = (min(first, event.at), max(last, event.at))
    result = []
    for identity, available in sorted(grouped.items()):
        available.sort()
        times = [at for at, _ in available]
        for query in sorted(dates):
            instant = datetime.combine(query, time.min)
            index = bisect_left(times, instant)
            value = None
            if index < len(times) and times[index] == instant:
                value = available[index][1]
            elif mode == "forward" and index:
                value = available[index - 1][1]
            elif mode in ("backward", "next_then_previous"):
                if index < len(times):
                    value = available[index][1]
                elif mode == "next_then_previous" and index:
                    value = available[index - 1][1]
            elif mode == "linear" and 0 < index < len(times):
                before, left = available[index - 1]
                after, right = available[index]
                weight = (instant - before).total_seconds() / (after - before).total_seconds()
                value = (1 - weight) * left + weight * right
                if not isfinite(value):
                    _fail("interpolation_domain", "interpolation result is not finite")
            elif mode == "linear" and identity in bounds:
                first, last = bounds[identity]
                if first <= instant <= last:
                    if linear_fallback in ("next", "next_then_previous") and index < len(times):
                        value = available[index][1]
                    elif linear_fallback in ("previous", "next_then_previous") and index:
                        value = available[index - 1][1]
            result.append(EventValue(identity, query, value))
    return tuple(result)
