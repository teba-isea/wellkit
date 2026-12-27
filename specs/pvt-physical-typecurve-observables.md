# PSS physical fit by mean pressure or cumulative

## Public contract: `reservoir.fit`

Stable since the release after 0.6.0, in Python and `wellkit.call`, with a
`VerticalRectangle` or `ConstantProductivity` well. It is a numerical method:
unweighted least squares of the closed-tank model at constant pressures, in Pa, s,
reservoir m³ and m³/s. Public combinations:

| Observations | S, with J from the well | J and S |
| --- | --- | --- |
| rate | at least 3 rows | at least 4 rows |
| average reservoir pressure | at least 3 rows | rejected: pressure depends only on J/S |
| cumulative volume from t = 0 | at least 3 rows | at least 4 rows |

Every well model can be used. For J and S, the fitted J is returned in the well by
scaling its permeability (both kx and kz; permeability and fracture conductivity
together for `FracturedRectangle`, so anisotropy and dimensionless conductivity
stay as supplied), or by replacing the constant J. Except in the rate S-only fit,
the highest J times the last fitted time over the lowest storage bound must be at
most 1e6.

`informative`, and the `weak_identification` status, come from fixed sensitivity
thresholds. **The thresholds only label the result.** They do not change the
search, the fitted values or the bounds, and they are not a statistical test or
uncertainty interval. No parameter uncertainty is estimated.

### Published case and measured error

