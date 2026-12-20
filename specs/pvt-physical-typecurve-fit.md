# Bounded storage fit with explicit PSS geometry

## Status and scope

New independent contract for a subset of TODO.md line 95 at base
`b5d490e33f3cfb7f7af5d3ed6170a8cb5ee259f9`:
`- [ ] Physical typecurve fitting with explicit parameters and geometry.`
The item remains **partial**. It fits **storage S only** with geometry,
productivity J, initial mean pressure and bottomhole pressure fixed and explicit.
It does not infer geometry from data nor accept a generic prediction callback.

It composes only the verified public forecast of
[VerticalPSS](pvt-vertical-pss.md) or
[CenteredHorizontalPSS](pvt-horizontal-pss.md), both based on
[closed single-phase PSS balance](pvt-pss-material-balance.md). Their
assumptions, limits, approximate corrections, boundary conditions and units are
kept. The horizontal branch remains partial, centered/isotropic/full-penetration;
these tests do not widen its geometry nor validate new coefficients.

Simultaneous fitting of permeability/J and S, other physical parameters,
variable PVT, multiphase, variable bottomhole-pressure history, volume per period,
cumulative objective, history offsets, area/skin or regime identification,
uncertainty, confidence intervals and equivalence with another optimizer remain
outside. A second parameter requires an identifiability design and additional
oracles; a free degree that data or domain cannot justify is not added.

## Model, fitted variable and original units

Each geometry solves J in m3/(Pa*s), which remains unchanged. For H=pi-pwf,
constant-closure rate is `q(t;S)=J*H*exp(-J*t/S)` and cumulative/mean pressure are
evaluated through its public API, without duplicating balance in the fitter.
S>0 is fitted, unit **m3/Pa**, under supplied finite positive bounds.
S is not used as another name for permeability nor are its properties recalculated.

Fixed objective, without weights or observable transformation:

`SSE(S) = sum((q_model(t_i;S)-q_observed_i)**2)`.

Rates are reservoir m3/s and SSE is m6/s2; RMSE in m3/s. They are not STB/day nor
cumulative values divided by thousand. Volume is not converted to surface nor
log(q) fitted to handle zeros. Observed zero is a selectable measurement
contributing its residual; None is absent and does not contribute.
Negative and non-finite rates are outside the defined physical domain.

Required input metadata must be exactly Pa,m3,s,m3/s,m3/Pa for pressure, volume,
time, rate and storage. Parameter/output suffixes agree with those units.
Geometry already requires its k/length/mu units. Conversions, phase or reference
condition are not inferred from history. Mislabeled numbers remain the caller's
responsibility; labels do not certify physical suitability.

## API and historical selection

```python
from wellkit._kernels.pvt.vertical_pss import VerticalPSS
from wellkit._kernels.pvt.physical_typecurve_fit import RateObservation, fit_storage

geometry = VerticalPSS(
    permeability_m2=1e-13, thickness_m=20, viscosity_pa_s=.002,
    well_radius_m=.2, drainage_radius_m=200, skin=.5,
    context='closed_disk_centered_single_phase_pss',
    permeability_unit='m2', length_unit='m', viscosity_unit='Pa*s',
)
# Datos sintéticos por solución analítica independiente q=q0*exp(-J*t/S).
from math import exp
j = geometry.productivity_m3_per_pa_s
observed = [RateObservation(t, j*1e7*exp(-j*t/1e-6)) for t in (500,1000,2000,4000)]
result = fit_storage(
    observed, geometry=geometry, initial_pressure_pa=2e7, bottomhole_pressure_pa=1e7,
    bounds_m3_per_pa=(2.5e-7,4e-6), fit_start_s=400, fit_stop_s=5000,
    pressure_unit='Pa', volume_unit='m3', time_unit='s',
    rate_unit='m3/s', storage_unit='m3/Pa',
)
assert abs(result.storage_m3_per_pa/1e-6-1) < 1e-8
assert result.status == 'interior'
forecast = result.forecast([0,1000,5000])
assert forecast[0].cumulative_m3 == 0
```

`fit_storage(observations, *, geometry, initial_pressure_pa,
bottomhole_pressure_pa, bounds_m3_per_pa, fit_start_s, fit_stop_s, pressure_unit,
volume_unit, time_unit, rate_unit, storage_unit)` accepts only exact-type
VerticalPSS or CenteredHorizontalPSS instances, not subclasses/callbacks/strings
that automatically select a family. k, radii, thickness, skin, length, context
or pressures of supplied geometry are not changed.

Each `RateObservation(time_s, rate_m3_per_s, selected=True)` is immutable:

- Strictly positive time, not date/index. Finite Python int/float, excluding
  bool/subclasses; converted to float. Duplicate times between **all** rows are
  rejected, even deselected or null ones.
- Rate None or finite non-negative Python int/float, without bool/subclasses.
  Types/domain are validated even in rows outside window or deselected.
- selected must be exact bool. 0/1 or a conditional expression is not converted.

Selection uses only selected=True, rate not None and time in
`[fit_start_s,fit_stop_s)`. Start may be zero and stop must be greater, both finite/
non-negative. Selected observations are sorted by time; permuting valid input keeps
result. Times are not compressed nor months/gaps filled. At least three selected
observations are required for one parameter (more than parameter+1), and at most
1024. That selection is not relaxed to achieve convergence. Every excluded row is
counted in excluded_count.

Bounds are a tuple/list of exactly two numbers with 0<lower<upper. The model is
validated at both endpoints through the public API before consuming history,
including pressure and product representability. Constant linear domain of #59 is
kept; invalid pressure is not compensated by fitting S.

