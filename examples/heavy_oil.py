"""Heavy-oil properties from a named set of correlations. Synthetic fluid."""

import warnings

from wellkit import ExperimentalWarning, WellkitError, fluids

warnings.simplefilter("ignore", ExperimentalWarning)

oil = fluids.BlackOil(temperature_f=150, stock_tank_api=12, gas_specific_gravity=0.8,
                      solution_gor_at_bubblepoint_scf_stb=90)
for pressure in (400, 2000):
    state = fluids.heavy_oil(oil, pressure_psia=pressure, correlation_set="de_ghetto_1995_heavy")
    print(f"{pressure} psia, Pb = {state.bubblepoint_pressure_psia:.0f} psia: "
          f"Rs = {state.solution_gor_scf_stb:.1f} scf/STB, "
          f"Bo = {state.formation_volume_factor_rb_stb:.4f} RB/STB, "
          f"density = {state.density_lbm_ft3:.2f} lbm/ft3")
    print(f"  viscosity = {state.viscosity_cp}; {state.unavailable_reasons.get('viscosity_cp')}")

# A measured dead-oil viscosity at the same temperature replaces the correlated one.
measured = fluids.heavy_oil(oil, pressure_psia=400, correlation_set="de_ghetto_1995_heavy",
                            dead_oil_viscosity_cp=520)
print(f"dead oil 520 cP measured: {measured.viscosity_cp:.0f} cP at 400 psia")

# The set for extra-heavy oil is another choice, never an automatic one.
try:
    fluids.heavy_oil(oil, pressure_psia=400, correlation_set="de_ghetto_1995_extra_heavy")
except WellkitError as error:
    print(error)

# Above 176 degF oil() has no dead viscosity of its own. Measure it, or name a correlation.
hot = fluids.BlackOil(temperature_f=220, stock_tank_api=30, gas_specific_gravity=0.75,
                      solution_gor_at_bubblepoint_scf_stb=350)
dead = fluids.oil_dead_viscosity(stock_tank_api=30, temperature_f=220,
                                 correlation="beggs_robinson_1975")
state = fluids.oil(hot, pressure_psia=1000, dead_oil_viscosity_cp=dead)
print(f"30 degAPI at 220 degF: dead {dead:.2f} cP, live {state.viscosity_cp:.2f} cP "
      f"({state.viscosity_model})")
