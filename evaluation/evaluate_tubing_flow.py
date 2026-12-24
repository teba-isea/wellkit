"""Error of the tubing pressure against measurements, and of its step, on declared cases.

Run against the installed package: ``python evaluation/evaluate_tubing_flow.py``.
To run the same cases with the open libraries, use an environment that has them and no Wellkit:
``python evaluation/evaluate_tubing_flow.py --library pyrestoolbox`` with pyrestoolbox 3.10.3, or
``--library fluids`` with fluids 1.3.0. pyResToolbox is GPL-3.0 and is only imported.
"""

import argparse
import json
import random
import warnings
from math import cos, exp, log, pi, radians
from pathlib import Path


CASES = json.loads((Path(__file__).resolve().parents[1] / "specs/cases/tubing-flow.json")
                   .read_text(encoding="utf-8"))
M_PER_FT = 0.3048
PA_PER_PSI = 6894.757293168361
FT3_PER_BBL = 5.614583333333333
# Both libraries take a pipe this short, ft, so that the answer is the gradient at the assumed
# pressure of 14.7 psia. The report prints neither the pressure nor the length of each run.
AIR_WATER_FT = 0.1


def area_ft2(inner_in):
    return pi / 4 * (inner_in / 12)**2


def summary(name, errors):
    absolute = [abs(error) for error in errors]
    print(f"  {name:<52} mean {100 * sum(errors) / len(errors):+6.1f} %   mean absolute "
          f"{100 * sum(absolute) / len(errors):5.1f} %   largest {100 * max(absolute):5.1f} %")


# PVT of the Forties wells for Wellkit. pyResToolbox calculates its own.

def gas_factor(pressure, temperature, gravity):
    """Papay's equation with the pseudocritical point of Sutton."""
    critical_pressure = 756.8 - 131.0 * gravity - 3.6 * gravity**2
    critical_temperature = 169.2 + 349.5 * gravity - 74.0 * gravity**2
    p, t = pressure / critical_pressure, (temperature + 459.67) / critical_temperature
    return 1 - 3.53 * p / 10**(0.9813 * t) + 0.274 * p**2 / 10**(0.8157 * t)


def crude(case, pressure):
    """Standing for solution gas and volume, Beggs and Robinson for viscosity."""
    api = 141.5 / case["oil_gravity"] - 131.5
    temperature, gravity = case["temperature_degf"], case["gas_gravity"]
    ratio = case["gas_rate_mscf_per_d"] * 1000 / case["oil_rate_stb_day"]
    dissolved = min(ratio, gravity * ((pressure / 18.2 + 1.4)
                                      * 10**(0.0125 * api - 0.00091 * temperature))**1.2048)
    volume = 0.9759 + 0.00012 * (dissolved * (gravity / case["oil_gravity"])**0.5
                                 + 1.25 * temperature)**1.2
    dead = 10**(10**(3.0324 - 0.02023 * api) * temperature**-1.163) - 1
    viscosity = (10.715 * (dissolved + 100)**-0.515
                 * dead**(5.44 * (dissolved + 150)**-0.338))
    density = (62.4 * case["oil_gravity"] + 0.0136 * dissolved * gravity) / volume
    space = gas_factor(pressure, temperature, gravity) * (temperature + 459.67) / pressure
    return volume, density, viscosity, (ratio - dissolved) * 0.02827 * space, 2.7 * gravity / space


def gassy_well(case, warmer):
    """One measured well in the form ``crude`` reads, at one pair of assumed temperatures."""
    data = CASES["measured_gassy_wells"]
    oil = case["liquid_rate_stb_day"] * (1 - case["water_cut"])
    return {**case, "oil_rate_stb_day": oil,
            "gas_rate_mscf_per_d": oil * case["gas_oil_ratio_scf_per_stb"] / 1000,
            "top_degf": data["wellhead_temperatures_degf"][warmer],
            "bottom_degf": data["bottomhole_temperatures_degf"][warmer]}


