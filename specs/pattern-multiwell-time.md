# Multi-well pore time on supplied polylines

## Status and scope

Autonomous core of **signed reservoir** volumetric rates, uniform in time, on a
homogeneous isotropic plane with constant supplied thickness h and porosity phi.
Single incompressible fluid and advective transport, without dispersion or
saturation effects. q>0 emits and q<0 absorbs. The field is radial superposition
on the open plane, without pressure boundary conditions or barriers; the tracer
rectangle only limits its lines, not the physical field.
Rate balance is not required; a total net rate may flow to infinity.

The public tracer API is connected to times, fronts and allocation through an
explicit adapter. None of those APIs is modified. Thickness, porosity, volumetric
basis, losses or surface conversions are not inferred.
There is no anisotropy, geodesy, calendar, multiphase flow or field calibration.

In the declared discrete scope, the tested isotropic chain delivers positions at
requested times and factors by seed counting, including termination without
arrival. It **does not close the general items** «Streamlines of a
producer–injector sweep», «Advancing sweep fronts at requested times» and
«Producer–injector allocation factors from the sweep»: they remain partial.
Fronts is sample interpolation, and allocation remains the equal-weight seed
convention, not per-tube flow integration. Uniform angular seeds at finite radius
do not guarantee equal physical weights under influence of other wells.
Anisotropy is outside even this model. No additional item is marked complete;
nor WGS84 geometry.

## Velocity and time

Volumetric conservation on a cylinder of radius r around an isolated radial well:
gross area `2*pi*r*h`, pore area `phi*2*pi*r*h`. Its pore-velocity contribution is
q divided by that latter area, in radial direction with the sign of q. The adopted
isotropic superposition is:

```
v(p) = sum_i q_i*(p-p_i)/(2*pi*h*phi*|p-p_i|²)
T = integral_path ds/|v(p)|
```

The tracer's formal field has the same direction if all rates and coordinates are
coherent with this model: the common positive factor
`1/(2*pi*h*phi)` does not alter directions. Here the physical velocity scale is
conserved, not the normalized direction used as if it had L/T units.
Rate: L³/T; pore velocity: L/T; ds: L; transit: T. Individual radial times or
velocity magnitudes are not summed: vectors are summed first.

Time is zero at the first supplied point (normally the seed), not at the singular
injector center. Integrating ds/|v| over a polyline approximates a physical
transit time only if that polyline approximates a forward streamline. It does not
solve the true trajectory or pressure field. The angular check described below
detects incompatibilities, but does not replace studying tracer convergence.

## Inputs

Import from `wellkit._kernels.patterns.multiwell_time`:

```python
from math import pi
from wellkit._kernels.patterns.streamlines import RadialWell
from wellkit._kernels.patterns.multiwell_time import MultiwellModel, integrate_path

model = MultiwellModel(
    wells=[RadialWell("I", 0, 0, 10*pi), RadialWell("P", 10, 0, -10*pi)],
    thickness=10, porosity=.25, coordinate_space="projected",
    length_unit="m", time_unit="day", rate_unit="m3/day", rate_basis="reservoir",
)
settings = dict(max_panel_length=.1, max_panels=100000, exclusion_radius=.25,
                minimum_speed=0, stagnation_tolerance=1e-12, minimum_forward_cosine=.9)
timing = integrate_path(model, [(1, 0), (9, 0)], **settings)
assert abs(timing.elapsed_time - 118/15) < 1e-12
```

`MultiwellModel` is immutable, with all keyword arguments required.
It copies and orders wells by identity; requires RadialWell from the public API,
unique identities and at least one non-zero rate. Coincident wells of distinct
identities are summed separately; they may cancel the field. A zero-rate well is
ignored in both velocity and exclusions. h>0 and phi in (0,1], as a fraction,
without percentages. Finite Python int/float numbers without bool, converted to
float.

coordinate_space must be projected and rate_basis must be reservoir.
length_unit admits m or ft; time_unit admits s, h or day. rate_unit must be
exactly length³/time (`m3/day`, `ft3/s`, etc.). All coordinates, lengths and rates
must be coherent, at reservoir conditions. Numbers are not converted when labels
change; bbl/day or incompatible mixes are rejected. An international foot is .3048
m; a day is 86400 s. Tests manually convert both volume and length and time in all
six combinations. Mislabeled coordinates or surface rates cannot be detected.

`velocity_at(model, point)` returns PoreVelocity(vx,vy,speed,length_unit,time_unit).
It inspects the field: it may show speed=0 at a stagnation point; evaluating an
active center fails. It does not by itself apply exclusion or velocity limits.

`integrate_path(model, points, *, max_panel_length, max_panels, exclusion_radius,
minimum_speed, stagnation_tolerance, minimum_forward_cosine)` requires all
controls explicit:

- points: non-empty iterable of finite planar pairs. No gaps. A single valid
  position gives zero time/distance; equal consecutive points are rejected.
