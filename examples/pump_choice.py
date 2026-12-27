"""Compare three pumps for one well, from two viscosities to torque at surface. All invented."""
from wellkit import pump_choice, rods, tubing, viscosity

line = viscosity.fit_temperature((
    viscosity.ViscosityPoint(temperature_f=122, viscosity_cp=2600, density_lbm_ft3=61.9),
    viscosity.ViscosityPoint(temperature_f=176, viscosity_cp=420, density_lbm_ft3=60.6)))
mu = viscosity.viscosity_at(line, temperature_f=140, density_lbm_ft3=61.5,
                            outside="refuse").viscosity_cp
discharge = tubing.tubing_pressure(
    (tubing.Station(0, 0, 140), tubing.Station(3000, 3000, 140)),
    (tubing.TubingSection(3000, 3.958, 0.0018, rod_diameter_in=1.25),),
    tuple(tubing.FluidPoint(140, p, 1.0, 61.5, mu) for p in (50, 3000)),
    liquid_rate_stb_day=500, wellhead_pressure_psia=200,
    step_tolerance_psi=0.5).bottom_pressure_psia

result = pump_choice.check_pumps(
    (pump_choice.PumpOption("small", 2.0, 2100, 300, 900),
     pump_choice.PumpOption("medium", 3.5, 1800, 300, 1200),
     pump_choice.PumpOption("large", 6.0, 1200, 250, None)),
    intake_rate_with_diluent_bbl_day=520, intake_pressure_psia=300, discharge_pressure_psia=discharge,
    efficiency_range=(0.6, 0.85), friction_share_of_rated_torque=0.2,
    rod_sections=(rods.RodSection(3000, 1.25, 3.958, mu, 0.985),),
    surface_torque_limit_lbf_ft=1500)

print(f"{mu:.0f} cP at 140 degF, pump must add {result.differential_pressure_psi:.0f} psi")
for pump in result.pumps:
    print(f"{pump.name:6} {pump.speed_low_rpm:3.0f}-{pump.speed_high_rpm:3.0f} rpm; breaks "
          f"{pump.violates}; at low efficiency {pump.violates_in_part}; unknown {pump.unknown}")
