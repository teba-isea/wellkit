# Fronts at requested times on already timed trajectories

## Status and scope

Exact item «Advancing sweep fronts at requested times»: **partial**.
This autonomous core interpolates positions on trajectories with supplied times;
it does not compute travel times. It assumes neither a field model nor a
relation between rate and velocity. Thickness, porosity and physical flow are
outside. It includes no allocation, anisotropy, polygon fronts, joining points
into a contour, geodesy or proximity arrival inference. It completes no other
item. WGS84 geometry and the physical sweep parts remain pending.

Output is a set of positions per time, identified by trajectory.
Sorting by identity only makes output deterministic; it is **not** a spatial order
for connecting points into a front. Contract, fixture and results are synthetic;
no external engine code, data or behavior is required.

## Public API

```python
from wellkit._kernels.patterns.fronts import TimedPoint, TimedPath, fronts_at_times

path = TimedPath("I/0", [TimedPoint(2, 0, 0), TimedPoint(5, 6, 0),
                         TimedPoint(9, 6, 8)], "arrived", "P")
result = fronts_at_times([path], [0, 3, 7, 9, 10],
                         coordinate_space="projected", length_unit="m", time_unit="day")
assert [f.positions[0].point for f in result.fronts] == [
    None, (2, 0), (6, 4), (6, 8), None]
assert [f.positions[0].status for f in result.fronts] == [
    "not_started", "interpolated", "interpolated", "arrived", "after_arrival"]
```

`TimedPoint(time, x, y)` is immutable. time is finite non-negative elapsed time.
x/y are either both finite known values or both `None` (position unknown at that
time). Unknown time is not admitted: its segment could not be ordered or
interpreted. Numbers: Python int/float, without bool, converted to float; numeric
strings, NaN or infinity are not accepted. `.point` returns pair (x,y) or None.

`TimedPath(path_id, samples, end_kind, target_id=None)` takes an immutable copy of
the TimedPoint iterable. Non-empty, non-whitespace-only identity, kept literally.
Sample times must be **strictly increasing after float conversion**; they are not
sorted, deduplicated or repaired. Spatial monotonicity is not required: stationary
segments, curves and reversals are valid.

end_kind is a required caller declaration:

- `arrived`: the last sample is a confirmed arrival. Requires a known last
  position and non-empty target_id. Final time is arrival time.
- `terminated`: the last sample is an end confirmed for another reason
  (for example boundary or cancellation). Requires known final position and
  target_id=None. Not presented as arrival.
- `incomplete`: end of available data, claiming neither arrival nor end.
  Admits empty samples or unknown last position and requires target_id=None.

There is no automatic inference from trajectory shape or length.
A one-sample trajectory is valid: it only allows knowing that instant; at it, the
final condition takes precedence over start.

`fronts_at_times(paths, times, *, coordinate_space, length_unit, time_unit)`:

- Copies trajectory and time iterables. Requires unique identities.
- Requested times are also non-negative, finite and strictly increasing after
  float conversion. Empty list valid. Duplicates are not accepted nor silently
  sorted.
- `coordinate_space="projected"` declares planar coordinates already projected in
  the same system. It neither transforms nor detects mislabeled numeric lat/lon.
- `length_unit`: exactly `m`, `km` or `ft` (international foot).
- `time_unit`: exactly `s`, `h` or `day`. All times use the same unit and common
  temporal origin, including samples and requests. They are not calendar dates.
  One day in this contract represents 24 hours.
- Declarations are required, without implicit conversions. Changing only the label
  modifies no number. The caller guarantees coherent projection, units and temporal
  origin across all trajectories.

The streamlines API is not modified nor given a clock. To compose both APIs, the
caller builds TimedPoint with each point and its already computed time and declares
end_kind according to external information. The composition test uses an explicit
synthetic time table: it does not constitute a physical model.

## Interpolation rule and limits

For `t_a < t < t_b` in the segment of adjacent samples a/b, both known:

```
f = (t - t_a) / (t_b - t_a)
p(t) = (1-f)*p_a + f*p_b
```

