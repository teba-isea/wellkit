"""Explicit calendar-month alignment and fixed-factor scaling; no imputation."""
from ..._validation import _iterable, shown
from ..._errors import WellkitError, _naming
from dataclasses import dataclass
from datetime import date
from math import isfinite
from typing import Iterable


class AlignmentError(WellkitError):
    """Invalid input, with a stable machine-readable code."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(f"{code}: {message}")


def _fail(code, message):
    raise AlignmentError(code, message)


def _month(value):
    if type(value) is not date or value.day != 1:
        _fail("invalid_month", f"expected datetime.date on first calendar day, got {shown(value)}")
    return value


def _number(value, *, positive=False):
    if type(value) not in (int, float):
        _fail("invalid_factor" if positive else "invalid_value", f"expected int or float, got {shown(value)}")
    try:
        valid = isfinite(value) and (value > 0 if positive else value >= 0)
    except OverflowError:
        valid = False
    if not valid:
        _fail("invalid_factor" if positive else "invalid_value", f"out of finite domain, got {shown(value)}")
    return value


@dataclass(frozen=True)
class MonthlyValue:
    completion_id: str
    month: date
    value: float | None


@dataclass(frozen=True)
class AlignedObservation:
    completion_id: str
    month: date
    anchor: date
    offset_months: int
    value: float | None
    normalized_value: float | None
    factor: float


def align(observations: Iterable[MonthlyValue], *, mode: str = "first_valid",
          events: dict[str, date] | None = None,
          factors: dict[str, float] | None = None) -> tuple[AlignedObservation, ...]:
    """Align each completion, preserving null rows, zeros and calendar gaps.

    Modes: first_valid (earliest non-null), peak (earliest maximum), event.
    Normalize by dividing values by a supplied positive factor per completion.
    Event dates must be month starts and may fall outside the observed span.
    """
    if mode not in ("first_valid", "peak", "event"):
        _fail("invalid_mode", "expected first_valid, peak or event")
    grouped = {}
    seen = set()
    for index, obs in enumerate(_iterable(observations, "observations", code="invalid_iterable")):
        if not isinstance(obs, MonthlyValue):
            _fail("invalid_observation", f"expected MonthlyValue, got {shown(obs)} in observations[{index}]")
        if type(obs.completion_id) is not str or not obs.completion_id.strip():
            _fail("invalid_completion", f"expected nonblank completion identifier, got {shown(obs.completion_id)} "
                  f"in observations[{index}]")
        _month(obs.month)
        key = (obs.completion_id, obs.month)
        if key in seen:
            _fail("duplicate_month", f"duplicate completion/month pair {shown(obs.completion_id)}, {obs.month}")
        seen.add(key)
        if obs.value is not None:
            with _naming(obs.month):
                _number(obs.value)
        grouped.setdefault(obs.completion_id, []).append(obs)
    if not grouped:
        _fail("empty_input", "at least one monthly observation required")
    ids = set(grouped)
    if mode == "event":
        if type(events) is not dict or set(events) != ids:
            _fail("event_keys", "events must cover exactly the input completions")
        for event in events.values():
            _month(event)
    elif events is not None:
        _fail("unexpected_events", "events are only accepted in event mode")
    if factors is not None:
        if type(factors) is not dict or set(factors) != ids:
            _fail("factor_keys", "factors must cover exactly the input completions")
        for factor in factors.values():
            _number(factor, positive=True)
    result = []
    for completion_id in sorted(grouped):
        rows = sorted(grouped[completion_id], key=lambda obs: obs.month)
        valid = [obs for obs in rows if obs.value is not None]
        if mode == "event":
            anchor = events[completion_id]
        elif not valid:
            _fail("no_valid_observation", f"no measured values for {completion_id}")
        elif mode == "first_valid":
            anchor = valid[0].month
        else:
            anchor = max(valid, key=lambda obs: obs.value).month
        factor = 1.0 if factors is None else factors[completion_id]
        for obs in rows:
            normalized = None if obs.value is None else obs.value / factor
            if normalized is not None and not isfinite(normalized):
                _fail("normalization_overflow", f"normalized value is not finite in {obs.month}")
            offset = (obs.month.year - anchor.year) * 12 + obs.month.month - anchor.month
            result.append(AlignedObservation(completion_id, obs.month, anchor,
                                             offset, obs.value, normalized, factor))
    return tuple(result)
