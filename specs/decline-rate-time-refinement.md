# Rate–time estimator with bounded refinement of D and b

## Status and scope

Base `84cabd3152f962fee6b07639fedc52d6d0dc6a48`, Python >=3.11 and standard
library. It covers L11: `Classic rate–time fit in the compared families and
constraints.` under the explicit Arps contract 0≤b≤1, D≥0, q0≥0, independent
q0/D/b bounds and normalized rate squared error. The estimator refines solutions
away from grid nodes and boundaries; it does not remain at the discrete minimum of the
previous PR. That scope is complete. It does not claim migration of unspecified
historical constraints or result/UI parity with another evaluator.

The acceptance criterion is the explicit numeric contract below. No global
certificate or statistical interval is required; the absence of those
certificates is a limit of the estimator.

The model's public sources are described in the
[free-b spec](decline-rate-time-free-b.md); the refinement and its synthetic
oracles are independent. They require no files or results from another
implementation. Method defined by Wellkit: the bounded pattern refinement,
polling tolerances and budgets are this contract's own numerical procedure on
the normalized rate objective. Only this module and its spec/test/fixture are
added, without touching previous APIs, TODO, infrastructure or dependencies.

## Inputs

```python
from wellkit._kernels.decline.classic_rate_time_refinement import refine_rate_time
pairs = [(t,12/(1+0.33*0.22*t)**(1/0.33)) for t in [0,1,4,8,15]]
r = refine_rate_time(pairs, anchor=0, reference_rate=12,
    rate_bounds=(1,20), decline_bounds=(0,0.5), b_bounds=(0,1),
    decline_steps=4, b_steps=4, profile_atol=1e-10, profile_rtol=0,
    missing="raise", starts=3, parameter_atol=1e-6,
    loss_atol=1e-16, loss_rtol=1e-12, ambiguity_distance=0.02,
    max_iter=3000, max_evaluations=50000)
assert r.converged and r.solution is not None
assert abs(float(r.solution.b)-0.33) < 2e-5
rates = r.solution.rates([0,1,4,8,15])
```

It reuses `fit_rate_time_free_b` unchanged to validate data/options and create
the original grid. It keeps that complete result in `result.grid`; the grid object
remains a grid diagnostic, not renamed as the refined solution.
Internally it shares the previous module's helpers to preserve exactly the
criterion and numeric form. It is a local package dependency, with no external
library and no API changes to the previous module.

The domain and rules of the `decline-rate-time-free-b.md` spec are kept:
already resolved `(time, instantaneous rate)` pairs, at least three complete
pairs and three distinct times, times≥anchor, non-negative rates, measured zero
included, None with omit/raise policy, finite int/float validation without
bool/subclasses, no interpretation of months, integrated volume, dates or
session. It allows arbitrary order, repetitions and sparse data, without time
weights or filling.

Explicit bounds: 0≤qmin≤qmax, qmax>0; 0≤Dmin≤Dmax;
0≤bmin<bmax≤1. Equality of q0 or D fixes that parameter. Dmax*max(t−anchor)≤600,
finite bounds, positive reference and the original grid budget are kept. Units:
common time/anchor, D in time⁻¹, q0/observed/qref in the same rate; b and
normalized coordinates are dimensionless. It does not convert units, growth,
effective decline, b>1 or regime changes.

## Objective and profiling, preserved

q(t)=q0*g(D,b,t−anchor), with g=exp(−Dτ) for b=0 and
(1+bDτ)^(−1/b) for b>0, evaluated with the previous API's stable log1p limit.
**L=Σ[(q_observed−q0*g)/qref]²**, with qref fixed across all candidates.
It does not compare SSE of different transformations or classify families.

For each D/b, a=q0/qref is profiled through
`a=clip(Σ(g*q_observed/qref)/Σg², qmin/qref, qmax/qref)`.
It is the exact minimum in q0 of that subproblem, not a later clip of a
three-parameter fit. It uses Fraction over float g to preserve sums, profiling
and loss comparison. Rounding of g itself remains.

## Starts, improvement and boundary refinement

`starts` is an exact integer between 1 and 20. It selects up to that number of
best minima of the grid b profile, ordered by (L,b,D,q0). Each one starts a free
search inside the D/b box. It does not assume a single node classifies the family.
In addition it chooses the best node of **each of the four edges** and refines it
with its coordinate fixed. Edges run even if one already appears among the starts;
a fixed D may give repeated or zero-length edges. q0 is profiled again at every
evaluation, so its own bounds are also respected.

