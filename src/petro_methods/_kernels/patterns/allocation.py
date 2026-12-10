"""Monthly allocation under explicit, first-day membership rules.

See specs/pattern-allocation.md for the independent contract and limits.
"""
from ..._validation import _iterable
from ..._errors import PetroMethodsError
from dataclasses import dataclass
from datetime import date
from math import isfinite


class AllocationError(PetroMethodsError):
    """Invalid input; ``code`` is a stable machine-readable rejection."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(f"{code}: {message}")


def _fail(code, message):
    raise AllocationError(code, message)


def _identifier(value):
    if not isinstance(value, str) or not value.strip():
        _fail("invalid_identity", "identities and units must be nonblank strings")


def _date(value, *, month=False):
    if type(value) is not date or (month and value.day != 1):
        _fail("invalid_date", "expected date, and first calendar day for a month")


def _number(value, *, fraction=False):
    if value is None:
        return
    if type(value) not in (int, float):
        _fail("invalid_number", "expected int, float or None; booleans are excluded")
    try:
        valid = isfinite(value)
    except OverflowError:
        valid = False
    if not valid or value < 0 or (fraction and value > 1):
        _fail("invalid_number", "expected finite nonnegative value; fractions are in [0, 1]")


@dataclass(frozen=True)
class Membership:
    completion_id: str
    pattern_id: str
    start: date
    stop: date | None
    factor: float | None
    injection_loss: float | None

    def __post_init__(self):
        _identifier(self.completion_id)
        _identifier(self.pattern_id)
        _date(self.start)
        if self.stop is not None:
            _date(self.stop)
            if self.stop <= self.start:
                _fail("invalid_interval", "stop must be later than start")
        _number(self.factor, fraction=True)
        _number(self.injection_loss, fraction=True)


@dataclass(frozen=True)
class Assignment:
    month: date
    completion_id: str
    pattern_id: str
    factor: float | None
    injection_loss: float | None


@dataclass(frozen=True)
class CompletionVolume:
    month: date
    completion_id: str
    production: float | None
    injection: float | None

    def __post_init__(self):
        _date(self.month, month=True)
        _identifier(self.completion_id)
        _number(self.production)
        _number(self.injection)


@dataclass(frozen=True)
class AllocatedVolume:
    month: date
    completion_id: str
    pattern_id: str
    production: float | None
    injection: float | None
    volume_unit: str
    factor: float | None
    injection_loss: float | None


def _memberships(memberships):
    groups = {}
    for membership in _iterable(memberships, "memberships"):
        if type(membership) is not Membership:
            _fail("invalid_record", "expected Membership")
        key = membership.completion_id, membership.pattern_id
        groups.setdefault(key, []).append(membership)
    result = []
    for group in groups.values():
        group.sort(key=lambda m: m.start)
        for previous, current in zip(group, group[1:]):
            if previous.stop is None or current.start < previous.stop:
                _fail("overlapping_membership", "same completion/pattern has overlapping intervals")
        result.extend(group)
    return tuple(result)


def _active(month, memberships):
    return (m for m in memberships if m.start <= month and
            (m.stop is None or month < m.stop))


def assign_monthly(months, memberships) -> tuple[Assignment, ...]:
    """Return all memberships active on requested month starts, sorted by identity.

    Months must be unique; absent membership produces no assignment.
    """
    months = tuple(_iterable(months, "months"))
    for month in months:
        _date(month, month=True)
    if len(set(months)) != len(months):
        _fail("duplicate_month", "requested months must be unique")
    memberships = _memberships(memberships)
    rows = [Assignment(month, m.completion_id, m.pattern_id, m.factor, m.injection_loss)
            for month in months for m in _active(month, memberships)]
    return tuple(sorted(rows, key=lambda r: (r.month, r.completion_id, r.pattern_id)))


def allocate_monthly(observations, memberships, *, volume_unit: str) -> tuple[AllocatedVolume, ...]:
    """Allocate production by factor and injection by factor * (1-loss).

    Every observation needs at least one active membership. None propagates even
    when another operand is zero. Fractions are not normalized across patterns.
    """
    _identifier(volume_unit)
    observations = tuple(_iterable(observations, "observations"))
    memberships = _memberships(memberships)
    seen = set()
    for observation in observations:
        if type(observation) is not CompletionVolume:
            _fail("invalid_record", "expected CompletionVolume")
        key = observation.month, observation.completion_id
        if key in seen:
            _fail("duplicate_observation", "one observation per month/completion required")
        seen.add(key)
    rows = []
    for observation in sorted(observations, key=lambda o: (o.month, o.completion_id)):
        active = sorted((m for m in _active(observation.month, memberships)
                         if m.completion_id == observation.completion_id),
                        key=lambda m: m.pattern_id)
        if not active:
            _fail("missing_membership", "observation has no active membership")
        for m in active:
            production = (None if observation.production is None or m.factor is None
                          else observation.production * m.factor)
            injection = (None if observation.injection is None or m.factor is None or
                         m.injection_loss is None else
                         observation.injection * m.factor * (1 - m.injection_loss))
            for value in (production, injection):
                if value is not None and not isfinite(value):
                    _fail("nonfinite_result", "allocation is not representable as a finite number")
            rows.append(AllocatedVolume(observation.month, observation.completion_id,
                                        m.pattern_id, production, injection, volume_unit,
                                        m.factor, m.injection_loss))
    return tuple(rows)
