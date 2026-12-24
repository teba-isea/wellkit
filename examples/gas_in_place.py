"""Gas with CO2 and H2S, then gas in place from p/z. The reservoir is synthetic."""
import warnings

from wellkit import ExperimentalWarning, WellkitError, fluids, reservoir

warnings.simplefilter("ignore", ExperimentalWarning)

PSI, SCF = 6894.757293168, 0.028316846592


def gas(pressure_psia):
    return fluids.sour_gas(gas_specific_gravity=0.75, co2_mole_fraction=0.04,
                           h2s_mole_fraction=0.06, n2_mole_fraction=0.01,
                           pressure_psia=pressure_psia, temperature_f=200)


state = gas(4000)
print(f"4000 psia, 200 degF: Z = {state.z_factor:.4f}, "
      f"Bg = {state.formation_volume_factor_rcf_scf:.6f} rcf/scf, "
      f"density = {state.density_lbm_ft3:.2f} lbm/ft3")
print(f"  viscosity = {state.viscosity_cp}: {state.viscosity_unavailable_reason}")

# Average reservoir pressure in psia after a long shut-in, and Bscf produced.
history = [(4000, 0), (3800, 5.0), (3590, 10.5), (3215, 21.0), (2870, 31.0),
           (2430, 44.5), (2020, 57.5)]
points = [reservoir.GasMaterialBalancePoint(
    pressure_pa=pressure * PSI, z_factor=gas(pressure).z_factor,
    cumulative_gas_m3=produced * 1e9 * SCF) for pressure, produced in history]


def balance(points):
    # A constant relative error of Z cancels. This is the part that changes with pressure.
    return reservoir.gas_material_balance(
        points, pressure_error_pa=15 * PSI, initial_pressure_error_pa=15 * PSI,
        production_relative_error=0.01, z_relative_error=0.005)


billion = 1e9 * SCF
for count in (2, 4, 7):
    result = balance(points[:count])
    low, high = (limit / billion for limit in result.gas_in_place_interval_m3)
    print(f"{count - 1} points after the initial one: G = {result.gas_in_place_m3 / billion:.0f} "
          f"Bscf, {low:.0f} to {high:.0f} if the reservoir is volumetric. "
          f"R2 = {result.r_squared:.4f}")
print(f"The points cannot settle: {', '.join(result.diagnostics)}")

# A gas richer in H2S than any measurement the function answers is refused.
try:
    fluids.sour_gas(gas_specific_gravity=1.0, co2_mole_fraction=0.05, h2s_mole_fraction=0.7,
                    n2_mole_fraction=0, pressure_psia=2000, temperature_f=200)
except WellkitError as error:
    print(error)
