# Explicit sets and monthly aggregation by pattern

## Status and scope

Independent contract `pattern-aggregation-v1`, Python >=3.11, standard library.
It covers lines 52–54 of `TODO.md` at base
`8fbb5d2174df8f89710f2903d774a92b836ea4cb`: explicit combination and filtering,
monthly sum and monthly mean with explicit zero treatment.
It does not modify items in the shared file.

Test cases are new and synthetic. The API defines explicit selection and
filtering, distinct set patterns, monthly series and sum/mean **per contribution**.
Missing values are omitted; the mean zero policy is declared, and negatives and
cancellation are admitted. The contract limits selection to five non-empty
patterns. It implements only sum and mean; other reductions are outside scope.

## Inputs

It uses algebra of pairs `(PatternKey, completion_id)`, without name lookup,
implicit precedence, resurrection of filtered completions or switch to gross
volume. A nested call defines the tree; `union` is associative and idempotent.
Any tree may be unioned and intersected, without text parser or overloaded
operators. Mean modes `include` and `exclude` explicitly select zero treatment.
These rules and their fixtures do not depend on an external catalog or executable.

Geometry, sweep, membership inference, factors, losses, allocation, conversions,
continuous calendars and other frequencies are outside scope. Contributions arrive
already resolved by the caller, for example from `allocate_monthly`.

## Public API

Import from `wellkit.patterns`:

- `PatternKey(set_id, pattern_id)` identifies a pattern without confusing equal
  names from different sets. Identities and units are non-empty,
  non-whitespace-only strings; kept literally, including case and spaces.
- `Selection.of_pattern(key, completion_ids)` returns an immutable `Selection`.
  Completions are explicit; duplicates are collapsed. Empty selection is valid.
- `selection.union(other)` unions pattern/completion pairs.
- `selection.intersect(other)` keeps pairs present in both selections.
- `selection.restrict(completion_ids)` restricts each pattern to the
  supplied completions. It does not change aggregation semantics.
- `Selection(members)` allows constructing a selection with
  `(PatternKey, completion_iterable)` pairs; it takes a canonical ordered
  immutable copy, unifies repeated patterns and removes patterns without completions.
- `MonthlyContribution(month, pattern, completion_id, record_id, value)` is a
  contribution of **one variable**, already allocated if applicable. `month` is
  exactly `datetime.date`, first day of the month. `record_id` distinguishes
  contributions of one completion within a month: mean is per contribution, not
  per completion or number of days. The same variable, unit and revision must be
  coherent throughout the call; the caller guarantees that provenance.
  `value` admits finite Python `int` or `float`, positive, zero and negative, or
  `None` (unknown). Excludes bool, numeric strings, Decimal and non-finite values.
- `aggregate_monthly(contributions, selection, Sum(), *, unit)` sums known values.
- `aggregate_monthly(contributions, selection, Mean(zero_policy=...), *, unit)`
  requires `zero_policy="include"` or `"exclude"`, without default. Both omit
  `None`; `exclude` also omits zeros from numerator and denominator. Negatives
  count; cancellation of non-null contributions can yield a valid zero.

Example with explicit precedence:

```python
from datetime import date
from wellkit.patterns import (
    Mean, MonthlyContribution, PatternKey, Selection, aggregate_monthly,
)
a = Selection.of_pattern(PatternKey("S", "A"), ["C1", "C2"])
b = Selection.of_pattern(PatternKey("S", "B"), ["C1"])
selection = a.union(b).intersect(a)
rows = [MonthlyContribution(date(2024, 1, 1), PatternKey("S", "A"), "C1", "r1", 10),
        MonthlyContribution(date(2024, 1, 1), PatternKey("S", "A"), "C2", "r1", 0)]
result = aggregate_monthly(rows, selection, Mean(zero_policy="exclude"), unit="m3")
assert result[0].value == 10
```

## Absence, zero and double-counting condition

An unselected row is omitted. A month without selected rows does not appear.
A month with selected rows all unknown appears with value `None`.
A sum of known zeros gives zero. A mean of only zeros gives zero with
`include` and `None` with `exclude`. There is no filling of temporal gaps.

Contribution identity is `(month, PatternKey, completion_id, record_id)`.
Functions reject duplicates **globally**, even outside selection and even if
values coincide. Union keeps each pattern/completion pair once and each selected
row is traversed once. Verifiable condition:
`reduce(rows, s.union(s)) == reduce(rows, s)`; duplicating a row produces
`duplicate_contribution`. Different patterns may receive contributions from the
same completion, but they leave in different aggregates: no "total of all
patterns" is offered nor is factor conservation presumed. If a source relabels
the same contribution with another `record_id`, this API cannot detect the
semantic duplicate: stable source uniqueness is the caller's responsibility.

## Outputs

Both reductions return a tuple of `MonthlyAggregate`, ordered by
`(month, PatternKey)`, with `value`, `unit`, `valid_contributions` (denominator
in mean; known in sum), `missing_contributions` and `zero_contributions`
(observed zeros, even excluded). Input is not modified and there is no state.
Sum uses `math.fsum`; mean divides by valid contributions. If the intermediate sum
overflows, mean attempts to sum values divided by the number of contributions.
Non-finite results are rejected. No additional decimal rounding.
Fixture numeric tolerance: relative and absolute `1e-12`; identities, selections,
dates, counters and `None` are compared exactly.

`AggregationError(ValueError)` exposes `.code`. Total rejection without partial
output:

| Code | Condition |
| --- | --- |
| `invalid_identity` | Empty identity/unit or wrong pattern type in contribution |
| `invalid_selection` | Not Selection/PatternKey where required or IDs as a string |
| `selection_scope` | More than five non-empty patterns |
| `invalid_month` | Not time-free date or not first day |
| `invalid_number` | Number of wrong type or non-finite |
| `invalid_record` | Not MonthlyContribution |
| `invalid_zero_policy` | Policy other than include/exclude |
| `duplicate_contribution` | Repeated contribution identity |
| `nonfinite_result` | Overflow or non-finite result |

Dataclasses validate on construction. In reduction, selection, unit and policy
are validated; then rows and duplicates in input order; finally calculation
ordered by month/pattern. No stable diagnostic is defined for malformed containers
that cannot be iterated or unpacked.

## Portable tests

[JSON fixture](cases/pattern-aggregation.json) specifies fields and expected
results. ISO dates are converted to date on load; JSON is not a special engine
input. It includes equal names in different sets, repeated contributions of one
completion, negatives, cancellation, zero, missing values and gaps.
Tests exercise the API and integration with assignment/allocation, empty
selection, filter, call precedence, idempotent overlap, duplicates, five patterns,
numeric limits and reverse order.

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
python -m pip wheel . --no-deps --no-build-isolation -w /tmp/pattern-wheels
```

To verify installation, create a venv outside the checkout, install the wheel,
copy `tests/` and `specs/cases/` to an external directory and run from there:

```sh
/tmp/pattern-venv/bin/python -I -c 'import wellkit._kernels.patterns.aggregation as a; print(a.__file__)'
/tmp/pattern-venv/bin/python -I -m unittest discover -s tests -v
```

Exact SHA, test count and wheel hash are recorded in the PR. Acceptance covers
Python/Linux and synthetic cases; no proprietary benchmarks, Windows/macOS or
real data were run.

## Stability and evidence

`patterns.aggregate_monthly` and `patterns.Selection` are stable. Sum and mean
are methods defined by Wellkit. Hand case: known contributions 10 and 0 and one
missing give a sum of 10, a mean of 5 counting zeros and 10 without them.
