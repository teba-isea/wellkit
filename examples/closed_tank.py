"""Closed single-phase depletion at fixed bottomhole pressure, in reservoir m³."""

from math import isclose, log

from wellkit import reservoir

initial_pa = 20e6
storage = 1e-5  # reservoir m³/Pa
productivity = 1e-9  # reservoir m³/(Pa s)
half_time = log(2) * storage / productivity
result = reservoir.forecast(
    reservoir.ConstantProductivity(productivity_m3_per_pa_s=productivity),
    [0, half_time, 2 * half_time],
    initial_pressure_pa=initial_pa,
    bottomhole_pressure_pa=10e6,
    storage_m3_per_pa=storage,
)
for row in result.states:
    withdrawal = storage * (initial_pa - row.average_pressure_pa)
    assert isclose(row.cumulative_m3, withdrawal, rel_tol=1e-12)
    print(
        f"{row.time_s:.2f} s: {row.average_pressure_pa / 1e6:g} MPa, "
        f"{row.rate_m3_per_s:g} m³/s, {row.cumulative_m3:g} reservoir m³"
    )
