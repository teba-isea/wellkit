# Interpolation, steps and integration on explicit XY support

## Scope and traceability

Autonomous standard-library Python >=3.11 contract; synthetic cases, without
vendor code/data or assumptions from previous evaluators. It completes these
TODO.md items at base `3db70f63e0529fc2007f1968c4d06d0952367fa4`:

- L75: `Series interpolation with explicit XY pairs.`
- L76: `Evaluation of stepped series.`
- L77: `Area integration under a series.`

All three are complete within the described scope, without pending parts.
It only adds interpolation.py, tests, spec and fixture of its own. It changes no
other series, calendar, TODO, indices, dependencies or infrastructure. It offers
no parity with third-party software and does not interpret legacy formats.

## Common domain, units and order

`points` is a finite non-empty iterable of `(x, y)` pairs of **one series**.
x is an exact Python int/float (not bool or subclasses), finite and within float
range. y has the same numeric domain or None. Rejects NaN, infinities, strings,
dates, arbitrary objects and integers outside finite float range. Null is only
expressed as None (`null` in JSON); zero, negatives and −0.0 are measured values.
There is no coercion, series selection or identity mixing.

x values must be **strictly increasing** in supplied order. Any duplicate, even
0 and 0.0 or a null y, and any inversion is rejected. It does not sort or
deduplicate. A single observation defines a one-point domain; it does not allow
interpolating segments or area of positive width. Empty input is invalid.
All points are validated, even outside the selected interval/query.
It does not mutate inputs, consumes each iterable once and returns materialized
outputs.

The caller declares numeric axes and compatible units before invoking the API.
It does no dimensional analysis or date-to-time conversion. x and queries/start/
stop share a unit; y and evaluated values share another. The integral has unit
**x unit × y unit**. For example, days and m³/day produce m³. It does not remove
gaps or replace duration with ordinal indices. If a gap must prevent support, the
caller must declare it with a null node; two consecutive finite nodes declare the
segment between them, whatever their distance.

## Models and support

`method` is required in both functions:

| method | Segment interior (x[i], x[i+1]) | Required support |
| --- | --- | --- |
| linear | (1−w)y[i] + w y[i+1], w=(q−x[i])/(x[i+1]−x[i]) | Both y non-null |
| previous | y[i], left node value | Only y[i] non-null |
| next | y[i+1], right node value | Only y[i+1] non-null |

At any **exact node**, all three models return their own y, including None,
without taking a neighbor value. It uses no tolerance, axis rounding or
approximate search: 1.0 matches 1, but a distinct neighboring float does not.
Integers are preserved exactly, including consecutive x above 2**53.
Float queries are interpreted with their supplied binary value, not their ideal
decimal representation.

`previous` carries the value to the right: it is right-continuous at interior
nodes with finite values. `next` carries to the left and is left-continuous. In
both cases the exact-node rule applies at domain endpoints. The difference at an
isolated node does not alter the area. A null node is not removed to join finite
nodes on its sides. With linear it invalidates both adjacent segments; with
previous only the one leaving to the right, and with next only the one arriving
from the left. They are distinct supports by contract, not automatic filling.

## Public evaluation

```python
from wellkit._kernels.series.interpolation import evaluate
points = [(0, -2), (2, 2), (5, 2)]
assert evaluate(points, queries=[0, 1, 2, 6], method="linear",
                outside="null", missing="raise") == (-2, 0, 2, None)
assert evaluate(points, queries=[1, 2], method="previous",
                outside="raise", missing="raise") == (-2, 2)
assert evaluate(points, queries=[1, 2], method="next",
                outside="raise", missing="raise") == (2, 2)
```

`evaluate(points, *, queries, method, outside, missing)` returns a tuple of
float/None with one output per query, in requested order and retaining
repetitions. Queries may arrive unordered and be negative if within the domain;
they must satisfy the numeric domain of x and not be None.

- `outside="raise"`: query outside [x[0], x[-1]] fails.
- `outside="null"`: outside query returns None, without extrapolating or
  saturating to the endpoint. This policy applies independently of missing.
- `missing="raise"`: exact null node or interior without support fails.
- `missing="null"`: missing support returns None, without bridging or filling.

Empty queries return (), after validating options and the whole series.
A valid exact query does not require neighbors to have support. With a single
observation, only its x belongs to the domain.

## Public integration and explicit coverage

```python
from wellkit._kernels.series.interpolation import integrate
r = integrate([(0, 0), (1, 2), (2, None), (3, 4), (4, 0)],
              start=0, stop=4, method="linear", missing="omit")
assert (r.area, r.complete) == (3, False)
assert r.supported_segments == (0, 3)
assert r.missing_segments == (1, 2)
```

