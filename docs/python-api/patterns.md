# `wellkit.patterns`

Pattern membership by month, allocation of completion volumes to patterns, explicit pattern selections with monthly sums and means, and pattern geometry. Every rejection raises `wellkit.WellkitError` with a stable `error.code`, `error.field` and a message that names the value and its limit.

The module is stable, with `wellkit.call` operations `patterns.assign_monthly`, `patterns.allocate_monthly`, `patterns.reconcile_monthly`, `patterns.aggregate_monthly`, `patterns.planar_geometry` and `patterns.geodesic_geometry`. `Selection` operations are methods of the record.

## Monthly membership

`assign_monthly(months, memberships) -> tuple[Assignment, ...]`

Returns every membership active on each requested month start. A membership covers `start <= month < stop`; `stop=None` is open-ended. Rows are sorted by month, completion and pattern. A month without membership produces no row.

- `Membership(completion_id, pattern_id, start, stop, factor, injection_loss)`: `factor` and `injection_loss` are fractions in [0, 1] or `None` (unknown).
- `Assignment(month, completion_id, pattern_id, factor, injection_loss)`.
- Rejections: `invalid_date` (month not a first day), `duplicate_month`, `overlapping_membership` (same completion and pattern), `invalid_interval`, `invalid_number`.

## Monthly allocation

`allocate_monthly(volumes, memberships, *, volume_unit) -> tuple[AllocatedVolume, ...]`

Allocates production as `production * factor` and injection as `injection * factor * (1 - injection_loss)`. Factors are not normalized across patterns. `None` in any operand gives `None`, even when another operand is zero.

- `CompletionVolume(month, completion_id, production, injection)`: one record per completion and month, nonnegative or `None`, all in `volume_unit`.
- `AllocatedVolume(month, completion_id, pattern_id, production, injection, volume_unit, factor, injection_loss)`.
- Rejections: `missing_membership` (a volume with no active membership), `duplicate_observation`, `invalid_identity` (blank `volume_unit`), `nonfinite_result`.

```python
from datetime import date
from wellkit import patterns

memberships = [
    patterns.Membership("C1", "A", date(2024, 1, 1), None, factor=0.6, injection_loss=0.25),
    patterns.Membership("C1", "B", date(2024, 1, 1), None, factor=0.4, injection_loss=0.5),
]
volumes = [patterns.CompletionVolume(date(2024, 2, 1), "C1", production=100.0, injection=200.0)]
rows = patterns.allocate_monthly(volumes, memberships, volume_unit="m3")
# [(r.pattern_id, r.production, r.injection) for r in rows] == [("A", 60.0, 90.0), ("B", 40.0, 40.0)]
```

Spec: [pattern-allocation.md](../../specs/pattern-allocation.md).

## Selections

A `Selection` stores a sorted tuple of (`PatternKey(set_id, pattern_id)`, completion IDs) pairs in `members`. Each pair contains a sorted tuple of unique completion IDs. A selection holds at most five nonempty patterns (`selection_scope`). Display names are never joined.

- `Selection.of_pattern(key, completion_ids)`: explicit completions of one pattern.
- `selection.union(other)`: a pair present in both appears once.
- `selection.intersect(other)`: pairs present in both.
- `selection.restrict(completion_ids)`: keeps only the given completions in every pattern.

## Monthly aggregation

`aggregate_monthly(contributions, selection, reducer, *, unit) -> tuple[MonthlyAggregate, ...]`

Reduces the selected contributions per month and pattern. Contributions of completions outside the selection are ignored.

| Reducer | Value | Controls |
| --- | --- | --- |
| `Sum()` | Sum of known values; all missing gives `None` | none |
| `Mean(zero_policy=...)` | Mean of known values | `zero_policy`: `"include"` counts measured zeros in the denominator, `"exclude"` drops them. Required. |

- `MonthlyContribution(month, pattern, completion_id, record_id, value)`: `value` is finite or `None` (missing). One row per month, pattern, completion and record.
- `MonthlyAggregate(month, pattern, value, valid_contributions, missing_contributions, zero_contributions, unit)`: `valid_contributions` is the denominator actually used. A month with no eligible value returns `value=None`, never zero.
- Rejections: `invalid_reducer`, `invalid_zero_policy`, `duplicate_contribution`, `invalid_selection`, `nonfinite_result`.

