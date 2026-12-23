"""Transient rate of one well and the response of its aquifer, with synthetic inputs."""
from wellkit import reservoir

scales = reservoir.RadialScales(
    permeability_m2=1e-15, thickness_m=10, viscosity_pa_s=0.001, porosity=0.2,
    total_compressibility_per_pa=1e-9, well_radius_m=0.1, initial_pressure_pa=2e7,
    bottomhole_pressure_pa=1e7, formation_volume_factor_m3_m3=1.2)

# Surface rate one hour and one day after the pressure step.
for elapsed_s in (3600, 86400):
    state = reservoir.radial_surface_rate(elapsed_s, scales=scales)
    print(f"{elapsed_s:>6} s: t_D {state.radial.time_d:.4g}, {state.surface_rate_m3_s:.6g} m3/s")

# Surface volume between those two times: the mean rate times the interval.
start = 3600 / scales.time_scale_s
stop = 86400 / scales.time_scale_s
mean = reservoir.radial_mean_rate(start, stop)
volume = mean.mean_rate_d * scales.surface_rate_scale_m3_s * (86400 - 3600)
print(f"volume {volume:.6g} m3")

# Cumulative influx W_D of an infinite and of a sealed aquifer for a unit pressure step.
for exterior in (reservoir.InfiniteAquifer(), reservoir.SealedAquifer(radius_ratio=2)):
    response = reservoir.aquifer_response([0.1, 1, 10], inner_boundary="pressure_step",
                                          exterior=exterior)
    print(type(exterior).__name__, [round(s.response_d, 4) for s in response.samples])
