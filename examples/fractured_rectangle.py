"""Productivity of a square with a fracture from end to end, as the fracture conductivity grows."""

from math import pi

from wellkit import call, from_dict, to_dict
from wellkit.reservoir import FracturedRectangle

PERMEABILITY_M2, HALF_SIDE_M, THICKNESS_M, VISCOSITY_PA_S = 1e-15, 200, 10, 0.001
print("Proppant number, J in m3/(Pa s), dimensionless J on the mean pressure")
for proppant_number in (1, 10, 100, 1000):
    well = FracturedRectangle(
        permeability_m2=PERMEABILITY_M2, half_width_m=HALF_SIDE_M, half_length_m=HALF_SIDE_M,
        # In a square whose fracture spans it, the proppant number is kf*w / (k * half length).
        fracture_conductivity_m3=proppant_number * PERMEABILITY_M2 * HALF_SIDE_M,
        thickness_m=THICKNESS_M, viscosity_pa_s=VISCOSITY_PA_S,
    )
    response = call("reservoir.productivity", {"well": to_dict(well)})
    assert response["ok"], response
    j = from_dict(response["result"]).productivity_m3_per_pa_s
    dimensionless = j * VISCOSITY_PA_S / (2 * pi * PERMEABILITY_M2 * THICKNESS_M)
    print(f"{proppant_number:>5}  {j:.4g}  {dimensionless:.3f}")
print(f"Limit of a fracture without pressure loss: {6 / pi:.3f}")
