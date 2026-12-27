"""Dead oil viscosity at pump and line temperature, from two laboratory measurements.

The oil is synthetic.
"""
from wellkit import viscosity

line = viscosity.fit_temperature((
    viscosity.ViscosityPoint(temperature_f=122, viscosity_cp=2600, density_lbm_ft3=61.9),
    viscosity.ViscosityPoint(temperature_f=176, viscosity_cp=420, density_lbm_ft3=60.6)))

# The pump lies between the measurements; the other two are beyond them, asked for explicitly.
for name, temperature_f, density in (
        ("pump", 140, 61.5), ("flow line", 95, 62.5), ("downhole", 200, 60.0)):
    found = viscosity.viscosity_at(
        line, temperature_f=temperature_f, density_lbm_ft3=density, outside="extrapolate")
    error = found.measured_error
    print(f"{name:9} {temperature_f} degF {found.viscosity_cp:7.0f} cP ({found.position}); "
          f"published oils: median {error.median_percent} %, 9 in 10 within "
          f"{error.p90_percent} %, worst {error.worst_percent} %")
