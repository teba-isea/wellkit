# Declared late Fetkovich: optional b fit with common objective

## Status and scope

The `wellkit._kernels.pvt.fetkovich_late_free_b` core does not modify
fetkovich_late, Arps, their exports, TODO or the transient work. It reuses only
public APIs: refine_rate_time and its Arps refinement results to fit; LateBDF to
represent, evaluate and integrate the late branch.

It extends the fixed-b contract of [fetkovich-late](fetkovich-late.md) with
optional b estimation within explicit bounds in [0,1]. It is a numerical estimator
of the **empirical_arps_bdf** contract, not a physical regime identification.
It does not adapt to single_phase_constant_pwf: that single-phase basis requires
b=0 and keeps the fixed-b API. Permeability, reserves, geometry, PVT, production
start, transition or regime are not inferred from rates.

The origin is fixed and supplied; it is not fitted simultaneously. The inclusive
BDF window [bdf_since,bdf_until] is declared, not detected or selected.
All data must fall inside it: observations that could be transient are not silently
filtered. Transient-regime work is not touched.

This contract resolves the bounded free fit and its diagnostics; it does not
certify Fetkovich's graphical procedure or general physical inversion. No item
status is modified. Synthetic data and oracles, without new dependencies.

## Scales and common residual across the family

With t=(date-origin).days, instantaneous surface oil rate in bbl/day,
q_i>0 and D_i>=0 initial nominal per day:

```
g(D_i,b,t) = exp(-D_i*t)                         b=0
            (1+b*D_i*t)^(-1/b)                 0<b<=1
q(t) = q_i*g(D_i,b,t)
L = sum_k ((q_observed_k - q_i*g_k)/q_reference)^2
```

q_reference>0 is an explicit rate scale common to all data and b.
The same normalized rate squared residual is used at b=0, b=1 and interior values.
SSE of log(rate) is not compared with SSE of rate raised to -b to select family:
those are the objectives of the previous **fixed-b** fit.
There are no date weights, monthly volume fitting or implicit noise change.

For each D/b, the Arps estimator profiles amplitude analytically:
`a=sum(y_k*g_k)/sum(g_k²)`, y=q_observed/q_reference, q_i=q_reference*a,
clipping a to explicit q_i bounds. A finite grid initializes the public refiner
with multiple starts and edges. Search coordinates D/b are normalized to the
declared box; stopping criterion and budget are those of the public refiner, not
a new solver or global guarantee.

q_i is mathematical rate at origin, which may precede BDF; D_i remains its
initial nominal decline, not local decline at window start.
t_Dd=D_i*t and q_Dd=q/q_i of LateBDF are kept. They are not interpreted as radial
t_D/q_D nor are fitted scales converted into physical properties.

## Inputs

```python
from datetime import date
from wellkit.decline import LateFreeB, RatePoint, RefinementControls, fit_late

observations = [(date(2024,1,11), 900), (date(2024,2,1), 700),
                (date(2024,4,1), 450), (date(2024,8,1), 250)]
settings = LateFreeB(
    reference_rate_bbl_day=1000, rate_bounds_bbl_day=(500, 2000),
    decline_bounds_per_day=(0,.04), b_bounds=(0,1),
    controls=RefinementControls(decline_steps=4, b_steps=4, profile_atol=1e-12, profile_rtol=0,
                  starts=3, parameter_atol=1e-6, loss_atol=1e-20, loss_rtol=1e-12,
                  ambiguity_distance=.02, max_iter=3000, max_evaluations=50000),
    b_sensitivity_floor=1e-6, sensitivity_det_floor=1e-8,
)
result = fit_late(
    [RatePoint(at, rate) for at, rate in observations], settings,
    origin=date(2024, 1, 1), bdf_since=date(2024, 1, 11),
    bdf_until=date(2024, 8, 1), basis="empirical_arps_bdf",
)
# Check status, identification and diagnostics before using result.model.
```

