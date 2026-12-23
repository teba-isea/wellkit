# grid-subtract-aligned

## Status and scope

Implemented v1 contract for cell-by-cell subtraction `a - b` of two aligned
regular rectangular grids. Independent Python API, no new dependencies;
acceptance with fully synthetic cases. No parity with third-party software is
claimed.

There is no reprojection, resampling, unit conversion, clipping, extent union or
automatic alignment.

## Inputs

Each case in the [JSON](cases/grid-subtract-aligned.json) has `id`, `description`,
`input: {a, b}` and `expected`. Both grids have exactly these fields:

| Field | Contract |
| --- | --- |
| `shape` | `[ny, nx]`, two strictly positive integers; booleans are not valid integers. |
| `x` | `nx` column-center coordinates, finite numbers, strictly increasing. |
| `y` | `ny` row-center coordinates, finite numbers, strictly increasing. The first row has the smallest Y. |
| `crs` | Explicit CRS identifier, non-empty string without outer spaces; literal comparison. |
| `coordinate_unit` | Unit of both coordinates, non-empty string without outer spaces. |
| `value_unit` | Value unit, non-empty string without outer spaces. |
| `values` | Vector of `nx * ny` finite numbers or `null`, row-major: index `row * nx + column`. |

All numeric quantities are interpreted as IEEE 754 binary64. Booleans, numeric
strings and values outside their finite range are rejected. Strict JSON does not
admit `NaN` or `Infinity` tokens; an adapter receiving them in memory must reject
them equally. There are no numeric sentinels for absence: only `null`. `0` and
`-99999` are valid data.

For each axis with at least two centers, the first step `axis[1] - axis[0]` must be
finite. With three or more centers the endpoint step is
`s = (axis[-1] - axis[0]) / (n - 1)` and each center is compared with
`e = axis[0] + i * s`. The endpoint interval, product and sum must be finite.
The internal absolute tolerance is:

```text
t = min(s / 4, max(1e-12 * s,
                  2 * max(ulp(axis[0]), ulp(axis[-1]), ulp(e))))
abs(axis[i] - e) <= t
```

`ulp` is the binary64 separation given by `math.ulp`. The endpoint step avoids
accumulating first-step error; the two-ULP term admits coordinate rounding with a
large origin, and the quarter-step limit avoids absorbing large deviations from
the cell. It is an explicit numeric policy, not a physical precision inference.
An irregularity within this threshold is indistinguishable under this contract.
For example, `[500000, 500000.1, 500000.2]` is regular; shifting only its middle
center by `1e-5` is rejected. A single-center axis is valid and needs no step.

This tolerance only checks internal regularity: **across grids the binary64
coordinates must be exactly equal**, even with a one-ULP shift. Equivalences
between CRS or unit identifiers are not deduced.

## Rules

1. Validate shape, fields and types of `a`, then `b`: `invalid_grid` on a missing
   or extra field, wrong length, non-increasing or irregular axis, empty unit or
   invalid container or label type. Reject a coordinate or value that is not a
   finite number, including booleans, strings and a null coordinate, with
   `invalid_number`.
   Finiteness is checked before using a number in arithmetic or geometric
   comparison.
2. Compare, in this order, `shape`, `crs`, `coordinate_unit`, `value_unit`, `x`,
   `y`; reject the first incompatibility with the code in the following table.
   Do not apply geometric tolerance between operands.
3. For each position, if either operand is `null`, the output is `null`. Otherwise
   subtract `a.values[i] - b.values[i]`. If a result is not finite, reject the whole
   operation with `numeric_range`. Never hide a non-finite result through
   `null` nor return partial output.

All inputs are validated before propagating `null`: a non-finite datum is rejected
even if its pair is absent. Output zero is compared as zero, without distinguishing
IEEE 754 sign. Operands are not modified.

## Outputs

A successful case result is `expected: {grid: ...}`: it keeps exactly `shape`, `x`,
`y`, `crs`, `coordinate_unit` and `value_unit` of `a`, with the difference vector.
A rejection result is `expected: {error: "CODE"}` and has no grid.

