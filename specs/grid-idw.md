# grid-idw

## Status and scope

Contract `grid-idw/v1`: inverse-distance interpolation of finite point samples at
the centers of a destination grid. The public mathematical algorithm of weighted
average with inverse distance power is explicitly defined, with synthetic data
and no new dependencies. It does not include reprojection, CRS resolution,
geodesic distances, surface fitting or physical inference of support.

Base: `1f1ff34f0507157eccc594bf9d37cd812e4d4897`. It covers exclusively
`TODO.md:34`, whose exact line is:

Quoted from TODO.md in the original Spanish.

```text
- [ ] Interpolación por distancia inversa (IDW), con reglas de vecindad y radio explícitas.
```

The item and all previous modules are kept unchanged. Other capabilities remain
open.

## Inputs

```python
from wellkit.spatial import IDW, GridGeometry, Sample, SampleSet, interpolate

source = SampleSet(
    samples=(Sample(x=0, y=0, value=0), Sample(x=2, y=0, value=2), Sample(x=0, y=2, value=2)),
    crs="LOCAL", coordinate_unit="m", value_unit="u",
)
destination = GridGeometry(x=(0.5,), y=(0.5,), crs="LOCAL", coordinate_unit="m")
result = interpolate(source, destination, IDW(power=2.0, max_neighbors=3, radius=None, min_neighbors=1))
```

The public API returns a `Grid` with the `SampleSet` `value_unit`.
The core validates the fixture format described below.

`source` has exactly `crs`, `coordinate_unit`, `value_unit` and `samples`. Labels
are non-empty strings without outer spaces. `samples` is a possibly empty list of
dictionaries with exactly `x`, `y`, `value`: finite Python `int` or `float`
numbers, without booleans. Samples with missing value are not accepted: they must
be explicitly omitted before calling the API. `null`, numeric strings, extra
fields and wrong types are errors. The API does not discard invalid samples.

`destination` is a complete grid with the same rules and validation as
[grid-subtract-aligned/v1](grid-subtract-aligned.md), reused without modifying
that module. It includes `shape: [ny,nx]`, regular increasing-center axes `x`, `y`,
the three labels and row-major `values`. `destination.values` is validated and
then replaced; it may be a list of `null`.

All coordinates must be **already resolved in the same Cartesian frame**, with X
and Y in homogeneous units. CRS and unit labels are compared literally; they are
not interpreted to validate the projection. The caller must guarantee that
precondition. The API does not convert longitude/latitude to metric distance nor
consider degrees as meters. Radius uses the same coordinate unit.

The output keeps exactly the destination metadata and geometry after the binary64
interpretation defined by the grid contract. Matching `value_unit` is also
required so as not to label results with another unit. Destination values do not
influence interpolation. Inputs are not modified and output lists are not shared
with them.

## Options and support

| Option | Rule |
| --- | --- |
| `power` | Strictly positive finite number, required in `IDW`. The core receives it as `exponent`. |
| `radius` | `None` (no limit) or finite number >= 0; **inclusive bound** `distance <= radius`. Zero admits only exact match. |
| `min_neighbors` | Strict integer >= 1; default 1. |
| `max_neighbors` | Strict integer >= `min_neighbors`, required by the public record. The kernel also takes `None` (no limit). |

Distances are Euclidean: `hypot(sample.x - x, sample.y - y)`, with finite
binary64 differences and result. All distances for each center are computed before
applying radius, exact match or minimum. An overflowed distance produces an error
even if that sample would fall outside the radius or an exact sample existed.

Duplicate sample coordinates are rejected globally with `duplicate_sample`, even
if values coincide or samples are outside the radius. Detection occurs after
converting all numbers to binary64; `0` and `-0.0` coincide. They are not
implicitly deduplicated or averaged.

For each center:

1. Filter distances by inclusive radius and sort by increasing
   `(distance, x, y)` over actual binary64 values. Thus ties prefer smaller X then
   smaller Y, regardless of input order. No tolerance is applied to radius, ties or
   matches.
2. If a zero-distance sample exists, return its value exactly. Exact match
   **prevails over the minimum neighbor count**, even if the minimum is greater
   than the total number of samples. Full preceding validation is still required.
3. Take up to `max_neighbors` samples from the sorted list, without widening the
   quota to include ties. If fewer than `min_neighbors` remain, return `null`.
4. Otherwise apply the normalized IDW average described below.

Only lack of support returns `null`. An empty list produces `null` at all centers.
No sample is fabricated and no error is replaced by absence. Support is defined
exclusively by radius and count, not by convex hull: with unlimited radius, all
finite samples are candidates even outside their hull. To limit scope a radius
must be supplied; physical validity outside the data is not claimed.

## Rules

For selected positive distances `d_i`, exponent `p > 0` and values `v_i`, the
real definition is:

```text
f = sum(v_i * d_i**(-p)) / sum(d_i**(-p))
```

Those direct powers are not computed, nor are differences squared. `hypot` is used
for distance and weights are normalized against `d_min`:

```text
w_i = exp(p * log(d_min / d_i))
```