NIST Statistical Reference Datasets,
[Misra1a](https://www.itl.nist.gov/div898/strd/nls/data/LINKS/DATA/Misra1a.dat),
y = b₁(1 − e^(−b₂x)), 14 points. **These are dental adsorption data, not data from
a well.** With x read as seconds and y as cumulative m³, the model is this tank at
constant pwf: b₁ = S(pᵢ − pwf) and b₂ = J/S. With pᵢ − pwf = 1e7 Pa, Wellkit gives
b₁ and b₂ within 4.2e-9 relative of the certified 238.94212918 and
5.5015643181e-4, and a residual sum of squares within 4e-11 relative of the
certified 0.12455138894.

## Status and scope

This contract completes selection of **observable objectives** of the physical fit
in an explicit useful domain: homogeneous closed linear single-phase tank, constant
bottomhole pressure and SI units.
J comes from any tank closure behind the public well records (vertical disk or rectangle, the
horizontal well, the two fracture models, or a supplied constant J),
with constant effective storage S.
Historical selection and bounds are required. Geometry, PVT properties or time
origin are not estimated.

| Objective | Free parameters | Public entry |
| --- | --- | --- |
| Rate | S with fixed J | [fit_storage](pvt-physical-typecurve-fit.md), unchanged |
| Rate | J and S | [fit_productivity_storage](pvt-physical-typecurve-joint-fit.md), unchanged |
| Mean absolute pressure | S with fixed J | `fit_pressure_storage` |
| Cumulative volume from t=0 | J and S | `fit_cumulative_productivity_storage` |
| Cumulative volume from t=0 | S with fixed J | `fit_cumulative_storage` |

The last three entries are imported from
`wellkit._kernels.pvt.physical_typecurve_observables`. `PhysicalFitError`, the
[well closures](pvt-vertical-pss.md) and the
[public balance](pvt-pss-material-balance.md) are reused.

The capability «Physical typecurve fitting with explicit parameters and geometry»
is **closable within this bounded domain**: verifiable fitting of one or two
parameters identifiable by the signal, rate/pressure/cumulative objectives,
explicit selection, forecast of all three observables and diagnostics.
This does not close equivalence with all physical formulations.
Interval-volume objectives, mixed signals, dates/offsets, flowing-pressure
schedules, variable PVT, unknown initial pressure, surface volume and inferred
geometry remain excluded. TODO is not changed. There is no global minimum,
uniqueness, statistical confidence certificate nor field-data applicability
guarantee.

## Model and identification

For H=pi−pwf>0, q=J(p−pwf) and S dp/dt=−q produce, with λ=J/S:

- p(t)=pwf+H exp(−λt), in absolute mean reservoir Pa;
- q(t)=JH exp(−λt), in reservoir m3/s;
- N(t)=SH[1−exp(−λt)], in m3 at the same conditions;
- N(t)=S[pi−p(t)], with N(0)=0.

Pressure alone observes **λ**: changing J→cJ and S→cS leaves p(t) identical.
Therefore `fit_pressure_storage` fixes J through the supplied geometry and fits
only S. The API admits no J bounds nor two parameters. Its rate and volume forecast
depends on that external J; it is not presented as inferred from pressure.

Cumulative observes amplitude SH and shape λ. With t2=2t1,
e=exp(−λt1)=N(t2)/N(t1)−1, λ=−ln(e)/t1,
S=N(t1)/[H(1−e)] and J=λS. This identifies both in appropriate ideal data,
but early cumulative N≈JHt barely observes S; late N≈SH barely observes J.
A very short time window may also be ill-conditioned.
A good SSE is not turned into an identification guarantee.

Geometry is an exact instance of one of the closures above, already validated.
When J and S are fitted, J is proportional to the scaled inputs (permeability; kx
and kz together; permeability and fracture conductivity together; or the supplied
constant), so a new geometry is built through the public constructor and the
original kept. When only S is fitted the same geometry is returned,
without changing k. Final states and forecast always come from public geometry
and balance, without duplicating implementation.

## Inputs

All units are required and exact: `pressure_unit='Pa'`, `volume_unit='m3'`,
`time_unit='s'`, `storage_unit='m3/Pa'` and for cumulative
`productivity_unit='m3/(Pa*s)'`. Geometry declares `m2`, `m`, `Pa*s`.
pi>pwf>=0, constant, is required. Volume is reference reservoir volume;
there is no PVT conversion or surface conversion.

Pressure requires `pressure_basis='absolute_reservoir_average'` and rows of exact
type `PressureObservation(time_s, average_pressure_pa, selected=True)`.
It accepts no bottomhole, gauge or other basis by label.

Cumulative requires `volume_basis='reservoir_reference'`,
`cumulative_origin='model_time_zero'` and rows of exact type
`CumulativeObservation(time_s, cumulative_m3, selected=True)`. N always starts at
zero in the physical initial state: selecting a later window does not restart
cumulative. They are not interval volumes or successive differences.
Labels are consumer declarations; numerical shape cannot detect a falsely declared
basis.

All rows are validated, even excluded ones. Finite positive unique time, exact
boolean selection, value `None` or finite non-negative number. Only incorporated
`int`/`float` accepted, without booleans or numeric subclasses. No monotonicity is
required for noisy measurements nor that they lie between modeled extremes;
an observation outside that range keeps its residual. No clipping or filling.

`fit_start_s` and `fit_stop_s` are finite, 0<=start<end. Selected rows with non-null
value and start<=t<end are chosen and sorted by time.
Minimum three pressure observations or four cumulative; maximum 1024.
Zero counts as a measurement, null is excluded, duplicates are rejected even
outside window. No filling, physical scaling/unit change or historical inference.
Selected history, excluded count and inputs are kept.

## Rules

Each call accepts **one signal**; it does not mix Pa, m3 or m3/s nor introduce
implicit weights between signals. SSE=Σ(modeled−observed)², without weights and in
original units: Pa2 for pressure, m6 for cumulative. RMSE and residuals use Pa or
m3, exposed in `residual_unit`/`sse_unit`. log(p) or log(N) is not fitted.

`storage_bounds=(SL,SU)` requires finite 0<SL<SU. For pressure λ is searched in
[J_fixed/SU,J_fixed/SL], S=J_fixed/λ, minimizing pressure residuals.

For cumulative, `productivity_bounds=(JL,JU)` requires finite 0<JL<JU.
λ is searched in [JL/SU,JU/SL]. For each λ, g_i=1−exp(−λt_i) and:

`max(SL,JL/λ) <= S <= min(SU,JU/λ)`.

Conditioned linear optimum is S*=Σ(N_i g_i)/(H Σg_i²), projected onto the preceding
interval, with J=λS. Search does not ignore coupled bounds.

513 nodes in log λ, endpoints and four corner ratios are sampled.
Nodes at relative distance <=1e-12 are grouped so rounding coincidences between
corner and grid do not form a false tiny refinement interval; upper extreme is
kept and, except that substitution, the smallest of the group.
In extremely narrow boxes both extremes are kept. Sampled minima with at least
one strictly worse neighbor are refined by 100 golden-section steps, including the
interval beside each extreme. Candidates are compared and ties choose smaller J
then smaller S. A candidate beside an extreme and better only by rounding gives way
to it, by the
[rule of the monthly fit](arps-general-fit.md#answer-at-an-endpoint).
There is no global-minimum proof for arbitrary signals; a minimum narrower than
the grid could be missed. `evaluations` counts distinct cached costs.

Only to protect arithmetic, the whole objective is divided by a common constant C².
For cumulative, C=max(SU H,max N_i). For pressure, the same constant pwf is
subtracted from model and observations and C=max(H,max |p_i−pwf|). These algebraic
operations do not change minima or weights of the original objective. C is exposed
as `diagnostic_scale`; final metrics are recomputed with public states and exact
rational SSE of those float states. The sum of squares never returns infinity or
zero due solely to metric underflow.

## Diagnostics, errors and limits

`ObservableFit` is immutable: observable, free parameters, original and fitted
geometry, J/S/λ, pressures, bounds, rows, states, residuals, units, SSE/RMSE,
active bounds, sensitivities, dimensionless time range, status and evaluations.
`forecast(times_s)` returns `PSSState` with mean pressure, rate and cumulative
through public APIs. It admits their times and numeric limits; the fit's numeric
domain is not physical validation of an extrapolated forecast.

Jacobians normalized by C, with respect to free logarithmic parameters:

- pressure: ∂p/∂log S = H x exp(−x), with fixed J;
- cumulative: ∂N/∂log J = SH x exp(−x),
  ∂N/∂log S = SH[1−(1+x)exp(−x)], with x=λt.

For small x the last bracket is evaluated with its convergent series from x²/2.
Minimum/maximum RMS singular values and their ratio are reported. For one parameter
both values coincide; that ratio does not support two pressure parameters.
`informative` requires minimum sensitivity>=1e-6; for cumulative it additionally
requires ratio >=1e-4 and `decay_span=λ(tmax−tmin)>=1e-3`. They are local warnings
of this contract, not universal statistical criteria or confidence intervals; they
depend on C and bounds. `active_bounds` names `J_lower/J_upper/S_lower/S_upper` at
logarithmic distance<=1e-8 (only S in pressure). `status` prioritizes
`weak_identification`, then `active_bounds` or `interior`. Several bounds may be
active.

Conservative numeric domain: extreme λ positive finite representable and distinct;
λ_max tmax<=1e6 and λ_min tmin positive representable. All corner models, SH and
k transformation must be representable in public APIs.
Amplitude/C>=1e-50 required, for cumulative SL/SU>=1e-50, and for pressure
H/pi>=1e-12 to resolve the differential. A conditioned denominator that underflows
is rejected. Relative rounding <=1e-14 is tolerated when checking coupled intervals
and final J reconstructed from k; S remains at its float bounds.
Covering all finite IEEE numbers is not intended.

`PhysicalFitError` errors with `.code`: `unsupported_basis`, `unsupported_units`,
`unsupported_geometry`, `invalid_pressure`, `invalid_bounds`, `invalid_window`,
`invalid_observation`, `invalid_time`, `duplicate_time`, `invalid_selection`,
`invalid_value`, `insufficient_observations`, `history_limit`, `numerical_domain`,
`metric_range` (non-representable, infinite or positive-rounded-to-zero SSE).
Geometry/balance errors propagate. An invalid iterable or unaccepted argument may
raise standard `TypeError`. No alternative physical solution is returned when the
declared domain fails.

## Synthetic cases and acceptance

The [fixture](cases/pvt-physical-typecurve-observables.json) uses finite-annulus
radial J calculated independently with Decimal80, k=2e-13 m2, S=2e-6 m3/Pa,
H=1e7 Pa and times t_i=i ln(2) S/J, i=1..6. Then p_i=pwf+H/2^i,
N_i=20(1−2^−i). Inverse oracles from one pressure or two cumulative values recover
the parameters. Separate non-identification of J/S by pressure is also checked
through two models with equal λ and different volume/rate.

Independent noisy cases: explicit perturbations in Pa or m3; Decimal70 and 120-step
bisection of stationarity for pressure, and analytic amplitude elimination plus
stationarity for cumulative. Parameters, SSE and an independent 441-pair
rectangular grid for the cumulative case are compared. These oracles do not call
fit or forecast code to generate data.

Tests cover exact/noisy prediction and conservation, the four bounds, poorly
identified early/short/late windows, Jacobians by central differences,
selection/nulls/zero, duplicates, non-mutation, basis, unit, representable extremes,
rejected metrics and compatibility of rate APIs.

## Public example

```python
from math import exp, expm1
from wellkit._kernels.pvt.vertical_pss import VerticalPSS
from wellkit._kernels.pvt.physical_typecurve_observables import (
    PressureObservation, CumulativeObservation, fit_pressure_storage,
    fit_cumulative_productivity_storage)

g = VerticalPSS(permeability_m2=1e-13, thickness_m=20, viscosity_pa_s=.002,
                well_radius_m=.2, drainage_radius_m=200, skin=.5,
                context='closed_disk_centered_single_phase_pss',
                permeability_unit='m2', length_unit='m', viscosity_unit='Pa*s')
j, s = g.productivity_m3_per_pa_s, 1e-6
common = dict(geometry=g, initial_pressure_pa=2e7, bottomhole_pressure_pa=1e7,
              storage_bounds=(s/2,s*2), fit_start_s=0, fit_stop_s=4000,
              pressure_unit='Pa', volume_unit='m3', time_unit='s', storage_unit='m3/Pa')
times = (500,1000,2000,3000)
p = fit_pressure_storage(
    [PressureObservation(t,1e7+1e7*exp(-j*t/s)) for t in times],
    pressure_basis='absolute_reservoir_average', **common)
n = fit_cumulative_productivity_storage(
    [CumulativeObservation(t,s*1e7*(-expm1(-j*t/s))) for t in times],
    productivity_bounds=(j/2,j*2), productivity_unit='m3/(Pa*s)',
    volume_basis='reservoir_reference', cumulative_origin='model_time_zero', **common)
assert p.fitted_parameters == ('S',)
assert abs(p.storage_m3_per_pa/s-1) < 1e-7
assert abs(n.productivity_m3_per_pa_s/j-1) < 1e-7
assert abs(n.storage_m3_per_pa/s-1) < 1e-7
for fit in (p,n):
    state = fit.forecast([0,1000])[1]
    assert abs(state.cumulative_m3-fit.storage_m3_per_pa*(2e7-state.average_pressure_pa)) < 1e-10
```