The public entry point `wellkit.decline.fit_late` with `LateFreeB` returns
`LateFit`, whose `model` is None unless `status` is `"converged"`; see
[public status](#public-status). In the core, all named arguments are required. Dates exactly
datetime.date, without datetime, implicit units or parser.
origin<=bdf_since<=bdf_until.
Observations are copied and sorted without mutating them; each pair is
(date, positive rate). At least four distinct dates, without duplicates, absences,
zero/negatives, booleans, texts or non-finite values. There is no automatic subset
selection. Python int/float numbers, without bool or subclasses, converted to float.

Finite closed ordered bounds: 0<q_min<=q_max, 0<=D_min<=D_max,
0<=b_min<b_max<=1. Fixing q_i or D_i through equal bounds is valid; for fixed b
the previous API is used. The solver keeps its scaled-time domain
D_max*max(t)<=600 and its grid/budget limits.

controls requires exactly the eleven keys of the example. Tolerances and budgets
keep the Arps refiner validation: grid up to 500 steps per axis and 250000 planned
evaluations, starts between 1 and 20, positive budgets, normalized parameter_atol
in (0,1/4], non-negative loss_atol/rtol, ambiguity_distance in (0,1]. It does not
retry with a larger budget nor turn the grid minimum into a refined solution if
there was no convergence.

b_sensitivity_floor>=0 and sensitivity_det_floor in (0,1) are explicit diagnostic
thresholds, not values inferred from noise or statistical levels.
A rate reference that overflows normalized rates is rejected.

## Sensitivities and identification: deliberate limits

The Jacobian of q/q_reference with respect to dimensionless parameters
`theta=(log(q_i/q_reference),log(D_i*1 day),b)` is evaluated for D_i>0. The following
logarithmic derivative names are abbreviations of those relative scales. With
z=D_i*t and x=b*z:

```
d(q/qref)/dlog(q_i) = q/qref
d(q/qref)/dlog(D_i) = -(q/qref)*z/(1+b*z)
d(q/qref)/db = (q/qref)*z²*phi(x)
phi(x) = [log(1+x)-x/(1+x)]/x², phi(0)=1/2
```

For x<1e-4 the continuous series
`phi=1/2-2*x/3+3*x²/4-4*x³/5+5*x⁴/6-6*x⁵/7` is used; log1p otherwise.
It is arithmetic stabilization, not a physical coefficient. It is compared against
independent Decimal differences, including b=0/1 extremes. For small scaled time,
sensitivity to b is of order z²: observing little decline does not identify
curvature well even though a rate may be fitted with small residual.

SensitivityDiagnostic contains RateSensitivity rows per date, RMS of each column
and determinant of the Gram matrix of normalized columns. hypot is used for norms;
a small determinant indicates nearly dependent columns and therefore correlated
scales. It is limited to [0,1] by rounding, not a certificate of exact rank or
inverse covariance. It is the local unconstrained Jacobian; if a parameter is
fixed/bounded, its active constraints remain separately visible and the matrix is
not interpreted as a free statistical rank.

Additional flags:

- weak_b_rate_sensitivity: RMS of column b <=b_sensitivity_floor.
- correlated_parameter_sensitivities: determinant <=sensitivity_det_floor.
- b_unresolved_on_declared_grid: the grid profile admits several b at the given
  threshold.
- profile_or_refinement_ambiguity: flat profile, separated alternatives or
  distinct refined solutions with close losses, per the public solver.

Grid warnings remain grid warnings. They do not construct a complete continuous
profile or confidence intervals. Absence of flags is called **not_flagged**, never
identified/unique. Decisions depend on window, reference, bounds, resolution and
tolerances. Statistical uniqueness, physical identifiability or global minimum
are not claimed.

## Result, budgets and null scale

This section describes the core result `LateFreeBFit`. The public `LateFit`
returns less: see [public status](#public-status).

LateFreeBFit is immutable and keeps status, identification, model, refinement,
bdf_until, rate_sse_bbl2_day2, sensitivity and diagnostics. refinement is the
complete public RefinementResult: normalized loss, grid, profile, constraints,
runs, evaluations and auditable stopping criterion.

- Without a refined solution: status iteration_limit/evaluation_limit,
  identification not_evaluated, model/SSE/sensitivity=None. The diagnostic grid is
  kept.
- Solution with D_i=0: numerically converged status, identification
  undefined_time_scale and model/SSE/sensitivity=None. A constant candidate does
  not define t_Dd and a small positive decline is not fabricated to create LateBDF.
- D_i>0: model is LateBDF with fixed origin and empirical basis. Identification
  weak if there are flags, which warn that the candidate is sensitive; the flag
  does not decide the public status or withhold the model
  ([public status](#public-status)). If no flags, not_flagged.

Original-rate SSE is recomputed through LateBDF predictions, in (bbl/day)². It
must match q_reference²*loss up to rounding of Fraction parameters to float and
public model evaluation. The solver keeps its original Fraction loss; it is not
replaced by transformed SSE. Active constraints and solver warnings are preserved.
If origin precedes BDF, the rate scale is labeled extrapolated to that mathematical
origin.

bdf_until limits fit data; it does not modify LateBDF nor prove BDF continues
outside the window. Evaluating/projecting with that model outside the fitted range
is conditional extrapolation under its existing contract; it is not a prediction
of regime change. Origin or window are not fitted together with b.

## Synthetic cases and acceptance

Synthetic fixture [JSON](cases/fetkovich-late-free-b.json), independent rates
computed with 80-digit Decimal: exponential q_i=1000,D_i=.01,b=0;
harmonic q_i=1000,D_i=.01,b=1; interior q_i=1200,D_i=.013,b=.37. Dates at
10/30/70/130/250/400 days from fixed origin; BDF from day 10 to day 400.
The interior case is off initial D/b grid nodes. No fixture value is generated by
the new fit or by field/vendor data.

API tests check parameters (q_i up to .003 bbl/day, D_i up to 2e-7/day,
b up to 3e-5), SSE <1e-5 (bbl/day)², exact b=0/1 extremes, residuals along the
profile with the same objective, composition with Arps and previous fixed-b fit,
LateBDF integrals and sensitivities against Decimal differences (2e-9 absolute).

Poor-identification cases: constant rates with D=0 candidate and no model;
four dates in a very short window with little curvature, weak sensitivity flag;
deliberately wide profile tolerance with unresolved b. Budget exhaustion without
solution, order invariance, origin/dates translated together without changing
relative times, common rate scale change by factor 2 (same loss/D/b, double q_i
and quadruple SSE), window, physical basis, limits and range are also tested.
They are numerical trials, not confidence intervals.

LateFreeBError inherits FetkovichError and exposes .code. It adds invalid_bounds,
invalid_b_bounds, invalid_bdf_window, outside_declared_bdf_window,
free_b_requires_empirical_bdf, invalid_controls, invalid_identification_threshold,
invalid_observation and numeric_range; keeps date, rate, insufficient_points and
duplicate_date validations. Public solver ValueError keeps its textual code.
Omitted required parameters raise TypeError.
Non-finite results/sensitivities are rejected; very small float losses may round
to zero while the refiner keeps Fraction. There is no silent data repair or
partial result on contract errors.

Distribution validation: wheel without new dependencies, clean venv,
Python -I outside the checkout and suite/fixtures exported from the tested SHA.
Optional geodesic tests may be skipped in the base environment without
GeographicLib; they are not dependencies of this fit. SHA, digest and results are
recorded in the PR.

## Public status

`decline.fit_late` with `LateFreeB` is stable. It uses the finishing descent and
status of the [refinement](decline-rate-time-refinement.md#public-route-finishing-descent-and-status):
`model` is None unless `status` is `"converged"`. The interval of b decides
`"b_unidentified"`; `identification`, described above, is a sensitivity flag only. `free_b`
holds the candidate and the interval. A candidate on a bound, including D = 0 with
a lower bound of 0, gives `"bound_limited"`. Rejections keep the codes above and
carry a message and `field`. Published case: NIST StRD Bennett5, as there,
with the origin at x = 0 and the window over all observations. It checks the
fit, not the late-time regime: the data are not from a well.
