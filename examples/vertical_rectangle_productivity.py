"""Calculate and store constant-property productivity for a centered vertical well."""

from wellkit import call, from_dict, to_dict
from wellkit.reservoir import VerticalRectangle

well = VerticalRectangle(
    permeability_m2=1e-12, thickness_m=10, viscosity_pa_s=0.001,
    well_radius_m=0.1, side_x_m=1000, side_y_m=1000, skin=1,
)
response = call("reservoir.productivity", {"well": to_dict(well)})
assert response["ok"], response
result = from_dict(response["result"])
print(f"Productivity: {result.productivity_m3_per_pa_s:.6g} m³/(Pa·s)")
