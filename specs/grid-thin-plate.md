# grid-thin-plate

## Status and scope

Small local exact interpolation core with radial function `phi(r) = r² log(r)`,
affine term and side conditions, identified by its mathematics. Contract
`grid-thin-plate/v1`, without new dependencies. It accepts up to 256 source
samples and solves systems of 3 to 12 neighbors per destination center. It does
not offer smoothing, global fitting of arbitrary size, projection resolution or
a universal precision guarantee: it rejects geometries and evaluations that fail
the explicit numerical controls of this contract.

Base `06d9e8947ddde59f2926d9584ce3f65fa37f2c54`. It covers only `TODO.md:35`,
kept without editing:

Quoted from TODO.md in the original Spanish.

```text
- [ ] Interpolación por spline de placa delgada, con política de selección de vecinos explícita.
```

Previous modules, shared files and other capabilities are kept unchanged. No
parity with external tools is claimed.

## Independent mathematical derivation

Let distinct points be `p_i=(x_i,y_i)`, values `v_i`, and `phi(0)=0`, the
continuous extension of `r² log(r)`. We seek:

```text
f(q) = sum(w_i * phi(||q-p_i||)) + a0 + ax*qx + ay*qy
sum(w_i) = sum(w_i*x_i) = sum(w_i*y_i) = 0
```

Imposing `f(p_j)=v_j` and the three side conditions directly produces the block
system:

```text
[ K  P ] [ w ] = [ v ]
[ Pᵀ 0 ] [ a ]   [ 0 ]
K_ij = phi(||p_i-p_j||), P_i = [1, x_i, y_i]
```

This derivation defines the algorithm, without copying implementations or
external data. If values are affine, `w=0` and the affine term satisfies the whole
system; for an accepted system with a unique solution it reproduces that plane.
At least three non-collinear points are necessary for P to have rank 3. Inversion
and its controls reject singular or practically degenerate systems; the neighbor
quota is not automatically widened to repair a bad geometry.

Translating coordinates preserves distances and affine space. A uniform positive
scale `s` satisfies `phi(s*r)=s²*phi(r)+s²*log(s)*r²`. By the side conditions,
`sum(w_i*||q-p_i||²)=sum(w_i*||p_i||²)` is constant in q; the extra term can be
absorbed into the constant term. Therefore a single uniform spatial scale can be
used for normalization without changing the exact interpolant. Independent X/Y
scales are not used.

### Closed non-affine reference

For points `(0,0),(1,0),(0,1),(1,1)` and values `(0,0,0,1)`, side conditions force
`w=c*(1,-1,-1,1)`. K entries between opposite vertices are `log(2)` and unit
distances have zero kernel. The four equations give `c=1/(4 log(2))` and
`a=(-1/4,1/2,1/2)`. At `(1/4,1/4)` the affine term is zero and:

```text
f = ((1/8)*log(1/8) - (5/4)*log(5/8) + (9/8)*log(9/8)) / (8*log(2))
  = 0.0829694385016748  (redondeado a binary64)
```

At the center the value is 1/4. The reference is computed with 80-digit `Decimal`
using this formula, without assembling or solving the matrix under test.

## Inputs

```python
from wellkit.spatial import ThinPlate, GridGeometry, Sample, SampleSet, interpolate

source = SampleSet(
    samples=(Sample(x=0, y=0, value=0), Sample(x=2, y=0, value=2), Sample(x=0, y=2, value=2)),
    crs="LOCAL", coordinate_unit="m", value_unit="u",
)
destination = GridGeometry(x=(0.5,), y=(0.5,), crs="LOCAL", coordinate_unit="m")
result = interpolate(source, destination, ThinPlate(max_neighbors=12, radius=None))
```

The public API returns a `Grid` with the `SampleSet` `value_unit`.
The core validates the fixture format described below.

`source` has exactly `samples`, `crs`, `coordinate_unit`, `value_unit`. Labels are
non-empty strings without outer spaces. `samples` is a list of up to 256
dictionaries with exactly `x`, `y`, `value`. Each quantity must be a finite Python
`int` or `float` number interpreted as binary64; it accepts no booleans, numeric
strings or `None`. An absent sample must be explicitly omitted before calling;
zero and `-99999` are valid values. An empty list is valid. Types and finiteness of
all samples are checked before detecting duplicates.

