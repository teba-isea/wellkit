# Physical radial transit of an isolated injector

## Status and scope

Autonomous model for a single injector with constant volumetric rate **at
reservoir conditions**, in a homogeneous, isotropic and incompressible medium,
with constant supplied thickness and porosity. Radial advective outward movement
of a fluid particle in the connected pore space.

There is no multi-well integration, time superposition, arbitrary trajectories,
anisotropy, pressure, variable mobility, compressibility, dispersion, gravity,
multiphase flow or saturation fronts. Surface volume is not translated to
reservoir conditions. The radial case has an analytic solution, so no numerical
integrator is introduced and no field simulation is chosen.

«Pattern streamlines of a producer–injector sweep», «Advancing sweep fronts at
requested times» and «Producer–injector allocation factors from the sweep» remain
**partial/open**. «Pattern geometry: contours, areas and distances» is not closed
either (see [local WGS84 geometry](pattern-geodesic.md)).
This physical case validates a radial subset and does not complete another item.
Contract, fixture and tests are synthetic and require no external software or data.

## Derivation and dimensions

Let q>0 be volume injected per time at the reservoir, h>0 thickness and
0<phi<=1 the connected porosity fraction occupied by the considered fluid.
A single incompressible fluid is assumed, with uniform horizontal radial flow
over thickness and without sources, sinks or compressible storage in the annulus.

The gross cylindrical area at radius r is `A=2*pi*r*h`. Volumetric conservation
gives Darcy flux (superficial velocity) `u=q/A`. The effective pore passage area
of the continuum is `phi*A`; the mean pore velocity is:

```
v_p(r) = u/phi = q/(2*pi*r*h*phi)
dr/dt = v_p(r)
dt = (2*pi*h*phi/q)*r*dr
Delta_t = (pi*h*phi/q)*(r1²-r0²),     0 < r0 <= r1
```

The same time is obtained from advective storage: the annulus pore volume is
`pi*h*phi*(r1²-r0²)`, and filling it by q takes that volume divided by q.
Permeability is not needed for this kinematic relation with **imposed** q;
the pressure required to maintain it is not solved nor is injection feasibility
in a particular reservoir guaranteed.

Dimensions, with length L and time T:

- q: L³/T; h and r: L; phi: dimensionless.
- u and v_p: L/T. They differ by the factor phi.
- Radial distance r1-r0: L; transit time: T.

Velocity is not a normalized direction nor a distance by itself.
The interval mean speed `(r1-r0)/Delta_t` generally does not match pore velocity
at either endpoint. Time zero at r0 is a relative origin, without claiming it is
the injection start instant at r=0. The r=0 singularity is excluded; the caller
chooses a positive r0 where the continuous radial model applies. There is no well
radius or hidden correction.

## Inputs

Import from `wellkit.sweep`:

```python
from math import pi
from wellkit.sweep import (
    RadialInjector, radial_travel_time,
)
model = RadialInjector(reservoir_rate=10*pi, thickness=10, porosity=.25,
                       length_unit="m", time_unit="day", rate_unit="m3/day",
                       rate_basis="reservoir")
v = radial_travel_time(model, start_radius=1, end_radius=1)
travel = radial_travel_time(model, start_radius=1, end_radius=3)
assert abs(v.start_pore_speed - 2) < 1e-12
assert abs(travel.elapsed_time - 2) < 1e-12
assert travel.distance == 2
```

`RadialInjector` is immutable. All its arguments are keyword-only and required,
without defaults. reservoir_rate, thickness and porosity are finite positive
Python int/float without bool, converted to float. Porosity greater than 1 is
rejected: a fraction is required, not a percentage such as 25. Zero or negative
rate is rejected; a sink is not this isolated injector model.

`rate_basis` must be exactly `reservoir`; `surface` and `stock_tank` are not
admitted. The API cannot detect a mislabeled surface rate: coherent provenance
and thermodynamic conditions are the caller's responsibility. There are no
formation-volume factors, losses or PVT conversions.

`length_unit` admits exactly `m` or `ft` (international foot).
`time_unit` admits `s`, `h` or `day`; one day represents 24 hours.
`rate_unit` must be exactly `length_unit + "3/" + time_unit`, for example:

| Length | Time | Required rate |
| --- | --- | --- |
| m | day | m3/day |
| m | s | m3/s |
| ft | h | ft3/h |

All six coherent combinations are admitted. bbl/day, degrees, years or mixes of
feet with m3/day are not accepted. There are no implicit conversions. To use feet,
the caller converts radii and thickness by `1/.3048` and volume by the cube of
the same factor. To go from day to second, divide q by 86400: numeric time
increases by 86400 and numeric velocity decreases by 86400.

To query pore velocity at a radius, pass that radius as `start_radius` and
`end_radius` and read `start_pore_speed`. The unit is in `velocity_unit`, for
example `m/day`. Velocity is positive outward magnitude; no geographic direction
is attributed nor x/y position computed.

`radial_travel_time(model, *, start_radius, end_radius)` validates positive finite
radii and `end_radius >= start_radius` after conversion to float. Returns
`RadialTravel(start_radius, end_radius, distance, elapsed_time, start_pore_speed,
end_pore_speed, length_unit, time_unit)`, with velocity_unit property.
Equal radii produce zero distance/time and equal velocities; they are not an
additional valid time segment for an API requiring increasing times.
Reverse order is rejected, without taking absolute value or producing negative
time. All results are immutable and there is no persistent state.

