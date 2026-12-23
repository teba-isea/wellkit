"""Brine and dry sweet gas properties from the stable correlations."""

from wellkit import call, fluids

gas = fluids.gas_from_gravity(gas_specific_gravity=0.65, pressure_psia=2000, temperature_f=220)
print(f"gas: Z = {gas.z_factor:.4f}, Bg = {gas.formation_volume_factor_rb_scf:.8f} RB/scf, "
      f"viscosity = {gas.viscosity_cp:.5f} cP")

# Below the bubblepoint water() needs the volume factor of the free gas.
water = fluids.water(temperature_f=220, pressure_psia=2000, salinity_weight_percent=10,
                     bubblepoint_pressure_psia=3000, gas_volume_factor=gas)
print(f"brine: Bw = {water.equilibrium.formation_volume_factor_rb_stb:.5f} RB/STB, "
      f"Rsw = {water.equilibrium.solution_gwr_scf_stb:.3f} scf/STB, "
      f"Cw = {water.compressibility_per_psi:.4e} 1/psi")
print(f"viscosity = {water.viscosity_cp:.4f} cP from {water.viscosity_model}, valid at "
      f"{water.viscosity_temperature_range_c} degC, {water.viscosity_pressure_range_mpa} MPa, "
      f"{water.viscosity_molality_range_mol_kg} mol/kg")

response = call("fluids.water_solution_gas_mccain", {
    "temperature_f": 150, "pressure_psia": 2000, "salinity_weight_percent": 5,
    "bubblepoint_pressure_psia": 2500})
assert response["ok"], response
print(f"Rsw at 150 degF = {response['result']['data']:.5f} scf/STB")
