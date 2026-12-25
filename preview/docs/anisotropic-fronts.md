# Sampled fronts with pore clock in a homogeneous SPD model

**Not in wellkit because** the same evidence is missing as for the [streamlines](anisotropic-streamlines.md). **It would come back with** the same solved case.

## Status and scope

The pipeline behind `sweep.fronts`: constant volumetric rates at reservoir
conditions, a constant SPD tensor, supplied uniform thickness and porosity,
numerical trajectories with metric capture and positions interpolated at the
requested times. It admits m, day and m3/day. It is stable with `Isotropic()`
permeability in Wellkit; with `Anisotropic` it is in `wellkit_preview.sweep.fronts`.

A front here is a set of identified particle positions, not a spatial polygon or
continuous saturation front. It is not a multiphase, heterogeneous, compressible
or field-calibrated model. It computes neither allocation nor weights. The
specification and fixture are synthetic, without external data or software.

## Affine clock derivation

Let K be SPD, `C=K/sqrt(det K)` and `C=A*A^T` with det A=1, as in the anisotropic
lines model. A physical coordinate is written `p=o+A*xi` with a single origin o.
For signed rates q_i, constant thickness h and porosity phi:

```
v_metric(xi) = sum_i q_i*(xi-xi_i)/(2*pi*h*phi*|xi-xi_i|²)
v_physical(p) = sum_i q_i*(p-p_i) /
    (2*pi*h*phi*sqrt(det K)*((p-p_i)^T*K^-1*(p-p_i)))
```

The second equation comes from Darcy: grad(log(rho))=K^-1*d/rho²; multiplying by
K produces d/rho², with rate normalization sqrt(det K). Since
`|xi-xi_i|²=d_i^T*C^-1*d_i=sqrt(det K)*d_i^T*K^-1*d_i`, it follows exactly:

```
v_physical(o+A*xi) = A*v_metric(xi)
```

Normalization det A=1 preserves area, pore volume `h*phi*dArea` and rates q_i
between frames; h/phi do not change. It is not enough to multiply a normalized
vector by A and treat it as physical velocity: magnitude
q/(2*pi*h*phi*r) is preserved and the whole vector is transformed.

If an exact trajectory satisfies `dxi/dt=v_metric`, then
`dp/dt=A*dxi/dt=v_physical`, with **the same t**. On that trajectory:

```
ds_metric = |v_metric|*dt
ds_physical = |A*v_metric|*dt
integral ds_metric/|v_metric| = integral ds_physical/|v_physical|
```

It is not claimed that A preserves lengths or velocity norms. On an approximate
polyline with unit metric tangent T, the physical quadrature would be
`integral |A*T|*ds_metric/|A*v_metric|`; the metric integrates
`ds_metric/|v_metric|`. They coincide when T is parallel to the field and converge
to the same solution when refining a convergent trajectory. The implementation
keeps the metric clock of the numerical approximation, with that declared geometric
error; it does not presume exact equality of both integrals on every Euler segment.

## Inputs

```python
from math import pi
from wellkit.sweep import (
    PermeabilityTensor, RadialWell, TimingControls, TraceControls, WellField,
)
from wellkit_preview.sweep import Anisotropic, fronts

result = fronts(
    WellField(wells=[RadialWell("I", 0, 0, 10*pi), RadialWell("P", 20, 0, -10*pi)],
              coordinate_space="projected", length_unit="m", rate_unit="m3/day",
              rate_basis="reservoir"),
    [0, 1, 5, 100],
    permeability=Anisotropic(tensor=PermeabilityTensor(4, 0, 1, tensor_unit="relative"), origin=(0, 0)),
    thickness=10, porosity=.25, time_unit="day",
    controls=TraceControls(metric_bounds=(-5, -5, 25, 5), seed_count=2,
                         metric_seed_radius=1, metric_step=2, metric_stop_radius=.5,
                         max_steps=30, cancellation_tolerance=1e-12),
    timing_controls=TimingControls(max_panel_length=.1, max_panels=100000,
                               exclusion_radius=.25, minimum_speed=0,
                               stagnation_tolerance=1e-12, minimum_forward_cosine=.9),
)
assert all(position.point is None for position in result.fronts.fronts[-1].positions)
```

