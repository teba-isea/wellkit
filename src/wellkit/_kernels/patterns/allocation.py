"""Monthly allocation under explicit, first-day membership rules.

See specs/pattern-allocation.md for the independent contract and limits.
"""
from ..._validation import _iterable, shown
from collections.abc import Iterable
from ..._errors import WellkitError, _naming
from dataclasses import dataclass
from datetime import date
from math import isfinite
from ..._validation import _each


class AllocationError(WellkitError):
    """Invalid input; ``code`` is a stable machine-readable rejection."""

    def __init__(self, code, message, field=None):
        super().__init__(f"{code}: {message}", code=code, field=field)


def _fail(code, message, field=None):
    raise AllocationError(code, message, field)


def _identifier(value, name):
    if not isinstance(value, str) or not value.strip():
        _fail("invalid_identity", f"{name} = {shown(value)}. Expected a nonblank string", name)


def _date(value, name, *, month=False):
    if type(value) is not date or (month and value.day != 1):
        expected = "the first day of a month as a date" if month else "a date"
        _fail("invalid_date", f"{name} = {shown(value)}. Expected {expected}", name)


def _number(value, name, *, fraction=False):
    if value is None:
        return
    if type(value) not in (int, float):
        _fail("invalid_number", f"{name} = {shown(value)}. Expected an int, float or None", name)
    try:
        valid = isfinite(value)
    except OverflowError:
        valid = False
    if not valid or value < 0 or (fraction and value > 1):
        limit = "a fraction from 0 to 1" if fraction else "a finite volume, at least 0"
        _fail("invalid_number", f"{name} = {shown(value)}. Expected {limit}", name)


@dataclass(frozen=True)
class Membership:
    completion_id: str
    pattern_id: str
    start: date
    stop: date | None
    factor: float | None
    injection_loss: float | None

    def __post_init__(self):
        _identifier(self.completion_id, "completion_id")
        _identifier(self.pattern_id, "pattern_id")
        _date(self.start, "start")
        if self.stop is not None:
            _date(self.stop, "stop")
            if self.stop <= self.start:
                _fail("invalid_interval",
                      f"stop = {self.stop}. Expected a date later than start {self.start}", "stop")
        _number(self.factor, "factor", fraction=True)
        _number(self.injection_loss, "injection_loss", fraction=True)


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
        _date(self.month, "month", month=True)
        with _naming(self.month):
            _identifier(self.completion_id, "completion_id")
            _number(self.production, "production")
            _number(self.injection, "injection")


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
    for membership in _iterable(memberships, "memberships", code="invalid_record"):
        if type(membership) is not Membership:
            _fail("invalid_record", f"memberships holds {shown(membership)}. Expected Membership records",
                  "memberships")
        key = membership.completion_id, membership.pattern_id
        groups.setdefault(key, []).append(membership)
    result = []
    for group in groups.values():
        group.sort(key=lambda m: m.start)
        for previous, current in zip(group, group[1:]):
            if previous.stop is None or current.start < previous.stop:
                _fail("overlapping_membership", f"completion_id = {shown(current.completion_id)} in pattern "
                      f"{shown(current.pattern_id)} overlaps from {current.start}. Expected "
                      f"disjoint intervals",
                      "memberships")
        result.extend(group)
    return tuple(result)


def _active(month, memberships):
    return (m for m in memberships if m.start <= month and
            (m.stop is None or month < m.stop))


def assign_monthly(months: Iterable[date],
                   memberships: Iterable[Membership]) -> tuple[Assignment, ...]:
    """Return all memberships active on requested month starts, sorted by identity.

    Months must be unique; absent membership produces no assignment.
    """
    months = tuple(_iterable(months, "months", code="invalid_record"))
    _each(months, "months", lambda month: _date(month, "months", month=True))
    if len(set(months)) != len(months):
        repeated = next(month for month in months if months.count(month) > 1)
        _fail("duplicate_month", f"months repeats {repeated}. Expected unique months", "months")
    memberships = _memberships(memberships)
    rows = [Assignment(month, m.completion_id, m.pattern_id, m.factor, m.injection_loss)
            for month in months for m in _active(month, memberships)]
    return tuple(sorted(rows, key=lambda r: (r.month, r.completion_id, r.pattern_id)))


def allocate_monthly(volumes: Iterable[CompletionVolume], memberships: Iterable[Membership], *,
                     volume_unit: str) -> tuple[AllocatedVolume, ...]:
    """Allocate production by factor and injection by factor * (1-loss).

    Every volume record needs at least one active membership. None propagates even
    when another operand is zero. Fractions are not normalized across patterns.
    """
    _identifier(volume_unit, "volume_unit")
    observations = tuple(_iterable(volumes, "volumes", code="invalid_record"))
    memberships = _memberships(memberships)
    seen = set()
    for observation in observations:
        if type(observation) is not CompletionVolume:
            _fail("invalid_record",
                  f"volumes holds {shown(observation)}. Expected CompletionVolume records", "volumes")
        key = observation.month, observation.completion_id
        if key in seen:
            _fail("duplicate_observation",
                  f"completion_id = {shown(observation.completion_id)} has two records for "
                  f"{observation.month}. Expected one per completion and month", "volumes")
        seen.add(key)
    rows = []
    for observation in sorted(observations, key=lambda o: (o.month, o.completion_id)):
        active = sorted((m for m in _active(observation.month, memberships)
                         if m.completion_id == observation.completion_id),
                        key=lambda m: m.pattern_id)
        if not active:
            _fail("missing_membership",
                  f"completion_id = {shown(observation.completion_id)} has no membership on "
                  f"{observation.month}. Expected an active membership", "memberships")
        for m in active:
            production = (None if observation.production is None or m.factor is None
                          else observation.production * m.factor)
            injection = (None if observation.injection is None or m.factor is None or
                         m.injection_loss is None else
                         observation.injection * m.factor * (1 - m.injection_loss))
            for value in (production, injection):
                if value is not None and not isfinite(value):
                    _fail("nonfinite_result",
                          f"allocation of completion {shown(observation.completion_id)} for {observation.month} in "
                          f"{volume_unit} is not representable as a finite number", "volumes")
            rows.append(AllocatedVolume(observation.month, observation.completion_id,
                                        m.pattern_id, production, injection, volume_unit,
                                        m.factor, m.injection_loss))
    return tuple(rows)