## Deterministic bounded search and metrics

129 uniform values in log(S) are used, including exactly both endpoints.
All **sampled** local minima are refined by 100 golden-section steps in log(S),
and all those candidates are compared with grid and endpoints.
Lower cost is chosen; cost ties resolve by lower S. Internal trials exp(log(S))
are clamped to bounds to prevent rounding leaving them. User constraints are not
modified. It is independent bounded search, without guarantee that a finite grid
finds every global minimum of arbitrary noisy histories.

To compare costs each residual is divided by a common positive scale
`scale=max(q_initial,max(selected_rates))`, or 1 when all are zero. That only
normalizes numerical objective evaluation; it introduces no per-observation weight
nor transforms rates. Final ranking uses that cost proportional to SSE.
Reported residuals are in original units. SSE is summed using rationals of final
floats; if its magnitude is non-representable or a non-zero value rounds to zero,
metric_range rejects it, without publishing a false perfect SSE.
RMSE=sqrt(SSE)/sqrt(n). evaluations counts distinct S values whose objective was
evaluated; not every auxiliary validation/diagnostic call.
Cache keeps costs, not all state series of each trial.

## Diagnostics and use of the fitted model

Immutable `StorageFit` is returned with fixed geometry, pressures, chosen S,
bounds, normalized selected observations, excluded_count, modeled states,
residuals, SSE/RMSE and evaluations. `result.forecast(times_s)` calls the same
public physical API again with that S, without another fit or inference.
It allows t=0 for forecast although fit observations must be positive.
That forecast keeps original physical limitations even if the fit is numerically
accurate.

Explicit deterministic diagnostics:

- at_lower_bound/at_upper_bound indicate distance <=1e-8 in log(S) to the extreme.
  They are numeric indicators; an extremely narrow interval may activate both.
  They are not automatic widening of bounds.
- response_span_relative is RMS of `(q_upper-q_lower)/scale` over selected times.
  If <1e-6 refinement is skipped and the best grid candidate is kept as
  low-information diagnostic.
- rms_log_storage_sensitivity uses `dq/dlog(S)=q*J*t/S`, normalized by scale.
  It is evaluated so numerically null tails do not generate 0*inf.
- informative is True only if span and sensitivity are both >=1e-6. It is a
  declared diagnostic rule, **not** proof of uniqueness, physical accuracy or a
  parameter identifiable against other fixed parameters.
- status is weak_identification if informative=False; otherwise lower_bound,
  upper_bound or interior per bound indicators, in that order.

A nearly constant history at very small times, a depleted tail or zero gradient
may not inform S although SSE is zero. The numerical value returned then must not
be presented as a determined physical estimate. A boundary solution does not
certify the true value lies inside the interval either.
No confidence intervals are computed nor field decision suggested.

## Errors and scope not inferred

`PhysicalFitError(ValueError)` exposes .code:

| Code | Condition |
| --- | --- |
| unsupported_geometry | Type other than the two explicit geometries |
| unsupported_units | Labels do not match declared SI |
| invalid_bounds | Non-positive/coherent/finite bounds or invalid structure |
| invalid_window | Invalid window |
| invalid_pressure | Invalid pressure type/finiteness before model validation |
| invalid_observation | Row other than RateObservation |
| invalid_time | Non-positive/non-finite time or invalid type |
| duplicate_time | Repeated time, even deselected/null |
| invalid_selection | selected is not bool |
| invalid_rate | Invalid type/finiteness or negative rate |
| insufficient_observations | Fewer than three valid selected rows |
| history_limit | More than 1024 selected |
| metric_range | SSE non-finite or non-zero rounding to zero |

Geometry, units, bounds, window, endpoint pressures/model, rows and count are
validated in that order; then search and metrics. Public geometry/balance errors
propagate. Broken or non-iterable iterators keep Python errors. No partial results
nor silenced failures. History, geometry or bound lists are not modified.

## Independent oracles and acceptance

[cases/pvt-physical-typecurve-fit.json](cases/pvt-physical-typecurve-fit.json)
contains own data from fixed SI vertical geometry, J computed with finite radial
average in 80-digit Decimal, S=1e-6 m3/Pa and H=1e7 Pa. Times
`t_i=S*ln(2)*i/J`, rates `q_i=J*H/2**i`, i=1..4, define an exact case.
Additional out-of-window, deselected and null rows test selection without filling.
Noise uses explicit fixed factors, without randomness.

`tests/test_pvt_physical_typecurve_fit.py` checks exact S recovery, forecast and
conservation, original SSE and selection (inclusive start, exclusive end),
permutation, non-mutation and immutability. For noise, it derives stationary
condition `sum((q-y)*q*J*t/S)=0` and solves it **separately** with 75-digit
Decimal bisection inside a sign-change interval, without using the tested optimizer
as oracle. S relative tolerance: 1e-10 exact case and 2e-8 noisy case; SSE compared
at 1e-22 absolute.

Active lower/upper bounds, low early information, zero gradient with zero SSE but
weak diagnostic, observed zero preserved, type/unit/domain/count rejections and
extreme metrics are tested. Another test fixes public horizontal geometry in its
previous scope and recovers only S from independent analytic rates; it does not
extend that physics nor fit two parameters.
The PR records exact SHA, wheel SHA256, suite and example through installed API in
clean venv with Python -I outside checkout. Real data, external parity, excluded
geometries or other versions/platforms are not verified.