- max_panel_length > 0: desired maximum panel length, in length_unit.
- max_panels: integer from 1 to 1000000, total budget for that trajectory.
- exclusion_radius > 0: common exclusion disk of **all** active wells.
  The trajectory may touch its boundary but not enter. It is not a capture radius
  nor chosen automatically from the tracer.
- minimum_speed >= 0: absolute threshold in length_unit/time_unit.
- stagnation_tolerance in [0,1): relative vector-cancellation threshold, compared
  with the sum of contribution magnitudes at each node.
- minimum_forward_cosine in [0,1): minimum cosine between segment and velocity,
  checked at start, midpoint and end of each panel. .9 admits approximately
  25,8 degrees of local deviation; no implicit tolerance is selected.

## Exclusions, stagnation and quadrature

Before integrating, each **complete** segment is examined: minimum geometric
distance to any active well center must be at least exclusion_radius.
Checking endpoints is not enough. This avoids crossing wells or singularities
with a large step. On tracer data exclusion smaller than the declared capture
radius is recommended: no tolerance is secretly adjusted to compensate rounding.
Geometric comparisons use float, without exact predicates.

Each segment of length l is divided into `ceil(l/max_panel_length)` equal panels.
The global budget is validated before quadrature. In each panel v and |v| are
evaluated at endpoints and midpoint. Velocity <=minimum_speed, relative
cancellation `|v| <= stagnation_tolerance*sum_i |v_i|` or direction below the
minimum cosine are rejected. Reversing a trajectory does not produce valid
transit time.

Nodes alone are not trusted to avoid a zero velocity. The Jacobian norm of a
well's radial contribution is bounded by `|q_i|/(2*pi*h*phi*r²)` (its radial/
tangential eigenvalues have equal magnitude). For minimum distance d_i from the
whole panel to each well:

```
B = sum_i |q_i|/(2*pi*h*phi*d_i²)
|v(p)| >= |v(mid)| - B*panel_length/2
```

This lower bound is required to be strictly greater than minimum_speed.
If not certified, it is rejected with uncertified_panel; the caller may refine
max_panel_length. It is a conservative condition: a safe but thick panel may fail.
In exact arithmetic the bound rules out zeros inside the panel; the implementation
keeps float geometric and arithmetic limitations. Relative tolerance and angular
alignment are checked at nodes, not additional continuous certificates. Real
stagnation is not crossed or replaced by an invented minimum velocity.

Panel time is approximated by Simpson:
`dt=(panel_length/6)*(1/|v_left|+4/|v_mid|+1/|v_right|)`.
Positive times are summed, storing samples at each panel endpoint, including all
original vertices. There is no hidden adaptation, guaranteed error estimator or
extrapolation to the well center. Each cumulative time must increase strictly as
float; a contribution that does not change the clock produces an error instead of
samples with repeated times.

`PathTiming(samples,distance,elapsed_time,panels,length_unit,time_unit)` is
immutable. samples is a tuple of TimedPoint from the fronts API, starting at t=0;
distance sums geometric lengths, elapsed_time sums quadratures. They are kept as
separate magnitudes. No partial result is returned on error.

## Adapter to tracer, fronts and allocation

`time_streamline(model,line,*,path_id,**integration_settings)` requires Streamline
from the public API and an explicit non-empty path identity. It validates declared
positive source, non-negative index and correctly signed target.
Returns TimedSweepLine(path,outcome,timing): path is TimedPath for fronts;
outcome is SeedTermination for `sweep.allocate`. Explicit adapter policy:

| Tracer termination | end_kind/status |
| --- | --- |
| producer_reached | arrived; keeps declared negative target_id |
| boundary, outside_bounds, source_encounter | terminated; no producer target |
| cancelled, max_steps, stagnation, no_progress | incomplete; no producer target |

source_encounter validates positive target. Other states without encounter cannot
declare target_id. A classification does not authorize violating exclusions or
stagnation: if the whole line cannot be timed, the adapter fails.
A line ending at a zero-velocity point does not receive a fictitious time.

The caller guarantees that tracer rates, coordinates and units correspond to the
physical model: Streamline does not contain all that provenance, so the adapter
cannot verify it retrospectively. It also does not revalidate the tracer capture
criterion from a hidden arrival radius. Units admitted by each previous API remain
intact: the end-to-end example uses m, day and m3/day; other units may need explicit
conversions before delivering rates to allocation.

path is passed to `fronts_at_times` with coherent units and requested times. That
API interpolates linearly in time between samples, does not integrate a new curve;
it keeps absence before/after its interval. For exact endpoints, returned float
times are used, not rounded versions. Outcomes are passed to `sweep.allocate` with
net rates and **total** declared seed population.
A failed integration is not silently omitted or turned into arrival.
Seeds not traced due to cancellation remain absent for the denominator.
The clock does not alter counting, factors or allocation accounting closure.

## Synthetic cases and acceptance

Fixture `specs/cases/pattern-multiwell-time.json`: source (0,0), sink (L,0),
rates +q/-q, L=10, q=10*pi, h=10 and phi=.25; `k=q/(2*pi*h*phi)=2`.
On the interior axis, the superposition is positive:

