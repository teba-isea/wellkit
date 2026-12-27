"""Extra-heavy oil with gas from two dead viscosities and a solution gas ratio. Synthetic values."""
from wellkit import diluent, heavy_oil, viscosity

# Laboratory dead oil viscosities, moved to the temperature wanted.
line = viscosity.fit_temperature((
    viscosity.ViscosityPoint(temperature_f=100, viscosity_cp=30000, density_lbm_ft3=62.5),
    viscosity.ViscosityPoint(temperature_f=160, viscosity_cp=2800, density_lbm_ft3=61.3),
))
dead = viscosity.viscosity_at(line, temperature_f=120, density_lbm_ft3=62.1, outside="refuse")

state = heavy_oil.state(
    stock_tank_api=8.5, temperature_f=120, dead_oil_viscosity_cp=dead.viscosity_cp,
    solution_gor_scf_stb=80, gas_specific_gravity=0.6,
    pressure_psia=900, bubblepoint_pressure_psia=600)
print(f"{state.phase}: {state.viscosity_cp:.0f} cP, Bo {state.formation_volume_factor_rb_stb:.4f}, "
      f"{state.density_lbm_ft3:.2f} lbm/ft3")
print(f"published oils like this one: median {state.viscosity_error.median_percent}%, worst "
      f"{state.viscosity_error.worst_percent}% of {state.viscosity_error.oils} oils")

# With diluent: blend the dead oil first. The gas stays with the crude, so per barrel of blend it
# is the crude's share. Measure the blend viscosity if you can: the errors stated were not measured
# on a blend calculated this way.
fraction = 0.1
blend = diluent.blend_density(crude_api=8.5, diluent_api=47, diluent_fraction=fraction,
                              fraction_basis="volume", volume_method="ideal")
mixed = diluent.blend_viscosity(
    temperature_f=120, crude_viscosity_cp=dead.viscosity_cp, diluent_viscosity_cp=1.0,
    crude_density_lbm_ft3=62.1, diluent_density_lbm_ft3=47.8,
    diluent_mass_fraction=blend.diluent_mass_fraction, rule="refutas")
diluted = heavy_oil.state(
    stock_tank_api=blend.blend_api, temperature_f=120,
    dead_oil_viscosity_cp=mixed.viscosity_cp,
    solution_gor_scf_stb=80 * (1 - fraction),
    gas_specific_gravity=0.6)
print(f"diluted to {blend.blend_api:.1f} degAPI: {diluted.viscosity_cp:.0f} cP with gas")
