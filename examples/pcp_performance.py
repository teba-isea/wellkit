"""A progressing cavity pump from a fluid level to torque and a check against its curve.

Synthetic well and curve. Fluid properties are made up for the example: supply your own.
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
# A bench test with one liquid of 100 cP: rate at two speeds and three differential pressures.
bench = pcp.PumpCurve(100, tuple(
    pcp.CurvePoint(speed, pressure, displacement * speed - 0.1 * pressure)
    for speed in (100, 300) for pressure in (0, 1000, 2000)))

check = pcp.operating_check(
    intake_pressure_psia=intake.pressure_psia,
    intake_psi_per_ft_of_level=intake.psi_per_ft_of_level,
    displacement_bbl_day_per_rpm=displacement, speed_rpm=200,
    oil_rate_stb_day=200, water_rate_stb_day=200,
    fluid=(pcp.IntakeFluid(100, 1.05, 1.0, 1.0), pcp.IntakeFluid(900, 1.13, 1.0, 0.2)),
    minimum_intake_pressure_psia=150, maximum_intake_gas_fraction=0.4,
    level_uncertainty_ft=100, speed_uncertainty_rpm=5, rate_uncertainty_fraction=0.1,
    gas_fraction_uncertainty=0.05, curves=(bench,), discharge_pressure_psia=1600,
    viscosity_cp=100)
# Ideal torque and power. They did not match measured bench torque: do not size equipment.
load = pcp.pump_load(
    displacement_bbl_day_per_rpm=displacement, speed_rpm=200,
    pumped_rate_bbl_day=check.efficiency.intake_total_bbl_day,
    intake_pressure_psia=intake.pressure_psia, discharge_pressure_psia=1600,
    friction_torque_lbf_ft=50)

print(f"intake pressure      {check.intake_pressure_psia:7.1f} psia")
print(f"surface efficiency   {check.efficiency.surface_efficiency:7.1%}")
print(f"intake efficiency    {check.efficiency.intake_efficiency:7.1%}")
print(f"unexplained          {check.balance.unexplained_low_bbl_day:7.1f} bbl/d, "
      f"{check.balance.status}")
print(f"ideal total torque   {load.ideal_total_torque_lbf_ft:7.0f} lbf ft")
print(f"ideal shaft power    {load.ideal_shaft_power_hp:7.1f} hp")
print(f"diagnostics          {', '.join(load.diagnostics)}")