```python
a = patterns.PatternKey("S", "A")
selection = patterns.Selection.of_pattern(a, ["C1", "C2"])
contributions = [
    patterns.MonthlyContribution(date(2024, 1, 1), a, "C1", "r1", 10.0),
    patterns.MonthlyContribution(date(2024, 1, 1), a, "C2", "r1", 0.0),
]
mean, = patterns.aggregate_monthly(contributions, selection, patterns.Mean(zero_policy="exclude"), unit="m3")
# mean.value == 10.0, mean.valid_contributions == 1, mean.zero_contributions == 1
total, = patterns.aggregate_monthly(contributions, selection, patterns.Sum(), unit="m3")
# total.value == 10.0
```

Spec: [pattern-aggregation.md](../../specs/pattern-aggregation.md).

## Planar geometry

`planar_geometry(members, *, coordinate_space, length_unit, center_role) -> PlanarGeometry`

Convex contour, enclosed area and distances from the one member whose role is `center_role`. Coordinates must already be projected (`coordinate_space="projected"`) in one common `length_unit` (`m`, `km` or `ft`). No conversion is applied.

- `ProjectedMember(member_id, role, x, y)`.
- `PlanarGeometry(contour, area, center_id, distances, length_unit, area_unit)`: the contour is closed, counterclockwise and starts at the smallest (x, y). One point or a collinear set gives an unclosed contour and zero area. `distances` are `MemberDistance(member_id, distance)` sorted by ID.
- Rejections: `invalid_coordinate_space`, `invalid_unit`, `ambiguous_center` (zero or several members with the role), `duplicate_member`, `invalid_coordinate`.

```python
members = [patterns.ProjectedMember("I1", "injector", 0, 0), patterns.ProjectedMember("P1", "producer", 400, 0),
           patterns.ProjectedMember("P2", "producer", 400, 300), patterns.ProjectedMember("P3", "producer", 0, 300)]
geometry = patterns.planar_geometry(members, coordinate_space="projected", length_unit="m",
                                    center_role="injector")
# geometry.area == 120000.0, geometry.area_unit == "m2", P2 distance == 500.0
```

Spec: [pattern-geometry.md](../../specs/pattern-geometry.md).

## Geodesic geometry

`geodesic_geometry(members, *, center_role, datum, angular_unit, backend=None) -> GeodesicGeometry`

The same contour, area and distances on the WGS84 ellipsoid. `datum="WGS84"` and `angular_unit="degree"` are required declarations. The pattern must be local: |latitude| <= 80 degrees and spans of at most 2 degrees after unwrapping longitudes.

- `backend=None` uses `GeographicLibBackend()`, which needs the optional `geographiclib` package (install with `pip install "wellkit[geodesy]"`), imported only then; without it the call raises `optional_backend_missing` with that command. `wellkit.call` requests omit `backend`. Any object with `a`, `f` equal to WGS84, a nonblank `name`, `inverse(lat1, lon1, lat2, lon2) -> InverseGeodesic(distance_m, initial_azimuth_deg)` and `polygon_area(vertices) -> float` also works.
- `GeographicMember(member_id, role, latitude, longitude)` in degrees.
- `GeodesicGeometry(contour, area_m2, center_id, distances, unwrap_start, backend_name, datum, angular_unit, length_unit, area_unit)`: contour pairs are (latitude, longitude); longitudes may exceed 180 after unwrapping. `distances` are `GeodesicDistance(member_id, distance_m)`.
- Rejections: `invalid_reference`, `invalid_backend`, `nonlocal_pattern`, `ambiguous_unwrap`, `ambiguous_center`, `backend_failure`, `invalid_backend_result`.

```python
geo = [patterns.GeographicMember("I1", "injector", 0, 0), patterns.GeographicMember("P1", "producer", 0, 1),
       patterns.GeographicMember("P2", "producer", 1, 1), patterns.GeographicMember("P3", "producer", 1, 0)]
result = patterns.geodesic_geometry(geo, center_role="injector",
                                    datum="WGS84", angular_unit="degree")
# round(result.area_m2) == 12308778361, P1 distance_m == 111319.491 (GeographicLib 2.1)
```

Spec: [pattern-geodesic.md](../../specs/pattern-geodesic.md).

## Reconcile a field allocation

`reconcile_monthly(volumes, memberships, *, volume_unit) -> tuple[AllocationBalance, ...]` groups the same rows as `allocate_monthly` by month and completion. Each record keeps the source, allocations, unit, factor sum, production and gross injection residuals, and allocated injection loss. A negative residual means over-allocation. An unknown factor leaves totals unknown. Missing loss leaves gross injection residual measurable. Use the signed residuals before adding patterns across a field.

[Balance example](../../examples/pattern_balance.py) · [Equations](../../specs/workflow-controls.md)

## Other records

Results and parts of results that the text above does not name.

| Record | What it holds | Fields |
| --- | --- | --- |
| `GeodesicBackend` | What `geodesic_geometry` needs from a WGS84 implementation. | - |
