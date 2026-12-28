# Bounded storage fit with explicit PSS geometry

## Status and scope

New independent contract for a subset of TODO.md line 95 at base
`b5d490e33f3cfb7f7af5d3ed6170a8cb5ee259f9`:
`- [ ] Physical typecurve fitting with explicit parameters and geometry.`
The item remains **partial**. This rate fit solves for **storage S only**, with
productivity J, initial mean pressure and bottomhole pressure fixed and explicit.
It does not infer geometry from data nor accept a generic prediction callback.

J comes from any tank closure behind the public well records (vertical disk or rectangle, the
horizontal well, the two fracture models, or a supplied constant J).
Each keeps the assumptions, limits and units of its own contract, over the
[closed single-phase PSS balance](pvt-pss-material-balance.md).

Simultaneous fitting of permeability/J and S, other physical parameters,
variable PVT, multiphase, variable bottomhole-pressure history, volume per period,
history offsets, area/skin or regime identification,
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

Every value is in SI: Pa, m3, s, m3/s and m3/Pa for pressure, volume, time, rate and
storage, as the argument and result names say.
Conversions, phase or reference
condition are not inferred from history. Mislabeled numbers remain the caller's
responsibility; names do not certify physical suitability.

## Inputs

```python
from math import exp
from wellkit import reservoir

well = reservoir.VerticalDisk(
    permeability_m2=1e-13, thickness_m=20, viscosity_pa_s=.002,
    well_radius_m=.2, drainage_radius_m=200, skin=.5,
)
# Synthetic data from the independent analytical solution q=q0*exp(-J*t/S).
j = reservoir.productivity(well).productivity_m3_per_pa_s
observed = [reservoir.RateObservation(t, j*1e7*exp(-j*t/1e-6)) for t in (500,1000,2000,4000)]
pressures = dict(initial_pressure_pa=2e7, bottomhole_pressure_pa=1e7)
result = reservoir.fit(
    observed, well=well, fit_start_s=400, fit_stop_s=5000, **pressures,
    parameters=reservoir.FitStorage(storage_bounds_m3_per_pa=(2.5e-7,4e-6)),
)
assert abs(result.storage_m3_per_pa/1e-6-1) < 1e-8
assert result.status == 'interior'
forecast = reservoir.forecast(result.well, [0,1000,5000],
                              storage_m3_per_pa=result.storage_m3_per_pa, **pressures)
assert forecast.states[0].cumulative_m3 == 0
```

`reservoir.fit` with `RateObservation` rows and `FitStorage` takes one of the public
well records, not a subclass, callback or string
that automatically select a family. k, radii, thickness, skin, length
or pressures of the supplied well are not changed.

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
including the interval beside each bound,
and all those candidates are compared with grid and endpoints.
Lower cost is chosen; cost ties resolve by lower S. A candidate beside a bound and
better only by rounding gives way to it, by the
[rule of the monthly fit](arps-general-fit.md#answer-at-an-endpoint). Internal trials exp(log(S))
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

Immutable `PhysicalFit` is returned with the well as supplied, J, chosen S, J/S,
normalized selected observations, excluded_count, modeled states,
residuals, SSE/RMSE and evaluations. `reservoir.forecast` with that well and S calls
the same physical model again, without another fit or inference.
It allows t=0 for forecast although fit observations must be positive.
That forecast keeps original physical limitations even if the fit is numerically
accurate.

Explicit deterministic diagnostics:

- active_bounds names `S_lower` or `S_upper` at a distance <=1e-8 in log(S) from it.
  They are numeric indicators; an extremely narrow interval may activate both.
  They are not automatic widening of bounds.
- The response span is the RMS of `(q_upper-q_lower)/scale` over selected times.
  If <1e-6 the fit is labelled as a low-information diagnostic; the search is
  unchanged.
- relative_sensitivity_min and relative_sensitivity_max are both the RMS of
  `dq/dlog(S)=q*J*t/S`, normalized by scale.
  It is evaluated so numerically null tails do not generate 0*inf.
- informative is True only if span and sensitivity are both >=1e-6. It is a
  declared diagnostic rule, **not** proof of uniqueness, physical accuracy or a
  parameter identifiable against other fixed parameters.
- status is weak_identification if informative=False; otherwise active_bounds or
  interior.

A nearly constant history at very small times, a depleted tail or zero gradient
may not inform S although SSE is zero. The numerical value returned then must not
be presented as a determined physical estimate. A boundary solution does not
certify the true value lies inside the interval either.
No confidence intervals are computed nor field decision suggested.

## Rejections

`WellkitError` exposes .code:

| Code | Condition |
| --- | --- |
| unsupported_well | Type other than the public well records |
| invalid_bounds | Non-positive/coherent/finite bounds or invalid structure |
| invalid_window | Invalid window |
| invalid_pressure | Invalid pressure type/finiteness, or bottomhole above initial |
| invalid_observation | Row other than RateObservation |
| invalid_time | Non-positive/non-finite time or invalid type |
| duplicate_time | Repeated time, even deselected/null |
| invalid_selection | selected is not bool |
| invalid_rate | Invalid type/finiteness or negative rate |
| insufficient_observations | Fewer than three valid selected rows |
| history_limit | More than 1024 selected |
| numerical_domain | Rates or capacities at the bounds outside floating-point range |
| metric_range | SSE non-finite or non-zero rounding to zero |

Well, window, rows and count, pressures and bounds are
validated in that order, once; then the model at both bounds, search and metrics. No
partial results nor silenced failures. History, well or bound lists are not modified.

## Synthetic cases and acceptance

[cases/pvt-physical-typecurve-fit.json](cases/pvt-physical-typecurve-fit.json)
contains own data from fixed SI vertical geometry, J computed with finite radial
average in 80-digit Decimal, S=1e-6 m3/Pa and H=1e7 Pa. Times
`t_i=S*ln(2)*i/J`, rates `q_i=J*H/2**i`, i=1..4, define an exact case.
Additional out-of-window, deselected and null rows test selection without filling.
Noise uses explicit fixed factors, without randomness.

`tests/test_tank_fit.py` checks exact S recovery, forecast and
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
