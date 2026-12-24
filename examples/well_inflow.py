"""A pumped well from fluid level to maximum rate.

Data: well 3 of McCoy, Podio and Huddleston, "Analyzing Well Performance XV" (1987), Table 2.
The source works in gauge pressure; 14.7 psi is the atmosphere assumed here.
"""
from datetime import date

from wellkit import well

ATMOSPHERE = 14.7

survey = well.FluidLevel(
    date=date(2026, 1, 15), level_tvd_ft=3900, depth_datum="wellhead",
    casing_pressure_psi=10, casing_pressure_basis="gauge",
    atmospheric_pressure_psia=ATMOSPHERE)
# The casing pressure does not build up when the casing is closed: no gas in the column.
# The source prints no gas gravity or temperature: these are assumed.
gas = well.AnnulusGas(gas_specific_gravity=0.8, surface_temperature_f=80, deep_temperature_f=152,
                      deep_temperature_tvd_ft=4800)
intake = well.annulus_pressure(
    survey, gas=gas, depth_tvd_ft=4800, intake_tvd_ft=4800, oil_gradient_psi_per_ft=0.333,
    effective_oil_fraction=1)
print(f"producing pressure  {intake.pressure_psia - ATMOSPHERE:6.0f} psig (published 311)")
print(f"one foot of level   {intake.psi_per_ft_of_level:6.3f} psi")

# The inflow takes absolute pressures. The source fed gauge values to Vogel's ratio, so its
# printed maximum of 25 STB/d differs slightly from this one.
test = well.WellTest(date=date(2026, 1, 15), liquid_rate_stb_day=22, water_cut=1 - 17 / 22,
                     bottomhole_pressure_psia=intake.pressure_psia)
inflow = well.calibrate_inflow(
    (test,), reservoir_pressure_psia=1020 + ATMOSPHERE,
    bubblepoint_pressure_psia=1020 + ATMOSPHERE, reservoir_pressure_uncertainty_psi=50,
    bottomhole_pressure_uncertainty_psi=20, rate_uncertainty_fraction=0.1)
empty = well.inflow_rate(inflow, bottomhole_pressure_psia=0)
print(f"maximum liquid      {inflow.max_liquid_rate_stb_day:6.1f} STB/d")
print(f"maximum oil         {empty.oil_rate_stb_day:6.1f} STB/d")
print(f"declared range      {inflow.max_liquid_rate_low_stb_day:6.1f} to "
      f"{inflow.max_liquid_rate_high_stb_day:.1f} STB/d")
