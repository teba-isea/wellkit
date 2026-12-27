# Joint fit of vertical PSS productivity and storage

## Status and scope

Advance of «Physical typecurve fitting with explicit parameters and geometry»:
**two bounded positive parameters**, J and S, are fitted to rates of a homogeneous
closed single-phase tank. The reference geometry is any tank closure behind the public well records (vertical disk or rectangle, the
horizontal well, the two fracture models, or a supplied constant J).
Its dimensions, viscosity and skin remain fixed. No dimension is estimated nor is
geometry selected from the signal. The worked example below uses `VerticalPSS`.

The concrete capability of fitting two parameters and selecting history is
covered. The general item remains **partial**: it does not include variable
properties, inferred PVT, variable flowing pressure, period-volume objectives,
dates, offsets or conversion to surface volume. It also does not certify physical
validity of field data, statistical uncertainty or global uniqueness.
TODO is not modified.

## Model, units and parameterization

`fit_productivity_storage` lives in
`wellkit._kernels.pvt.physical_typecurve_joint_fit`. It requires exact labels:

| Magnitude | Label | Meaning |
| --- | --- | --- |
| Initial and bottomhole pressure | `Pa` | absolute, constant, pi > pwf >= 0 |
| Volume | `m3` | reference reservoir conditions |
| Time | `s` | elapsed from declared initial state |
| Rate | `m3/s` | same volume and time basis |
| J | `m3/(Pa*s)` | pseudo-steady productivity |
| S | `m3/Pa` | constant linear effective storage |

Geometry units are `m2`, `m`, `Pa*s`, validated by the geometry's own contract.
There is no automatic conversion, physical scaling, time-origin fitting, PVT
estimation or unit inference. Zero pressure differential is rejected: no rate of
that model identifies J or S.

With H=pi−pwf>0, balance S dp/dt=−q and q=J(p−pwf) gives:

- q0 = J H, λ = J/S;
- q(t) = q0 exp(−λt);
- p(t) = pwf + H exp(−λt);
- N(t) = S H [1−exp(−λt)] = S[pi−p(t)].

Parameterization q0, λ separates amplitude and falloff. With positive ideal rates
at two distinct times, λ=ln(q1/q2)/(t2−t1), J=q1 exp(λt1)/H, S=J/λ.
This allows an exact oracle. It does not demonstrate that a noisy, nearly flat
signal or one measured after depletion identifies two parameters with useful
precision.

J is proportional to permeability when the other inputs are fixed, so the fitted
geometry scales it by J_fitted/J_reference (for the vertical disk,
J=2πkh/[μ(F+skin)] and k_fitted=k_reference J_fitted/J_reference). Anisotropic
wells scale kx and kz together, the finite-conductivity fracture scales
permeability and fracture conductivity together, and a supplied constant J is
replaced. The geometry is built with the public constructor;
h, rw, re, μ and skin do not change. Both reference and fitted geometries are
exposed. J and S are fitted independently: no relation between k and S is imposed
without porosity/compressibility data. Balance conserves reservoir-conditions
volume; it does not predict reserves or economic decisions.

## Explicit history

`observations` is an iterable of `RateObservation(time_s, rate_m3_per_s, selected)`.
**All** rows are validated, even excluded ones:

- exact `RateObservation` type; finite, strictly positive, unique time;
- exact boolean `selected`; rate `None` or finite non-negative number;
- incorporated `int`/`float` numbers; no booleans, strings or numeric subclasses.

`fit_start_s` and `fit_stop_s` are finite seconds, 0 <= start < end.
`selected=True`, non-null rate, start <= t < end are selected and sorted by t.
Between **4 and 1024** selected observations (two parameters) are required.
Zero is a measured rate and counts; `None` is excluded. There is no interpolation,
filling, time compression or implicit selection of a convenient window.
Duplicates are rejected even if a row is null or outside window.
Result keeps selected rows and excluded count; does not mutate inputs.

## Objective, coupled bounds and algorithm

`productivity_bounds=(JL,JU)` and `storage_bounds=(SL,SU)` are finite pairs with
0 < lower < upper. Objective is SSE = Σ(q(ti)−yi)², without weights,
**in original rate units**, without rate logarithms or per-observation normalization.
Residuals, SSE in m6/s2 and RMSE in m3/s are reported.

For each λ in [JL/SU, JU/SL], feasible interval is:

`max(JL, λ SL) <= J <= min(JU, λ SU)`.

Let ei=exp(−λti). Without bounds, J*=Σ(yi ei)/(H Σei²). J* is projected onto the
preceding coupled interval and S=J/λ. Thus amplitude conditioned on λ is solved
analytically; J and S are not searched as two independent black-box coordinates.

