"""Forecast a closed tank from a centered well in a disk and from a full-width fracture."""

from wellkit import call, from_dict, to_dict
from wellkit.reservoir import FracturedSlabs, VerticalDisk

disk = VerticalDisk(
    permeability_m2=1e-13, thickness_m=10, viscosity_pa_s=0.001,
    well_radius_m=0.1, drainage_radius_m=500, skin=0,
)
# A square 400 m on a side, cut across its middle by the fracture.
slabs = FracturedSlabs(
    permeability_m2=1e-15, area_per_side_m2=400 * 10, half_width_m=200, viscosity_pa_s=0.001,
)
for well in (disk, slabs):
    response = call("reservoir.forecast", {
        "well": to_dict(well), "times_s": [0, 86400, 864000], "initial_pressure_pa": 3e7,
        "bottomhole_pressure_pa": 1e7, "storage_m3_per_pa": 1e-3,
    })
    assert response["ok"], response
    result = from_dict(response["result"])
    print(f"{type(well).__name__}: J = {result.productivity.productivity_m3_per_pa_s:.6g} "
          f"m³/(Pa·s), rate after 10 days = {result.states[-1].rate_m3_per_s:.6g} m³/s")
