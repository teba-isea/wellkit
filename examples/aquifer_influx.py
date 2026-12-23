"""Water influx from an infinite aquifer: a published case, then a shorter time step.

Data: University of Mosul, reservoir engineering, tutorial 8A.
"""
from wellkit import reservoir

PSI, BARREL, DAY = 6894.757293168, 0.158987294928, 86400.0

aquifer = reservoir.InfiniteRadialAquifer(
    permeability_m2=100 * 9.869233e-16,         # 100 md
    porosity=0.2,
    viscosity_pa_s=0.8e-3,                      # 0.8 cP
    total_compressibility_per_pa=1e-6 / PSI,    # water 0.7e-6 plus rock 0.3e-6 1/psi
    thickness_m=25 * 0.3048, inner_radius_m=2000 * 0.3048, circle_fraction=1)

times = [182.5 * DAY * i for i in range(5)]
pressures = [p * PSI for p in (2500, 2490, 2472, 2444, 2408)]
result = reservoir.aquifer_influx(times, pressures, initial_pressure_pa=2500 * PSI,
                                  aquifer=aquifer)
print("months  influx, bbl  tutorial, bbl")
for month, sample, printed in zip((6, 12, 18, 24), result.samples[1:],
                                  (7798.56, 35691.75, 94154.68, 193088.47)):
    print(f"{month:>6}  {sample.cumulative_influx_m3 / BARREL:>11,.0f}  {printed:>13,.0f}")

# The same pressures joined by straight lines, with ten intervals in each one.
fine_times, fine_pressures = [0.0], pressures[:1]
for i in range(4):
    for k in range(1, 11):
        fine_times.append(times[i] + (times[i + 1] - times[i]) * k / 10)
        fine_pressures.append(pressures[i] + (pressures[i + 1] - pressures[i]) * k / 10)
fine = reservoir.aquifer_influx(fine_times, fine_pressures, initial_pressure_pa=2500 * PSI,
                                aquifer=aquifer)
for n in range(1, 5):
    change = fine.samples[10 * n].cumulative_influx_m3 / result.samples[n].cumulative_influx_m3 - 1
    print(f"month {6 * n}: {100 * change:+.1f} % with the shorter step")
