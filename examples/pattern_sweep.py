"""Trace a synthetic injector-producer pair, time its fronts and allocate its rate."""

from wellkit import sweep

well_field = sweep.WellField(
    wells=[sweep.RadialWell("I", 0, 0, 100), sweep.RadialWell("P", 10, 0, -100)],
    coordinate_space="projected",
    length_unit="m",
    rate_unit="m3/day",
    rate_basis="reservoir",
)
controls = sweep.TraceControls(
    metric_bounds=(-5, -5, 15, 5), seed_count=4, metric_seed_radius=1, metric_step=0.5,
    metric_stop_radius=0.5, max_steps=200, cancellation_tolerance=1e-12,
)
timing = sweep.TimingControls(
    max_panel_length=0.1, max_panels=100000, exclusion_radius=0.25, minimum_speed=0,
    stagnation_tolerance=1e-12, minimum_forward_cosine=0.9,
)

result = sweep.fronts(
    well_field, [0, 4, 8], permeability=sweep.Isotropic(), thickness=10, porosity=0.25,
    time_unit="day", controls=controls, timing_controls=timing,
)
for line in result.timed_lines:
    print(f"Seed {line.seed_index}: {line.physical_path.end_kind} "
          f"after {line.metric_timing.elapsed_time:.3f} days")

allocation = sweep.allocate(
    [sweep.Injector("I", 100, 4)], [sweep.Producer("P", -100)], result.trace.physical_lines,
    weighting=sweep.EqualSeeds(), rate_unit="m3/day", rate_basis="reservoir",
)
(balance,) = allocation.injectors
print(f"Allocated to P: {allocation.pairs[0].assigned_rate:g} {allocation.rate_unit}")
print(f"Unassigned: {balance.balance.unassigned_rate:g} {allocation.rate_unit}")
