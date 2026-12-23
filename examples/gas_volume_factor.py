"""Gas volume factor from a measured or charted Z, at the default standard conditions."""

from wellkit import fluids

gas = fluids.gas_volume_factor_from_z(
    pressure_psia=2000, temperature_f=140, z_factor=0.8, standard_z_factor=1.0)
print(f"standard conditions: {gas.standard_pressure_psia} psia, {gas.standard_temperature_f} degF")
print(f"Bg = {gas.formation_volume_factor_rb_scf:.8f} RB/scf"
      f" = {gas.formation_volume_factor_rcf_scf:.8f} rcf/scf")
