"""Black-oil properties from the stable correlations. Synthetic fluid."""

from wellkit import call, dumps, fluids

oil = fluids.BlackOil(temperature_f=150, stock_tank_api=35, gas_specific_gravity=0.75,
                      solution_gor_at_bubblepoint_scf_stb=600)
pb = fluids.oil_bubblepoint(oil)
above = fluids.oil(oil, pressure_psia=4000)
print(f"Pb = {pb:.1f} psia; at 4000 psia: Bo = {above.formation_volume_factor_rb_stb:.5f} RB/STB, "
      f"co = {above.compressibility_per_psi:.4e} 1/psi, viscosity = {above.viscosity_cp:.5f} cP")

# Rs and Bo need no gas state; compressibility below Pb does.
gas = fluids.gas_from_gravity(gas_specific_gravity=0.75, pressure_psia=1000, temperature_f=150)
below = fluids.oil(oil, pressure_psia=1000, gas_volume_factor=gas)
print(f"at 1000 psia: Rs = {below.solution_gor_scf_stb:.3f} scf/STB, "
      f"co = {below.compressibility_per_psi:.4e} 1/psi")

# Beyond the data of a correlation the result says so.
hot = fluids.BlackOil(temperature_f=300, stock_tank_api=35, gas_specific_gravity=0.75,
                      solution_gor_at_bubblepoint_scf_stb=600)
state = fluids.oil(hot, pressure_psia=1000)
print(state.outside_data_reasons[0])
print(f"viscosity = {state.viscosity_cp}: {state.viscosity_unavailable_reason}")

response = call("fluids.oil_bubblepoint", {"fluid": {
    "wellkit": "0.6.0", "type": "fluids.BlackOil", "data": {
        "temperature_f": 150, "stock_tank_api": 35, "gas_specific_gravity": 0.75,
        "solution_gor_at_bubblepoint_scf_stb": 600}}})
assert response["ok"] and response["result"]["data"] == pb, response
assert dumps(above)
