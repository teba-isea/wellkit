"""Evaluate methane-free NaCl brine viscosity in cP from absolute pressure."""

from wellkit import call, fluids

request = {"temperature_c": 75, "pressure_mpa": 20, "nacl_molality": 2.5}
viscosity_cp = fluids.water_viscosity_kestin(**request)
response = call("fluids.water_viscosity_kestin", request)

print(f"Brine viscosity: {viscosity_cp:.4f} cP")
print(response)
