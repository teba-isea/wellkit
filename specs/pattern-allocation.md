# Monthly assignment and allocation by pattern

## Status and scope

Independent contract `pattern-allocation-v1`, implemented in Python >=3.11
with standard library. It covers monthly assignment by validity and allocation of
production and injection volumes. They are new explicit project decisions based
on the requested scope; no compatibility or parity with another program is claimed.
No vendor code, data or executables were used. All examples are synthetic.

It does not include per-pattern aggregation, set filtering, geometry, sweep, unit
conversion, membership inference, balances or factor calculation.
A supplied factor does not prove physical connectivity.

## Inputs

Import from `wellkit._kernels.patterns.allocation`:

- `Membership(completion_id, pattern_id, start, stop, factor, injection_loss)`.
  Explicit completion and pattern identities as non-empty, non-whitespace-only
  strings. Kept literally; case- and space-sensitive.
  `start` is `datetime.date` without time, inclusive; `stop` is an exclusive date
  or `None` (no end). Any calendar day is allowed. `stop > start`.
  `factor` and `injection_loss` are dimensionless fractions in `[0, 1]` or `None`.
  There are no implicit values: even zero and unknown loss are supplied.
- `CompletionVolume(month, completion_id, production, injection)`: month as
  `datetime.date` of the first day; explicit completion; two complete-month
  volumes, finite and non-negative or `None`. They are not rates. No proration or
  validation of physical measurement completeness; the caller must supply complete
  monthly volumes. A month without observation is not invented.
- `assign_monthly(months, memberships)` receives iterables of unique months and
  `Membership`. It returns all memberships valid in those months.
- `allocate_monthly(volumes, memberships, *, volume_unit)` receives iterables
  of `CompletionVolume` and `Membership`; `volume_unit` is an explicit non-empty,
  non-whitespace-only string common to both columns and all observations.
  The unit is kept without conversion or interpretation. The caller guarantees
  dimensional coherence.

Accepted numbers are Python `int` and `float` (not booleans), representable as
finite; numeric strings, Decimal or non-finite values are not accepted.
`None` corresponds to `null` in JSON and means unknown, never zero.
Input classes are immutable dataclasses validated on construction.
JSON is not received directly; the fixture uses ISO dates `YYYY-MM-DD`, which the
caller converts with `date.fromisoformat` before constructing rows.

## Rules

Only validity at the first day of the month is consulted:
`start <= month < stop`, omitting the upper comparison when `stop=None`.
A change on the 15th affects the next month; the previous membership, valid on
the first day, receives the full monthly volume. An end exactly on the first day
is excluded and a start that day is included. No continuous calendar is traversed
or synthesized; requested months are respected, including gaps.

For the same `(completion_id, pattern_id)` pair **any** overlap of intervals is
rejected, even outside queried months and even if factors coincide. Duplicating a
membership is also a conflict. Adjacent intervals are valid. Different completions
may belong to the same pattern; a completion may belong to several patterns
simultaneously. There is no implicit priority or last-row selection.

Each observation row generates one row per active pattern of that completion:

```text
production_allocated = production * factor
injection_allocated  = injection * factor * (1 - injection_loss)
```

Loss affects injection only. If any operand of a formula is missing, its result is
`None`, even with zero factor, zero volume or loss one.
A numeric zero volume remains zero when the other operands are known.
Production remains computable with unknown loss. Factors are not normalized across
patterns nor required to sum to one; an allocation may be partial or sum to more
than the original volume. Remnants or physical losses outside the indicated formula
are not inferred. Anyone needing conservation must validate their explicit factors
before calling this API.

`assign_monthly` omits pairs without validity: it emits no rows with a fictitious
pattern. `allocate_monthly` rejects an observation without at least one valid
membership, so its volume is not silently discarded. It rejects duplicate
observations by `(month, completion_id)`, even if values coincide.
It does not require observations for all completions in the memberships.

## Outputs

Both functions return tuples ordered by `(month, completion_id, pattern_id)`,
independently of input order. `Assignment` contains those three fields, `factor`
and `injection_loss`. `AllocatedVolume` adds `production`, `injection` (allocated
volumes) and `volume_unit`; it also keeps the used factors. It does not aggregate
completions. Empty iterables are valid, but memberships are always validated
globally. Functions do not modify inputs or keep session state.

Calculations use Python numeric arithmetic, without additional decimal rounding.
A non-finite result is rejected. No tolerance is applied to dates, intervals,
identities, duplicates or factor domain. Fixture numeric results are compared with
`rel_tol=1e-12`, `abs_tol=1e-12`.

`AllocationError` inherits from `ValueError`; `.code` is stable. Rejection is total:
no partial tuple is returned. If there are several errors, the first is reported
in this order: validation of each dataclass on construction; then, in
`assign_monthly`, dates/duplicate months and memberships; in `allocate_monthly`,
unit, memberships, observation types/duplicates and finally validity and
calculation in output order. Among membership errors, the order of the first pair
found in input is followed, and within the pair sorted by start.

| Code | Condition |
| --- | --- |
| `invalid_identity` | Identity or unit is not a non-empty string |
| `invalid_date` | Date with time, wrong type or month not starting on day 1 |
| `invalid_interval` | End equal to or before start |
| `invalid_number` | Unaccepted numeric type, non-finite, negative or fraction outside `[0,1]` |
| `invalid_record` | Iterable element of type other than the expected dataclass |
| `overlapping_membership` | Overlapping validity of the same completion/pattern pair |
| `duplicate_month` | Repeated requested month in `assign_monthly` |
| `duplicate_observation` | More than one observation for the same completion and month |
| `missing_membership` | Observation without valid membership on the first day |
| `nonfinite_result` | Non-finite numeric result |

## Synthetic cases and acceptance

[Interoperable JSON fixture](cases/pattern-allocation.json): volumes in m3,
completions C1–C4 and patterns A/B. Leap February for C1 uses factor 0.6 and
loss 0.25 in A, even though it changes on the 15th: `100*0.6=60` production and
`200*0.6*(1-0.25)=90` injection. B receives 40 and 40. March uses factor 0.2
and zero loss: A receives 20 and 40. Expected results are written explicitly,
along with zero cases, unknown factors/losses and rejections.

Tests exercise both entry points, reverse order, inclusive and exclusive limits,
open and adjacent intervals, absence, global conflict, completion/pattern
identity, unnormalized factors, duplicates, booleans, NaN, infinity and `None`
propagation even with zeros.

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
```

To test an installed wheel, install it in a new venv, copy `tests` and
`specs/cases` outside the checkout and from there run:

```sh
/path/to/venv/bin/python -I -c 'import wellkit._kernels.patterns.allocation as a; print(a.__file__)'
/path/to/venv/bin/python -I -m unittest discover -s tests -v
```

Evidence of this delivery is recorded in the PR. Acceptance is limited to these
synthetic cases on Linux; Windows, macOS, real data and parity with external
products were not verified.

## Stability and evidence

`patterns.assign_monthly` and `patterns.allocate_monthly` are stable methods
defined by Wellkit. Hand case: 100 m3 of production and 200 m3 of injection
shared 0.6 and 0.4 without losses give 60 and 120, and 40 and 80. When the
factors of a completion sum to one, the allocated volumes add back to the source.
A volume without an active membership is rejected with `missing_membership`; it
is never dropped.
