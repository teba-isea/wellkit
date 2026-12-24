"""Explicit pattern selections and monthly reductions; see pattern-aggregation.md."""
from ..._errors import WellkitError
from ..._validation import _iterable, _pairs, shown
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from math import fsum, isfinite


class AggregationError(WellkitError):
    """Invalid input, with a stable machine-readable code."""

    def __init__(self, code, message, field=None):
        super().__init__(f"{code}: {message}", code=code, field=field)


def _fail(code, message, field=None):
    raise AggregationError(code, message, field)


def _identity(value, name):
    if not isinstance(value, str) or not value.strip():
        _fail("invalid_identity", f"{name} = {shown(value)}. Expected a nonblank string", name)


def _ids(values):
    if isinstance(values, str):
        _fail("invalid_selection",
              f"completion_ids = {shown(values)}. Expected an iterable of identities, not one "
              f"string", "completion_ids")
    ids = set()
    for value in _iterable(values, "completion_ids", code="invalid_selection"):
        _identity(value, "completion_ids")
        ids.add(value)
    return ids


@dataclass(frozen=True, order=True)
class PatternKey:
    set_id: str
    pattern_id: str

    def __post_init__(self):
        _identity(self.set_id, "set_id")
        _identity(self.pattern_id, "pattern_id")


@dataclass(frozen=True)
class Selection:
    # Canonical, immutable pairs of pattern and selected completion identities.
    members: tuple[tuple[PatternKey, tuple[str, ...]], ...]

    def __post_init__(self):
        merged = {}
        for key, completions in _pairs(self.members, "members", code="invalid_selection"):
            if type(key) is not PatternKey:
                _fail("invalid_selection",
                      f"members holds key {shown(key)}. Expected a PatternKey paired with "
                      f"completion IDs", "members")
            merged.setdefault(key, set()).update(_ids(completions))
        members = tuple((key, tuple(sorted(ids))) for key, ids in sorted(merged.items()) if ids)
        if len(members) > 5:
            _fail("selection_scope", f"selection holds {len(members)} patterns. Expected at most 5",
                  "members")
        object.__setattr__(self, "members", members)


    @classmethod
    def of_pattern(cls, key: PatternKey, completion_ids: Iterable[str]) -> "Selection":
        """Select explicit completions of one fully qualified pattern."""
        return cls(((key, completion_ids),))

    def union(self, other: "Selection") -> "Selection":
        """Set union of (pattern, completion) pairs; overlap appears once."""
        _selection(other, "other")
        return Selection(self.members + other.members)

    def intersect(self, other: "Selection") -> "Selection":
        """Set intersection of fully qualified (pattern, completion) pairs."""
        a, b = _selection(self, "selection"), _selection(other, "other")
        return Selection(tuple((key, ids & b.get(key, frozenset())) for key, ids in a.items()))

    def restrict(self, completion_ids: Iterable[str]) -> "Selection":
        """Keep only the supplied completion identities in every pattern."""
        members, keep = _selection(self, "selection"), _ids(completion_ids)
        return Selection(tuple((key, ids & keep) for key, ids in members.items()))


def _selection(value, name):
    if type(value) is not Selection:
        _fail("invalid_selection", f"{name} = {shown(value)}. Expected a Selection", name)
    return {key: set(ids) for key, ids in value.members}


@dataclass(frozen=True)
class MonthlyContribution:
    month: date
    pattern: PatternKey
    completion_id: str
    record_id: str
    value: float | None

    def __post_init__(self):
        if type(self.month) is not date or self.month.day != 1:
            _fail("invalid_month",
                  f"month = {shown(self.month)}. Expected the first day of a month as a date", "month")
        if type(self.pattern) is not PatternKey:
            _fail("invalid_identity", f"pattern = {shown(self.pattern)}. Expected a PatternKey", "pattern")
        _identity(self.completion_id, "completion_id")
        _identity(self.record_id, "record_id")
        if self.value is not None:
            try:
                valid = type(self.value) in (int, float) and isfinite(self.value)
            except OverflowError:
                valid = False
            if not valid:
                _fail("invalid_number", f"value = {shown(self.value)} in {self.month}. Expected a finite "
                      f"int, float or None", "value")


@dataclass(frozen=True)
class MonthlyAggregate:
    month: date
    pattern: PatternKey
    value: float | None
    valid_contributions: int
    missing_contributions: int
    zero_contributions: int
    unit: str


def _reduce(contributions, selection, unit, zero_policy, average):
    members = _selection(selection, "selection")
    _identity(unit, "unit")
    if zero_policy not in ("include", "exclude"):
        _fail("invalid_zero_policy", f"zero_policy = {shown(zero_policy)}. Expected include or exclude",
              "zero_policy")
    groups, seen = {}, set()
    for row in _iterable(contributions, "contributions", code="invalid_record"):
        if type(row) is not MonthlyContribution:
            _fail("invalid_record", f"contributions holds {shown(row)}. Expected MonthlyContribution records",
                  "contributions")
        identity = row.month, row.pattern, row.completion_id, row.record_id
        if identity in seen:
            _fail("duplicate_contribution",
                  f"record_id = {shown(row.record_id)} of completion {shown(row.completion_id)} "
                  f"repeats in {row.month}. Expected one row per month, pattern, completion and "
                  f"record", "contributions")
        seen.add(identity)
        if row.completion_id in members.get(row.pattern, frozenset()):
            groups.setdefault((row.month, row.pattern), []).append(row)
    result = []
    for (month, pattern), rows in sorted(groups.items()):
        values = [row.value for row in rows if row.value is not None and
                  (not average or zero_policy == "include" or row.value != 0)]
        # Stable ordering makes results independent of input order.
        values.sort()
        try:
            value = fsum(values) if values else None
            if average and value is not None:
                value /= len(values)
        except OverflowError:
            if not average:
                _fail("nonfinite_result", f"sum of {month} in {unit} exceeds float range", "value")
            # A finite mean can exist even when the sum overflows.
            try:
                value = fsum(v / len(values) for v in values)
            except OverflowError:
                _fail("nonfinite_result", f"mean of {month} in {unit} exceeds float range", "value")
        if value is not None and not isfinite(value):
            _fail("nonfinite_result", f"reduction of {month} in {unit} is not finite", "value")
        result.append(MonthlyAggregate(month, pattern, value, len(values),
                                      sum(r.value is None for r in rows),
                                      sum(r.value == 0 for r in rows), unit))
    return tuple(result)


def monthly_sum(contributions, selection, *, unit) -> tuple[MonthlyAggregate, ...]:
    """Sum known contributions per month/pattern; all missing gives None."""
    return _reduce(contributions, selection, unit, "include", False)


def monthly_average(contributions, selection, *, unit, zero_policy) -> tuple[MonthlyAggregate, ...]:
    """Mean per contribution, with required include/exclude zero policy."""
    return _reduce(contributions, selection, unit, zero_policy, True)
