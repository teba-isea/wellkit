"""Water that a sealed aquifer gives a reservoir, by two methods. Synthetic values."""
from wellkit import finite_aquifer as fa

YEAR = 365.25 * 86400.0
aquifer = fa.FiniteRadialAquifer(
    permeability_m2=1.5e-13, porosity=0.22, viscosity_pa_s=6e-4,
    total_compressibility_per_pa=1e-9, thickness_m=20.0, inner_radius_m=1000.0,
    outer_radius_m=6000.0, circle_fraction=0.5)
times_s = tuple(i * YEAR / 2 for i in range(9))
pressures_pa = tuple(20e6 - 0.4e6 * i for i in range(9))

tank = fa.fetkovich_influx(times_s, pressures_pa, initial_pressure_pa=20e6, aquifer=aquifer)
tracy = fa.carter_tracy_influx(times_s, pressures_pa, initial_pressure_pa=20e6, aquifer=aquifer)

print(f"capacity {tank.capacity_m3_per_pa * 1e6:,.0f} m3/MPa, "
      f"time constant {tank.time_constant_s / YEAR:.2f} years")
for a, b in zip(tank.samples[2::2], tracy.samples[2::2]):
    print(f"{a.time_s / YEAR:.0f} years: Fetkovich {a.cumulative_influx_m3:,.0f} m3, "
          f"Carter-Tracy {b.cumulative_influx_m3:,.0f} m3, "
          f"t / outer time {a.time_over_outer_time:.2f}")