Each weight is between 0 and 1 and at least one is exactly 1. If the binary64
ratio `d_min / d_i` underflows to zero, its logarithm is computed as
`log(d_min) - log(d_i)`; this preserves meaningful weights for small exponents. A
logarithmic product that overflows negative represents a negligible weight and
becomes zero through `exp(-inf)`; it is not a geometric error or absence. An
underflowed weight still counts as a neighbor of geometric support.

To avoid overflow in sums of large values, use `scale = max(abs(v_i))`,
compensated `math.fsum`, and:

```text
f = (fsum((v_i / scale) * w_i) / fsum(w_i)) * scale
```

If all values are zero, return zero. The sum of weights is positive. The result
must be finite or the whole operation is rejected. It is a binary64 policy, not a
promise of exact real arithmetic: very small terms may round or underflow; extreme
cancellation may lose relative precision. It does not change support or introduce
`null`. The sign of zero is not part of the contract. IDW does not in general
reproduce an affine plane; acceptance uses a plane in a symmetric hand-computable
configuration, where its central value is known.

## Rejections

1. Validate `source` structure and labels; then structure, types and finiteness of
   each sample in input order (`x`, `y`, `value`). Then detect duplicates.
2. Fully validate `destination` with the existing validator, with its order,
   internal regularity tolerances and intact codes.
3. Validate type and finiteness of `exponent`, then `radius` if present; then
   positivity and count constraints. Booleans are not valid numbers or integers.
4. Compare labels in order `crs`, `coordinate_unit`, `value_unit`.
5. Evaluate centers row-major, smaller Y first. An error rejects the whole
   operation, without partial output.

| Code | Condition |
| --- | --- |
| `invalid_samples` | Invalid structure, labels or types in source/samples. |
| `duplicate_sample` | Two samples coincide in binary64 coordinates. |
| `invalid_grid` | Invalid destination under the grid contract. |
| `invalid_options` | Non-integer count, or an option outside its range or relation. |
| `invalid_number` | Input or option that is not a number, including booleans, or is non-finite or outside binary64 range. |
| `crs_mismatch` | Different CRS labels. |
| `coordinate_unit_mismatch` | Different coordinate-unit labels. |
| `value_unit_mismatch` | Different value-unit labels. |
| `numeric_range` | Non-finite internal geometry, distance or result with finite inputs. |

All rejections use the existing `GridError(ValueError)` class and its stable `code`
attribute. Labels are not normalized nor are invalid data hidden by neighbor
filters.

## Synthetic cases and acceptance

[Fixture](cases/grid-idw.json): `contract`, `operation`, list `cases` with `id`,
`input: {source, destination, options}` and `expected: {grid: ...}` or
`{error: ...}`. The 20 cases have independent expectations: symmetric plane, two
points with powers 1 and 2 (40/3 and 12), rectangular constant, inclusive radius,
exclusion, minimum/quota, empty, exact, X/Y ties, duplicates, non-finite values,
overflowed distance, large values and cancellation.

The strict JSON reader rejects `NaN`/`Infinity`; the legal JSON number `1e309`
checks `invalid_number`. The test runs the public entry point and compares
metadata, lists, `null` and zeros exactly; other values must be finite with
relative error <= `1e-12`, without absolute floor. Additional regressions verify
all permutations of ties, radius by one ULP, exact sample, metadata, non-mutation,
types, error order, 1e-200/1e200 magnitudes and extreme exponents. An independent
80-digit `Decimal` calculation checks the relative weight between distances
`5e-324` and `1e308` for exponent 0.001, whose direct ratio underflows.

Distribution verification: build a wheel without new dependencies, install in a
clean venv and run `python -I -m unittest discover -s tests -v` from outside the
checkout with copies of tests and fixtures. Check that import comes from that
venv's `site-packages`. Exact SHA and results are recorded in the PR. This
verifies the synthetic contract and distributed API; real data, validity of
supplied projections and physical support precision remain unverified.

## Public contract and evidence

This function is stable and is registered in `wellkit.call`; its records travel as JSON.
Coordinates are planar and already projected, and labels are compared literally.

`spatial.interpolate` with `IDW`. Published case: Freie Universitaet Berlin, SOGA-R,
[Inverse Distance Weighting](https://userpage.fu-berlin.de/soga/soga-r/300/30000_Multivariate_approaches/30900_geostatistics/30930_Inverse_Distance_Weighting.html)
(web page, CC BY-SA 4.0; only its numbers are used). Five samples, power 2, printed
estimate 5.952. No original journal description of IDW was opened.

The public record requires `max_neighbors`, the number of nearest samples used;
there is no default. Pass the sample count to use all of them. `None` is rejected
with `invalid_options`.

IDW is a weighted mean, so it never leaves the range of the neighbor values and does
not reproduce a plane. Measured with 60 samples on a 0 to 100 m square, power 2 and 8
neighbors, largest error inside the samples: plane 0.73 m (surface range about 30 m),
bilinear 1.48 m, smooth 0.40 m. Between 15 and 30 m outside the square: 5.5, 45.8 and
5.4 m. Centers outside the samples' convex hull are extrapolated without a mark; limit
them with `radius` or `mask_centers`. No uncertainty is returned.
