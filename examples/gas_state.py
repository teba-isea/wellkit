"""Compare two absolute pressures for dry sweet gas with fixed gravity."""

from wellkit import fluids

for pressure in (1000, 2000):
    gas = fluids.gas_from_gravity(
        gas_specific_gravity_air=0.75,
        air_molar_mass_g_mol=28.9647,
        pressure_psia=pressure,
        temperature_rankine=609.67,
        standard_pressure_psia=14.65,
        standard_temperature_rankine=519.67,
        standard_z_factor=1.0,
    )
    print(f"{pressure} psia: Z={gas.z_factor:.6f}, Bg={gas.bg_rb_scf:.8f} rb/scf")