| Code | Condition |
| --- | --- |
| `invalid_grid` | Invalid structure, types, axes or metadata. |
| `invalid_number` | Value or coordinate that is not a finite number in binary64, including booleans. |
| `shape_mismatch` | Different dimensions. |
| `crs_mismatch` | Different CRS strings. |
| `coordinate_unit_mismatch` | Different coordinate units. |
| `value_unit_mismatch` | Different value units. |
| `x_mismatch` | Different X centers. |
| `y_mismatch` | Different Y centers. |
| `numeric_range` | Subtraction overflow or internal non-finite geometric calculation with finite inputs. |

Original rejection cases isolate a single condition. Within each grid, check:
fields; shape; X, Y and value lengths; CRS, coordinate-unit and value-unit
metadata; types and finiteness of all numbers in X, Y and values; X geometry then
Y geometry. Validation of `a` finishes before starting `b`. Cross-grid
incompatibilities are checked only after validating both.

## Synthetic cases and acceptance

The JSON file uses `contract: "grid-subtract-aligned/v1"`, `operation: "subtract"`
and a `cases` list; it is not a production interchange format. Each pair is
complete and independent, without files, seeds or external services. CRS and
units are explicit labels in these synthetic data; no transformations are used.

The rectangular case has three columns and two rows (`shape: [2, 3]`):
`[7, null, -99999, 0, null, 0] - [2, 3, 0, -2, 1, null]` produces
`[5, null, -99999, 2, null, null]`. Other cases cover small positive and negative
differences, cancellation, zero, one cell, total absence, incompatible geometry
even by a small shift, and overflows.

The acceptance test loads the JSON with a strict reader, runs the public
subtraction entry point for each `input` and compares the code or the complete
grid. The 37 original cases are kept and three precision regressions are added.
Metadata, zeros and `null` are compared exactly. For non-zero expected values,
require `abs(actual - expected) <= 1e-12 * abs(expected)` and finiteness; do not
use an absolute floor that turns small differences into zero. Expected values are
file constants, not results recomputed by the implementation under test.

## Public API and execution

```python
from wellkit._kernels.grid.subtract_aligned import GridError, subtract_aligned

try:
    result = subtract_aligned(a, b)  # grid dictionary, new lists
except GridError as exc:
    print(exc.code)  # stable rejection code; subclass of ValueError
```

`a` and `b` are dictionaries with lists for `shape`, `x`, `y` and `values`, and
Python `int` or `float` numbers (without booleans). The API converts coordinates
and values to binary64 before operating. It never modifies or shares lists with
inputs; rejection returns no partial output. It offers no file adapter or
automatic JSON loading. To load a case, use
`json.loads(text, parse_constant=reject_constant)`, where
`reject_constant(token)` raises `ValueError`: this rejects non-standard `NaN`,
`Infinity` and `-Infinity` tokens, while a valid JSON number `1e309` arrives as
infinity to validation and produces `invalid_number`. `null` arrives as `None`
and keeps its absence meaning.

Tests: `python -m unittest discover -s tests -v` with the package installed.
`tests/test_grid_subtract_aligned.py` runs all cases through the public API and
also tests precedence, non-mutation, invalid types, non-finite values in memory,
exact X/Y equality by one ULP and regularity of both axes. Acceptance does not
verify reprojection, resampling, semantic metadata equivalence or real data.

## Sources and decisions

Contract and data fully synthetic derived from the rules of this task. No external
sources used and no vendor code, data or dependency. Raw-major vector, explicit
centers, exact geometric comparison, absence with `null`, bounded internal
tolerance and total rejection are defined here for an independent implementation.

## Public contract and evidence

This function is stable and is registered in `wellkit.call`; its records travel as JSON.
Coordinates are planar and already projected, and labels are compared literally.

`spatial.subtract`. Method defined by Wellkit: cellwise difference. Case worked by
hand: 1530 - 1510 = 20 and a missing operand stays missing. The result is in the
common `value_unit`. Error is the binary64 rounding of one subtraction.
