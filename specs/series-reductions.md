# Explicit reductions of a series

## Scope and traceability

Autonomous specification, standard-library Python >=3.11, without vendor data or
code and without new dependencies. It completes the following TODO.md items at
base `a5a886e8363ad74e67a4edd9e935a30c05f994af`, without modifying TODO, index,
README, build configuration or CI:

- Line 67: `Moving sum and mean over explicit windows.`
- Line 68: `Period reductions: sum, mean, extremes and first/last value.`
- Line 69: `Cumulative reductions and explicit accumulator reset.`
- Line 70: `Dispersion measures over series: variance, standard deviation and absolute deviation.`

All four are complete within the described contract; none is partial.
It does not implement other series items, nor parity with third-party software.

## Input and public API

```python
from wellkit._kernels.series.reductions import (
    reduce_values, moving_reduce, reduce_periods, cumulative_reduce,
)

options = dict(operation="sum", min_points=1, null_policy="omit")
assert moving_reduce([0, None, 4, -2], windows=[(0, 2), (1, 4)], **options) == (0, 2)
assert cumulative_reduce([0, None, 4, -2], reset_before=[3], **options) == (0, 0, 4, -2)
assert reduce_values([0, 2, 4], operation="variance", min_points=2,
                     null_policy="omit", normalization="sample", center="mean") == 4
```

Each call represents **one series**, one magnitude and comparable unit, resolved
by the caller. It receives no identities and combines no columns, wells or series.
It does not check dimensions. Sum, mean, extremes, first/last value and deviations
keep the unit; variance uses its square. It does not weight by duration or
exposure. Finite iterables are consumed once without mutating them; outputs are
materialized.

Values: exact Python int/float (not bool or subclasses), finite and within float
input range, or `None`. Negatives and measured zero are admitted; NaN, infinities,
strings and out-of-range integers are rejected. Integers are kept exactly for
calculation; they are not rounded to float first. Null is represented only by
None (`null` in JSON). There is no coercion, interpolation or filling.

All functions require explicit `operation`, `min_points` and `null_policy`:

- `min_points`: positive integer, excluding bool; counts only non-null values.
- `null_policy="omit"`: omits None inside the selected set.
- `null_policy="propagate"`: any None in the set produces None.

If it does not reach the minimum, it returns None. Even empty/all-null sum returns
None, never artificial zero. It validates values of the entire input, even outside
requested windows or in insufficient sets. An invalid input fails without partial
results. It does not include percentage coverage diagnostics.

## Operations and formulas

`reduce_values(values, *, operation, min_points, null_policy,
normalization=None, center=None)` returns float or None. Basic operations are
`sum`, `mean`, `min`, `max`, `first`, `last`. First/last select the first/last
**non-null value** under omit; propagate follows the preceding rule.
It does not sort values to decide first/last. All occurrences weigh the same.

Dispersion operations are also available in periods and cumulatives:

| operation | required normalization | required center | Formula |
| --- | --- | --- | --- |
| variance | population or sample | mean | Σ(x−μ)² / n or Σ(x−μ)² / (n−1) |
| stddev | population or sample | mean | square root of preceding variance |
| absolute_deviation | population | mean or median | Σ\|x−c\| / n |

μ=Σx/n. `median` sorts only to compute the center; for even n it takes the mean
of the two central values. Absolute deviation is the **mean** of absolute
distances to the declared center, not median of distances (MAD).
No sample correction is admitted for that operation. Sample requires at least two
valid values, besides min_points; it returns None with one. Population of one
value and a sufficiently large constant sample have valid zero dispersion.
Dispersion parameters must be omitted (None) in basic operations; incompatible
parameters are not ignored.

## Windows, calendar and resets

`moving_reduce(values, *, windows, operation, min_points, null_policy)` admits
only sum and mean. `windows` contains pairs of integer indices `[start, stop)`,
0 ≤ start ≤ stop ≤ length. **Both** limits must be non-decreasing across windows.
It admits overlap, repetition and empty windows. Each window produces exactly one
output, in supplied order. It adds no initial windows, does not compress null
positions and does not turn gaps into observations. The caller builds the windows;
no length or calendar is inferred.

