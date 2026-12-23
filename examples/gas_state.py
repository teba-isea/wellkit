"""Compare two absolute pressures for dry sweet gas with fixed gravity."""

from wellkit import fluids

for pressure in (1000, 2000):
    gas = fluids.gas_from_gravity(
        gas_specific_gravity=0.75,
        pressure_psia=pressure,
        temperature_f=150,
        standard_z_factor=1.0,
    )
    print(f"{pressure} psia: Z={gas.z_factor:.6f}, Bg={gas.formation_volume_factor_rb_scf:.8f} RB/scf")