## Explicit composition and separation from fronts

For an increasing succession of positive radii on a radial ray, the caller can
compute cumulative times from a fixed r0 and build TimedPoint of the fronts API.
No previous API is modified:

```python
from wellkit._kernels.patterns.fronts import TimedPoint, TimedPath, fronts_at_times
samples = [TimedPoint(radial_travel_time(model, start_radius=1, end_radius=r).elapsed_time,
                      r, 0) for r in (1, 2, 3)]
path = TimedPath("radial", samples, "incomplete")
fronts = fronts_at_times([path], [samples[1].time, samples[-1].time, 3],
                         coordinate_space="projected", length_unit="m", time_unit="day")
```

Here x=r and y=0 explicitly define the ray and spatial origin. For an injector
at another origin the caller translates/rotates that ray. The formula cannot be
applied to points of a curved trajectory as if they were cumulative radii.
Times of different wells are not summed nor is this velocity applied to the
multi-well normalized streamlines field.

Analytic times are input to temporal interpolation. Between samples, the fronts
API linearly interpolates positions by time; the actual radial model gives
`r(t)=sqrt(r0²+q*t/(pi*h*phi))`, which is not linear. Therefore the interpolated
front is a sampling approximation, even though each sample time is analytic.
Refining samples improves that case, but does not turn interpolation into an
exact or multi-well solution. An end of supplied radii is declared incomplete,
not arrival at a producer. The computed float times are reused to request exact
endpoints; they are not rounded to nominal times.
After the last datum, fronts keeps position absent, without extrapolation.

## Numerical calculation, errors and evidence

To avoid subtracting large squares, evaluate:

```
r1²-r0² = (r1-r0)*r1*(1+r0/r1)
```

Positive products/quotients are accumulated by separating binary mantissas and
exponents with math.frexp/ldexp. Thus r1² or q/(h*phi) need not be representable
separately when the final result is. There is no exact arithmetic or decimal
rounding: double-precision float and math.pi are used.
A strictly positive quantity that underflows to zero, or one that overflows,
produces an error; zero velocity or false zero time is not reported for a positive
interval. Both endpoint velocities are computed, and the call fails if either is
not representable, even if time was. A positive subnormal result is admissible
with limited precision.

`TravelTimeError(ValueError)` exposes `.code`, without partial results:

| code | Condition |
| --- | --- |
| invalid_parameter | Invalid rate/thickness/porosity, including signs and phi>1 |
| invalid_rate_basis | Basis other than reservoir |
| invalid_unit | Length or time not admitted |
| incompatible_units | Rate different from declared length³/time |
| invalid_model | Object other than RadialInjector |
| invalid_radius | Non-finite, non-numeric, bool, zero or negative radius |
| inward_interval | End radius smaller than start radius |
| unrepresentable_result | Positive time or velocity outside float range |

Omitting required arguments raises TypeError. Precision already lost converting
inputs is not recovered: distinct integers may collapse to the same float radius.
An unrepresentable radius change cannot be distinguished from equal radius.
There is no estimate of physical model error nor validation of its assumptions.

Portable fixture: `specs/cases/pattern-travel-time.json`. q=10*pi m3/day, h=10 m,
phi=.25, radii 1 to 3 m. Then `v_p=2/r` m/day,
`Delta_t=(r1²-r0²)/4` day. Distance 2 m, time 2 days, velocities 2 and 2/3 m/day.
The inverse trajectory from r0=1 is `r=sqrt(1+4*t)`.

Public tests compare pore-volume and time oracles, q continuity, interval
additivity, difference from Darcy flux, parameter scales, m/ft and day/s
conversion, equal/inverted radii, singularity and numeric range.
Trapezoidal quadrature of 1/v is exact in this model due to its linear dependence
on r; it is compared with the analytic formula without introducing multi-well
integration. Composition with fronts tests the independent inverse at interior
times: with 2/4/8 radial segments error decreases and final maximum error is less
than .007 m. No global convergence rate is claimed.

Test-declared tolerances: 1e-12 absolute on ordinary magnitudes, 1e-8 for times
converted to seconds, 1e-15 for speed in m/s, 1e-10 for differential quotient and
1e-14 relative in an extreme-range case.
Distribution validation installs the wheel without dependencies in a new venv
and runs copied suite/fixtures outside the checkout with Python `-I`.
After installing the package, run `python -m unittest discover -s tests`.

## Stability and evidence

`sweep.radial_travel_time` is stable. Evidence:
[USGS Water-Resources Investigations Report 90-4102](https://pubs.usgs.gov/wri/1990/4102/report.pdf),
page 15, the volumetric method of equation 7, `r = sqrt(Qt/(pi*n*H))`. Its
example (equation 8) has Q = 1,990,675 ft3/yr, n = 0.2 and H = 15 ft, and prints
460 ft after 1 year and 2,055 ft after 20 years. Wellkit's time to those radii
matches within what rounding the radius to the foot allows. The page prints
3.1459 for pi; the printed radii agree with the usual value. The report treats
flow toward a pumping well, whose radial time equals that of an injector with the
same rate.