`reduce_periods(observations, *, periods, operation, min_points, null_policy,
normalization=None, center=None)` receives `(datetime.date, value)` pairs and
`wellkit._kernels.series.calendar.Period` objects. It reuses `group_observations`
to validate and group ordered, disjoint half-open periods `[start, stop)`. All
observations must be covered: it rejects gaps containing observations and the
final stop date. It requires non-decreasing dates before grouping; it accepts no
datetime or strings. Repeated dates represent distinct explicit observations and
keep order and weight. It does not deduplicate. Returns a tuple of immutable
`PeriodReduction(period, count, value)` dataclasses; count counts non-null, even
if propagate prevents the result. It keeps empty periods with count=0,
value=None. It creates no intermediate days. Without periods or rows it returns ().

`cumulative_reduce(values, *, reset_before, operation, min_points, null_policy,
normalization=None, center=None)` returns a tuple with one output per row.
Output i reduces from the last reset to i inclusive. `reset_before` contains valid
strictly increasing integer indices; [] declares no resets. The reset is applied
**before** incorporating that row, which starts the new segment. Redundant index 0
is admitted; duplicates, bool, negative or out-of-input indices are rejected.
None does not reset; with propagate it contaminates only until the next explicit
reset. It does not reset on reaching min_points, date change, sign, null or zero.
Empty input and resets return ().

## Precision, errors and limits

Calculations use standard-library Fraction to preserve the exact value of each
supplied int or binary float: sums with cancellation and small differences over
large centers do not suffer floating subtraction of squares. The final result is
rounded to float. For stddev, a decimal root with 80 digits before float conversion
avoids requiring variance to be a finite float. Normal rounding/underflow are
allowed; correct rounding is not guaranteed in all root edge cases. An output
outside finite float range fails with SeriesError `result_out_of_range`, without
saturating or returning infinity.

The implementation prioritizes clarity and exactness over performance: it
materializes inputs and recomputes each window/prefix. Cumulatives may require
quadratic work and expensive rational arithmetic; it is not a streaming API or
for massive volumes. There is no global state or shared accumulator between calls.

SeriesError with stable text: `invalid_operation`, `invalid_min_points`,
`invalid_null_policy`, `dispersion_convention_required`,
`unexpected_dispersion_convention`, `invalid_value`, `result_out_of_range`,
`invalid_moving_operation`, `invalid_window`, `unordered_windows`,
`invalid_reset_indices`, `date_required`, `unordered_observations`, and the errors
documented by calendar when validating periods/coverage. Options are validated
before values; windows and resets after values. Broken iterables, malformed/non-
unpackable rows and missing parameters keep the corresponding Python error. Result
constructors are containers, without additional validation for manual
construction.

## Reproducible evidence

[cases/series-reductions.json](cases/series-reductions.json) is a portable,
synthetic and independent JSON fixture with constant expectations. For example,
[0,null,4] has sum 4 and mean 2; [0,2,4] has μ=2, sum of squares 8,
population variance 8/3 and sample variance 4. [0,0,9] has absolute deviation 4
around mean 3, and 3 around median 0. It does not generate expectations from the
implementation. Tests consume only the public API and verify order, extremes,
count, limits, errors, calendars and resets.

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
git diff --check
python -m pip wheel --no-deps --no-build-isolation --wheel-dir /tmp/series-wheel .
```

The PR records exact SHA and installed wheel test in a clean venv,
`python -I` from outside the checkout with portable copy of tests and fixture.
Vendor software, other Python versions or operating systems are not verified.

## Sources and decisions

Method defined by Wellkit: explicit window, period and cumulative reduction
semantics, dispersion conventions and rational accumulation are Wellkit's own
explicit series contract definitions; no vendor software or external standard is
attributed.
