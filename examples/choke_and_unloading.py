"""Rate through a wellhead choke and the least gas rate that lifts liquids. Synthetic numbers."""
from wellkit.tubing import critical_flow_choke, minimum_unloading_rate

choke = critical_flow_choke(correlation="gilbert_1954", choke_size_64ths=32,
                            gas_liquid_ratio_scf_stb=500, wellhead_pressure_psia=800,
                            downstream_pressure_psia=200)
print(f"{choke.liquid_rate_stb_day:.0f} STB/d")
for other in choke.alternatives:
    print(f"  {other.correlation}: {other.liquid_rate_stb_day:.0f} STB/d")

gas = minimum_unloading_rate(model="turner_1969", pressure_psia=500, temperature_degf=100,
                             gas_specific_gravity=0.65, inner_diameter_in=2.441,
                             liquid_density_lb_per_ft3=67, surface_tension_dyn_cm=60)
print(f"Turner {gas.gas_rate_mscf_day:.0f} Mscf/d, Coleman {gas.other_gas_rate_mscf_day:.0f}")