def gassy_wells():
    """Measured wells in tubing of 2.99 and 2.44 in, over the assumed temperatures."""
    from wellkit import WellkitError, tubing

    print("Wells of Hasan and Kabir, pressure drop to the deepest gauge")
    for case in CASES["measured_gassy_wells"]["wells"]:
        for warmer in range(3):
            well, cut = gassy_well(case, warmer), case["water_cut"]
            points = []
            for temperature in (well["top_degf"], well["bottom_degf"]):
                for i in range(41):
                    pressure = 150 * (6000 / 150)**(i / 40)
                    volume, density, viscosity, free, gas_density = crude(
                        {**well, "temperature_degf": temperature}, pressure)
                    # Water of 63.5 lb/ft3 rides with the oil, whose viscosity is kept.
                    both = (1 - cut) * volume + cut
                    points.append(tubing.GasFluidPoint(
                        temperature, pressure, both,
                        ((1 - cut) * volume * density + cut * 63.5) / both, viscosity,
                        (1 - cut) * free, gas_density, 0.018, 30))
            length, top = case["depths_ft"][-1], case["wellhead_psig"]
            name = f"  {case['id']}, {well['top_degf']} to {well['bottom_degf']} degF: "
            try:
                result = tubing.gas_tubing_pressure(
                    [tubing.Station(0, 0, well["top_degf"]),
                     tubing.Station(length, length * cos(radians(case["deviation_deg"])),
                                    well["bottom_degf"])],
                    [tubing.TubingSection(length, case["inner_diameter_in"], 0.0018)], points,
                    liquid_rate_stb_day=case["liquid_rate_stb_day"],
                    wellhead_pressure_psia=top + 14.7, step_tolerance_psi=0.1)
            except WellkitError as error:
                print(f"{name}{error.code}, {error}")
                continue
            drop = result.bottom_pressure_psia - 14.7 - top
            print(f"{name}{100 * (drop / (case['measured_psig'][-1] - top) - 1):+.1f} %")
        if printed := case.get("printed_beggs_brill_psig"):
            measured = case["measured_psig"][-1] - case["wellhead_psig"]
            print(f"  {case['id']}, Beggs and Brill as the thesis prints it: "
                  f"{100 * ((printed[-1] - case['wellhead_psig']) / measured - 1):+.1f} %")


def wellkit_errors():
    from wellkit import tubing

    case = CASES["vertical_air_water"]
    fluid = case["assumed"]
    base = fluid["pressure_psia"]
    print("Air and water, total gradient at the assumed pressure")
    slow_liquid, accelerated = [], []
    for pipe in case["pipes"]:
        inner, errors = pipe["inner_diameter_in"], []
        for liquid, gas, measured in pipe["rows"]:
            rate = liquid / M_PER_FT * area_ft2(inner) * 86400 / FT3_PER_BBL
            volume = gas / M_PER_FT * area_ft2(inner) * 86400 / rate
            points = [tubing.GasFluidPoint(
                60, p, 1, fluid["liquid_density_lb_per_ft3"], fluid["liquid_viscosity_cp"],
                volume * base / p, fluid["gas_density_lb_per_ft3"] * p / base,
                fluid["gas_viscosity_cp"], fluid["surface_tension_dyn_per_cm"])
                for p in (base, 10 * base)]
            result = tubing.gas_tubing_pressure(
                [tubing.Station(0, 0, 60), tubing.Station(AIR_WATER_FT, AIR_WATER_FT, 60)],
                [tubing.TubingSection(AIR_WATER_FT, inner, 0)], points, liquid_rate_stb_day=rate,
                wellhead_pressure_psia=base, step_tolerance_psi=1e-4)
            drop = result.bottom_pressure_psia - base
            errors.append(drop / AIR_WATER_FT * PA_PER_PSI / M_PER_FT / 1000 / measured - 1)
            if liquid < 0.2 and gas > 1:
                slow_liquid.append(errors[-1])
            if result.acceleration_psi > 0.2 * drop:
                accelerated.append(errors[-1])
        summary(f"{inner} in, {len(errors)}", errors)
    summary(f"liquid below 0.2 m/s and gas above 1 m/s, {len(slow_liquid)}", slow_liquid)
    summary(f"acceleration above a fifth, {len(accelerated)}", accelerated)

    print("Forties, pressure drop")
    forties = []
    for well in CASES["forties_wells"]["wells"]:
        points = []
        for i in range(60):
            pressure = 150 * (5000 / 150)**(i / 59)
            volume, density, viscosity, free, gas_density = crude(well, pressure)
            points.append(tubing.GasFluidPoint(
                well["temperature_degf"], pressure, volume, density, viscosity, free, gas_density,
                0.015, 10))
        length, temperature = well["length_ft"], well["temperature_degf"]
        result = tubing.gas_tubing_pressure(
            [tubing.Station(0, 0, temperature),
             tubing.Station(length, length * cos(radians(well["inclination_deg"])), temperature)],
            [tubing.TubingSection(length, CASES["forties_wells"]["inner_diameter_in"], 0.0006)],
            points, liquid_rate_stb_day=well["oil_rate_stb_day"],
            wellhead_pressure_psia=well["outlet_psia"], step_tolerance_psi=0.1)
        measured = well["inlet_psia"] - well["outlet_psia"]
        forties.append((result.bottom_pressure_psia - well["outlet_psia"]) / measured - 1)
        print(f"  {well['id']}: {100 * forties[-1]:+.1f} %, step error "
              f"{result.step_error_psi:.2g} psi, {', '.join(result.diagnostics) or 'no flags'}")
    summary("3 wells", forties)


