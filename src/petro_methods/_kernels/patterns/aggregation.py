"""Explicit pattern selections and monthly reductions; see pattern-aggregation.md."""
from ..._errors import PetroMethodsError
from ..._validation import _iterable, _pairs
from dataclasses import dataclass
from datetime import date
from math import fsum, isfinite


class AggregationError(PetroMethodsError):
    """Invalid input, with a stable machine-readable code."""

    def __init__(self, code, message):
        self.code = code
        super().__init__(f"{code}: {message}")


def _fail(code, message):
    raise AggregationError(code, message)


def _identity(value):
    if not isinstance(value, str) or not value.strip():
        _fail("invalid_identity", "expected a nonblank string")


def _ids(values):
    if isinstance(values, str):
        _fail("invalid_selection", "expected an iterable of identities, not a string")
    ids = set()
    for value in _iterable(values, "completion_ids"):
        _identity(value)
        ids.add(value)
    return ids


@dataclass(frozen=True, order=True)
class PatternKey:
    set_id: str
    pattern_id: str

    def __post_init__(self):
        _identity(self.set_id)
        _identity(self.pattern_id)


@dataclass(frozen=True)
class Selection:
    # Canonical, immutable pairs of pattern and selected completion identities.
    members: tuple[tuple[PatternKey, tuple[str, ...]], ...]

    def __post_init__(self):
        merged = {}
        for key, completions in _pairs(self.members, "members"):
            if type(key) is not PatternKey:
                _fail("invalid_selection", "expected PatternKey")
            merged.setdefault(key, set()).update(_ids(completions))
        members = tuple((key, tuple(sorted(ids))) for key, ids in sorted(merged.items()) if ids)
        if len(members) > 5:
            _fail("selection_scope", "at most five distinct patterns are supported")
        object.__setattr__(self, "members", members)


def select_pattern(key, completion_ids) -> Selection:
    """Select explicit completions of one fully qualified pattern."""
    return Selection(((key, completion_ids),))


def _selection(value):
    if type(value) is not Selection:
        _fail("invalid_selection", "expected Selection")
    return {key: set(ids) for key, ids in value.members}


def union(left, right) -> Selection:
    """Set union of (pattern, completion) pairs; overlap appears once."""
    _selection(left)
    _selection(right)
    return Selection(left.members + right.members)


def intersect(left, right) -> Selection:
    """Set intersection of fully qualified (pattern, completion) pairs."""
    a, b = _selection(left), _selection(right)
    return Selection(tuple((key, ids & b.get(key, frozenset())) for key, ids in a.items()))


def filter_completions(selection, completion_ids) -> Selection:
    """Restrict each pattern independently to the supplied completion identities."""
    members, keep = _selection(selection), _ids(completion_ids)
    return Selection(tuple((key, ids & keep) for key, ids in members.items()))


@dataclass(frozen=True)
class MonthlyContribution:
    month: date
    pattern: PatternKey
    completion_id: str
    record_id: str
    value: float | None

    def __post_init__(self):
        if type(self.month) is not date or self.month.day != 1:
            _fail("invalid_month", "expected first calendar day as date")
        if type(self.pattern) is not PatternKey:
            _fail("invalid_identity", "expected PatternKey")
        _identity(self.completion_id)
        _identity(self.record_id)
        if self.value is not None:
            try:
                valid = type(self.value) in (int, float) and isfinite(self.value)
            except OverflowError:
                valid = False
            if not valid:
                _fail("invalid_number", "expected finite int, float or None, excluding bool")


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
    members = _selection(selection)
    _identity(unit)
    if zero_policy not in ("include", "exclude"):
        _fail("invalid_zero_policy", "choose include or exclude explicitly")
    groups, seen = {}, set()
    for row in _iterable(contributions, "contributions"):
        if type(row) is not MonthlyContribution:
            _fail("invalid_record", "expected MonthlyContribution")
        identity = row.month, row.pattern, row.completion_id, row.record_id
        if identity in seen:
            _fail("duplicate_contribution", "one row per month/pattern/completion/record required")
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
                _fail("nonfinite_result", "reduction overflow")
            # A finite mean can exist even when the sum overflows.
            try:
                value = fsum(v / len(values) for v in values)
            except OverflowError:
                _fail("nonfinite_result", "reduction overflow")
        if value is not None and not isfinite(value):
            _fail("nonfinite_result", "reduction is not finite")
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
