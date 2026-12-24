"""A pumped heavy oil well: pressure up the tubing, and the rate where well and pump balance.

Synthetic data. The viscosities are those of the produced mixture, oil with diluent and water,
as a laboratory would report them: the library does not estimate an emulsion.
"""
from datetime import date

from wellkit import pcp, tubing, well

DEPTH_FT = 3000
WELLHEAD_PSIA = 150
BUBBLEPOINT_PSIA = 100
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
    return tubing.tubing_pressure(stations, sections, fluid, liquid_rate_stb_day=rate,
                                  wellhead_pressure_psia=WELLHEAD_PSIA, step_tolerance_psi=TOLERANCE_PSI)


# ``tubing_pressure`` is for liquid alone, so no gas may come free anywhere in the tubing.
curve = []
for rate in (50, 150, 250, 350, 450):
    low, middle, high = (outflow(rate, factor) for factor in (0.7, 1.0, 1.4))
    assert min(point.pressure_psia for point in low.profile) > BUBBLEPOINT_PSIA
    curve.append(tubing.OutflowPoint(
        rate, middle.bottom_pressure_psia, low.bottom_pressure_low_psia, high.bottom_pressure_psia))
    print(f"{rate:4d} STB/d  discharge {middle.bottom_pressure_psia:6.0f} psia  gravity "
          f"{middle.gravity_psi:5.0f}  friction {middle.friction_psi:5.0f}  step error "
          f"{middle.step_error_psi:.2g} psi")

tests = [well.WellTest(date=date(2026, 1, 15), liquid_rate_stb_day=240, water_cut=0.3,
                       bottomhole_pressure_psia=700)]
errors = dict(reservoir_pressure_psia=1150, bubblepoint_pressure_psia=BUBBLEPOINT_PSIA,
              reservoir_pressure_uncertainty_psi=50, bottomhole_pressure_uncertainty_psi=30,
              rate_uncertainty_fraction=0.05)

# Bench tests of the pump with two liquids, and what one stock-tank barrel of liquid takes at the
# intake, free gas included. It holds at one intake pressure, assumed here and checked at the end.
SPEED_RPM = 200
DISPLACEMENT = 1.7
INTAKE_BBL_PER_STB = 1.04
ASSUMED_INTAKE_PSIA = 575
bench = tuple(pcp.PumpCurve(viscosity, tuple(
    pcp.CurvePoint(speed, added, DISPLACEMENT * speed - slip * added)
    for speed in (100, 300) for added in (0, 1000, 2000)))
    for viscosity, slip in ((100, 0.03), (1000, 0.01)))
pump = []
for added in (0, 500, 1000, 1500, 2000):
    read = pcp.curve_rate(bench, displacement_bbl_day_per_rpm=DISPLACEMENT, speed_rpm=SPEED_RPM,
                          differential_pressure_psi=added, viscosity_cp=420)
    low, high = (rate / INTAKE_BBL_PER_STB
                 for rate in (read.rate_low_bbl_day, read.rate_high_bbl_day))
    pump.append(tubing.PumpPoint(added, 0.5 * (low + high), low, high))

answer = tubing.operating_points(
    well.calibrate_inflow(tests, **errors), curve, inflow_to_node_psi=0,
    pressure_tolerance_psi=TOLERANCE_PSI, pump=pump,
    inflow_alternatives=tubing.inflow_corners(tests, **errors))
print(answer.status)
for point in answer.crossings:
    print(f"{point.stability}: {point.liquid_rate_stb_day:.0f} STB/d of liquid, "
          f"{point.oil_rate_stb_day:.0f} of oil, intake {point.node_pressure_psia:.0f} psia, "
          f"pump adds {point.added_pressure_psi:.0f} psi")
    if abs(point.node_pressure_psia - ASSUMED_INTAKE_PSIA) > 25:
        print(f"convert the pump curve again: it assumes {ASSUMED_INTAKE_PSIA} psia at the intake")
span = answer.declared_range
print(f"declared errors: {span.liquid_rate_low_stb_day:.0f} to "
      f"{span.liquid_rate_high_stb_day:.0f} STB/d over {span.cases} cases, "
      f"{span.cases_without_stable_crossing} without a stable crossing")