def smooth_pipe():
    from wellkit import tubing

    errors = []
    for case in CASES["smooth_pipe"]["surveys"]:
        inner = case["diameter_m"] / M_PER_FT * 12
        velocity = case["velocity_m_per_s"] / M_PER_FT
        fluid = [tubing.FluidPoint(70, p, 1, case["density_kg_per_m3"] / 0.45359237 * M_PER_FT**3,
                                   case["viscosity_pa_s"] * 1000) for p in (1, 1000)]
        result = tubing.tubing_pressure(
            [tubing.Station(0, 0, 70), tubing.Station(10, 0, 70)],
            [tubing.TubingSection(10, inner, 0)], fluid,
            liquid_rate_stb_day=velocity * area_ft2(inner) * 86400 / FT3_PER_BBL,
            wellhead_pressure_psia=100, step_tolerance_psi=1e-6)
        errors.append(result.friction_psi * PA_PER_PSI
                      / (10 * M_PER_FT * case["pressure_drop_pa_per_m"]) - 1)
    print("Turbulent liquid friction")
    summary("18 surveys", errors)
    errors = []
    for ratio, log_reynolds, log_factor in CASES["rough_pipe"]["rows"]:
        inner, viscosity, density = 4.0, 1.0, 62.4
        velocity = 10**log_reynolds * viscosity / (1488.16 * density * inner / 12)
        result = tubing.tubing_pressure(
            [tubing.Station(0, 0, 70), tubing.Station(10, 0, 70)],
            [tubing.TubingSection(10, inner, inner / (2 * ratio))],
            [tubing.FluidPoint(70, p, 1, density, viscosity) for p in (1, 1000)],
            liquid_rate_stb_day=velocity * area_ft2(inner) * 86400 / FT3_PER_BBL,
            wellhead_pressure_psia=100, step_tolerance_psi=1e-6)
        drop = density * velocity**2 * 10 / (2 * 32.174 * inner / 12) / 144
        errors.append(result.friction_psi / drop / (10**log_factor / 100) - 1)
    summary("sand-coated pipe, fully rough, 5", errors)


