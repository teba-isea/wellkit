# Flowing-pressure schedules in a linear single-phase PSS tank

## Public route

`reservoir.forecast` is the public entry: pass contiguous `PressureInterval`
records, in Pa and s from 0 s, as `bottomhole_pressure_pa`. See
[the public contract](pvt-pss-material-balance.md#public-contract-reservoirforecast).
The kernel below also accepts psia with other volume and time labels and requires
a positive J in its original scope; the public route is SI only and also accepts
J = 0.

## Status and scope

Completes in this domain the TODO.md items at the requested base
`dbf55f801102b73a39aab3579fb46f351e4a4506`:

- L92: `Evaluation with a step flowing-pressure schedule.`
- L93: `Evaluation with piecewise linear flowing-pressure schedule.`

The branch was updated, without recreating it, to descendant base
`f306cc6888f10a4ae7cda7e921151e4c34dd2e0c`, which contains #59 already merged as
`3142a6e6ee82a8bf539d99a2cd49bbc26c5f6651`. Constant comparison uses its public API
`wellkit._kernels.pvt.pss_material_balance.pss_material_balance`. That module is
not modified nor imported by the implementation: the propagator is autonomous.

Both capabilities are complete for the following contract of **constant S/J,
absolute pressure and linear storage**. They are not generalized to arbitrary PVT,
fluid or geometry. It only adds pressure_schedule.py and its own test/spec/fixture;
without changes to TODO, neighboring modules, infrastructure, dependencies or
legacy material.

## Inputs

Storage S>0 and productivity J≥0 are supplied constant:

`S * dp_res/dt = -q`, `q=J*(p_res-p_wf(t))`.

p_res is mean pressure of the homogeneous closed tank; it is not a local spatial
pressure computed by diffusion. J is declared as already resolved PSS productivity,
without inferring geometry, skin, permeability or viscosity. S is linear storage
capacity, not a volume by itself. Its pressure dependence is not estimated.

The canonical SI system composes with #59: absolute pressure in **Pa**, time in **s**,
reservoir volume in **m3**, S in m3/Pa and J in m3/(s*Pa). Rates in m3/s and
cumulatives in m3 are **at reservoir conditions**, not surface tank volume nor
stock-tank; there is no implicit volume factor. For Pa pressure, exactly
ScheduleUnits("m3","s","Pa") is required.

It also admits absolute pressure **psia** with explicit non-empty reservoir-volume
and time labels; in that case S/J and all inputs must already be expressed in those
same compatible units. It converts no numbers or units and does not accept the
ambiguous psi label or gauge pressure. The SI case and its equivalence with an
explicitly converted psia case are tested. psia volume/time labels are caller
declarations, not dimensional checking or conversion.

It does not model multiphase, variable phase, pressure-dependent PVT/compressibility,
aquifer, external influx, heterogeneity, general geometries, well storage or
diffusion transients. Instantaneous q response to a p_wf jump is a property of the
lumped model without well storage, not validation of PSS hydrodynamics at all
frequencies. It includes no operational limits, pumps or calendar. Applicability
of constant S and J is resolved by the client.

## API, intervals and absolute pressure

```python
from wellkit._kernels.pvt.pressure_schedule import (
    ScheduleUnits, PressureInterval, evaluate_pressure_schedule,
)
r = evaluate_pressure_schedule(initial_pressure=200, storage=10, productivity=2,
    intervals=[PressureInterval(0,5,100,100), PressureInterval(5,10,50,50)],
    kind="step", queries=[(0,"right"),(5,"left"),(5,"right"),(10,"left")],
    flow_mode="production_only", units=ScheduleUnits("m3","s","Pa"))
left, right = r.states[1:3]
assert left.reservoir_pressure == right.reservoir_pressure
assert left.cumulative == right.cumulative
assert abs((right.rate-left.rate)-100) < 1e-12
```

`PressureInterval(start, stop, pressure_start, pressure_stop)` is a validated
immutable dataclass: start<stop and both absolute pressures ≥0. All numbers are
exact Python int/float, without bool/subclasses, finite and within float range.
It accepts no None, strings, NaN, infinities or integers outside float range. Axes
are kept as Fraction when validating/subtracting, including large nearby integers.
Zero absolute pressure is mathematically valid in this model; it does not mean null.

Intervals must be non-empty, ordered and **exactly contiguous**: previous stop
coincides with next start, without gaps, overlaps, implicit sorting or filling.
Initial time is start of first interval; initial pressure is declared there and
must be ≥0. Numeric origin need not be zero and dates/times are not interpreted.

- `kind="step"` requires pressure_start==pressure_stop in each interval. The value
  may jump between adjacent intervals.
- `kind="linear"` interpolates affinely between the two values of each interval.
  Zero slope and jumps between intervals are allowed: each segment's endpoints are
  declared separately. Continuity of p_wf is not forced if not supplied.

S must be strictly positive. J = 0, as accepted by #59, leaves the pressure and
the cumulative volume unchanged.

## Constant and affine analytic propagation

In a segment of duration h, let k=J/S, p_wf(u)=w0+m*u, δ0=p_res(0)−w0 and
z=k*u, 0≤u≤h. Define E=exp(−z), phi1=(1−E)/z and phi2=1−phi1, with their continuous
limits at z=0. The exact solution of the model is:

- δ(u)=δ0*E−m*u*phi1.
- Δp=p_res(0)−p_res(u)=δ0*(1−E)−m*u*phi2.
- q(u)=J*δ(u).
- ΔN=S*Δp (signed net production of the segment).

m=0 reduces exactly to the constant case: p_res=w0+(p_res(0)−w0)E,
q=Jδ0E and ΔN=Sδ0(1−E). No time discretization, reservoir-pressure interpolation
or sampled-rate integration is used. Queries inside the segment are resolved from
its initial state, do not modify propagation and do not depend on query order.

At each jump, p_res and N remain continuous; δ updates by the p_wf difference
between sides. There is no impulsive volume. q jumps by J*(p_wf_left−p_wf_right).
Δp is accumulated per segment for N=S*ΣΔp; production from a jump is not inferred.

## Query side and segment ends

`queries` is an iterable of `(time, side)` pairs, with required side `"left"` or
`"right"`. Query order and repetitions are kept. At an interior boundary, left
evaluates the ending segment and right the starting one. Inside a segment both
sides physically coincide but keep their query label.

The first start only has a right side; the last stop only left. Requesting the
other side fails with `undefined_endpoint_side`, instead of inventing a segment
before/after. Queries outside the schedule are rejected, without extrapolation or
saturation. A valid schedule and empty queries return states=(), but **the whole
schedule is validated and propagated**, including physical policy and numeric
duration.

Returns `ScheduleEvaluation(units, states)`. Each PressureState contains exact
Fraction time, side and floats flowing_pressure, reservoir_pressure, rate,
cumulative and pressure_drop. cumulative is net production since first start, not
since previous query; pressure_drop is stable cumulative drawdown with respect to
start, not the result of subtracting two exported float pressures. A nonzero
drawdown/volume may remain even if the absolute-pressure float does not change by
rounding. Conservation is verified with cumulative=S*pressure_drop and, at nominal
scales, S*(p_initial−p_res). No input is mutated.

## Non-physical differential and signed contract

`flow_mode` is required:

- `production_only`: rejects if p_res−p_wf<0 **at any point** of the schedule,
  even at an unqueried future or the right side of a jump. It does not clip pressure
  or rate to zero nor omit that segment.
- `signed`: admits q<0 as net injection in the same linear model. N may be negative
  and reservoir pressure may increase. It is an explicit signed mathematical
  contract; it adds no injection physics, other phase or changes to S/J.

In an affine segment δ'(u)=−(kδ0+m)E, of constant sign: δ is monotone and its
extrema are at segment ends. Therefore validating δ0 and δ(h) suffices for
production_only over the whole interval. At jumps the new segment's δ is validated.
Zero differential is allowed. Non-negative initial/bottomhole pressures and the
convex-combination solution keep absolute reservoir pressure non-negative.

## Stability, numeric domain and errors

Propagation uses 80-digit Decimal in a local context, without modifying the global
context. The solution remains analytic, with finite numerical evaluation.
For small z it computes phi2=z/2−z²/6+z³/24−... until the term no longer changes its
sum; it computes 1−E=z*phi1 without subtracting nearby floats. It carries δ, pressure
and cumulative drawdown separately to preserve small rates and volumes beside large
absolute pressures. It evaluates p_res through non-negative weights:
p_res(0)*E+w0*((1−E)−phi2)+p_wf(u)*phi2, avoiding cancellation in signed cases.
Times and endpoint differences are formed rationally before passing to Decimal.
It never divides by k to propagate the very-small-k case.

**k*h≤10000 in each complete interval** is required; otherwise it fails with
`scaled_duration_out_of_range`, even if queries are early or empty. There is no
hidden asymptotic clipping. Every exposed value must fit in finite float;
if a non-zero result underflows to zero it also fails with `result_out_of_range`.
Real zero is valid. Extreme inputs are arithmetic tests of the model, not validation
of physical S/J at all pressures.

Relative precision is not guaranteed in arbitrarily extreme signed cancellations
or bitwise equivalence with another implementation. Identities are compared with
declared tolerances and stable pressure_drop; clipping is not used to hide negative
signs for a physical policy. Result constructors are containers; ScheduleUnits and
PressureInterval validate their input.

ValueError with stable text: `invalid_number`, `unit_required`,
`absolute_pressure_unit_required`, `si_units_required`, `invalid_interval`,
`negative_absolute_pressure`, `invalid_schedule_kind`, `invalid_flow_mode`,
`units_required`, `positive_storage_productivity_required`,
`pressure_interval_required`, `noncontiguous_intervals`, `nonconstant_step`,
`empty_schedule`, `invalid_side`, `query_outside_schedule`,
`undefined_endpoint_side`, `scaled_duration_out_of_range`, `negative_differential`,
`result_out_of_range`. Malformed query rows or broken iterables keep their original
Python error. It returns no partial results on error.

## Synthetic cases and acceptance

[cases/pvt-pressure-schedules.json](cases/pvt-pressure-schedules.json) contains new
synthetic SI cases, without vendor data. An independent 80-digit Decimal oracle uses
the direct formula for constant m:
`p(u)=w0+m*(u−1/k)+(p(0)−w0+m/k)*exp(−k*u)`, without phi representation or its
series. Expectations are constants, not generated by calling the tested module.
An independent RK4 integration of p' and N'=q compares a linear segment.

Tests also check continuity at jumps, query limits, decay, equilibrium, segment
partition, m=0 reduction, signed/total rejection, conservation, SI/psia equivalence,
extreme axes/values and rejection of exposed overflow or underflow. Public reference
of #59 is evaluated with Pa, m3 and s for constant bottomhole pressure, comparing
pressure, rate and cumulative. That neighboring module was neither recreated nor
edited.

The PR records effective base, exact SHA and results of full suite from source and
against a wheel installed without dependencies in a clean venv. The installed test
uses Python -I outside the checkout and portable copies of tests/specs, verifying
import from site-packages without source on sys.path. Another evaluator, Python
versions or operating systems are not verified. No PR merge or CI retries.
