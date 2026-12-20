# Linear and quadratic polynomial fit on explicit pairs

## Scope and item

Autonomous contract with standard-library Python >=3.11, without new
dependencies or vendor data/code. Base: `d94140d398b92ae5cbebc381d19d15a912546e4e`.
It covers TODO.md item L79, `Curve fitting on explicit data in the compared
families.`, **only in the compared polynomial families of degrees 1 and
2**, including conditional selection through an already resolved boolean mask.

The linear/quadratic scope is complete. A general scope of degrees 1–12 or other
families remains partial/not implemented; enumerating those degrees in another
API does not constitute compared evidence. It is not necessary to widen degrees
to cover the two contracts defined here. Degrees 0 and 3–12 are rejected, not
presented as migrated. It does not reproduce a legacy API, formula parser,
special flags, automatic family selection or session state.
It modifies no TODO, Common, other series or infrastructure. It adds only
series/fit.py, this spec, its fixture and its tests.

## Minimal API and input

```python
from wellkit._kernels.series.fit import fit_polynomial
model = fit_polynomial([(0, 1), (1, 2), (2, 2), (3, 1000)],
                       degree=1, missing="raise", selected=[True, True, True, False])
assert model.count == 3 and model.excluded == 1
assert model.predict([0, 1, 2]) == (7/6, 5/3, 13/6)
```

`fit_polynomial(points, *, degree, missing, selected=None)` fits unweighted
ordinary least squares, with intercept, on explicit `(x,y)` pairs of **one
series**. Each selected complete row minimizes the same Σ(y−p(x))²; it does not
fit errors in x nor impose constraints on coefficients.
It receives no separate lists that could accidentally align. Row order may be
arbitrary; it does not need an ordered axis like interpolation.
It does not transform units, dates or identities nor infer pairs or filters.

`degree` is an exact Python int 1 or 2, without bool or subclasses. It explicitly
selects the complete family of degree **up to** degree: a quadratic solution may
have zero quadratic coefficient and keeps degree=2. It does not automatically
choose linear for a better score nor add regularization.

x and y are exact Python int/float, without bool/subclasses, finite and within
float range; None indicates missing. Rejects NaN, infinities, strings and
integers outside float range. Zero, negatives and −0.0 are measured. Keeps the
exact value of each int and binary float for calculation; does not round integers
to float first. All x must share one unit and all y another unit, declared by the
caller. Prediction keeps y unit; squared error has unit y². It performs no
dimensional check.

`selected=None` includes all rows. Another selection must be a finite iterable
with **one exact bool per row**, without integers 0/1, null values or truthiness
coercion. It is applied in original order, before building normalization and
system. It does not accept a function, condition text or session field. The mask
is resolved by the caller and the result does not depend on excluded observations.
Non-null values of excluded rows must also be valid numeric; type errors are not
hidden by the filter. Null in an excluded row is allowed and does not activate
the missing policy.

`missing` is required: `"raise"` rejects a selected row if x or y is missing;
`"omit"` omits **the whole pair**. It does not fill null or keep only one member
of the pair. It never invents x, y, weight or zero. It counts each selected
incomplete row once even if both values are missing. It materializes iterables
without mutating them. It validates options and mask, then each numeric row
before applying its selection and missing policy; an error may stop before
reading later rows.

## Normalization, representation and range

For the n selected complete rows, it requires n ≥ degree+1. Otherwise it fails
with `insufficient_points`. It requires at least degree+1 **exactly distinct** x
values; otherwise it fails with `rank_deficient`. Repeated x are allowed and keep
each occurrence's weight, even when their y differ. It does not deduplicate,
average repetitions or replace a rank-deficient system with lower degree.

With minimum x a and maximum b of those pairs, define center=(a+b)/2 and
scale=(b−a)/2. The rank criterion guarantees scale>0. The normalized axis
z=(x−center)/scale is in [-1,1] for used rows. An excluded or incomplete value
does not change center/scale. Differences, means and scale are computed
rationally to admit ±1e308 axes and consecutive integers above 2**53.

The design matrix has rows [1,z] or [1,z,z²]. It solves its normal equations by
Gaussian elimination in **exact rational fractions**, without forming or
inverting a float matrix. In rational arithmetic, the Vandermonde rank criterion
reduces to the number of distinct x; there is no hidden epsilon threshold or
singularity decided by moment rounding. Exact arithmetic avoids amplifying
numerical rounding errors of normal equations.

Nearby but distinct float values, including adjacent ones, have algebraic rank
and are accepted. This **does not** guarantee statistical stability under data
perturbation or practical identifiability with noise. The caller must decide
whether measurement precision justifies that rank; no jitter is invented, no
condition number is computed and robustness to perturbed data is not promised.

Returns immutable dataclass `PolynomialFit(center, scale, coefficients, count,
excluded, omitted, residual_sum_squares)`:

