"""Discharge pressure of a pumped well that carries some free gas up its tubing.

Synthetic data. The fluid table is what a laboratory or your own PVT model would give: the library
does not estimate it. Here the dissolved gas grows with pressure up to 120 scf/STB.
"""
from wellkit import tubing

GAS_LIQUID_RATIO = 200  # scf per stock-tank barrel of liquid that goes through the pump
DISCHARGE_MD_FT, DISCHARGE_TVD_FT = 4200, 4000

stations = [tubing.Station(md_ft=0, tvd_ft=0, temperature_degf=100),
            tubing.Station(DISCHARGE_MD_FT, DISCHARGE_TVD_FT, temperature_degf=140)]
sections = [tubing.TubingSection(bottom_md_ft=DISCHARGE_MD_FT, inner_diameter_in=2.992,
                                 roughness_in=0.0018)]
fluid = [tubing.GasLiquidPoint(
    temperature_degf=temperature, pressure_psia=pressure,
    solution_gas_liquid_ratio_scf_stb=min(0.08 * pressure, 120),
    liquid_volume_factor_bbl_per_stb=1.02 + 0.00002 * min(pressure, 1500),
    liquid_density_lb_per_ft3=57, liquid_viscosity_cp=viscosity, surface_tension_dyn_cm=28,
    gas_z_factor=1 - 0.00008 * pressure, gas_viscosity_cp=0.013)
    for temperature, viscosity in ((100, 40), (140, 18)) for pressure in (20, 500, 1500, 3000)]

result = tubing.gas_liquid_pressure(
    stations, sections, fluid, liquid_rate_stb_day=600,
    gas_liquid_ratio_scf_stb=GAS_LIQUID_RATIO, gas_specific_gravity=0.7,
    wellhead_pressure_psia=200, step_tolerance_psi=0.5)
print(f"discharge {result.bottom_pressure_psia:.0f} psia: weight {result.gravity_psi:.0f}, "
      f"friction {result.friction_psi:.0f}, acceleration {result.acceleration_psi:.1f} psi; "
      f"free gas over {result.gas_length_ft:.0f} of {DISCHARGE_MD_FT} ft")
for point in result.profile:
    print(f"  {point.md_ft:6.0f} ft {point.pressure_psia:6.0f} psia  holdup "
          f"{point.liquid_holdup:.2f}  {point.flow_pattern}")
print(result.diagnostics)
