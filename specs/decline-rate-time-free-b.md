# Rate–time fit with searched b and common rate error

## Scope and sources

Base `e2a4c5038ed0a5c125a2640c31d163e69f7c4f53`, standard library Python >=3.11.
Adds a separate API; keeps the transformed fixed-b fit and other Arps modules
unchanged. TODO.md item L11, `Classic rate–time fit in the compared families
and constraints.`, **remains partial**. This PR searches b on a bounded domain
through an explicit grid and profiles q0 analytically using rate error. It does
not claim a certified continuous minimum nor cover historical constraints not
specified here. It changes no TODO, infrastructure or dependencies.

Public sources consulted:

- [Arps, 1945, Analysis of Decline Curves, SPE-945228-G](https://doi.org/10.2118/945228-G):
  historical context of rate–time, cumulative and decline relations. Its
  bibliographic description/abstract was consulted, not vendor implementation or
  data.
- [Shirman, 1998, Universal Approach to the Decline Curve Analysis](https://doi.org/10.2118/98-50):
  its abstract distinguishes exponential, hyperbolic and harmonic and describes a
  derivative approach. **That approach is not implemented** nor is this objective
  attributed to it.

The optimization and diagnostic below are an autonomous contract on synthetic
data. Objective, constraints and budgets are declared here; no selector,
interface or results from another implementation are required.

## Input, physical domain and units

```python
from wellkit._kernels.decline.classic_rate_time_free_b import fit_rate_time_free_b
model = fit_rate_time_free_b([(0,12.3), (1,9.2), (4,5.6), (8,2.8)],
    anchor=0, reference_rate=12, rate_bounds=(1,20), decline_bounds=(0,0.5),
    b_bounds=(0,1), decline_steps=8, b_steps=8,
    profile_atol=1e-12, profile_rtol=0, missing="raise")
assert model.b == 0.5 and model.decline == 0.25
predictions = model.rates([0,1,4,8])
```

`fit_rate_time_free_b(pairs, *, anchor, reference_rate, rate_bounds,
decline_bounds, b_bounds, decline_steps, b_steps, profile_atol, profile_rtol,
missing)` receives explicit `(time, instantaneous rate)` pairs from one series. It
does not use monthly volumes, integrated average rates, dates or session data.
It allows arbitrary order, sparse and repeated times; each complete row weighs
the same, without duration weighting, gap compression or observation merging.

Time and anchor share a unit, rates and reference_rate another, D uses inverse of
the time unit and b is dimensionless. The caller resolves units/identities;
effective percentages, calendar or constraints from another API are not converted.
q0 is the rate exactly at anchor; anchor is not fitted and may precede the first
point. All non-null times must be >=anchor, even if their rate is missing.

Exact Python int/float numbers, excluding bool/subclasses, finite and within float
range. Strings, NaN, infinities and out-of-range integers are rejected. Each exact
int or binary float value is kept as Fraction. None represents missing;
`missing="omit"` omits the whole pair and `"raise"` fails. Both non-null values
are validated before omitting: invalid data are not hidden by a null.

Observed **zero rates are measurements and are included**, unlike the previous
API's logarithmic objective; negative rate is rejected. At least three complete
pairs and three distinct times are required to avoid offering a free three-parameter
fit with less support. That condition is necessary, not sufficient for practical
identification. It also applies with D or q0 fixed.

Required finite bounds:

- `rate_bounds=(qmin,qmax)`: 0≤qmin≤qmax and qmax>0. They are q0 bounds, not clips
  of each datum. q0=0 is allowed and activates lack of identification of D and b.
- `decline_bounds=(Dmin,Dmax)`: 0≤Dmin≤Dmax. Equality fixes D.
- `b_bounds=(bmin,bmax)`: 0≤bmin<bmax≤1. There must be a real interval for b;
  for fixed b the previous API can be used, with its **different** error criterion.

The numeric domain is explicitly limited to Dmax*max(t−anchor)≤600. Thus all decay
forms evaluated on the sample are positive and representable as float. The **whole
box** is validated before searching; failed candidates are not skipped nor is the
domain widened automatically. Extreme axes may be valid if their D is scaled
coherently. No growth (D<0), b>1 or regime changes are admitted; it is not
automatic family selection.

## Model and comparable objective for all b

For τ=t−anchor and g(D,b,τ):

- b=0: g=exp(−Dτ).
- b>0: g=(1+bDτ)^(−1/b).
- q(t)=q0*g, always with the same instantaneous rate meaning.

The common objective is L=Σ[(q_observed−q0*g)/qref]². qref is a fixed positive
scalar for **all** candidates, not the predicted rate nor a function of b.
Dividing by qref² only rescales original-rate SSE: it does not change its minimum.
Noise is weighted equally in rate, without relative weights per observation. It
does not compare SSE of ln(q) and q^(−b), nor use their values to classify family.
If the caller changes rate units and also scales qref/bounds, L keeps its meaning.
R² or uncertainty are not inferred from L.

For each (D,b), normalize y=q_observed/qref and a=q0/qref. The exact solution of
the quadratic subproblem is a*=Σ(g*y)/Σ(g²), bounded to
[qmin/qref,qmax/qref]. This projection is the analytic minimum in q0, not
subsequent clipping of a three-parameter solution. L is computed with that same a.
The sum of squares is solved rationally over float g; ratios and sums need not fit
in float. L and q0 remain Fraction.

To evaluate g stably around b=0, use exp(−Dτ*[log1p(u)/u]), u=bDτ, with ratio 1
when u rounds to zero. It is the continuous limit of the formula, not a
classification decision. Transcendental functions are float; later rational
arithmetic does not recover information they already rounded. Bit-for-bit
reproducibility across libm/platforms is not promised.

## Explicit search and resolution

`decline_steps` and `b_steps` are numbers of **uniform subintervals**, exact
integers between 1 and 500. Both endpoints are included, without random seeds,
hidden initialization or implicit refinement. The nominal product
(decline_steps+1)*(b_steps+1) must be ≤250000; this control is conservative even
if D is fixed. If Dmin=Dmax it evaluates a single D per b. The caller controls
cost and resolution; exceeded budgets are not silenced.

All rational points Dmin+i*(Dmax−Dmin)/decline_steps and
bmin+j*(bmax−bmin)/b_steps are enumerated. For each b the smallest L across D is
kept, with exact ties by smaller D and then q0. Across those profiles it chooses
smallest L, smaller b, smaller D and then q0. Ties are decided reproducibly,
without interpreting smaller b as a preferred family.

The minimum is global **on that grid and with q0 profiled**, not on the continuous
D/b rectangle. An off-grid optimum may be better. A finer nested grid does not
worsen the computed minimum, but may leave it equal; neither improvement nor
stability between two grids certifies identification, continuous convergence,
parameter error or statistical confidence. No continuous success, Hessian,
confidence interval or model probability is reported. This limit is part of the
public result through the `grid_minimum_only` diagnostic.

## Profile and identification diagnostic

`profile_atol` and `profile_rtol` are non-negative, finite and explicit. Define
T=profile_atol+profile_rtol*abs(Lmin). They are numeric comparison tolerances of
**this normalized objective**, without statistical calibration. A grid b is near
if its profiled minimum satisfies L≤Lmin+T.

Returns immutable dataclass `FreeBFit` with anchor, reference_rate, initial_rate,
decline, b and loss as Fraction; b_step and decline_step record grid spacing.
`profile` is an ordered tuple of `ProfilePoint(b, decline, initial_rate, loss)`
for **each b**: it is a profile over discrete D, not a continuous profiled
likelihood. `near_b_bounds` are the smallest and largest near b; if there are
separated groups, intermediate values may not be near, so profile must be kept.
It is not a confidence interval.

`active_constraints` lists exact equalities with rate_lower/rate_upper,
decline_lower/decline_upper and b_lower/b_upper. Equal q0/D bounds may activate
both. `diagnostics` may contain:

| Diagnostic | Meaning limited to this search |
| --- | --- |
| grid_minimum_only | Always: no certification of the continuous minimum |
| constraint_limited | Solution touches a bound; does not prove interior optimum or identification |
| zero_rate_unidentified | q0=0 makes D and b unidentifiable from rates |
| zero_decline_b_unidentified | D=0 makes b unidentifiable from rates |
| flat_b_profile | All sampled b are within T of the minimum |
| b_unresolved_at_tolerance | More than one sampled b is within T |
| separated_b_alternatives | At least two near groups separated by non-near b |

An active boundary alone does not prove statistical lack of identification; it
indicates that bounds condition inference and does not allow claiming an interior
solution. A flat/ambiguous profile is a numeric warning about the chosen
resolutions and tolerances; it does not replace noise analysis, experiment design
or uncertainty. A single near b does not prove real identification either.
`count`, `omitted` and `grid_evaluations` record pairs used, incomplete pairs
omitted and D/b points evaluated. There is no global session data/result state.

## Prediction, errors and open limits

`model.rates(times)` returns floats in the requested order, with repetitions and
empty queries allowed. It validates t≥anchor and D*(t−anchor)≤600 using the
chosen D; it allows model extrapolation in that domain, without guaranteeing
physical applicability. For q0=0 it returns valid zero. If a positive rationally
computed q rounds to zero on export, it fails with `prediction_out_of_range`,
without presenting an artificial zero. Float predictions may round differently
from the internal rational residual, which uses float g and rational amplitude.

ValueError errors with stable text: `invalid_number`, `invalid_reference_rate`,
`invalid_bounds`, `invalid_grid_steps`, `grid_budget_exceeded`,
`invalid_profile_tolerance`, `invalid_missing_policy`, `time_before_anchor`,
`negative_rate`, `incomplete_pair`, `insufficient_points`,
`unidentifiable_time_axis`, `scaled_time_out_of_range`, `prediction_out_of_range`.
Options are validated before data; each pair before omitting. Malformed rows or
broken iterables keep Python errors. It does not mutate inputs or return partial
results after error. Dataclass constructors do not validate manual instances.

O(n*N_D*N_b) time and potentially expensive rational arithmetic; it materializes
rows and profile. No new dependencies, integrated-month fitting, variable weights,
additional coupled parameters or complete historical constraints. Certified
continuous optima, b>1, other criteria/constraints, regime cutoffs and equivalence
with other evaluators or interfaces remain open. L11 remains partial.

## Oracles and verification

[cases/decline-rate-time-free-b.json](cases/decline-rate-time-free-b.json) contains
constant synthetic profiles generated by an independent 60-digit Decimal oracle:
it uses exp or direct power (1+bDt)^(−1/b), q0 projection and sums in Decimal. The
tests include that reproducible oracle, without calling the tested function to
generate expectations.

The exact case q0=12,D=1/4,b=1/2 at t=[0,1,4,8] gives rates [12,256/27,16/3,3].
The noisy case [12.3,9.2,5.6,2.8] at the same times chooses b=1/2,D=1/4 on the
declared grid, q0≈12.077541466768448 and L≈0.001868146447105822.
**All** b values of the profile are checked, not only the winner. There are tests
of boundary, fixed parameters, flat profiles, separated alternatives, constant/
zero, refinement, sparse data, units, extreme axes/rejection and the previous API.

The PR records exact SHA, wheel hash and separate results of the full suite from
source and the installed suite. The wheel is installed without dependencies in a
new venv, with external copies of tests/specs and Python -I outside the checkout.
Import from site-packages without source on sys.path is checked. Vendor software,
other Python versions, operating systems and statistical confidence are not
verified.
