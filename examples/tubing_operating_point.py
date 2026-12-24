"""A pumped heavy oil well: pressure up the tubing, and the rate where well and pump balance.

Synthetic data. The viscosities are those of the produced mixture, oil with diluent and water,
as a laboratory would report them: the library does not estimate an emulsion.
"""
from datetime import date

from wellkit import tubing, well

DEPTH_FT = 3000
WELLHEAD_PSIA = 150
TOLERANCE_PSI = 0.1

# Two legs: vertical to 1000 ft, then deviated. The flowing temperatures are declared.
stations = [tubing.Station(md_ft=0, tvd_ft=0, temperature_degf=95),
            tubing.Station(md_ft=1000, tvd_ft=1000, temperature_degf=107),
            tubing.Station(md_ft=3400, tvd_ft=DEPTH_FT, temperature_degf=130)]
sections = [tubing.TubingSection(bottom_md_ft=3400, inner_diameter_in=3.5, roughness_in=0.002,
                                 rod_diameter_in=1.0)]


def outflow(rate, viscosity_factor):
    """Discharge pressure for one rate, with the viscosity scaled inside its declared error."""
    fluid = [tubing.FluidPoint(
        temperature_degf=temperature, pressure_psia=pressure,
        liquid_volume_factor_bbl_per_stb=1.01, liquid_density_lb_per_ft3=60.5,
        liquid_viscosity_cp=viscosity * viscosity_factor)
        for temperature, viscosity in ((95, 1800), (130, 420)) for pressure in (100, 6000)]
    return tubing.tubing_pressure(stations, sections, fluid, liquid_rate_stb_per_d=rate,
                                  wellhead_pressure_psia=WELLHEAD_PSIA, step_tolerance_psi=TOLERANCE_PSI)


curve = []
for rate in (50, 150, 250, 350, 450):
    low, middle, high = (outflow(rate, factor) for factor in (0.7, 1.0, 1.4))
    curve.append(tubing.OutflowPoint(
        rate, middle.bottom_pressure_psia, low.bottom_pressure_low_psia, high.bottom_pressure_psia))
    print(f"{rate:4d} STB/d  discharge {middle.bottom_pressure_psia:6.0f} psia  gravity "
          f"{middle.gravity_psi:5.0f}  friction {middle.friction_psi:5.0f}  step error "
          f"{middle.step_error_psi:.2g} psi")

tests = [well.WellTest(date=date(2026, 1, 15), liquid_rate_stb_per_d=240, water_cut=0.3,
                       bottomhole_pressure_psia=700)]
errors = dict(reservoir_pressure_psia=1150, bubblepoint_pressure_psia=400,
              reservoir_pressure_uncertainty_psi=50, bottomhole_pressure_uncertainty_psi=30,
              rate_uncertainty_fraction=0.05)

# The pump at one speed, in stock-tank barrels, from the user's own curve.
pump = [tubing.PumpPoint(added_pressure_psi=added, liquid_rate_stb_per_d=rate,
                         liquid_rate_low_stb_per_d=0.93 * rate,
                         liquid_rate_high_stb_per_d=1.04 * rate)
        for added, rate in ((0, 330), (1000, 310), (2000, 270), (3000, 190))]

answer = tubing.operating_points(
    well.calibrate_inflow(tests, **errors), curve, inflow_to_node_psi=0,
    pressure_tolerance_psi=TOLERANCE_PSI, pump=pump,
    inflow_alternatives=tubing.inflow_corners(tests, **errors))
print(answer.status)
for point in answer.crossings:
    print(f"{point.stability}: {point.liquid_rate_stb_per_d:.0f} STB/d of liquid, "
          f"{point.oil_rate_stb_per_d:.0f} of oil, intake {point.node_pressure_psia:.0f} psia, "
          f"pump adds {point.added_pressure_psi:.0f} psi")
span = answer.declared_range
print(f"declared errors: {span.liquid_rate_low_stb_per_d:.0f} to "
      f"{span.liquid_rate_high_stb_per_d:.0f} STB/d over {span.cases} cases, "
      f"{span.cases_without_stable_crossing} without a stable crossing")