All keyword arguments are required, except cancel=None. Wells and dictionaries are
copied; results and records are immutable. Controls require exactly the example
keys, without extra keys or implicit defaults. Validations of each reused API are
preserved.

The pipeline uses a single physical origin, the same tensor and the same rates in
each phase. It transforms well positions to xi once to build MultiwellModel;
trace_anisotropic uses the same transformation for tracing. h and phi are explicit,
h>0, 0<phi<=1, without bool/non-finite values; signed rates at reservoir
conditions, with at least one positive injector. Each well keeps a unique identity.

The implemented common unit domain is **m, day, m3/day**. Other units are rejected,
even if an individual API admits them. ft3/day is not relabeled as m3/day to
bypass tracer validation. The caller can convert data to this domain before
calling; conversions are not hidden.
coordinate_space requires projected, rate_basis requires reservoir. The API cannot
detect mislabeled surface rate or lat/lon: the caller guarantees provenance, same
revision, projection and volumetric basis.

## Phases and auditable output

1. Validate physical parameters, controls and requested times, materializing
   requests once even if they are a generator. Times follow the strict
   non-negative/increasing contract of fronts_at_times.
2. Trace with trace_anisotropic. Seed, step, capture and rectangle are in xi.
   Their physical images are ellipses/variable steps/parallelograms. No physical
   circular capture or impermeable field boundary is attributed.
3. Time **the metric lines** with time_streamline and metric MultiwellModel.
   An anisotropic physical line is not passed to the isotropic time model.
   Exclusion_radius and max_panel_length are metric lengths; minimum_speed is
   metric velocity norm in m/day, not physical norm. Segment exclusion, stagnation,
   orientation and node velocity bound checks are kept, besides the panel limit.
   Exclusion should be smaller than capture radius to avoid floating discrepancies
   at the endpoint. It is not adjusted automatically.
4. Map each known sample to o+A*xi, keeping time **exactly** as float, not
   recomputing it from physical distance. Arrival classification, termination and
   incomplete information from the time adapter are preserved.
5. Call fronts_at_times on physical samples with the same units.
   An affine transformation commutes with linear interpolation, so mapping a
   metric interpolated position gives the same physical position up to rounding.

SweepFronts contains trace (both line representations), metric_model (including
q/h/phi/units), timed_lines and fronts. Each TimedLine keeps source_id, seed_index,
metric_timing and physical_path. metric_timing delivers metric distance, panels
and clock; physical_path has physical TimedPoint, target_id and end_kind. Metric
distance is not labeled physical length. Path identities are generated as
`len(source_id):source_id:seed_index`, without delimiter collisions in names;
source_id/seed_index fields remain available without parsing that string.

All seeds use t=0 at their initial position: particles released at the same
relative temporal origin. It is not injection time from a singular center nor a
calendar date. Positive cumulative times must grow strictly; quadrature or
stagnation errors fail without partial output. Times are not invented for lines
that cannot be safely timed.

After the last time of a trajectory, fronts returns position None with
after_arrival/after_termination/beyond_data. Before the start it is also None;
there is no extrapolation or endpoint freezing. Cancellation returns only the
generated prefix, marked incomplete by the adapter and auditable in trace. No
trajectories are fabricated for seeds that were not generated.

## Paths with gaps

`map_timed_paths(metric_paths,*,tensor,origin)` is also public. It accepts already
timed TimedPath; it converts known positions and keeps None, times, identities,
target and final condition. It does not skip gaps or invent times.
It is a geometric operation: it does not prove external times come from Darcy.
The caller must justify that provenance; anisotropic_fronts builds it through the
described physical composition.