Normalize u=(D−Dmin)/(Dmax−Dmin), v=(b−bmin)/(bmax−bmin), inside [0,1]².
If D is fixed, u=0 and it does not move. This makes parameter tolerances
independent of choosing days or months as the time unit.

Each search starts with step h=1/4 and evaluates the neighborhood of offsets
(−h,0,+h) in each free coordinate (eight directions plus the current point). It
projects each candidate onto the box and removes repetitions. Evaluation and tie
order is deterministic. It selects the smallest candidate by (L,b,D,q0), with
coordinates as final tie-breaker, without a random seed.

An improvement is accepted only if L_current−L_candidate > loss_atol +
loss_rtol*|L_current|. `loss_atol`/`loss_rtol` are explicit, finite and non-negative.
After an improvement it attempts up to eight pattern extrapolations in the
movement direction, doubling the displacement and projecting onto the box. Each
must exceed the same threshold of that iteration; otherwise extrapolation ends.
It does not accept an extrapolation that worsens L.

If there is no sufficient improvement, it halves h. Stopping requires a complete
neighborhood with no sufficient improvement and **h≤parameter_atol**, where
parameter_atol is finite in (0,1/4], in normalized coordinates. If there is still
sufficient improvement, it keeps searching even when h is small. Each run records
final h and iterations. The refined minimum cannot be worse than the best
included grid start.

After all runs converge, each run's point is finished by a Levenberg-Marquardt
descent in floating point over u and v with q0 projected into its bounds, and the
exact objective is evaluated at its end, outside `max_evaluations`. That point
replaces the run's point only when L falls by more than loss_atol +
loss_rtol*|L|. The solution is the best of the resulting points, and the
ambiguity test compares those points. Run records keep the poll's own points.

This is a reproducible local numerical convergence criterion at finite
resolution. It does not guarantee a global minimum, exact zero gradient, bounded
parameter error or reliability on any multimodal surface. Grid, multiple starts
and edges reduce initialization dependence; they are not a certificate. No CI or
family probability is presented.

## Budgets and absence of solution on non-convergence

`max_iter` is a positive integer per run (includes each neighborhood and up to
eight accepted/attempted extrapolations). `max_evaluations` is a positive integer
for new D/b points evaluated during **the entire refinement**, shared across
starts and edges. The grid has its own original budget and its count in
grid.grid_evaluations. A rational cache shares already evaluated points across
runs; reuse consumes no new evaluations.

All requested runs must reach their stopping criterion before exposing a solution.
`RefinementResult` is returned:

- status=`converged`: solution is `RateTimeSolution`; converged=True.
- status=`evaluation_limit`: solution=None, converged=False. The global budget was
  exhausted; runs contains only runs that finished before cutoff.
- status=`iteration_limit`: solution=None, converged=False. At least one run
  exhausted max_iter; its states are kept and no other run is promoted to solution.

It does not return the last estimate as solution after exhausting a budget. Grid
and completed runs remain as explicit diagnostics, without fallback to a grid
model. An invalid input keeps validation errors; an exhausted budget is a
diagnosed numeric result, not a success or generic exception.

## Outputs

`RateTimeSolution` contains anchor, reference_rate, q0=`initial_rate`, D=`decline`,
b and loss as Fraction, plus `active_constraints`. `rates(times)` keeps the
previous API's prediction rules: t≥anchor, Dτ≤600, extrapolation allowed without
physical guarantee, zero valid if q0=0, and rejection if a positive rate
underflows to zero on float conversion. There are no monthly volumes.

`RefinementRun(region,status,iterations,final_step,candidate)` records box or the
chosen edge. candidate is ProfilePoint only if that run converged; it is None if
it exhausted iterations. `RefinementResult` includes solution or None, complete
grid, runs, refinement_evaluations and diagnostics. There is no shared state
between calls.

Active bounds are detected by exact equality with qmin/qmax, Dmin/Dmax and
bmin/bmax. A fixed parameter may activate both bounds. Diagnostics:

- `local_poll_convergence`: local numeric criteria were met.
- `constraint_limited`: solution touches a boundary; does not claim interior identification.
- `zero_rate_unidentified`: q0=0 leaves D and b unidentified by rates.
- `zero_decline_b_unidentified`: D=0 leaves b unidentified.
- `ambiguous_refined_solutions`: converged runs are close in L and separated in
  normalized D/b by more than ambiguity_distance, explicit finite in (0,1].