def heavy_oil_steps():
    """Synthetic heavy oil and diluent, liquid only: the step, and what a rod string adds."""
    from wellkit import tubing

    def viscosity(temperature):
        return exp(log(9000) + (log(700) - log(9000)) * (temperature - 95) / 50)

    fluid = [tubing.FluidPoint(t, p, 1.02, 60.5, viscosity(t)) for t in (95, 145)
             for p in (50, 8000)]
    stations = [tubing.Station(0, 0, 95), tubing.Station(1500, 1500, 113),
                tubing.Station(4500, 3300, 145)]
    # Viscosity is exponential in length on each leg, so the friction has a closed form.
    mean = 0.0
    for top, bottom, length in ((95, 113, 1500), (113, 145, 3000)):
        mean += length * (viscosity(top) - viscosity(bottom)) / log(
            viscosity(top) / viscosity(bottom))
    velocity = 300 * 1.02 * FT3_PER_BBL / 86400 / area_ft2(3.5)
    # 32 mu v L / D^2, with 1 cP = 0.001 Pa s.
    exact = 32 * mean / 1000 * velocity * M_PER_FT**2 / (3.5 * 0.0254)**2 / PA_PER_PSI
    print("Synthetic heavy oil, 300 STB/d, 3.5 in")
    for tolerance in (1.0, 0.01):
        result = tubing.tubing_pressure(
            stations, [tubing.TubingSection(4500, 3.5, 0.002)], fluid, liquid_rate_stb_day=300,
            wellhead_pressure_psia=150, step_tolerance_psi=tolerance)
        actual = abs(result.friction_psi - exact)
        print(f"  tolerance {tolerance:g} psi: friction {result.friction_psi:.3f} psi, reported "
              f"step error {result.step_error_psi:.2g} psi, true error {actual:.2g} psi")
        assert actual <= tolerance
    rods = tubing.tubing_pressure(
        stations, [tubing.TubingSection(4500, 3.5, 0.002, 1.0)], fluid, liquid_rate_stb_day=300,
        wellhead_pressure_psia=150, step_tolerance_psi=0.01)
    print(f"  with a centred rod of 1 in: friction {rods.friction_psi:.1f} psi, "
          f"{rods.friction_psi / exact:.2f} times")


def switching_steps(wells):
    """True over reported step error in random gassy wells that change of flow pattern.

    The truth for each tolerance is the same march at a tolerance ten times finer. The pattern
    of each well is read at the stations of a separate coarse run.
    """
    from wellkit import WellkitError, tubing

    draw = random.Random(51)
    ratios, left_out, tried = {0.1: [], 0.01: []}, {}, 0
    while tried < wells:
        depth, bubblepoint = draw.uniform(1000, 4000), draw.uniform(600, 3500)
        gas_volume, viscosity = draw.uniform(5, 40), exp(draw.uniform(log(0.3), log(6)))
        density, inner = draw.uniform(45, 62), draw.choice((1.995, 2.441, 2.992, 3.958))
        rate, wellhead, rise = draw.uniform(100, 3000), draw.uniform(60, 500), draw.uniform(0.6, 1)
        pressures = sorted({50.0, bubblepoint, 12000.0,
                            *(50 * (bubblepoint / 50)**(i / 8) for i in range(1, 8))})
        fluid = [tubing.GasFluidPoint(
            100, p, 1.0, density, viscosity, gas_volume * max(bubblepoint - p, 0) / p, 0.004 * p,
            0.015, 25) for p in pressures]

        def solve(tolerance, depths):
            return tubing.gas_tubing_pressure(
                [tubing.Station(md, rise * md, 100) for md in depths],
                [tubing.TubingSection(depth, inner, 0.0018)], fluid, liquid_rate_stb_day=rate,
                wellhead_pressure_psia=wellhead, step_tolerance_psi=tolerance)

        try:
            coarse = solve(1.0, [depth * i / 40 for i in range(40)] + [depth])
        except WellkitError:
            continue
        if not {"distributed", "intermittent"} <= {row.flow_pattern for row in coarse.profile}:
            continue
        tried += 1
        for tolerance, found in ratios.items():
            try:
                result, truth = (solve(t, (0, depth)) for t in (tolerance, tolerance / 10))
            except WellkitError as error:
                key = tolerance, error.code
                left_out[key] = left_out.get(key, 0) + 1
                continue
            found.append(abs(result.bottom_pressure_psia - truth.bottom_pressure_psia)
                         / result.step_error_psi)
    print(f"{tried} random wells that pass from distributed to intermittent flow")
    for tolerance, found in ratios.items():
        print(f"  tolerance {tolerance:g} psi, {len(found)} wells: true over reported step error, "
              f"median {sorted(found)[len(found) // 2]:.2f}, worst {max(found):.2f}")
    for (tolerance, code), count in left_out.items():
        print(f"  tolerance {tolerance:g} psi, {count} wells left out: {code}")