- center and scale: exact Fractions; independent of row order.
- coefficients: tuple of Fractions in ascending powers of **z**, not x.
  p(x)=c[0]+c[1]z for degree=1; adds c[2]z² for degree=2.
- count: selected complete rows used; excluded: rows with mask False;
  omitted: selected incomplete rows under missing=omit. Their sum is the total.
- residual_sum_squares: non-negative Fraction Σ(y−p(x))², without rounding predictions.
- degree: property len(coefficients)−1; not reduced if the final term is zero.

The stable representation is the model in **z**. It does not expand coefficients
to x, which may introduce cancellation or needlessly non-float coefficients.
Fraction is part of the public representation; it can be persisted exactly as
numerator/denominator pairs. It is not a direct JSON container and no serializer,
text formula or legacy adapter is offered. Rational coefficients/SSE may exceed
float range and remain valid exact results.
Dataclass constructors are containers without additional manual validation.

## Prediction and composition with R²

`model.predict(queries)` receives a finite iterable of valid numeric x and returns
a tuple of floats, in query order and retaining repetitions. Empty queries produce
(). It rejects None and types outside the domain. It normalizes each exact x and
evaluates the polynomial by rational Horner, converting only the final result to
float. Normal rounding/underflow is allowed when exporting predictions.
If a prediction exceeds finite float it fails with `prediction_out_of_range`,
without infinity or saturation and without partial results.

A polynomial is evaluated at **any valid x**, also outside the fit range: this is
extrapolation of the chosen model, without guarantee on the data.
It is not clipped to a domain nor is automatic filling used. It provides no
confidence intervals, standard errors, probabilistic prediction or causal
evaluation.

R² is composed through the existing public API, without implementing it again:

```python
from wellkit._kernels.series.numerics import r_squared
xs, ys = [0, 1, 2], [1, 2, 2]
model = fit_polynomial(zip(xs, ys), degree=1, missing="raise")
r = r_squared(zip(ys, model.predict(xs)), missing="raise", min_pairs=2)
assert abs(r.score - 0.75) < 1e-15
```

The caller must pass the same selected complete pairs if in-fit quality is
wanted. R² describes the **exported float predictions**, which may lose small
increments over large y centers; it uses no hidden state and exact equality with
1−SSE/SST of the rational model is not promised. Result SSE does correspond to
the rational polynomial. With constant observed, the R² API still returns
undefined; a constant fit is valid and does not invent R²=1.

## Reproducibility, errors and limits

The rational solution is unique under full rank and reproducible independently of
row order: sums, normalization, solution and SSE do not accumulate float
rounding. This does not imply identical results for data the caller rounded
differently before calling. It does not convert dates or infer a unit or
condition. The result does not depend on previous calls.

SeriesError with stable text: `unsupported_degree`, `invalid_missing_policy`,
`invalid_selection`, `invalid_number`, `incomplete_pair`, `insufficient_points`,
`rank_deficient`, `prediction_out_of_range`. Invalid/broken iterables and
malformed pairs keep their original Python error. The solver checks exact pivots
as additional defense although the distinct-x criterion already establishes full
rank. There is no silent fallback.

Fractions, systems and pairs are materialized; integer cost and size may be high.
It is intended for the two documented small degrees, not degrees 3–12, massive
samples, global optimization or non-polynomial families.
It does not need to widen degrees to cover the compared cases; any widening would
require a contract, independent reference and additional tests.

## Cases and independent evidence

[cases/series-polynomial-fit.json](cases/series-polynomial-fit.json) is synthetic,
portable and has constant expectations in fractions or float. It includes exact
cases and cases with nonzero residual. For [(0,1),(1,2),(2,2)], the line is
7/6+x/2, SSE=1/6; in z=x−1 it has coefficients [5/3,1/2].
For x=[−2,−1,0,1,2], y=[4,1,1,1,4], the quadratic is
17/35+(6/7)x² and SSE=18/35; in z=x/2 it gives [17/35,0,24/7].
Expectations are not generated by calling the implementation.

The tests use independent oracles: centered covariance for the line and
projection onto x²−mean(x²) for the symmetric quadratic, without a matrix solver.
They compare mask against explicit subset and against unfiltered result,
permutations, translation/scale, repeated and adjacent x, insufficient rank,
x=±1e308, scale 1e−300, extreme y, prediction overflow, null/zero and composition
with R² through its public API. They cover only degrees 1 and 2; they do not claim
parity with a previous evaluator or vendor.

The PR records exact SHA and full suite separately in source and against a wheel
installed in a new venv without system packages. Installed tests use portable
copies of tests/specs, `python -I` and a directory outside the checkout; they
verify import from site-packages without source on sys.path. Not verified on other
Python versions, operating systems or vendor software.

## Sources and decisions

Method defined by Wellkit: unweighted ordinary least squares with intercept in
the rational normalized variable z, explicit missing and boolean-mask policies,
and exact rational Gaussian elimination are Wellkit's own explicit contract
definitions; no external statistics package or vendor code is attributed.
