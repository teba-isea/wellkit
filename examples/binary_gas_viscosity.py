"""Binary gas viscosity from supplied transport data, at zero and at low density.

The numbers are synthetic. Only CO2/N2 was checked against measurements.
"""

from wellkit import fluids

components = [fluids.DiluteComponent("A", 0.25, 0.020, 1.0e-5),
              fluids.DiluteComponent("B", 0.75, 0.040, 2.0e-5)]
common = dict(interaction_viscosity_pa_s=1.5e-5, cross_section_ratio=1.0, temperature_k=350)
dilute = fluids.binary_gas_viscosity(components, **common, model=fluids.DiluteLimit())
dense = fluids.binary_gas_viscosity(components, **common, model=fluids.FirstDensity(
    contact_diameters_m=(2e-10, 3e-10), pure_co_volumes_m3_per_mol=(4e-5, 6e-5),
    cross_co_volume_m3_per_mol=5e-5, molar_density_mol_m3=100))
print(f"Zero density {dilute.viscosity_pa_s:.6e} Pa s; "
      f"at 100 mol/m3 {dense.viscosity_pa_s:.6e} Pa s")
