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

# A bottomhole pressure that steps down and then ramps, in one call.
planned = reservoir.forecast(
    reservoir.ConstantProductivity(productivity_m3_per_pa_s=productivity),
    [half_time, 2 * half_time],
    initial_pressure_pa=initial_pa,
    bottomhole_pressure_pa=[
        reservoir.PressureInterval(0, half_time, 10e6, 10e6),
        reservoir.PressureInterval(half_time, 2 * half_time, 8e6, 6e6),
    ],
    storage_m3_per_pa=storage,
)
assert planned.states[0].average_pressure_pa == result.states[1].average_pressure_pa
print(f"after the ramp: {planned.states[1].average_pressure_pa / 1e6:g} MPa")

# The same tank with storage and productivity that change with pressure.
tabulated = reservoir.forecast_tabulated(
    [half_time],
    table=[
        reservoir.ConstitutivePoint(5e6, 0.8 * storage, 0.8 * productivity),
        reservoir.ConstitutivePoint(initial_pa, storage, productivity),
    ],
    initial_pressure_pa=initial_pa,
    bottomhole_pressure_pa=10e6,
    inventory_reference_pressure_pa=5e6,
    options=reservoir.TabulatedOptions(time_rtol=1e-9),
)
print(f"tabulated: {tabulated.states[0].average_pressure_pa / 1e6:g} MPa")

# Recover J and S from the rates of the constant-property forecast above.
rows = reservoir.forecast(
    reservoir.ConstantProductivity(productivity_m3_per_pa_s=productivity),
    [2000, 4000, 6000, 8000],
    initial_pressure_pa=initial_pa,
    bottomhole_pressure_pa=10e6,
    storage_m3_per_pa=storage,
).states
fitted = reservoir.fit(
    [reservoir.RateObservation(row.time_s, row.rate_m3_per_s) for row in rows],
    well=reservoir.ConstantProductivity(productivity_m3_per_pa_s=productivity),
    parameters=reservoir.FitProductivityAndStorage(
        productivity_bounds_m3_per_pa_s=(productivity / 10, productivity * 10),
        storage_bounds_m3_per_pa=(storage / 10, storage * 10),
    ),
    initial_pressure_pa=initial_pa,
    bottomhole_pressure_pa=10e6,
    fit_start_s=0,
    fit_stop_s=1e4,
)
assert isclose(fitted.storage_m3_per_pa, storage, rel_tol=1e-6)
print(f"fitted: J {fitted.productivity_m3_per_pa_s:g} m³/(Pa s), {fitted.status}")