Output can be passed to fronts_at_times with common units/temporal origin.
A missing sample blocks both adjacent intervals, as before. Known arrivals and
terminations require a known final endpoint. Gaps, a start after t=0, termination
and arrival without extrapolation are tested. The self-tracing pipeline creates
no gaps: if integration fails, it does not hide them with None.

## Synthetic cases and acceptance

Synthetic fixture `specs/cases/pattern-anisotropic-fronts.json`: K=diag(4,1),
A=diag(sqrt(2),1/sqrt(2)), physical source 0 and sink at x=20, rates ±10*pi,
h=10 and phi=.25. In metric, L=20/sqrt(2), k=q/(2*pi*h*phi)=2. For a=1 and
b=L-.5, arrival is compared against the independent antiderivative:

```
1/v_metric = x*(L-x)/(k*L)
T(a,b) = [L*x²/2-x³/3]_a^b/(k*L)
```

The oracle uses 60-digit Decimal and L=sqrt(200), without numerically integrating
the code field. That antiderivative is inverted by high-precision bisection to
check interior physical positions on days 1 and 5 (interpolation error <.003 m).
Physical seed sqrt(2), physical capture `20-.5*sqrt(2)`. Another line exits through
the boundary: it is timed as terminated, not arrival. After both, None.

Isotropy K=cI reproduces **exactly** the direct composition of previous APIs,
including times, samples and fronts. A rotated tensor `[[2.5,1.5],[1.5,2.5]]` with
origin (100,-200) is compared with a metric collinear pair of L=10 and an
independent rational antiderivative. Also `A*v_metric=v_physical` is verified at
points off that axis using the physical Darcy field, without comparing norms as if
equal.

On the metric semicircle R=5, from theta=pi-.3 to .3, the exact time is
`25*cos(.3)` days. It is transformed to the physical ellipse and
`ds_physical/|v_physical|` is independently integrated in theta parameter with
Simpson of 2048 panels: it matches that oracle with tolerance 1e-10 days. Metric
timing of polylines of 8/16/32/64 segments, then mapped, reduces error about four
times per refinement; final error <.005 days. Each sample time is kept exactly on
mapping. This compares the continuous clock and discrete convergence, without
promising exactness of a finite polyline off alignment.

Cancellation, incompatible units, shared origin, non-physical parameters,
incomplete controls and non-increasing times are also tested. Analytic axis
tolerances: 1e-11 days; fields, mapping and affine interpolation: 1e-12; the cited
convergence scales correspond only to analytic cases.

## Rejections

AnisotropicFrontError(ValueError) exposes codes invalid_tensor, invalid_settings,
invalid_well, invalid_path, no_injector and incompatible_pipeline_units. Reused
validations keep AnisotropyError, StreamlineError, MultiwellTimeError and FrontError
with their public codes. Omitting required parameters raises TypeError. It does
not retry with more permissive tolerances.

Euler tracing, Simpson quadrature and interpolation samples must be refined
separately. The transformation may amplify physical errors through its conditioning.
Global precision near separatrices or stagnation, or for nearly singular tensors,
is not demonstrated. Float limits, exclusions and numeric guarantees of previous
modules are preserved. The result is not an exact continuous front, a multiphase
front or evidence of field parity or external parity.

Distribution validation installs the wheel without dependencies in a new venv,
copies suite/fixtures outside the checkout and runs Python `-I`. After installing
the package, run `python -m unittest discover -s tests`.

## Stability and evidence

`sweep.fronts` rejects a first argument that is not a `WellField` with
`invalid_well_field` and a permeability that is not a known record with
`invalid_field`.

The evidence for `Isotropic()` is in [multiwell time](../../specs/pattern-multiwell-time.md#stability-and-evidence),
and what is missing for `Anisotropic` in [anisotropy](anisotropic-streamlines.md#evidence).