def pyrestoolbox_errors():
    from pyrestoolbox import nodal, oil

    case = CASES["vertical_air_water"]
    base = case["assumed"]["pressure_psia"]
    wells = CASES["forties_wells"]
    for method in ("BB", "HB", "WG", "GRAY"):
        print(method)
        for pipe in case["pipes"]:
            inner, errors = pipe["inner_diameter_in"], []
            short = nodal.Completion(segments=[nodal.WellSegment(
                md=AIR_WATER_FT, id=inner, deviation=0, roughness=0)], tht=60, bht=60)
            for liquid, gas, measured in pipe["rows"]:
                pressure = nodal.fbhp(
                    thp=base, completion=short, vlpmethod=method, well_type="gas", gsg=1.0,
                    wsg=1.0, qg_mscfd=gas / M_PER_FT * area_ft2(inner) * 86.4,
                    qw_bwpd=liquid / M_PER_FT * area_ft2(inner) * 86400 / FT3_PER_BBL)
                errors.append((pressure - base) / AIR_WATER_FT * PA_PER_PSI / M_PER_FT / 1000
                              / measured - 1)
            summary(f"air and water, {inner} in, {len(errors)}", errors)
        forties = []
        for well in wells["wells"]:
            api = 141.5 / well["oil_gravity"] - 131.5
            ratio = well["gas_rate_mscf_per_d"] * 1000 / well["oil_rate_stb_day"]
            gravity, temperature = well["gas_gravity"], well["temperature_degf"]
            tubing = nodal.Completion(segments=[nodal.WellSegment(
                md=well["length_ft"], id=wells["inner_diameter_in"],
                deviation=well["inclination_deg"], roughness=0.0006)],
                tht=temperature, bht=temperature)
            pressure = nodal.fbhp(
                thp=well["outlet_psia"], completion=tubing, vlpmethod=method, well_type="oil",
                qt_stbpd=well["oil_rate_stb_day"], gor=ratio, wc=0, api=api, gsg=gravity,
                sgsp=gravity, rsb=ratio,
                pb=float(oil.oil_pbub(api=api, degf=temperature, rsb=ratio, sg_g=gravity)))
            forties.append((pressure - well["outlet_psia"])
                           / (well["inlet_psia"] - well["outlet_psia"]) - 1)
        summary("Forties, 3 wells", forties)
        for gassy in CASES["measured_gassy_wells"]["wells"]:
            errors = []
            for warmer in range(3):
                well = gassy_well(gassy, warmer)
                ratio, gravity = gassy["gas_oil_ratio_scf_per_stb"], gassy["gas_gravity"]
                pressure = nodal.fbhp(
                    thp=gassy["wellhead_psig"] + 14.7, vlpmethod=method, well_type="oil",
                    completion=nodal.Completion(segments=[nodal.WellSegment(
                        md=gassy["depths_ft"][-1], id=gassy["inner_diameter_in"],
                        deviation=gassy["deviation_deg"], roughness=0.0018)],
                        tht=well["top_degf"], bht=well["bottom_degf"]),
                    qt_stbpd=gassy["liquid_rate_stb_day"], gor=ratio, wc=gassy["water_cut"],
                    api=gassy["api"], gsg=gravity, sgsp=gravity, rsb=ratio,
                    pb=float(oil.oil_pbub(api=gassy["api"], degf=well["bottom_degf"], rsb=ratio,
                                          sg_g=gravity)))
                measured = gassy["measured_psig"][-1] - gassy["wellhead_psig"]
                errors.append((pressure - 14.7 - gassy["wellhead_psig"]) / measured - 1)
            print(f"  {gassy['id']} well over the assumed temperatures: "
                  + ", ".join(f"{100 * error:+.1f} %" for error in errors))


