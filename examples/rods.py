"""Torque and stress of a rod string at one operating point. Every number is invented."""
from wellkit import pcp, rods

load = pcp.pump_load(displacement_bbl_day_per_rpm=3.0, intake_pressure_psia=300,
                     discharge_pressure_psia=1500)
sections = (
    rods.RodSection(2000, 1.25, 3.958, viscosity_cp=1500, fluid_specific_gravity=0.97),
    rods.RodSection(1500, 1.0, 3.958, viscosity_cp=900, fluid_specific_gravity=0.97),
)
torque = rods.rod_torque(sections, hydraulic_torque_lbf_ft=load.hydraulic_torque_not_shaft_lbf_ft,
                         pump_friction_torque_lbf_ft=150, speed_rpm=200)
# The axial load is yours, from your design tool or a load cell; it is not computed here.
stress = rods.rod_stress(rod_diameter_in=1.25, torque_lbf_ft=torque.surface_torque_lbf_ft,
                         axial_load_lbf=15000, yield_strength_psi=85000)
margin = rods.torque_margin(torque_lbf_ft=torque.surface_torque_lbf_ft,
                            torque_limit_lbf_ft=1500)

print(f"surface torque {torque.surface_torque_lbf_ft:.0f} lbf ft: hydraulic "
      f"{torque.hydraulic_torque_lbf_ft:.0f}, pump friction "
      f"{torque.pump_friction_torque_lbf_ft:.0f}, rod drag {torque.rod_drag_torque_lbf_ft:.0f}")
print(f"von Mises {stress.von_mises_stress_psi:.0f} psi, {stress.yield_share:.0%} of yield")
print(f"{margin.share_of_limit:.0%} of the torque limit, {margin.margin_lbf_ft:.0f} lbf ft left")