The scalar search includes 513 uniform points in log λ, endpoints and the four
corner J/S ratios. It refines by golden section (100 iterations) every sampled
local minimum with at least one strictly worse neighbor, including the interval
beside each endpoint. Nodes that differ only by rounding are grouped as in the
[cumulative fit](pvt-physical-typecurve-observables.md), so corners that coincide
hide no minimum. It compares all candidates; ties choose smaller J and then
smaller S. A candidate beside an endpoint and better only by rounding gives way to
it, by the
[rule of the monthly fit](arps-general-fit.md#answer-at-an-endpoint). It is deterministic under
the same numerical environment. It is not a global-minimum proof for arbitrary
signals; it may miss minima narrower than the grid. It is not a uniqueness
guarantee. `evaluations` counts distinct cached evaluations of the profiled
function.

A common constant C=max(JU H, max yi) protects internal calculations: dividing all
rates by C multiplies the whole objective by 1/C² and changes neither minima nor
weights. Final states and metrics are recomputed through public APIs in original
units; SSE is accumulated with exact rationals of the float states. Final J comes
from fitted geometry. Conversion k→J admits relative rounding deviation <=1e-14
from J bounds; S is clamped exactly to its float bounds. There is no bound
extrapolation.

## Diagnostics and numeric domain

`JointFit` is immutable. It includes J, S, λ, q0, geometries, pressures, bounds,
feasible λ interval, selected history, states, residuals, SSE/RMSE,
`active_bounds`, sensitivities, dimensionless time range and evaluations.
`forecast(times_s)` returns `PSSState` with mean pressure, rate and cumulative
through fitted geometry and public balance. Its time domain and errors are those
of balance; the fit exponent limit does not by itself limit a later forecast.
It is not physical validation of extrapolation.

The Jacobian of q/C with respect to (log J, log S) is computed:
`[q/C (1−λt), q/C λt]`. RMS singular values are exposed as
`relative_sensitivity_min/max`; `sensitivity_ratio` is minimum/maximum, and
`diagnostic_rate_scale_m3_per_s` exposes C. They are local relative sensitivities,
not confidence intervals or uncertainty ranges. A weighted-variance determinant
avoids subtracting nearly equal quantities near range one.

`decay_span` = λ(tmax−tmin). `informative=True` requires simultaneously minimum
singular value >=1e-6, ratio >=1e-4 and decay_span >=1e-3. They are warning
thresholds of this contract, not universal statistical criteria; they depend on
the bound box through C. `active_bounds` names `J_lower`, `J_upper`, `S_lower`,
`S_upper` at logarithmic distance <=1e-8. Several may activate.
`status` is `weak_identification`, or if informative, `active_bounds` or
`interior`. A good residual does not replace these warnings nor prove the model.

The fit is rejected with `PhysicalFitError('numerical_domain')` if corner λ
ratios are not positive finite representable/distinct, if (JU/SL)tmax >1e6, or
if λ_min tmin is not positive representable. Also if JH, k transformation or
corner SH capacities are not representable in the public model. JL/JU >=1e-50
and JU H/C >=1e-50 are required to keep conditioned regression in range. Other
non-representable intermediates or intervals that invert by more than 1e-14
rounding are rejected. This conservative domain avoids interpreting underflow as
identification; it does not intend to cover all finite IEEE numbers. Final SSE
non-representable, infinite or positive rounding to zero produces `metric_range`.

Other own codes: `unsupported_geometry`, `unsupported_units`, `invalid_bounds`,
`invalid_window`, `invalid_pressure`, `invalid_observation`, `invalid_time`,
`duplicate_time`, `invalid_selection`, `invalid_rate`,
`insufficient_observations`, `history_limit`. Public geometry and balance errors
propagate. An invalid iterable may raise standard `TypeError`.

## Synthetic cases and acceptance

The [synthetic fixture](cases/pvt-physical-typecurve-joint-fit.json) declares all
units and context. J was computed independently with 80-digit Decimal using the
finite annulus formula, k=2e-13 m2, S=2e-6 m3/Pa and H=1e7 Pa.
For i=1..6, ti=i ln(2) S/J and qi=JH/2^i. Therefore pressures are pwf+H/2^i and
N=20(1−2^−i) m3. J, S and k are recovered and balance, geometry conservation,
selection, permutation and non-mutation are checked.

The noisy case uses six declared multipliers. An independent 70-digit Decimal
oracle eliminates amplitude, solves for λ stationarity by 130-step bisection in
a sign-change interval and compares J, S and SSE. An independent enumeration of
441 J/S pairs checks none improves that case's result. It does not turn this
synthetic check into a general optimality proof. The four coupled bounds and
corners, poorly identified early/short/late windows, Jacobian against central
differences, zero, null, selection, extremes and numeric errors are tested
separately.

## API example

```python
from math import exp
from wellkit._kernels.pvt.vertical_pss import VerticalPSS
from wellkit._kernels.pvt.physical_typecurve_fit import RateObservation
from wellkit._kernels.pvt.physical_typecurve_joint_fit import fit_productivity_storage

g = VerticalPSS(permeability_m2=1e-13, thickness_m=20, viscosity_pa_s=.002,
                well_radius_m=.2, drainage_radius_m=200, skin=.5,
                context='closed_disk_centered_single_phase_pss',
                permeability_unit='m2', length_unit='m', viscosity_unit='Pa*s')
j, s = g.productivity_m3_per_pa_s, 1e-6
rows = [RateObservation(t, j*1e7*exp(-j*t/s)) for t in (500,1000,2000,3000)]
fit = fit_productivity_storage(
    rows, geometry=g, initial_pressure_pa=2e7, bottomhole_pressure_pa=1e7,
    productivity_bounds=(j/2, j*2), storage_bounds=(s/2, s*2),
    fit_start_s=0, fit_stop_s=4000, pressure_unit='Pa', volume_unit='m3',
    time_unit='s', rate_unit='m3/s', productivity_unit='m3/(Pa*s)', storage_unit='m3/Pa')
assert abs(fit.productivity_m3_per_pa_s/j-1) < 1e-7
assert abs(fit.storage_m3_per_pa/s-1) < 1e-7
state = fit.forecast([0,1000])[1]
assert abs(state.cumulative_m3-fit.storage_m3_per_pa*(2e7-state.average_pressure_pa)) < 1e-10
```
