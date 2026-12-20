# Classic fit on instantaneous rates and explicit times

## Scope and sources

Base `0e32e4814613aa1c0084703c896c9ebbd5fb142b`, Python >=3.11, standard library.
TODO.md item L11: `Classic rate–time fit in the compared families and
constraints.` It **remains partial.** This PR provides exponential, harmonic
and hyperbolic fits with fixed b through the transformed criterion and the two
constraints defined below. It does not claim parity with every family/constraint
of the closure, nor that its objective matches that of a previous evaluator.

The objective and acceptance constraints are those declared in this
specification. The fixture and its oracles are new and synthetic; they require
no files or external results. No dependencies are added and other Arps, TODO or
infrastructure are not modified.

As primary context for the families, [Gentry, 1972, Decline-Curve Analysis,
SPE-3356-PA](https://doi.org/10.2118/3356-PA) describes exponential, hyperbolic
and harmonic decline and the semilogarithmic use of the exponential. The
restricted estimator designed here is not attributed to that article; the
following formulas and criterion are an autonomous contract derived
algebraically.

## Inputs, pairs and units

```python
from wellkit._kernels.decline.classic_rate_time import fit_rate_time
model = fit_rate_time([(0, 12), (1, 6), (3, 2.4)], anchor=0, b=1,
                      reference_rate=12, rate_bounds=(1, 30),
                      decline_bounds=(0, 3), missing="raise")
assert abs(model.initial_rate-14) < 1e-12
assert abs(model.decline-19/12) < 1e-12
rates = model.rates([0, 1, 3, 5])
```

`fit_rate_time(pairs, *, anchor, b, reference_rate, rate_bounds, decline_bounds,
missing)` receives already paired numeric `(time, instantaneous rate)` values,
for a single magnitude/series. They are **not** monthly volumes or average rates
over an interval. It does not integrate volumes, interpret dates or compress gaps.
Times may be sparse, unordered or repeated. Each complete row weighs the same:
no duration weighting and no merging of duplicates.

The caller declares compatible units: time and anchor in the same unit, q and
reference_rate in a rate unit, D in the inverse of the time unit.
Example: t in days, q in m³/day, nominal D in day⁻¹. b and the transformations
are dimensionless. It does not convert effective decline, percentages or
calendar. The initial rate refers exactly to anchor, which may precede the first
observation and is fixed; it is not an adjustable start parameter.

Numeric: exact Python int/float, without bool or subclasses, finite and within
float range. Integer and binary floats are kept as Fraction when operating on
axes/systems. None is missing only in pairs. It rejects NaN, infinities and
strings. `missing="omit"` omits a pair with either member None;
`"raise"` fails. A measured zero is recognized as an observation, but is
**rejected** with `nonpositive_rate`: these transformations require q>0 and
cannot use it. It is not omitted as null nor converted to epsilon. q<0 is also
rejected. Non-null values are validated even when their companion is None. A
time before anchor is rejected even if its q is missing.

It requires at least two complete pairs and two distinct times; otherwise it
fails with `insufficient_points` or `unidentifiable_time_axis`. This requirement
is kept even with parameters fixed by equal bounds. It produces no uncertainty
nor claims practical identifiability under noise, scarce time amplitude or free b.

## Families and explicit error criterion

For τ=t−anchor ≥0 and D≥0:

- b=0: q(t)=q0*exp(−Dτ), exponential.
- b=1: q(t)=q0/(1+Dτ), harmonic.
- 1e−6 ≤ b <1: q(t)=q0/(1+bDτ)^(1/b), hyperbolic with **fixed** b.

Any other b is rejected. The explicit cutoff 1e−6 avoids offering the numerical
limit near zero of the inverse power here as if it were a stable logarithmic
regression. There is no automatic transition to exponential, b optimization,
family search or b>1 support. The sensitivity of a transformation for nearly
equal rates does not disappear with that cutoff.

Let s=max(t−anchor)>0, x=τ/s. The reference qref>0 is required and explicit.
A line y=A+C*x is fitted, where the transformed observations are:

- Exponential: y=ln(q/qref), A=ln(q0/qref), C=−D*s.
- b>0: y=(q/qref)^(−b), A=(q0/qref)^(−b), C=b*D*s*A.

The objective is **Σ(y_observed−A−C*x)²**, unweighted and over the same complete
set. It does not minimize Σ(q_observed−q_predicted)², relative rate error, volume
error or percentage residual. It is not the integrated-volume fit of other Arps
modules. This criterion assumes comparable errors in transformed space; it does
not claim they are homoscedastic in original rate or suitable for any history.
Changing b changes the metric: SSEs at different b are not compared to select a
family automatically.

ln(q/qref) is computed via log1p for ratios near one and difference of logarithms
otherwise, avoiding float ratios that overflow. For b>0 it applies
exp(−b*ln(q/qref)); if the result is zero/non-finite it is rejected with
`transform_out_of_range`. Transformations are float and are then kept as
Fraction; recovering distinctions rounded by those transformations is not
guaranteed. The time range is evaluated exactly, without a rank epsilon.

## Bounds and grounded constrained solution

`rate_bounds=(qmin,qmax)` requires finite 0<qmin≤qmax on the **initial rate q0**,
not on each observation. `decline_bounds=(Dmin,Dmax)` requires finite
0≤Dmin≤Dmax for the initial nominal decline. Equality fixes that parameter; there
are no implicit/infinite bounds. Observations may lie outside the q0 bounds;
rates, times or observations are not clipped to force them inside.

In exponential, the region in (A,C) is the rectangle:
ln(qmin/qref)≤A≤ln(qmax/qref), −Dmax*s≤C≤−Dmin*s.
In b>0 it is the convex quadrilateral:
(qmax/qref)^(−b)≤A≤(qmin/qref)^(−b),
b*Dmin*s*A≤C≤b*Dmax*s*A. A is always positive.
If distinct q bounds collapse to the same float transformation, it fails with
`collapsed_rate_bounds` instead of claiming the interval was preserved.

With two distinct x, the sum of squares is a strictly convex quadratic in (A,C).
Its unique feasible minimum lies at the interior stationary point or on the
boundary. The implementation solves the unconstrained regression in closed form;
it includes it only if feasible. Then it minimizes exactly over each of the four
sides: for P=P0+w*v, it computes
w=Σ[(y−P0·[1,x])*(v·[1,x])]/Σ(v·[1,x])² and clamps it to [0,1].
A zero-length side contributes its vertex. It evaluates all candidates and picks
the lowest SSE; exact ties use lexicographic order of (A,C).

This also covers equal bounds, degenerate segments and corners. It uses no
iterations, convergence tolerance, grid optimizer or later clipping of
parameters. Clamping w is the analytic solution of the one-dimensional minimum
on a segment. It reoptimizes A when D is bounded and vice versa: bounding D
after fitting free q0 would not be the same problem.
Sums, region and candidates are computed rationally on float transformations,
avoiding intermediate cancellation/overflow; there are no new dependencies.

## Result, prediction and errors

Immutable dataclass `RateTimeFit`:

- anchor, time_scale, reference_rate, intercept=A and slope=C are Fraction.
- b is fixed float; initial_rate and decline are derived physical float parameters.
- transformed_sse is Fraction of the defined objective, not rate squared error.
- active_constraints lists exact equalities of the solution with rate_lower,
  rate_upper, decline_lower and decline_upper, in that order. A fixed parameter
  may activate both ends. It does not use a tolerance to label bounds.
- count counts complete pairs used; omitted counts incomplete pairs omitted.

The authoritative representation is (A,C,s,qref,b,anchor), reproducible under
row permutation with the same input values. Float physical parameters and
predictions carry log/exp rounding, so comparison with bounds requires rounding
tolerance; bit equivalence with other software is not forced nor is exact
precision in the transformations presented. If a positive rational D rounds to
zero, it is rejected as a parameter out of range instead of presenting it as D=0.

`model.rates(times)` returns a tuple of instantaneous float rates in the requested
order. It requires finite times ≥anchor, allows model extrapolation and empty
queries. It does not ensure physical applicability outside the data, nor add a
terminal rate or economic cutoffs. It evaluates the transformed representation
with log/exp; if a prediction overflows **or underflows to zero**, it fails with
`prediction_out_of_range`. It does not return a zero that could be confused with
a measured rate. There is no monthly volume, calendar forecast, implicit R²,
bias-corrected logs or global state.

ValueError with stable text: `invalid_number`, `unsupported_b`,
`invalid_reference_rate`, `invalid_missing_policy`, `invalid_bounds`,
`time_before_anchor`, `nonpositive_rate`, `incomplete_pair`, `insufficient_points`,
`unidentifiable_time_axis`, `transform_out_of_range`, `collapsed_rate_bounds`,
`parameter_out_of_range`, `invalid_model_domain`, `prediction_out_of_range`.
Options are validated before pairs; each row is validated before omitting it.
Malformed and non-iterable pairs keep Python errors. There are no partial results
on error. Result constructors are containers; they do not validate manual
instances. It materializes pairs and uses potentially expensive fractions.

## Independent oracles, evidence and open parts

[cases/decline-classic-rate-time.json](cases/decline-classic-rate-time.json) is
synthetic, without vendor data. At times [0,1,3], transformation [1,2,5] has
line 6/7+(19/14)t and SSE=1/14. With qref=12, b=1 corresponds to rates
[12,6,2.4], q0=14, D=19/12. With b=1/2 rates [12,3,0.48] give q0=49/3 and
D=19/6. Exponential transformation [3,2,−1] gives A=22/7, D=19/14 and the same
SSE=1/14. Expectations are analytic constants, not generated by the function.

With D≤1 for harmonic, the boundary optimum is A=25/21, q0=252/25=10.08,
D=1 and SSE=5/21. With q0 fixed at 12, optimum D=13/10 and SSE=1/10. With both
fixed q0=12, D=1, SSE=1. A raw-moment reference and independent scalar projection
check those parameters; a feasible grid serves only as an SSE verification
bound, not as a fitting algorithm. The tests cover noise, sparse times, different
fixed b, unit reparameterization, permutations, repetitions, null/zero, boundaries
and extreme magnitudes/rejections.

Other error criteria, free b fitting, additional constraints or families and
case-by-case parity with other evaluators remain open. The consulted summaries
do not establish those contracts here: their detail is not inferred from counts.
No irreversible decision is needed to deliver this subset; the claim of the full
item is not widened.

The PR records exact SHA, Python version, wheel hash and the full suite in source
and against the installed wheel. The latter uses a new venv without system
packages, copies of tests/specs outside the checkout and Python -I, verifying that
the module is imported from site-packages without source on sys.path. The vendor
evaluator, other Python versions and operating systems are not verified.