It interpolates **by time in that segment**, without distributing by global
distance or assuming constant speed for the whole trajectory. The rule assumes
uniform linear motion only inside the observed interval; it does not reconstruct
unsampled trajectories. An exact sample time returns that exact position, without
recomputing it. The convex combination avoids overflowing the subtraction between
large opposite coordinates; it uses math.fsum to sum its terms.

An unknown sample blocks interpolation in its two adjacent intervals. It does not
skip the gap to other known samples. At its exact instant it returns absent
position. Known samples surrounding a gap remain valid at their own instants.

For t less than the first time, no initial position is invented. For t greater
than the last time, no extrapolation, segment extension or endpoint holding as if
it were a front observation. This also applies after a confirmed arrival: the
historical fact is kept, not a position.

## Output and states

`FrontResult(fronts, time_unit, length_unit)` is immutable. fronts is a tuple of
`Front(time, positions)` in requested-time order. positions is a tuple of
`FrontPosition(path_id, point, status, target_id)` ordered by path_id.
Each trajectory appears at every requested time, even if absent.

| status | point and meaning |
| --- | --- |
| missing_path | None: trajectory without samples |
| not_started | None: t before first sample |
| start | First known position, if not also the last |
| sample | Exact known position of an interior sample |
| interpolated | Position interpolated between adjacent known samples |
| missing_position | None: unknown sample or segment adjacent to it |
| arrived | Last known position, at exact declared arrival time |
| terminated | Last known position, at exact declared end time |
| last_sample | Last known position, without confirmed end or arrival |
| after_arrival | None: t after confirmed arrival |
| after_termination | None: t after confirmed end |
| beyond_data | None: t after last datum of incomplete trajectory |

At the last instant, an unknown position gives missing_position; a known one uses
arrived/terminated/last_sample according to the declaration. In a one-sample
trajectory this rule prevails over start. target_id is exposed only in arrived and
after_arrival: in the latter it is historical information, not extrapolated
position. In other states it is None. There is no confusion between a valid
position (0,0), absence None and an empty trajectory.

Without trajectories, each front has empty positions. Without requested times,
fronts is empty, but received trajectories are still validated. There is no
persistent state or partial results on error.

## Errors and precision

`FrontError(ValueError)` exposes `.code`:

| code | Condition |
| --- | --- |
| invalid_identity | Invalid trajectory or arrival target identity |
| invalid_time | Non-numeric, bool, non-finite, negative time or outside range |
| invalid_coordinate | Invalid coordinate or partially unknown pair |
| invalid_sample | Non-iterable samples or elements other than TimedPoint |
| nonincreasing_time | Repeated/decreasing sample or request times |
| invalid_termination | Incoherent or empty final declaration or without final position |
| invalid_coordinate_space | Declaration other than projected |
| invalid_unit | Unadmitted unit |
| invalid_input | Non-iterable trajectories or requests |
| invalid_path | Element other than TimedPath |
| duplicate_path | Repeated trajectory identity |
| nonfinite_result | Interpolation outside float range |

Omitting required arguments raises TypeError. Time comparisons are exact on float,
without tolerance or grouping. Very close integers may collapse after conversion
and are rejected if they break order. Interpolated positions use double precision,
without decimal rounding. Relative precision near spatial cancellation is not
guaranteed nor detail lost in inputs recovered. There is no estimate of physical
or temporal sampling error.

## Reproducible evidence

Fixture: `specs/cases/pattern-fronts.json`, without real data. Angular trajectory
(0,0) on day 2, (6,0) on day 5 and (6,8) on day 9: synthetic segment velocities
(2,0) and (0,2) m/day. Day 3 gives (2,0), day 7 gives (6,4). It includes a
trajectory with missing position, terminated end and absent trajectory. Before and
after the valid interval, None position and specific status are checked.

API tests compare fixture and endpoints exactly; they test non-uniform times,
gaps, stationary segment, one-sample trajectory, coherent unit/origin
transformation, composition with streamlines, immutability, extreme coordinates
and rejections. Manual km/ft conversion uses absolute tolerance 1e-12 in these
cases. No physical travel model is validated or attributed.

After installing the package, run `python -m unittest discover -s tests`.
Distribution validation installs the wheel without dependencies in a new venv,
copies suite and fixtures outside the checkout and runs Python with `-I`. The
package does not require fixtures as runtime resources.