Two samples whose binary64 coordinates coincide are rejected with
`duplicate_sample`, even with the same value, outside the radius or next to an
exact center. `0` and `-0.0` coincide. Duplicates are not implicitly averaged or
discarded.

`destination` is a complete grid conforming to
[grid-subtract-aligned/v1](grid-subtract-aligned.md), validated by the existing
module without modifying it. Its values are validated and then replaced; a list
of `null` is allowed. Its centers must follow the inherited growth and internal
regularity rules. CRS and both unit labels must match the source literally;
equivalences are not inferred. The output keeps exactly destination geometry and
metadata after the binary64 conversion specified in the inherited contract. Output
lists are new and inputs are not modified.

Coordinates must be **already projected in the same Cartesian frame**, with X and
Y in homogeneous units; this is a caller precondition. The API does not interpret
CRS identifiers or convert longitude/latitude to metric distance. Radius is in the
coordinate unit.

## Neighbors, absence and exact sample

- `radius`: `None` for unlimited or finite number >= 0. The bound is **inclusive**,
  `distance <= radius`; zero admits only exact matches.
- `max_neighbors`: strict integer between 3 and 12, required by the public record
  (kernel default 12). It does not accept
  booleans.
- Compute all distances with `hypot(sample.x-x, sample.y-y)` for each center,
  before filtering or returning an exact sample. If a distance overflows, the whole
  operation is rejected, even if it would fall outside the radius.
- Filter by radius and sort by increasing `(distance, x, y)`. Ties choose smaller X
  then smaller Y, regardless of input order. No tolerance is applied to radius or
  exact coordinates.
- If there is an exact sample (zero distance), return its value without solving a
  system, even if there are fewer than three samples or the others are collinear.
  Full preceding validation is still required.
- If there is no match, truncate to `max_neighbors`. Fewer than three neighbors
  produces `null`; three or more require a reliable non-collinear system.
  Collinearity or ill-conditioning is an error, never `null`.

Support is defined by radius and count; no convex hull is computed. An unlimited
radius allows evaluation outside it, subject to numeric controls; physical support
is not promised and the result is not limited to the source value range. Local
selection may change between centers and does not guarantee continuity between
different neighborhoods. No value is invented when neighbors are missing and no
numeric failure is replaced by absence.

## Normalization, resolution and controls

For selected neighbors, take `ox=min(x_i)`, `oy=min(y_i)` and
`s=max(max(x_i)-ox,max(y_i)-oy)`. Extents and s must be finite and s positive.
Normalize points and query as `((x-ox)/s,(y-oy)/s)`. Normalize values with
`t=max(abs(v_i))`, or 1 if all are zero. The system has maximum order 15; the
right-hand side contains `v_i/t` and three zeros.

Solve with Gauss-Jordan elimination and partial pivoting by maximum absolute value
of the active column; on ties, first remaining row. Solve the right-hand side and
identity matrix simultaneously to obtain the solution and an explicit inverse. It
is a bounded choice for small matrices, not a recommendation of explicit inversion
for large systems.

Contractual controls, all on the normalized system A:

1. An exactly zero pivot produces `singular_system`.
2. A non-zero pivot of magnitude <= `1e-14 * ||A||∞` produces `unreliable_system`.
3. Reject if `||A||∞ * ||A⁻¹||∞ > 1e8`.
4. Reject if `||A*A⁻¹-I||∞ > 1e-9`.
5. Reject if `||A*c-b||∞ > 1e-12*(||A||∞*||c||∞ + ||b||∞)`.
6. Evaluate radial and affine terms with `math.fsum`. If the sum of term magnitudes
   exceeds `1e8 * max(1,abs(normalized_value))`, reject for dominant cancellation.
7. Rescale the value by t. Any non-finite arithmetic in geometry, kernel, resolution
   or result produces `numeric_range`.

For matrices, infinity norm is the maximum sum of absolute values per row; for
vectors, the maximum absolute value. The thresholds are an explicit conservative
numerical policy, not a proof of forward precision for all possible data. Precision
also depends on geometry, values and query. Binary64 rounding or underflow may lose
small terms; relative error is not guaranteed near cancellations or zero. Some
mathematically invertible systems are rejected for being outside numerical scope.
Even constant-zero data must pass geometric and resolution controls when the query
is not exact.

