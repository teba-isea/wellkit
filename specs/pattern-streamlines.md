# Streamlines of a planar radial superposition

## Status and scope

Stable through `sweep.trace` with `Isotropic()` permeability. A geometric model
of point sources and sinks on an isotropic plane, bounded by a rectangle and stop
disks. It computes no transit time, fronts or rate allocation; those have their
own contracts. It does not cover geodesy, losses, formation-volume factors or
rates that change with time. No equivalence with any external engine is claimed.

There are no pattern contours, field metrics, anisotropy, fitted coefficients
or real data in this model.

## Autonomous derivation

For a point source of intensity q, imposing a formal constant radial flux q
through each circle gives `2*pi*r*F_r = q`, then `F_r = q/(2*pi*r)`.
Its vector direction is `(q/(2*pi))*(p-p_i)/|p-p_i|²`. Positive q emits;
negative q absorbs. Linear superposition of these fields defines this model.
The common positive factor `1/(2*pi)` does not change integral curves, so it
is evaluated:

```
F(p) = sum_i q_i * (p-p_i) / |p-p_i|²
T(p) = F(p) / |F(p)|
dp/ds = T(p)
```

s is geometric path length, without time meaning. F is not identified with pore
velocity: thickness, porosity and a physical mobility model are missing.
Intensities are received already resolved in one unit, without reconstructing
volumes, net production or multipliers.

Another equivalent derivation is the gradient of potential
`Phi(p) = sum_i q_i*log(|p-p_i|)`. Each potential is harmonic outside its
singular point. This model imposes no impermeable border: the rectangle only
limits tracing, and all active wells influence even if outside it.
There is no neighbor cutoff by radius.

## Inputs

Import from `wellkit._kernels.patterns.streamlines`:

```python
from wellkit._kernels.patterns.streamlines import RadialWell, trace_streamlines

result = trace_streamlines(
    [RadialWell("I", 0, 0, 100), RadialWell("P", 10, 0, -100)],
    coordinate_space="projected", length_unit="m", rate_unit="m3/day",
    bounds=(-5, -5, 20, 5), seed_count=1, seed_radius=1,
    step=2, stop_radius=.5, max_steps=20, cancellation_tolerance=1e-12,
)
line, = result.lines
assert line.points == ((1, 0), (3, 0), (5, 0), (7, 0), (9, 0), (9.5, 0))
assert (line.termination, line.target_id) == ("producer_reached", "P")
```

`RadialWell(well_id, x, y, rate)` is immutable. Non-empty, non-whitespace-only
identity; kept literally. Finite Python int/float numbers, without bool, converted
to float. Identities unique per call. Coincident coordinates of distinct
identities are valid and contribute separately.
Zero rate is inactive: it emits no seeds, does not contribute nor capture lines.

All keyword arguments except `cancel` are required:

- `coordinate_space="projected"`: states that the caller already projected all
  coordinates into the same appropriate Cartesian system. There are no lat/lon
  fields, transformation or numeric detection of mislabeled geographic coordinates.
- `length_unit`: exactly `m`, `km` or `ft` (international foot), common to x/y,
  bounds, seed_radius, step and stop_radius. It does not admit degrees.
- `rate_unit`: exactly `m3/day` or `bbl/day`, common to all rates.
  Numbers are not converted when labels change. A common positive factor in all
  rates does not change curves; changing proportions does.
- `bounds=(xmin,ymin,xmax,ymax)`: finite numbers, positive width and height.
  Borders are inclusive. Wells need not be inside the rectangle.
- `seed_count`: integer from 1 to 1024 per active source.
- `seed_radius > stop_radius > 0`: explicit finite lengths.
- `step > 0`: finite length of each Euler segment, unless clipped by event.
- `max_steps`: integer from 1 to 100000 per line. The planned budget
  `source_count * seed_count * max_steps` cannot exceed 1000000.
- `cancellation_tolerance`: finite number in [0,1). It declares when relative
  cancellation of contributions makes direction too weak.
- `cancel=None`: optional no-argument callable returning exactly bool.
  No threads, signals or external resources are managed by this function.

Well and limit iterables are copied. Wells are sorted by identity before summing
and seeding; no input is modified. Without positive sources an empty result is
returned, even if there are sinks. Source/sink balance is not required; lines may
leave the rectangle.

## Seeds, integration and events

For each source seeds `p_i + seed_radius*(cos(a),sin(a))` are generated, with
`a=2*pi*k/seed_count`, `k=0,...,seed_count-1`. The first exits on +x; the rest
distribute counterclockwise. No seeding on the singular point.
There is no random selection, per-rate seed weighting or allocation inference
from the number of lines.

In each iteration, in this order:

1. Query cancellation, even before checking the seed.
2. Terminate if the point is outside bounds.
3. Terminate if inside or on a stop_radius disk of an active well.
   If several disks already contain it, the lexicographically smallest identity wins.
4. Terminate if max_steps advancement attempts were already made.
5. Evaluate the radial direction. Before summing, all rates are divided by
   `max(abs(q_i))`, a common factor preserving direction and avoiding overflow
   from a large absolute rate scale. Each contribution is evaluated as
   `(q_i/scale)/r * (dx/r,dy/r)`; `math.fsum` is used per component.
   Let A be the sum of magnitudes of those contributions: if `|F|==0` or
   `|F| <= cancellation_tolerance*A`, terminate by stagnation.
6. Propose the straight segment `p + step*T(p)` (first-order explicit Euler).
   Compute analytically the first crossing of the segment with all disks and the
   rectangle; clip at the first, without jumping over a sink.
   On exact tie a well beats the border; among wells its identity wins.
   A tangential contact with a disk also terminates.