```
v_x = k*(1/x+1/(L-x)); v_y=0
1/|v| = x*(L-x)/(k*L)
T(a,b) = [L*x²/2-x³/3]_a^b/(k*L)
```

Between a=1 and b=9, time 118/15 days, distance 8 m, velocity .8 m/day at x=5
and 20/9 m/day at the extremes. The test uses an independent rational
antiderivative (Fraction), besides fixture values. Simpson integrates that
polynomial exactly up to rounding; each cumulative panel time is also compared.

There is also an independent curved oracle. On the upper semicircle
`p(theta)=(R+R*cos(theta),R*sin(theta))`, R=L/2, decreasing theta:

```
v = (k/R, -k*cot(theta)/R)
|v| = k/(R*sin(theta)); ds = R*|dtheta|
T = (R²/k)*(cos(theta_end)-cos(theta_start))
```

Velocity is tangent to that circle toward the producer. With theta_start=pi-.3
and theta_end=.3, time is `25*cos(.3)=23.88341222814015` days.
Approximating the arc with 8/16/32/64 segments and maximum panel .1, time errors
are approximately .298734/.075168/.018823/.004708 days: they decrease about a factor 4
when refining geometry.

On the **same** 16-segment polyline, maximum panels
.8/.4/.2/.1/.05/.025 reduce successive differences about 16 times, like Simpson
in this smooth domain. The last two times differ by less than 5e-10 days, but
still differ from the real arc by more than .07 days. Quadrature convergence does
not eliminate geometric error nor prove exactness of any trace.

The end-to-end test generates two seeds with trace_streamlines: one reaches
x=9.5 and another exits through the boundary. Both are timed; an interior front
is validated against the polynomial oracle (error <.001 m), exact arrival and
subsequent absence for arrival and termination. Allocation receives one arrival
from two seeds: fraction .5, factor .5 and half injection unassigned, with
accounting closure. No arrival is invented for the boundary exit. Incomplete
classification is also checked.

Additional tests: reduction to the analytic radial case, additivity, one sample,
exclusions crossing segment interior, stagnation/cancellation, uncertified panel
and its refinement, reverse direction, zero rate, units, translation, thickness
scale, budget and invalid inputs.

## Rejections

MultiwellTimeError(ValueError) exposes `.code`:
invalid_coordinate_space, invalid_rate_basis, invalid_unit, incompatible_units,
invalid_parameter, invalid_well, duplicate_well, empty_field, invalid_model,
invalid_point, empty_path, degenerate_segment, invalid_setting, invalid_limit,
budget_exceeded, singularity, exclusion_crossing, stagnation, misaligned_path,
uncertified_panel, nonincreasing_time, invalid_line, invalid_identity and
nonfinite_result. Missing required arguments raise TypeError.

Codes describe total rejections, not a partially valid simulation.
Arithmetic is float, with math.fsum in vector sums and quadratures. Non-finite
results or intermediates are rejected; using the whole representable range when
intermediates overflow is not guaranteed. Extreme scales may lose contributions
through underflow or coordinate resolution: that information is not recovered.
The velocity threshold does not replace physical validation.

Ordinary analytic tolerances are 1e-12, unit tolerances 1e-12 relative; the
convergence thresholds indicated above correspond only to those tests.
Global precision near separatrices or with any well configuration is not
validated. Inputs are not field data or results from an external engine.
Distribution validation installs the wheel in a new venv and runs the copied
suite with fixtures outside the checkout using Python `-I`.

## Stability and evidence

`sweep.fronts` is stable with `Isotropic()` permeability and takes a
`sweep.WellField`, the requested times, `thickness`, `porosity`, `time_unit`,
`controls` and `timing_controls`.

Evidence: M. J. Lippmann and C. F. Tsang,
[Ground water use for cooling: associated aquifer temperature changes](https://digital.library.unt.edu/ark:/67531/metadc846373/m2/1/high_res_d/1030568.pdf),
US DOE report, OSTI 1030568, after Tsang et al. (1977) and Gringarten and Sauty
(1975). Table 2 gives a thickness of 50 m, porosity 0.20 and volumetric heat
capacities of 1.0 for water and 0.5 for rock. With a rate of 1e4 m3/day, Table 3
prints analytical thermal breakthrough times of 2.15, 4.83 and 8.59 years at
500, 750 and 1000 m. The report's Equation 1 gives the ratio of water-swept to
heated volume, 3 for these properties. The water arrival time that Wellkit
computes, multiplied by that ratio, is compared with the printed values within
0.2 %. The ratio comes from the report, not from Wellkit.

The printed values differ from the report's own closed form (Equation 2) by up to
0.17 %, more than their rounding; the cause was not found. Wellkit agrees with
Equation 2 within 0.05 % in this case. The case covers the straight line between
the wells and a balanced pair only. Uncertainty in thickness, porosity, rates
and homogeneity is not estimated.
