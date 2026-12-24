"""What a linear waterflood could recover, for a light and a heavier oil in the same rock.

The curves are synthetic power laws, so the source is declared as "estimated".
"""
from wellkit import waterflood

curves = tuple(
    waterflood.RelativePermeabilityPoint(
        water_saturation=0.2 + 0.55 * i / 40, water=0.25 * (i / 40) ** 2.5,
        oil=0.9 * (1 - i / 40) ** 2)
    for i in range(41))

for oil_viscosity_cp in (2.0, 300.0):
    result = waterflood.linear_waterflood(
        curves, relative_permeability_source="estimated",
        initial_water_saturation=0.2, free_gas_saturation=0.0,
        oil_viscosity_cp=oil_viscosity_cp, water_viscosity_cp=0.6,
        oil_volume_factor_bbl_per_stb=1.08, water_volume_factor_bbl_per_stb=1.01,
        oil_viscosity_relative_error=0.2, water_viscosity_relative_error=0.05,
        relative_permeability_ratio_relative_error=0.3,
        pore_volumes_injected=(0.25, 0.5, 1.0))
    arrival = result.breakthrough_pore_volumes
    print(f"Oil {oil_viscosity_cp:g} cP: front {result.stability}, mobility ratio "
          f"{result.front_mobility_ratio.value:.2f}, water arrives after {arrival.value:.2f} "
          f"pore volumes ({arrival.low:.2f} to {arrival.high:.2f})")
    for point in result.points:
        oil, cut = point.oil_recovered_fraction, point.surface_water_cut
        recovery = (f"at most {oil.high:.0%}" if point.recovery_reading == "upper_bound"
                    else f"{oil.value:.0%} ({oil.low:.0%} to {oil.high:.0%})")
        print(f"  {point.pore_volumes_injected:g} pore volumes: recovery {recovery}, "
              f"surface water cut {cut.value:.0%}")
    print(f"  {', '.join(result.warnings)}")
