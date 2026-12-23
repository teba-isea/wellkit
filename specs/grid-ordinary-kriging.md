# grid-ordinary-kriging

## Status and scope

Contract `grid-ordinary-kriging/v1`: isotropic ordinary kriging local Cartesian
core, with linear semivariogram without sill and spherical models. It returns
estimates at destination centers and, as a separate operation, their
[kriging variance](#kriging-variance). It does not fit parameters, resolve projections or offer anisotropy, drift, block kriging or
measurement-error treatment. Up to 256 source samples and 2..12 neighbors per
system (maximum order 13), without new dependencies.

As public mathematical sources, [Samson and Deutsch, The Sill of the Variogram (2021)](https://geostatisticslessons.com/lessons/sillofvariogram)
was consulted for the distinction between semivariogram, sill and ordinary
kriging constraint, and [Kozubal et al., Non-Deterministic Assessment… (2020), table 3](https://pmc.ncbi.nlm.nih.gov/articles/PMC7321468/), for nugget and spherical model mathematical formulas. No external implementations or data are reused. The system derivation, conventions and following cases are explicitly established for this core with new synthetic data.

Base `11c8b6c18a7006b1d7311f4d8a2c042f1778d2bb`. It covers only these exact
lines, kept without editing:

Quoted from TODO.md in the original Spanish.

```text
TODO.md:36: - [ ] Kriging ordinario con semivariograma lineal.
TODO.md:37: - [ ] Kriging ordinario con semivariograma esférico en los casos cotejados.
```

Previous modules, shared exports, TODO and CI are kept unchanged. Other
capabilities remain open.

## Models, units and physical limits

`model` is a dictionary with exactly the indicated fields; all numeric parameters
must be finite, without booleans, and interpretable as binary64.

| Model | Fields |
| --- | --- |
| Linear | `kind: "linear"`, `nugget >= 0`, `slope >= 0`; at least one strictly positive. |
| Spherical | `kind: "spherical"`, `nugget >= 0`, `partial_sill >= 0`, `range > 0`; `nugget + partial_sill > 0` and finite. |

Distance `h` in coordinate units; nugget and partial sill in value-squared units;
slope in value-squared per coordinate unit. There is no implicit conversion.

In both models **`gamma(0)=0`**, including nugget: matrix diagonal is zero.
For `h > 0`:

```text
linear: gamma(h) = nugget + slope*h

spherical: t=h/range
  gamma(h) = nugget + partial_sill * (3*t/2 - t³/2),  0<h<range
  gamma(h) = nugget + partial_sill,                  h>=range
```

Nugget is a jump to the right of the origin, not a term added to the diagonal.
The core interpolates observed values of the field that includes that jump; it is
not an estimator of a latent field smoothed by measurement errors. With positive
nugget, approaching a sample may produce a limit different from its exact value.
Coincident samples are rejected, even with equal value.

Linear grows without bound if `slope > 0`, without invented range or sill. It is
an intrinsic semivariogram choice; a finite stationary variance is not claimed.
Pure nugget with zero slope is admitted. Spherical explicitly separates **range**
`range`, **partial sill** `partial_sill` and **total sill** `nugget+partial_sill`.
At t=1 the polynomial is 1 and its derivative is zero: it joins the sill
continuously, including derivative. In `SphericalVariogram`, range is passed as
`correlation_range`. Model range is not the search radius. Pure nugget with zero
partial sill and positive range is allowed.

Parameters are not inferred from data nor do they establish physical validity of
a domain. Local intrinsic homogeneity and constant unknown mean within each
neighborhood are assumed; the same model choice is kept for all centers. Labels
do not verify those hypotheses.

## System derivation and independent references

For weights `w`, estimate `sum(w_i*v_i)` and constant unknown mean, imposing
`sum(w_i)=1` removes bias with respect to that mean. With
`Gamma_ij=gamma(||p_i-p_j||)` and `g_i=gamma(||p_i-q||)`, error variance under that
constraint is proportional to `2*wᵀg-wᵀGamma*w`. Its stationary equations with a
multiplier give:

```text
[ Gamma  1 ] [ w  ] = [ g ]
[  1ᵀ    0 ] [ mu ]   [ 1 ]
```

Non-collinearity is not required: two distinct points or collinear points are
admissible if the system passes numeric controls. Weights may be negative; they
are not clipped, converted to IDW or limited to the sample range for the estimate.

With two points, `G=gamma(d12)>0`, `a=gamma(d1q)`, `b=gamma(d2q)`, the analytic
solution is `w2=(G+a-b)/(2*G)`, `w1=1-w2`. For points 0 and 2 with values 0 and 10,
query 1/2:

- Linear nugget 0, slope 1: G=2, a=1/2, b=3/2; result 5/2.
- Linear nugget 1, slope 1: G=3, a=3/2, b=5/2; result 10/3.
- Spherical nugget 0, partial sill 1, range 2: G=1, a=47/128, b=117/128; result 145/64 = 2.265625.
- Spherical nugget 1, partial sill 2, range 2: result 305/96.

For triangle `(-1,0),(1,0),(0,1)`, values `(0,0,10)` and query `(0,0)`, linear
slope 1 without nugget gives by symmetry `w1=w2` and
`w3=(sqrt(2)-1)/(2*sqrt(2)-1)`. Result `10*w3` is computed independently with
80-digit Decimal. Tests also recover weights with basis values and verify sum one
and a common multiplier through the original equations, without reusing the
implementation's matrix or solver.

## Inputs

```python
from wellkit.spatial import Kriging, SphericalVariogram, GridGeometry, Sample, SampleSet, interpolate

source = SampleSet(
    samples=(Sample(x=0, y=0, value=0), Sample(x=2, y=0, value=2), Sample(x=0, y=2, value=2)),
    crs="LOCAL", coordinate_unit="m", value_unit="u",
)
destination = GridGeometry(x=(0.5,), y=(0.5,), crs="LOCAL", coordinate_unit="m")
result = interpolate(source, destination, Kriging(
    variogram=SphericalVariogram(nugget=0, partial_sill=1, correlation_range=2),
    max_neighbors=12, radius=None, min_neighbors=2,
))
```

The public API returns a `Grid` with the `SampleSet` `value_unit`.
The core validates the fixture format described below.

`source` has exactly `samples`, `crs`, `coordinate_unit`, `value_unit`. Non-empty
labels without outer spaces. `samples` is a list of up to 256 dictionaries with
exactly `x`, `y`, `value`, all finite Python `int`/`float` numbers, without
booleans or numeric strings. It does not accept `null` source values: an absent
sample must be explicitly omitted. Zero and `-99999` are valid data; the empty
list is valid. After converting all numbers to binary64, duplicate coordinates
are rejected, including `0` vs `-0.0`, even outside the radius or with equal
values.

`destination` is a complete grid conforming to
[grid-subtract-aligned/v1](grid-subtract-aligned.md), validated by the previous
module without changing its rules. Its values are validated and replaced; it may
contain only `null`. Its geometry and metadata are kept exactly after the binary64
conversion already defined by that contract. CRS and both unit labels must match
the source literally; equivalences are not inferred. Inputs are not mutated and
output lists are new.

The caller must supply coordinates **already projected in the same Cartesian
frame**, X/Y in homogeneous units. The API does not interpret CRS identifiers nor
use longitude/latitude as metric distance. Radius uses the coordinate unit.

- `radius=None`: no limit; otherwise finite number >=0, with **inclusive** bound.
- `min_neighbors`, `max_neighbors`: strict integers with
  `2 <= min_neighbors <= max_neighbors <= 12`. The public record requires
  `max_neighbors`.
- At each center, compute all source distances with `hypot(px-x,py-y)` before
  filters or exact sample; a non-finite distance rejects the whole operation.
- Filter by `distance <= radius`, sort by increasing `(distance,x,y)` without
  tolerance. Ties prefer smaller X then smaller Y, independent of source order.
- If there is an exact sample, return its observed value, including zero, even
  without reaching the minimum. All input, model and distances have already been
  validated. This branch needs no semivariogram evaluation or system solve.
- Truncate to maximum quota; fewer than the minimum produces `null`. Otherwise
  solve using exclusively those neighbors. The neighborhood is not widened to
  repair a degenerate system.

Absence only means lack of support by radius/count; errors are not transformed
into `null`. No convex hull is computed. An unlimited radius allows distant points
and estimation outside the convex hull of observed samples, without claiming physical support. Local selection may
change between centers; continuity between different neighborhoods is not
promised.

## Normalization and bounded numerical reliability

Compute gamma in binary64, checking distances of each selected pair. Spherical
compares with range before dividing to avoid huge ratios on the sill; the
polynomial is evaluated as `t*(1.5-0.5*t*t)`. Linear checks that product and sum
are finite. Non-finite semivariance is rejected with `numeric_range`; an input
whose gamma calculation overflows is not rescued. Underflowing gamma to zero may
degenerate the system and cause rejection.

Let `s=max(Gamma_ij,g_i)`. If s=0, `singular_system`. Dividing Gamma and g by s
keeps weights and rescales the multiplier; this avoids an extreme common amplitude
dominating the constraint block. The diagonal remains zero. Solve by Gauss-Jordan
elimination with partial pivoting and simultaneous RHS/inverse; systems of maximum
order 13.

Controls on normalized matrix A:

1. Exactly zero pivot: `singular_system`; non-zero pivot <= `1e-14*||A||inf`:
   `unreliable_system`.
2. `||A||inf*||A^-1||inf <= 1e8`.
3. `||A*A^-1-I||inf <= 1e-9`.
4. `||A*c-b||inf <= 1e-12*(||A||inf*||c||inf+||b||inf)`.
5. `abs(fsum(w)-1) <= 1e-12` and `fsum(abs(w)) <= 1e6`, limiting amplification.
6. Scale values by `max(abs(v_i))` or 1 if all are zero; estimate with
   `fsum(w_i*(v_i/value_scale))` and rescale. Result must be finite.

Matrix infinity norm: maximum sum of absolute values per row; vector: maximum
absolute value. Every non-singular control failure is `unreliable_system`; every
non-finite internal arithmetic is `numeric_range`. The whole operation is
rejected without partial output. Thresholds are a conservative policy, not a
universal forward-precision guarantee. Cancellations of values or very small terms
may lose relative precision or underflow. No unlimited global API is frozen nor
is stability claimed outside the tested scope.

## Rejections

Order: complete source (structure/labels, all X/Y/value samples, duplicates);
complete destination per the previous validator; model structure and numbers in
order nugget, slope or partial sill/range, then physical constraints; radius and
options; CRS/coordinate-unit/value-unit labels; row evaluation. Invalid input is
never hidden by absence or exact match.

| Code | Condition |
| --- | --- |
| `invalid_samples` | Invalid source or more than 256 samples. |
| `duplicate_sample` | Coincident source coordinates in binary64. |
| `invalid_grid` | Invalid destination under inherited rules. |
| `invalid_model` | Invalid model, physical parameters, fields or types. |
| `invalid_options` | Negative radius, or counts that are not integers in the admitted range. |
| `invalid_number` | Parameter or option that is not a number, including booleans, or is non-finite or outside binary64 range. |
| `crs_mismatch`, `coordinate_unit_mismatch`, `value_unit_mismatch` | First incompatible label in that order. |
| `singular_system` | Zero gamma normalizer or zero pivot. |
| `unreliable_system` | Conditioning, small pivot, residual or unreliable weights. |
| `numeric_range` | Non-finite semivariance, distance, total sill, internal calculation or output. |

All rejections use the previous `GridError(ValueError)` class and its `code`
attribute. The public entry point is `wellkit.spatial.interpolate` with `Kriging`.

## Synthetic cases and acceptance

[Synthetic fixture](cases/grid-ordinary-kriging.json): 20 cases with `contract`,
`operation`, `cases`, each with `id`,
`input: {source,destination,model,options}` and `expected: {grid: ...}` or
`{error: ...}`. It covers analytic references for both models, triangle,
constants, pure nugget, cutoff, exact, empty, radius, tie/quota, duplicates, bad
conditioning, underflowed/overflowed semivariance and non-finite input. The strict
JSON reader rejects non-standard tokens; `1e309` is a legal number that arrives as
infinity to the validator.

Additional public tests: reconstructed weights and independent residuals; nugget
jump; spherical continuity at/below/above cutoff (one ULP); linear without sill;
spatial scale 1e-100/1e100, amplitude 1e-300/1e300, zero and large constants with
12 neighbors, permutations of ties, negative weights without clipping, output
overflow, metadata, non-mutation, exact sample and validation/precedence. Fixture:
exact metadata, zeros and `null`; other values finite with relative error <=1e-10
without absolute floor. Additional references use explicit tolerances for binary64
rounding.

Build a wheel without new dependencies, install in a clean venv and run the full
suite from outside the checkout with `python -I -m unittest discover -s tests`.
Confirm import from `site-packages`; exact SHA, wheel hash and results are recorded
in the PR. Real data, projections, physical model hypotheses or hosted execution
are not verified.

## Public contract and evidence

This function is stable and is registered in `wellkit.call`; its records travel as JSON.
Coordinates are planar and already projected, and labels are compared literally.

`spatial.interpolate` with `Kriging`. Published case: P. K. Kitanidis, Introduction to
Geostatistics, 1997, Example 3.2, as quoted in the
[PyKrige test suite](https://raw.githubusercontent.com/GeoStat-Framework/PyKrige/main/tests/test_core.py)
(BSD): two samples, linear variogram, printed estimate 1.6364. The book was not opened.
The kriging example attributed to Burrough and McDonnell is not used: its printed
semivariances contradict its own formula.

The public record requires `max_neighbors`, from 2 to 12; there is no default.

Measured with 60 samples on a 0 to 100 m square, a linear variogram without nugget and
12 neighbors, largest error inside the samples: plane 0.10 m, bilinear 0.23 m, smooth
0.13 m. Between 15 and 30 m outside the square: 4.3, 40.6 and 5.8 m. These are errors
against known surfaces, not a [kriging variance](#kriging-variance). Centers outside
the samples' convex hull are extrapolated without a mark; limit them with `radius`, or
with `mask_centers` and the polygon of [`convex_hull`](grid-convex-hull.md).

## Kriging variance

`spatial.kriging_variance(samples, destination, method)` returns a `Grid` with the
ordinary kriging variance at each center. It is stable and registered in `wellkit.call`.
`spatial.interpolate` is unchanged and returns no variance.

**Equation.** With the weights and the multiplier of the system above, the variance is
`sum(w_i*g_i) + mu`. It is the minimum of `2*wᵀg-wᵀGamma*w` under the constraint, that is,
the expected squared error of the estimate if the semivariogram is right. With two
samples it reduces to `w1*a + w2*b + (a+b-G)/2`.

**Unit.** `value_unit` squared. The label is `m²` for `m`. A label with any character
other than letters goes in parentheses: `(m/day)²` for `m/day`.

**Same support as the estimate.** Samples, model, neighbors, limits, numerical controls
and rejections are those of `interpolate` with `Kriging`, and the same centers are
`None`. The variance describes the estimate from those local neighbors. Another
`method`, such as `IDW`, is rejected with `invalid_method`.

**At a sample** the variance is 0, with or without a nugget, because the estimate there
is the observed value. This contract treats the nugget as variation at short distance and
not as measurement error. With a nugget the variance jumps beside the sample: it tends to
at least the nugget, not to 0.

**What it does not say:**

- It does not measure a wrong semivariogram. Multiply the nugget and the slope or sill by
  4 and the variance is 4 times larger, while the estimate does not change.
- It does not use the sample values. A bad sample, a trend or a local change in
  variability does not alter it.
- It is not a confidence interval. An interval needs an assumption about the distribution
  of the errors.
- It is not limited by the sill. Beyond the range of a spherical model, with two
  separated samples, it is 1.5 times the sill. With a linear model it grows with distance
  without limit.

**Rounding.** The matrix is symmetric, so a residual `r` of the solve changes the
normalized variance by the product of `r` and the solution. Control 4 bounds `r`. A
negative result inside the bound that follows is rounding of zero and is returned as 0.
A more negative result is rejected with `unreliable_system` on `variance`. A variance
outside the binary64 range is rejected with `numeric_range`.

**Evidence.**

- Equations: C. R. Bossong, M. R. Karlinger, B. M. Troutman and A. V. Vecchia, USGS
  [Water-Resources Investigations Report 98-4145](https://pubs.usgs.gov/wri/1998/4145/report.pdf),
  pp. 16-17, eqs. 3-35 and 3-36. The report was opened. It writes them with correlations
  and a sill. Substituting `gamma = s*(1-rho)` gives the form above, with the multiplier
  of opposite sign.
- Published solution: Example 3.3.1.1 of the same report, eqs. 3-40 to 3-42, the variance
  with two samples for any correlation. The report applies it to an exponential
  semivariogram and prints no numbers. The test applies it to the spherical model.
- Zero at a sample with a nugget: Example 3.3.1.2 of the same report.
- Published number: Kitanidis, Example 3.2, as quoted in the PyKrige test suite cited
  above: variance 0.4201, and 0 at a sample. The result is 0.420099. The book was not
  opened, so the number rests on that quotation.
- Independent solution: the [evaluation](../evaluation/evaluate_kriging_variance.py)
  solves the system with 60-digit decimals, for 40 samples, 64 centers inside, outside
  and beside a sample, 2, 5 and 12 neighbors, and both models with and without a nugget.
  The largest difference is about 1.5e-14 of the largest semivariance in the system. The
  published bound is 1e-12.
- [Cases with closed forms](cases/grid-kriging-variance.json), relative tolerance 1e-12.

No published number for more than two samples was found that this contract can reproduce.
Two examples were opened and not used. The five-sample example in a
[University of Texas handout](https://sites.utexas.edu/utarima/wp-content/uploads/sites/4959/2026/04/week15_kriging_handout.pdf)
uses an exponential semivariogram, which this contract does not have. Its variance, 11.22,
also leaves out the multiplier that eq. 3-36 includes. D. G. Rossiter's [worked example](https://css.cornell.edu/faculty/dgr2/_static/files/R_html/KrigingFromScratch.html)
uses 155 samples in one system, above the limit of 12 neighbors.
