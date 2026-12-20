# Explicit series comparison and selection

## Status and scope

Autonomous standard-library Python >=3.11 contract, with independent synthetic
fixture and no vendor code/data. Base:
`90c0ab2e2f3657cae2ba552038c174ab8b4a7da0`. It completes these four TODO.md
items without editing it:

- L71: `Series correlation with paired observations.`
- L72: `Sum and mean across series with explicit columns.`
- L73: `Selection of observations by position or date on an already resolved series.`
- L74: `Absolute and percentage change between observations.`

No pending parts remain for these items within this contract. It does not
implement other series operations nor modify reductions or calendar.
It introduces no dependencies, infrastructure, unit inference or sessions.

## Common numeric domain

Values are exact Python int/float (without bool or subclasses) or None. Zero is
measured and negatives are valid. Rejects NaN, infinities, strings and integers
outside finite float range. Null is expressed exclusively as None (`null`
in JSON). It neither replaces null with zero nor generates rows. Selection keeps
original values; arithmetic returns float. The caller must resolve magnitude,
units, identities and dates before invoking these functions.

All functions materialize outputs, consume finite iterables once and do not
mutate input. There are no partial results on error. Except unselected columns,
all values are validated, even rows without a pair, insufficient samples and
unselected observations. There is no shared state.

## Correlation by explicit key

```python
from wellkit._kernels.series.comparison import pearson
r = pearson([("a", 0), ("b", 2), ("c", 4)],
            [("c", 10), ("a", 2), ("b", 6)], min_pairs=3)
assert (r.count, r.coefficient, r.status) == (3, 1.0, "ok")
```

`pearson(left, right, *, min_pairs)` receives two iterables of `(key, value)`
pairs. Each key is a non-empty/non-whitespace-only string, exact int or
datetime.date; it accepts no bool, datetime, subclasses or arbitrary objects.
String keys are kept untrimmed, case-sensitive. Different types are not
converted: 1 and "1" are different keys. The key may include an identity and date
in a caller-resolved string. It does not build implicit composite keys.

It rejects any duplicate key within one input, even with null. The two inputs are
joined by key equality, never by position, proximity, implicit date or order.
Only keys present in both inputs with both values non-null are included. Each
complete pair weighs the same. Output keys follow the left input order; reordering
the right changes nothing.

`min_pairs` must be an integer >=2 excluding bool. Returns `PearsonResult(keys,
coefficient, status)`, immutable dataclass, with property `count=len(keys)`.
`keys` contains only keys of complete pairs actually used, also in unidentifiable
results. States:

| status | coefficient | Condition |
| --- | --- | --- |
| insufficient_pairs | None | count < min_pairs, including zero or one pair |
| constant_left | None | Zero left variance, positive right |
| constant_right | None | Zero right variance, positive left |
| constant_both | None | Both variances zero |
| ok | float in [-1,1] | Sufficient sample and two positive variances |

Insufficiency is checked before zero variance. For n complete pairs,
μx=Σx/n, μy=Σy/n; Sxx=Σ(x−μx)², Syy=Σ(y−μy)²,
Sxy=Σ(x−μx)(y−μy). Pearson r=Sxy/√(Sxx*Syy). There is no causal inference,
p-value, confidence interval, interpolation, weighting or correction by n.
Population/sample factors cancel in r. Two distinct pairs can give ±1.
Output is dimensionless; each series must be internally in comparable units.

## Sum and mean across resolved columns

```python
from wellkit._kernels.series.comparison import combine_columns
rows = [{"oil": 0, "water": 6}, {"oil": None, "water": 4}]
assert combine_columns(rows, columns=["oil", "water"], operation="mean",
                       null_policy="omit", min_points=1) == (3, 4)
```

`combine_columns(rows, *, columns, operation, null_policy, min_points)` receives
Mapping rows. Each row already represents one resolved observation with columns
aligned by the caller; it does not align rows across series. `columns` is an
ordered, non-empty iterable of unique, non-empty/non-whitespace-only string names.
It does not accept a string as a container of names. It keeps row order; evaluates
columns in explicit order. Operations are `sum` and `mean`; exact summation makes
the result independent of column permutation, although selection remains explicit.
Extra columns are ignored without validating their values.

Each requested column must exist in every row; absence is an error, different
from explicit None. `null_policy="omit"` excludes null; `"propagate"` produces
None if there is any selected null. `min_points` is a positive integer, without
bool, and counts only selected non-null columns. If it does not reach the minimum,
it returns None. All null produce None even for sum. Mean divides by the number
of non-null columns; it uses no fixed denominator or weights. Returns a tuple of
float/None with one output per row, or () if no rows. Columns must represent the
same magnitude/unit; the result keeps that unit.

## Selection of an already resolved series

```python
from datetime import date
from wellkit._kernels.series.selection import select_positions, select_dates
at = date(2024, 1, 1)
rows = [(at, 0), (at, None)]
assert select_positions(rows, positions=[1, 0, 7], missing="null") == (
    (at, None), (at, 0), None)
assert select_dates(rows, dates=[at], duplicates="all", missing="raise") == (
    ((at, 0), (at, None)),)
```

