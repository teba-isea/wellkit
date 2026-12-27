"""A deviated well: depths, dogleg, pump seat and rod contact. Every number is invented."""
from datetime import date

from wellkit import rods, survey, well

rows = [(0, 0), (1000, 0), (1300, 9), (1600, 18), (1900, 27), (2200, 36), (2500, 45), (2800, 54),
        (3100, 60), (3400, 60), (3700, 60), (4000, 60)]  # measured depth, inclination; azimuth 40
path = survey.Survey(tuple(survey.SurveyStation(md, inc, 40) for md, inc in rows),
                     max_spacing_ft=1000)
level_md, pump_top_md, pump_md = 2900, 3480, 3500
level, intake = survey.positions(path, depths_md_ft=(level_md, pump_md)).points
print(f"pump at {pump_md} ft MD is {intake.tvd_ft:.0f} ft TVD; highest dogleg "
      f"{survey.doglegs(path).highest.dogleg_deg_per_100ft:.1f} deg/100 ft")
seat = survey.pump_seat(path, top_md_ft=pump_top_md, bottom_md_ft=pump_md,
                        max_dogleg_deg_per_100ft=1.0)
print(f"pump seat within your limit: {seat.within_limit}")

# Pressure functions take vertical depth. Measured depth is accepted too, and reads high.
gas = well.AnnulusGas(0.7, 90, 130, 4000)
for name, liquid, bottom in (("TVD", level.tvd_ft, intake.tvd_ft), ("MD", level_md, pump_md)):
    reading = well.FluidLevel(date(2026, 1, 1), liquid, "wellhead", 60,
                              "gauge", 14.7)
    pressure = well.annulus_pressure(reading, gas=gas, depth_tvd_ft=bottom, intake_tvd_ft=bottom,
                                     oil_gradient_psi_per_ft=0.42, effective_oil_fraction=0.9)
    print(f"intake pressure with {name}: {pressure.pressure_psia:.0f} psia")

rod = rods.RodSection(pump_md, 1.25, 3.958, viscosity_cp=1500, fluid_specific_gravity=0.97)
string = (survey.RodOnTubing(rod, buoyed_weight_lbf_per_ft=3.7, contact_diameter_in=2.2,
                             coupling_spacing_ft=25),)
contact = survey.rod_contact(path, string, friction_coefficient=0.2,  # yours
                             axial_load_at_pump_lbf=8000, motion="rotating")
torque = rods.rod_torque((rod,), hydraulic_torque_lbf_ft=600, pump_friction_torque_lbf_ft=150,
                         speed_rpm=150)
print(f"side force up to {contact.highest_side_force_per_coupling_lbf:.0f} lbf per coupling; "
      f"torque {torque.surface_torque_lbf_ft:.0f} + {contact.contact_torque_lbf_ft:.0f} lbf ft; "
      f"surface tension {contact.surface_axial_load_lbf:.0f} lbf. Wear life is not predicted.")
