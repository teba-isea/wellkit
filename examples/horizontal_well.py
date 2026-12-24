"""Productivity of an off-centre horizontal well: Example 2 of PetroWiki, from Babu and Odeh (1989)."""

from wellkit import call, from_dict, to_dict
from wellkit.reservoir import HorizontalWell

FT, MD = 0.3048, 9.869233e-16
well = HorizontalWell(
    permeability_x_m2=100 * MD, permeability_y_m2=100 * MD, permeability_z_m2=20 * MD,
    viscosity_pa_s=0.001, box_x_m=2000 * FT, box_y_m=4000 * FT, thickness_m=200 * FT,
    well_length_m=1000 * FT, well_radius_m=0.25 * FT,
    # The midpoint of the well, from one corner of the box, and its height above the base.
    well_x_m=1000 * FT, well_y_m=1500 * FT, well_z_m=50 * FT,
)
response = call("reservoir.productivity", {"well": to_dict(well)})
assert response["ok"], response
result = from_dict(response["result"])
# Reservoir m3/(Pa s) to STB/D/psi, with 1.25 RB/STB.
surface = result.productivity_m3_per_pa_s * 86400 * 6894.757 / 0.1589873 / 1.25
print(f"Skin of the restricted entry: {result.terms['restricted_entry_skin']:.1f} (printed 31.7)")
print(f"J = {surface:.1f} STB/D/psi (printed 25.6), for equal inflow along the well")