`integrate(points, *, start, stop, method, missing)` integrates the explicit
interval [start, stop]. Both limits must be valid numbers and **inside the
domain**; it rejects any exterior part, even with missing=omit. It does not clip
to the domain or extrapolate. It requires start ≤ stop; it rejects reverse
direction instead of implicitly flipping sign. Area is algebraic/signed in y,
not geometric area of |y|. Negative contributions may cancel positive ones.

For each segment i, it takes its positive-width intersection [a,b] with the
requested interval. Linear evaluates its endpoints with the same interpolant and
applies the **trapezoid** (b−a)*(f(a)+f(b))/2. It is the exact integral of the
piecewise linear model, not adaptive quadrature of an unknown function.
Previous/next apply **rectangles** of width b−a and left/right height of the
original segment, respectively. Partial limits do not change step direction.
It does not integrate using only the evaluate query list.

Returns `AreaResult(area, complete, supported_segments, missing_segments)`, immutable
dataclass. `area` is float or None; `complete` indicates no positive-width
intersections are missing. The tuples contain indices i of the original left node,
in increasing order. The portion of that segment included in the calculation is
[max(start,x[i]), min(stop,x[i+1])]. It does not merge or renumber segments when
omitting them.

Required missing-segment policies:

| missing | At least one positive-width portion is missing |
| --- | --- |
| raise | SeriesError missing_support, without returning partial area |
| propagate | area=None and complete=False; keeps diagnostics of all segments |
| omit | Sums only supported portions; complete=False and explicit diagnostics |

With omit, if **no** positive portion has support, area=None: it never returns a
zero simulating measurement. If known support has y=0, its zero area is indeed
valid and its index is recorded. If no portions are missing, all three policies
give the same complete area. It does not redistribute missing width or normalize
a partial sum to total width. `area` with complete=False does not represent the
total integral of the interval: the caller must keep its coverage diagnostics.

An interval start=stop inside the domain has zero measure: area=0,
complete=True and both tuples empty, even if that point is null. It does not
claim positive-width support. An isolated null at the boundary of a rectangle
that uses the other node has zero measure and does not invalidate that rectangle;
evaluate at that exact boundary still returns null. Segments that only touch a
limit and nulls outside the requested interval do not affect area.

## Precision and errors

Standard-library Fraction is used to preserve exact integers and the received
binary value of each float. Differences of x, interpolants and partial areas are
computed rationally before rounding **the final output** to float. Thus x=±1e308
is admitted without requiring the distance 2e308 to be a float, and very large
partial areas may cancel before conversion. It introduces no dependencies.
Normal float rounding and underflow are allowed; a non-zero result is not
guaranteed when its magnitude is below the representable value.

A final output outside finite float range fails with `result_out_of_range`,
without infinity or saturation. For example, integrating y=1e308 on [0,2] fails in
all three models. Evaluation is convex between finite values, but keeps the
final range check. Under propagate without an identifiable area, it does not
convert a subtotal to float nor require that subtotal to be representable.

SeriesError with stable text: `invalid_number`, `empty_points`,
`axis_not_strictly_increasing`, `invalid_method`, `invalid_outside_policy`,
`invalid_missing_policy`, `query_outside_domain`, `missing_support`,
`reversed_interval`, `interval_outside_domain`, `result_out_of_range`.
It validates options, points, queries/limits, domain and support. Malformed rows,
non-iterables or broken iterables keep their original Python error. No partial
output on error. Result constructors are containers, without validating manual
instances. It materializes output points/queries and uses potentially expensive
rational arithmetic; it is not a streaming API for massive volumes.

## Cases and evidence

[cases/series-interpolation.json](cases/series-interpolation.json) contains
constant synthetic analytic cases: y=2x−2 on [0,2], followed by y=2 on [2,5], has
linear area 0+6=6; previous gives −4+6=2 and next gives 4+6=10. On [0.5,3], linear
gives 0.75+2=2.75. Null cases explicitly record support indices.
Expectations are not generated by calling the implementation.

`tests/test_series_interpolation.py` verifies the public API and uses the
independent oracle F(x)=m*x²/2+b*x with Decimal to integrate lines and the formula
m*x+b for queries. Steps are compared with sums of known rectangles.
It checks null versus zero, clipping by internal limits, discontinuities,
completely absent support, null interval, singleton, order/duplicates, exact
queries, cancellation, large consecutive integers, extreme x and rejection of
non-representable area.

The PR records exact SHA and separate results of the source full suite and the
full suite against a wheel installed in a new venv without system packages, with
`python -I` and portable copies of tests/fixtures **outside the checkout**. It
verifies import from site-packages without source code on sys.path. Vendor
software, other operating systems or Python versions are not verified.

## Sources and decisions

Method defined by Wellkit: linear/previous/next models, exact-node semantics,
support diagnostics and rational integration on an explicit XY axis are Wellkit's
own explicit series contract definitions; no external interpolation standard or
vendor code is attributed.
