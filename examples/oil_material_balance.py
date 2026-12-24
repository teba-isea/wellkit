"""Oil in place from pressures and production: Virginia Hills, Main Zone, then a synthetic case.

Data of the first case: Havlena and Odeh, J. Pet. Tech., July 1964, Table 3.
"""
from wellkit import fluids, reservoir

PSI, ATMOSPHERE, BARREL = 6894.757293168, 101325.0, 0.158987294928
MONTH = 30.4375 * 86400
RATIO = 0.028316846592 / BARREL     # scf/STB to m3/m3

# Months since October 1957, psig, thousand STB of oil, thousand bbl of water, and oil
# compressibility in 1e-6/psi.
table = [(0, 3685, 0, 0, 11.01), (6, 3680, 20.481, 0, 11.02), (15, 3676, 34.750, 0, 11.03),
         (18, 3667, 78.557, 0, 11.04), (27, 3664, 101.846, 0, 11.05), (30, 3640, 215.681, 0, 11.08),
         (33, 3605, 364.613, 0, 11.13), (36, 3567, 542.985, 0.159, 11.18),
         (39, 3515, 841.591, 0.805, 11.26), (42, 3448, 1273.530, 2.579, 11.35),
         (45, 3360, 1691.887, 5.008, 11.48),
         (48, 3275, 2127.077, 6.500, 11.60), (51, 3188, 2575.330, 8.000, 11.86)]
points = [reservoir.MaterialBalancePoint(
    time_s=month * MONTH, pressure_pa=pressure * PSI + ATMOSPHERE,
    cumulative_oil_m3=oil * 1e3 * BARREL, cumulative_net_water_m3=water * 1e3 * BARREL,
    oil_volume_factor_m3_m3=1.3102 * (1 + compressibility * 1e-6 * (3685 - pressure)),
    # Every pressure is above the bubble point, so the gas stayed dissolved.
    cumulative_net_gas_m3=None, solution_gas_ratio_m3_m3=None, gas_volume_factor_m3_m3=None)
    for month, pressure, oil, water, compressibility in table]
result = reservoir.oil_material_balance(
    points, water_volume_factor_m3_m3=1.0, connate_water_saturation=0.241,
    water_compressibility_per_pa=3.6e-6 / PSI, rock_compressibility_per_pa=4.95e-6 / PSI,
    gas_cap_ratio=0, influx=None, pressure_error_pa=10 * PSI, initial_pressure_error_pa=10 * PSI,
    production_relative_error=0.01)


def limits(result, unit):
    """The limits of N. There is no lower one when the data cannot exclude a missing drive."""
    low, high = result.oil_in_place_interval_m3
    start = "no lower limit" if low is None else f"{low / unit:.2f}"
    return f"{start} to {high / unit:.2f}"


million = 1e6 * BARREL
print(f"Virginia Hills: {result.oil_in_place_m3 / million:.1f} million STB "
      f"({limits(result, million)}), paper 270.6")
print(f"  {result.status}: {', '.join(result.reasons)}")

# Below the bubble point with an aquifer. Properties come from wellkit.fluids and the influx
# from aquifer_influx. The production is made from 6 million m3 of oil and 0.7 of that influx.
oil = fluids.BlackOil(temperature_f=200, stock_tank_api=35, gas_specific_gravity=0.75,
                      solution_gor_at_bubblepoint_scf_stb=600)
start = fluids.oil_bubblepoint(oil)
pressures = [start - drop for drop in (0, 250, 430, 570, 690, 790, 870, 930)]    # psia
aquifer = reservoir.InfiniteRadialAquifer(
    permeability_m2=5e-14, porosity=0.2, viscosity_pa_s=4e-4, total_compressibility_per_pa=1e-9,
    thickness_m=12, inner_radius_m=1500, circle_fraction=0.5)
influx = [sample.cumulative_influx_m3 for sample in reservoir.aquifer_influx(
    [year * 12 * MONTH for year in range(8)], [p * PSI for p in pressures],
    initial_pressure_pa=start * PSI, aquifer=aquifer).samples]
points = []
for year, pressure in enumerate(pressures):
    state = fluids.oil(oil, pressure_psia=pressure)
    gas = fluids.gas_from_gravity(gas_specific_gravity=0.75, pressure_psia=pressure,
                                  temperature_f=200)
    bo, rs = state.formation_volume_factor_rb_stb, state.solution_gor_scf_stb * RATIO
    bg = gas.formation_volume_factor_rcf_scf
    if not points:
        bo_initial, rs_initial = bo, rs
    withdrawal = 6e6 * (bo - bo_initial + (rs_initial - rs) * bg) + 0.7 * influx[year]
    producing = rs_initial * (1 + 0.05 * year)
    produced = withdrawal / (bo + (producing - rs) * bg)
    points.append(reservoir.MaterialBalancePoint(
        time_s=year * 12 * MONTH, pressure_pa=pressure * PSI, cumulative_oil_m3=produced,
        cumulative_net_gas_m3=producing * produced, cumulative_net_water_m3=0,
        oil_volume_factor_m3_m3=bo, solution_gas_ratio_m3_m3=rs, gas_volume_factor_m3_m3=bg))
balance = dict(water_volume_factor_m3_m3=1.0, connate_water_saturation=0,
               water_compressibility_per_pa=0, rock_compressibility_per_pa=0, gas_cap_ratio=0,
               pressure_error_pa=10 * PSI, initial_pressure_error_pa=10 * PSI,
               production_relative_error=0.02)
print("Synthetic, 6.00 million m3 and an influx multiplier of 0.70:")
for name, given in (("influx scaled", reservoir.ScaledInflux(cumulative_shape=influx)),
                    ("no influx", None)):
    result = reservoir.oil_material_balance(points, influx=given, **balance)
    if result.oil_in_place_m3 is None:
        print(f"  {name}: {result.status} ({', '.join(result.reasons)})")
        continue
    last = result.rows[-1]
    print(f"  {name}: {result.oil_in_place_m3 / 1e6:.2f} ({limits(result, 1e6)}), "
          f"{' '.join((result.status, *result.reasons))}")
    print(f"    last point: oil {last.oil_share:.0%}, water {last.influx_share:.0%}")