- `grid_flat_b_profile` / `grid_separated_b_alternatives`: warnings from the
  original grid, preserved with their grid scope, not tests on a continuous profile.
- `no_converged_solution`: budget failure, without solution.

L closeness uses profile_atol+profile_rtol*|best refined L| from the original
options. These thresholds and ambiguity_distance are numeric diagnostics,
**not statistical confidence**. Absence of warnings does not prove identification.
All dataclasses are immutable, but their manual constructors are containers
without additional validation.

## Independent reference and cases

[cases/decline-rate-time-refinement.json](cases/decline-rate-time-refinement.json)
contains synthetic data and constants from an independent numerical oracle.
It was generated using SciPy already available as a reference tool, **without
adding it as a package or test dependency**: `scipy.optimize.least_squares` fits
the three physical parameters q0/D/b, versus profiling and two-parameter pattern
search in the implementation. The exact version is in the fixture.

The reference uses 27 initializations, product of fractions 0.1,0.5,0.9 of each
physical interval, three-point difference Jacobian, xtol=ftol=gtol=1e−13,
max_nfev=10000. Among successful results it chooses the lowest SSE of residuals
in normalized rate. It evaluates the curve directly with log1p/exp to avoid
cancellation near b=0; it does not use transformed errors. It is a numerical
comparison of independent methods, not global or bitwise certification. The test
only reads the constants; it imports no SciPy/Numpy, nor generates expectations by
calling the tested module.

Five cases: exact off-grid optimum q0=12,D=0.22,b=0.33; noisy perturbation; active
upper b; active upper q0; active upper D. Loss is compared with absolute tolerance
2e−10 and parameters with tolerances declared in the test (up to 3e−4 in q0/b and
3e−5 in D), consistent with numerical resolution. The noisy case has
q0≈12.0571306343,D≈0.2298511266,b≈0.3845391642 and
L≈0.00033711283136506. The exact case is also checked against its analytic
parameters and reduces grid L by more than a million times.

Tests cover non-convergence, all boundaries, fixed q0/D, zero/constant, ambiguity,
numeric limits, sparse data, null, units and permutation. The oracle uses no
vendor data or code. Its result tolerance is not hidden or confused with
precision or statistical uncertainty of real data.

## Limits and delivery

Data and domain errors of the previous module are preserved. Adds ValueError
`invalid_starts`, `invalid_budget`, `invalid_refinement_tolerance`. It validates
refinement options before grid/data. It does not modify inputs, there are no
partial results after error; non-converged results are distinguished as explained
above. The cost of fractions, grid, cache and multiple runs may be high; budgets
are explicit and not retried automatically.

Variable weights, b>1, additional coupled constraints, regime changes or legacy
formats are not included. Concrete requirements of those classes have not been
corroborated from the aggregate summary; they are not declared migrated. The
usable refined local estimate in this domain is not blocked by demanding a global
mathematical proof or a CI that this contract does not promise.

The PR records exact SHA and full suite separately in source and against a wheel
installed in a clean venv. The installed suite runs with Python -I, portable
copies of tests/specs and cwd outside the checkout; it confirms import from
site-packages without source code on sys.path. Not verified against vendor
evaluator, other Python versions or operating systems. No merge or reruns.

## Public route and status

`decline.fit_rate_time` with `RateTimeFreeB`, and `decline.fit_late` with
`LateFreeB`, are stable. The `converged` of `RefinementResult` above is numerical
only. The public status is `"converged"` only for an interior solution that also
has a 95 % interval of b that reaches neither b bound, as in the
[API reference](../docs/python-api/decline.md#free-b); otherwise it is
`"bound_limited"` or `"b_unidentified"` and the model is None. The grid and
ambiguity flags above stay in `diagnostics` and do not decide the public status.
`free_b` holds the candidate and the interval.
The public bound test uses a tolerance, not the exact equality above.

The finishing descent exists because the pattern poll can stop early in the
narrow valley that D and b form: without it, Bennett5 stopped at b = 0.9304
against 0.9322 with parameter_atol=1e-6.

Published case: [NIST StRD Bennett5](https://www.itl.nist.gov/div898/strd/nls/data/LINKS/DATA/Bennett5.dat),
laboratory data and not well data, described with its rounding tolerance in the
[rate fit specification](decline-rate-time-robust.md#evidence-for-the-fit).
Against the optimum of the rounded data both routes are within 1e-7 relative.