## Rejections

Validate complete source (structure/labels, samples in X/Y/value order,
duplicates), complete destination with the previous validator, radius type and
finiteness, radius and quota ranges, then CRS/coordinate-unit/value-unit
compatibility. Evaluate centers row-major. Any rejection invalidates the whole
operation, without partial output.

| Code | Condition |
| --- | --- |
| `invalid_samples` | Invalid structure, labels, types or 256-sample limit. |
| `duplicate_sample` | Coincident source coordinates after binary64 conversion. |
| `invalid_grid` | Invalid destination under the inherited contract. |
| `invalid_options` | Negative radius, or a quota that is not an integer in the admitted range. |
| `invalid_number` | Input or option that is not a number, including booleans, or is non-finite or outside binary64 range. |
| `crs_mismatch`, `coordinate_unit_mismatch`, `value_unit_mismatch` | First incompatible label in that order. |
| `singular_system` | Zero pivot or zero spatial extent. |
| `unreliable_system` | Pivot, conditioning, residual or cancellation failure. |
| `numeric_range` | Overflow or non-finite internal arithmetic. |

Errors use the previous `GridError(ValueError)` class with stable `code` attribute.
The public entry point is `wellkit.spatial.interpolate` with `ThinPlate`.

## Synthetic cases and acceptance

[Synthetic fixture](cases/grid-thin-plate.json): `contract`, `operation`, list
`cases` with `id`, `input: {source,destination,options}` and `expected: {grid: ...}`
or `{error: ...}`. Its 16 cases cover plane, three points, non-affine reference,
zero, isolated exact sample, absence, inclusive radius, ties with quota,
collinearity, near collinearity, duplicates, non-finite values and overflow. The
strict reader rejects non-standard JSON tokens; a legal number `1e309` checks
non-finite input rejection.

Tests run the public entry point of the installed package. They compare all
metadata, list ownership and absence of mutation; fixture `null` and zeros are
compared exactly and non-zero values with relative error <= `1e-10`, without
absolute floor. Additional tests verify Decimal reference, translations and
uniform 1e-100/1e100 scales, overdetermined plane and with 12 neighbors,
1e-300/1e300 values, all permutations of ties, radius by one ULP, duplicates with
zero sign, types, source limit, precedence, near-collinear conditioning rejection
and dominant-cancellation evaluation. Real geometries and supplied projections
are not tested.

Build a wheel, install without dependencies in a new virtual environment and run
the full suite with `python -I -m unittest discover -s tests -v` from a directory
outside the checkout containing copies of tests and fixtures. Confirm import from
`site-packages`; exact SHA, wheel hash and result are recorded in the PR. No
unbounded global API or robustness outside documented controls is claimed.

## Public contract and evidence

This function is stable and is registered in `wellkit.call`; its records travel as JSON.
Coordinates are planar and already projected, and labels are compared literally.

`spatial.interpolate` with `ThinPlate`. Source: F. L. Bookstein, "Principal Warps",
IEEE PAMI 11(6), 1989, pp. 567-585, read from an
[archived copy](https://web.archive.org/web/2020id_/http://members.cbio.mines-paristech.fr/~jvert/svn/bibli/local/Bookstein1989Principal.pdf).
The four-landmark example on pp. 571-572 prints weights (-0.0902, 0.0902, -0.0902,
0.0902) and affine coefficients (0, 0, 1). Expected values are evaluated from those
printed coefficients, within the rounding of the weights. Bookstein writes
U = r^2 ln r^2; the kernel r^2 ln r differs by a factor that the weights absorb.

The public record requires `max_neighbors`, from 3 to 12; there is no default. The
method has no minimum-neighbor option, and passing one is refused.

Measured with 60 samples on a 0 to 100 m square and 12 neighbors, largest error inside
the samples: plane below 1e-9 m, bilinear 0.072 m, smooth 0.045 m. Between 15 and 30 m
outside the square: plane below 1e-9 m, bilinear 10.4 m, smooth 5.4 m. Centers outside
the samples' convex hull are extrapolated without a mark; limit them with `radius` or
`mask_centers`. No uncertainty is returned.
