"""Z, density, Bg and Cg of a methane and CO2 gas by Peng-Robinson.

Read the measured error in docs/python-api/fluids.md before trusting the density.
The component constants are illustrative; use your own sourced data.
"""

from wellkit import fluids

components = [
    fluids.PRComponent(name="C1", species_class="hydrocarbon", mole_fraction=0.9,
                       critical_temperature_k=190.56, critical_pressure_kpa=4599.0,
                       acentric_factor=0.011, source="example"),
    fluids.PRComponent(name="CO2", species_class="CO2", mole_fraction=0.1,
                       critical_temperature_k=304.13, critical_pressure_kpa=7377.0,
                       acentric_factor=0.224, source="example"),
]
state = fluids.gas_from_composition(
    components,
    interactions=[fluids.PRInteraction("C1", "CO2", 0.1, "example")],
    molar_masses=[fluids.ComponentMolarMass("C1", 16.043, "example"),
                  fluids.ComponentMolarMass("CO2", 44.010, "example")],
    pressure_kpa=10000, temperature_k=350,
    standard_pressure_kpa=101.325, standard_temperature_k=288.15,
)
print(f"Z {state.z_factor:.6f}, density {state.density_kg_m3:.4f} kg/m3, "
      f"Bg {state.formation_volume_factor_m3_m3:.7f}")
