"""Evaluate methane-free NaCl brine viscosity in cP from absolute pressure."""

from wellkit import call, fluids

request = {"temperature_c": 75, "pressure_mpa": 20, "nacl_molality": 2.5}
viscosity_cp = fluids.water_viscosity_kestin(**request)
response = call("fluids.water_viscosity_kestin", request)

print(f"Brine viscosity: {viscosity_cp:.4f} cP")
print(response)

# Above 30 MPa or 5.4 mol/kg the authors extrapolate beyond their measurements.
beyond = fluids.water_viscosity_kestin(
    temperature_c=75, pressure_mpa=35, nacl_molality=6,
    extrapolate_beyond_measurements=True)
print(f"Extrapolated brine viscosity: {beyond:.4f} cP")