def fluids_errors():
    """The ``fluids`` library, MIT, on the same inputs: it has no pressure along a well."""
    from fluids import friction_factor
    from fluids.two_phase import Beggs_Brill

    kg_m3, metre = 0.45359237 / M_PER_FT**3, M_PER_FT / 12

    def friction_psi(density, viscosity_cp, inner_in, roughness_in, rate_bbl_day, length_ft):
        velocity = rate_bbl_day * FT3_PER_BBL / 86400 / area_ft2(inner_in) * M_PER_FT
        diameter = inner_in * metre
        factor = friction_factor(density * kg_m3 * velocity * diameter / viscosity_cp * 1000,
                                 eD=roughness_in / inner_in)
        return (factor * length_ft * M_PER_FT / diameter * density * kg_m3 * velocity**2 / 2
                / PA_PER_PSI)

    case = CASES["vertical_liquid_well"]
    inner = case["inner_diameter_in"]
    weight = case["density_lb_per_ft3"] * case["length_ft"] * cos(
        radians(case["deviation_deg"])) / 144
    friction = friction_psi(case["density_lb_per_ft3"], case["viscosity_cp"], inner,
                            case["relative_roughness"] * inner, case["liquid_rate_stb_day"],
                            case["length_ft"])
    print(f"Printed well of 350 psi: {weight + friction:.2f} psi, with the weight by hand")
    case = CASES["turbulent_drillpipe"]
    print("Printed drillpipe of 756 psi: {:.2f} psi".format(friction_psi(
        case["density_lb_per_gal"] * 1728 / 231, case["viscosity_cp"], case["inner_diameter_in"],
        case["roughness_in"], case["rate_gal_per_min"] * 1440 / 42, case["length_ft"])))

    case = CASES["vertical_air_water"]
    fluid = case["assumed"]
    liquid, gas = (fluid[f"{phase}_density_lb_per_ft3"] * kg_m3 for phase in ("liquid", "gas"))
    print("Air and water, Beggs and Brill")
    for pipe in case["pipes"]:
        errors, area = [], area_ft2(pipe["inner_diameter_in"]) * M_PER_FT**2
        for slow, fast, measured in pipe["rows"]:
            flow = area * (slow * liquid + fast * gas)
            drop = Beggs_Brill(
                m=flow, x=area * fast * gas / flow, rhol=liquid, rhog=gas,
                mul=fluid["liquid_viscosity_cp"] / 1000, mug=fluid["gas_viscosity_cp"] / 1000,
                sigma=fluid["surface_tension_dyn_per_cm"] / 1000,
                P=fluid["pressure_psia"] * PA_PER_PSI, D=pipe["inner_diameter_in"] * metre,
                angle=90, L=1)
            errors.append(drop / 1000 / measured - 1)
        summary(f"{pipe['inner_diameter_in']} in, {len(errors)}", errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", choices=("wellkit", "pyrestoolbox", "fluids"),
                        default="wellkit")
    parser.add_argument("--wells", type=int, default=40,
                        help="random wells for the step error; the specification uses 250")
    warnings.simplefilter("ignore")
    options = parser.parse_args()
    if options.library == "pyrestoolbox":
        pyrestoolbox_errors()
        return
    if options.library == "fluids":
        fluids_errors()
        return
    smooth_pipe()
    heavy_oil_steps()
    switching_steps(options.wells)
    wellkit_errors()
    gassy_wells()


if __name__ == "__main__":
    main()