7. If there is no event and floating sum does not change the point, terminate for
   lack of progress. Otherwise count a step and store the new point if it differs
   from the previous one. If there was an event, terminate immediately.

Source disks also terminate lines: they are singularity exclusions, not producers.
A point at exactly zero distance is never evaluated in F.
Events are detected on the **numeric** segment, not on the exact curve:
a large step can capture a disk that the continuous solution would avoid.
Convergence under step reduction must be studied for a concrete use case.

## Outputs

`StreamlineResult(lines, cancelled, length_unit, rate_unit)` and its lines are
immutable records. `lines` is a tuple ordered by source then seed_index;
each `Streamline` has `source_id`, `seed_index`, `points` (tuple of pairs),
`termination`, `target_id` and `steps`. Points start at the seed, not at the well.
`steps` counts accepted attempted advances, including zero-length clipping event;
never exceeds max_steps. A line keeps at least its seed, even if outside bounds.
Output keeps declared units.

| termination | Meaning |
| --- | --- |
| producer_reached | Sink disk reached; target_id of the sink |
| source_encounter | Source disk reached; target_id of the source |
| boundary | Segment reaches rectangular border; target_id=None |
| outside_bounds | Seed outside rectangle; zero steps |
| stagnation | Null or cancelled field by relative tolerance |
| max_steps | Step budget of that line exhausted |
| no_progress | Step does not change coordinates due to float precision |
| cancelled | Callback requests ending the call |

If `cancel()` returns True, previous complete lines are kept and the current line
is added terminated with `cancelled`; no more seeds or lines are generated.
`result.cancelled=True`. It is not an exception nor is the prefix presented as a
complete trace. With zero sources callback is not queried and cancelled is False.
Arguments are validated before querying cancellation. A callback exception
propagates without conversion or delivering a prefix.

`StreamlineError(ValueError)` exposes `.code`; input or arithmetic errors return
no partial output. Omitting required arguments raises TypeError.

| code | Condition |
| --- | --- |
| invalid_identity | Invalid identity |
| invalid_number | Invalid coordinate or rate |
| invalid_coordinate_space | Declaration other than projected |
| invalid_unit | Unadmitted unit |
| invalid_input | Wells or bounds not iterable |
| invalid_well | Element other than RadialWell |
| duplicate_well | Repeated identity |
| invalid_bounds | Non-finite, malformed or degenerate rectangle |
| invalid_limit | Count, steps or planned budget outside limit |
| invalid_setting | Invalid radius, step or tolerance |
| invalid_cancel | Non-callable callback or result other than bool |
| nonfinite_result | Arithmetic outside float range or unresolved singularity |

## Verification and numeric limits

Portable fixture: `specs/cases/pattern-streamlines.json`. Synthetic equal-intensity
pair +100/-100 at (0,0)/(10,0). On axis `0<x<10`,
`Fx=100/x + 100/(10-x)>0` and `Fy=0`: the trajectory is horizontal. Seed x=1,
step 2, capture radius .5: points 1,3,5,7,9,9.5, five steps. Step 50 is also
tested: it must stop at 9.5 without jumping the sink.

Off axis, in y>0, the independent stream function
`psi=atan2(y,x)-atan2(y,x-10)` must remain constant on the exact curve:
its gradient is perpendicular to F by direct derivation. For two length units
traced from the upper seed, steps .02/.01/.005 produce maximum psi errors
approximately .0021835/.0010952/.0005485 radians.
Tests require error reduction close to half per refinement and final error less
than .0006. This validates Euler order in this case, without promising a global
tolerance for arbitrary configurations.

Other API tests: four seeds and isolated radial source, pair symmetry,
translation and rotation, coherent manual m/km/ft conversion, common rate scaling,
exact and relative cancellation, absence of sources, zero rates, singular disks,
borders, budget, lack of progress, cancellation with prefix and invalid input.
The horizontal case is compared exactly; transformations use test-declared
absolute tolerances (1e-14 to 1e-11 depending on scale).

Double-precision float arithmetic, without exact predicates or adaptive error
control. Rates with extreme ratios may lose contributions through underflow;
large translations may lose resolution. Overflow of distances, products or
intersections is rejected even if a higher-precision solution would exist.
Trigonometric seeds off +x have normal sin/cos rounding.
Precision is not demonstrated for any well set, separatrix or near-singular point.
Mislabeled units and coordinates are not detectable.

Run the suite with `python -m unittest discover -s tests` after installing the
package. Fixtures are repository files, not runtime resources.
Distribution validation installs the wheel without dependencies in a clean venv
and runs the copied suite outside the checkout with Python `-I`.

## Stability and evidence

`sweep.trace` also rejects a first argument that is not a `WellField` with
`invalid_well_field` and a permeability that is not a known record with
`invalid_field`.

`sweep.trace` is stable with `Isotropic()` permeability. The tracer is fixed-step
Euler, so its evidence is an analytic solution and a measured error. For a pair
of equal and opposite rates the difference between the polar angles seen from the
two wells is constant along a streamline (the stream function of a source plus a
sink). With wells 100 m apart, a seed radius of 1 m, a stop radius of 0.5 m and
eight seeds, the largest drift of that difference was 0.197, 0.107, 0.050 and
0.025 rad at steps of 2, 1, 0.5 and 0.25 m. The error roughly halves with the
step, as first order predicts. These figures describe this case, not a bound for
other fields: refine `metric_step` and compare. The published check of the direct
line is in [multiwell time](pattern-multiwell-time.md#stability-and-evidence).

Inputs are the field's wells and units (`sweep.WellField`), `permeability`,
`controls` and an optional `cancel` callable, which plain JSON cannot carry.