Both functions receive `(datetime.date, value)` pairs, with exact dates, ordered
non-decreasingly. They reject datetime, strings, None and out-of-order sequences.
A repeated date keeps each observation and original order; duplicates are not
resolved automatically. It does not process time zones, hours, implicit months,
intervals or approximate dates. Selectors run in requested order, allowing
repetitions, without reordering input.

`select_positions(observations, *, positions, missing)` uses zero-based
non-negative integer indices without bool. It does not admit negative indices,
ranges or slices. Returns a tuple of selected `(date, value)` observations. An
index >= n produces an error with `missing="raise"`, or None with
`missing="null"`. The None from absence is distinguished from an existing
observation `(date, None)`; it does not invent a date. Positional order includes
null observations and duplicate dates.

`select_dates(observations, *, dates, duplicates, missing)` performs exact
equality with each requested date. Returns **a tuple of matches per query**, even
when there is a single match. With `duplicates="all"` it keeps all;
`"first"`/`"last"` selects the first/last, including null value; `"raise"`
rejects multiple matches **on queried dates**, without rejecting duplicates that
are not queried. If there are no matches, `missing="raise"` fails and
`"empty"` produces (). An absent date remains distinct from one present with
null. Empty input and queries are valid; a query on empty input follows the
absence policy. It does not fill gaps.

## Change between two explicit observations

`observation_change(*, base, current)` receives values of two observations chosen
explicitly by the caller. It can be chained with the previous selection; it does
not assume adjacency or temporal direction. Returns immutable dataclass
`Change(absolute, percentage, status)`:

- If either is None: both results None, status `missing`.
- If base=0 (including −0.0): absolute=current−base, percentage=None, `zero_base`.
  Also 0→0 has undefined percentage; it does not invent 0% or infinity.
- Otherwise: absolute=current−base, percentage=100*(current−base)/base, `ok`.

«Absolute» means difference in original units, **signed**, not mathematical
absolute value. Percentage uses **signed** denominator, not |base|. Examples:
−10→−5 gives +5 and −50%; −10→−15 gives −5 and +50%; −10→10 gives +20 and
−200%; 10→0 gives −10 and −100%. With negative bases the percentage sign alone
does not express improvement or deterioration. Absolute change keeps unit and
percentage is dimensionless expressed as percentage change, without annualization
or time rate. The two observations must be comparable in magnitude/unit.

## Arithmetic, errors and limits

Fraction is used to preserve exact ints and received binary floats, without first
converting int to float, avoiding cancellation loss and large centering.
Pearson computes r squared exactly and takes the root with 80-digit Decimal
before converting to float, assigning the sign of Sxy. Intermediate covariance or
variances need not be representable in float. Correct rounding is not guaranteed
at all root edge cases; normal rounding/underflow of float outputs is admitted.
If a difference, sum or percentage exceeds finite float, the whole call fails with
`result_out_of_range`; it returns no partial results and does not saturate to
infinity. Examples: sum of two 1e308 or change −1e308→1e308.
Pearson does admit ±1e308 and ±1e−300 scales without overflowing intermediates.
Rational arithmetic cost may be high; no streaming API is offered.

SeriesError with stable text for numeric domain and options:
`invalid_value`, `result_out_of_range`, `invalid_key`, `duplicate_key`,
`invalid_min_pairs`, `invalid_columns`, `invalid_operation`, `invalid_null_policy`,
`invalid_min_points`, `mapping_required`, `missing_column`, `date_required`,
`unordered_observations`, `invalid_missing_policy`, `invalid_duplicates_policy`,
`invalid_position`, `position_absent`, `date_absent`, `duplicate_date`.
Options are validated before consuming rows (columns is materialized first).
Selection validates the whole series before queries; Pearson validates left and
right before deciding coverage. Broken iterables, non-iterables and malformed rows
keep their original Python error. Dataclass constructors are containers, without
additional validation of manually constructed instances.

## Synthetic cases and acceptance

[cases/series-comparison.json](cases/series-comparison.json) contains constant
synthetic expectations, without generating results through the implementation.
It includes unordered keys, zero, null, absences, duplicates, negatives and zero
denominator.
`tests/test_series_comparison.py` uses the public API, Pearson against the
independent raw-moments identity `(nΣxy−ΣxΣy)/sqrt((nΣx²−(Σx)²)(nΣy²−(Σy)²))`
in small cases, permutations of right input and changes against Decimal.
It tests extreme magnitudes, small integer increments over large centers,
overflow rejections and selection→change integration.

The PR evidence distinguishes source suite (`PYTHONPATH=src`) from the complete
installed suite: wheel without dependencies, new venv without system site-packages,
external copy of tests and fixtures, and `python -I` from outside the checkout.
It also verifies that both modules import from the venv and not from source.
The PR records exact SHA, Python version and wheel hash. Not compared with vendor
software, other Python versions or operating systems.

## Sources and decisions

Method defined by Wellkit: explicit-key Pearson correlation, column combination,
position/date selection and signed observation change are Wellkit's own explicit
series contract definitions; no vendor software or external standard is
attributed.
