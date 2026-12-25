"""A progressing cavity pump from a fluid level to hydraulic torque.

Synthetic well.
"""
from datetime import date

from wellkit import pcp, well

survey = well.FluidLevel(
    date=date(2026, 1, 15), level_tvd_ft=2900, depth_datum="wellhead",
    casing_pressure_psi=60, casing_pressure_basis="gauge", atmospheric_pressure_psia=14.7)
gas = well.AnnulusGas(gas_specific_gravity=0.7, surface_temperature_f=80, deep_temperature_f=132,
                      deep_temperature_tvd_ft=3500)
intake = well.annulus_pressure(
    survey, gas=gas, depth_tvd_ft=3500, intake_tvd_ft=3500, oil_gradient_psi_per_ft=0.42,
    effective_oil_fraction=0.7)

pump = pcp.displacement_from_geometry(
    eccentricity_mm=10, rotor_diameter_mm=40, stator_pitch_mm=300, radial_clearance_mm=0)
displacement = pump.displacement_bbl_day_per_rpm

# Hydraulic torque only. The shaft also carries friction: do not size equipment with this alone.
load = pcp.pump_load(
    displacement_bbl_day_per_rpm=displacement, intake_pressure_psia=intake.pressure_psia,
    discharge_pressure_psia=1600)

print(f"intake pressure      {intake.pressure_psia:7.1f} psia")
print(f"hydraulic torque     {load.hydraulic_torque_not_shaft_lbf_ft:7.0f} lbf ft, "
      f"{', '.join(load.diagnostics)}")
