# Monthly alignment and completion normalization

## Status and scope

New independent contract and implementation, Python >=3.11, standard library
and synthetic data. It covers the four capabilities of alignment by first valid
observation, peak, supplied event and normalization by fixed factor. It does not
claim parity with third-party products. It does not compute percentiles,
forecasts, filling, identity resolution, unit conversion or averages across
completions. A spec does not change TODO.md status.

## Inputs and API

```python
from datetime import date
from wellkit.typewell import EventMonth, MonthlyValue, align

rows = align(
    [MonthlyValue("C1", date(2024, 1, 1), 0),
     MonthlyValue("C1", date(2024, 3, 1), 12)],
    EventMonth(months={"C1": date(2024, 2, 1)}), factors={"C1": 2},
)
assert [(r.offset_months, r.normalized_value) for r in rows] == [(-1, 0), (1, 6)]
```

`align(observations, anchor, *, factors)` receives
a finite non-empty iterable of `MonthlyValue(completion_id, month, value)`.
The identifier is a non-empty, non-whitespace-only `str`. It is preserved
exactly, case-sensitive; spaces are not trimmed and aliases are not resolved.
`month` is strictly `datetime.date` on day 1, without time. It represents the
complete calendar month, from that start to the next (exclusive endpoint),
including leap February. Partial rows or close dates are not accepted. Month
9999-12 is allowed as a label without constructing its successor outside the
`date` domain.

`value` is `None` or a finite non-negative `int`/`float`, excluding booleans and
numeric subclasses. The caller supplies a single magnitude and comparable unit
for all rows; there is no dimensional inference or validation. The peak is
computed on those monthly values, without dividing by calendar days. A zero is
measured and valid; `None` is explicitly unknown data. A month without a row
remains absent. Rows are not invented to complete a range.

`EventMonth(months=...)` receives a `dict` with exactly one month-start date per
present ID. An event before, after or inside a history gap is allowed; it does
not need a matching observation. Intra-month event dates are rejected: the
caller must explicitly resolve its month.
`factors` is `None` or a `dict` covering exactly the present IDs, with a strictly
positive finite `int`/`float` number per ID (not boolean).
With `factors=None`, each factor is 1. Additional or missing keys are not accepted.

## Rules and outputs

- `FirstValid()`: anchors at the first chronological month with a value other than
  `None`, including zero. Previous null rows with negative offsets are kept.
- `Peak()`: maximum measured monthly value; exact ties are resolved by the
  chronologically oldest month. There is no tie tolerance or smoothing.
- `EventMonth(months=...)`: anchors at the supplied date. All earlier and later
  months are kept, even if none has a measured value.
- If a completion has only nulls, the first two anchors fail and `EventMonth`
  allows keeping it. Failure is total, without returning partial results.
- `offset_months = 12 * (año_mes - año_ancla) + mes_mes - mes_ancla`.
  The calendar does not compress gaps. It is not a duration in days nor 30-day
  months.
- `normalized_value = value / factor`, or `None` if the value is null. It is
  division, not multiplication. The anchor choice is not modified. The resulting
  unit is value unit / factor unit (the fixture uses a dimensionless factor).

A tuple of immutable `AlignedObservation` is returned ordered by ID
(Python string order) and then by month. Each row keeps `completion_id`,
`month`, `value`, `anchor`, `offset_months`, `factor` and `normalized_value`.
Inputs are not mutated. Division uses Python `float` precision; a non-finite
result is rejected and its normal rounding/underflow is allowed.
For valid data, any permutation of input gives the same output.

## Rejections

`AlignmentError` inherits from `ValueError` and exposes a stable `.code`. The
message text is informative. Mode is validated first; then each row in input
order (type, ID, date, duplicate, value); then empty input, events, factors and,
finally, anchors/outputs in ID order. When there are multiple simultaneous
failures, the first in that order is reported. A non-iterable argument in
`observations` keeps normal Python `TypeError`; errors raised by the iterator
itself propagate.

| Code | Condition |
| --- | --- |
| `invalid_mode` | Mode other than the three admitted ones |
| `invalid_observation` | Element is not MonthlyValue |
| `invalid_completion` | Invalid ID |
| `invalid_month` | Row/event date is not a month-start date |
| `duplicate_month` | Repeated ID/month pair, even if both rows are null or zero |
| `invalid_value` | Negative, non-finite, non-numeric value or outside finite domain |
| `empty_input` | No rows |
| `event_keys` | Missing events, wrong type or non-exact keys in event mode |
| `factor_keys` | Factors with wrong type or keys |
| `invalid_factor` | Non-numeric, non-finite or non-positive factor |
| `no_valid_observation` | Completion without a measured value for FirstValid or Peak |
| `normalization_overflow` | Division produces a non-finite result |

## Synthetic cases and acceptance

[cases/typewell-alignment.json](cases/typewell-alignment.json) is standard JSON
without NaN/Infinity, with ISO dates, explicit units, case IDs, inputs,
hand-calculated results and expected rejections. A keeps null December, zero
January, absent February and March/April with a tied peak of 12.
B shows another completion with a different factor. Events cover gaps and both
external endpoints. Tests consume these results, compare offsets, anchors,
values, factors and order exactly and check reverse permutation.
Fixture ratios are exact; the division-by-3 test uses 14 decimals.
Types, duplicates, IDs, keys, all-null completion, non-finite values, overflow,
calendar limits and input-list immutability are also tested.

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
PYTHONPATH=src python -m unittest discover -s tests -p test_typewell_alignment.py -v
git diff --check
```

The installed validation uses a wheel without runtime dependencies, a new venv
and `python -I` from outside the checkout; it consults evidence in the PR.
Local verification on Linux and the Python available in Cloud. Not compared
against vendor software/data, and Windows/macOS were not verified.

## Sources and decisions

The date representation uses the Gregorian calendar of
[datetime.date, primary Python documentation](https://docs.python.org/3/library/datetime.html#date-objects).
Method defined by Wellkit: anchor selection, tie-breaking, division by factor
and events outside the history are explicit Wellkit contract decisions, not
attributed to any vendor. Offset arithmetic comes from the difference of integer
month indices, independent of month length. All code and cases are new; they
require no legacy software or additional dependencies.
