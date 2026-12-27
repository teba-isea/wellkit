"""Errors of wellkit.heavy_oil on published measurements, through the installed API.

Run with python -I against an installed wheel.

    evaluate_heavy_oil.py                 the error tables that the library states
    evaluate_heavy_oil.py compare PART    the candidate methods on "choose" or "confirm" oils
    evaluate_heavy_oil.py solubility PART the bubblepoint candidates on "choose" or "confirm" oils
    evaluate_heavy_oil.py methane         methane solubility in bitumen, and one measurement
    evaluate_heavy_oil.py undersaturated  viscosity above the bubblepoint, candidates

The split is by oil. Methods were chosen on the "choose" oils and confirmed once on the others.
The candidates of ``compare`` are written here from their equations, not taken from Wellkit.
"""
import json
import sys
from collections import defaultdict
from math import exp, log, log10
from pathlib import Path
from statistics import mean, median, quantiles

from wellkit import heavy_oil, viscosity

CASES = json.loads((Path(__file__).resolve().parents[1] / "specs/cases/heavy-oil.json")
                   .read_text(encoding="utf-8"))
SCF_STB_PER_M3_M3 = 5.614583
PSI_PER_MPA = 145.0377
# Saturation pressure of the Motahhari live oils, measured near 20 degC (Table 3.6).
MOTAHHARI_PB_PSIA = 2100 / 6.894757
METHANE_GRAVITY = 0.554
# The library refuses further above the bubblepoint.
MOST_ABOVE_PSI = 2000.0
WATER_KG_M3 = 999.016


def degf(celsius):
    return 1.8 * celsius + 32


def psia(kpa_gauge):
    return kpa_gauge / 6.894757 + 14.7


def part(is_choose):
    return "choose" if is_choose else "confirm"


def blend(oil):
    """Gravity, gas-oil ratio and gas gravity of a Motahhari live oil, neat or with condensate."""
    fraction = oil["condensate_mass_fraction"]
    crude = 141.5 / (131.5 + oil["base_api"]) * WATER_KG_M3
    light = 141.5 / (131.5 + CASES["condensate_api"]) * WATER_KG_M3
    density = 1 / (fraction / light + (1 - fraction) / crude)
    gas = oil["live_gas_mass_fraction_of_neat_oil"] * (1 - fraction)
    molar = oil["gas_molar_mass_g_mol"]
    # 23.765 m3/kmol of ideal gas at 60 degF and 14.65 psia.
    gor = gas / (1 - gas) / molar * 23.765 * density * SCF_STB_PER_M3_M3
    return 141.5 / (density / WATER_KG_M3) - 131.5, gor, molar / 28.964


def dead_at(oil, celsius):
    """Dead viscosity at 0.1 MPa, measured, or read from the line when no point is that close."""
    rows = {t: (mu, rho) for p, t, mu, rho in oil["dead"] if p == 0.1}
    for t, (mu, _) in rows.items():
        if abs(t - celsius) <= 0.3:
            return mu
    if celsius > 23:
        return None
    low = min(rows)
    high = min(t for t in rows if t - low >= 20)
    points = tuple(viscosity.ViscosityPoint(
        temperature_f=degf(t), viscosity_cp=rows[t][0], density_lbm_ft3=rows[t][1] / 16.018463)
        for t in (low, high))
    density = rows[low][1] + (rows[high][1] - rows[low][1]) * (celsius - low) / (high - low)
    return viscosity.viscosity_at(
        viscosity.fit_temperature(points), temperature_f=degf(celsius),
        density_lbm_ft3=density / 16.018463, outside="extrapolate").viscosity_cp


def viscosity_cases():
    """Viscosity with gas: oil, part, the state inputs and the measurement."""
    def case(oil, chosen, api, t, dead, gor, measured, p=None, pb=None, added=False):
        """``added`` marks points brought in after the confirmation run, left out of compare."""
        return dict(oil=oil, part=part(chosen), api=api, t=t, dead=dead, gor=gor, p=p, pb=pb,
                    measured=measured, added=added)

    for oil in CASES["coates"]:
        for t, _, gor, dead, mu, _ in oil["live"]:
            yield case(oil["oil"], oil["oil"] == "MacKay River", oil["stock_tank_api"], degf(t),
                       dead, gor * SCF_STB_PER_M3_M3, mu)
    for oil in CASES["motahhari"]:
        if oil["dead"] is None:
            continue
        api, gor, _ = blend(oil)
        for p, t, mu, _ in oil["live"]:
            dead = dead_at(oil, t)
            if dead is not None:
                yield case(oil["oil"], oil["part"] == "choose", api, degf(t), dead, gor, mu,
                           p * PSI_PER_MPA, MOTAHHARI_PB_PSIA,
                           added=not any(abs(t - row[1]) <= 0.3 for row in oil["dead"]
                                         if row[0] == 0.1))
    for chosen, row in agip():
        sample, api, t, pr, rs, pb, _, _, dead, mub, mu = row
        yield case(f"De Ghetto {sample}", chosen, api, t, dead, rs, mub, pb, pb)
        if pr > pb:
            yield case(f"De Ghetto {sample}", chosen, api, t, dead, rs, mu, pr, pb, added=True)
    third = CASES["mexico_sample_3"]
    bubble = third["bubblepoint_pressure_kgf_cm2"] * 14.22334
    at_bubble = max(gor for gor, _ in third["saturated"])
    for gor, mu in third["saturated"]:
        yield case("Mexican 3", True, 11.1, 253.0, third["dead_oil_viscosity_cp"],
                   gor * SCF_STB_PER_M3_M3, mu)
    for kgf, mu in third["undersaturated"]:
        yield case("Mexican 3", True, 11.1, 253.0, third["dead_oil_viscosity_cp"],
                   at_bubble * SCF_STB_PER_M3_M3, mu, kgf * 14.22334, bubble, added=True)
    for _, t, dead, gor, mu in CASES["study_2024"]:
        yield case("2024 study", False, CASES["study_2024_stock_tank_api"], degf(t), dead,
                   gor * SCF_STB_PER_M3_M3, mu)


def agip():
    """De Ghetto's oils in order of gravity; every other one is a choosing oil."""
    rows = sorted(CASES["de_ghetto"]["rows"], key=lambda row: (row[1], row[0]))
    return [(index % 2 == 0, row) for index, row in enumerate(rows)]


def volume_cases():
    """Volume factor or density with gas. ``kind`` names what was measured."""
    def case(oil, chosen, api, t, gor, gas, kind, measured, p=None):
        return dict(oil=oil, part=part(chosen), api=api, t=t, gor=gor, gas=gas, kind=kind,
                    measured=measured, p=p)

    for chosen, row in agip():
        sample, api, t, _, rs, pb, gas, bo, _, _, _ = row
        if bo and bo < 5 and gas > 0:
            yield case(f"De Ghetto {sample}", chosen, api, t, rs, gas, "volume_factor", bo, pb)
    for sample, api, t, pb, rs, gas, bo, calculated, rho in CASES["mexico"]["rows"]:
        if api > 22.3:
            continue
        name, chosen = f"Mexican {sample}", sample % 2 == 1
        if not calculated:
            yield case(name, chosen, api, t, rs, gas, "volume_factor", bo, pb)
        if rho:
            yield case(name, chosen, api, t, rs, gas, "density", rho * 62.428, pb)
    for oil in CASES["motahhari"]:
        api, gor, gas = blend(oil)
        for p, t, _, rho in oil["live"]:
            if rho:
                yield case(oil["oil"], oil["part"] == "choose", api, degf(t), gor, gas,
                           "density", rho / 16.018463, p * PSI_PER_MPA)


def rs_cases():
    """Gas left below the bubblepoint, with the viscosity measured with it."""
    for oil in CASES["coates"]:
        saturated = defaultdict(dict)
        for t, kpa, gor, dead, mu, state in oil["live"]:
            if state == "saturated":
                saturated[t][kpa] = (gor, dead, mu)
        for t, rows in saturated.items():
            for kpa in (1500, 500):
                if kpa in rows:
                    gor, dead, mu = rows[kpa]
                    yield dict(oil=oil["oil"], part=part(oil["oil"] == "MacKay River"),
                               api=oil["stock_tank_api"], t=degf(t), p=psia(kpa),
                               pb=psia(4000), rsb=rows[4000][0] * SCF_STB_PER_M3_M3,
                               gas=METHANE_GRAVITY, rs=gor * SCF_STB_PER_M3_M3, dead=dead,
                               mu=mu)
    third = CASES["mexico_sample_3"]
    by_gor = {round(gor * SCF_STB_PER_M3_M3): mu for gor, mu in third["saturated"]}
    for p, rs in ((578, 96), (393, 73), (195, 46)):
        near = min(by_gor, key=lambda value: abs(value - rs))
        yield dict(oil="Mexican 3", part="choose", api=11.1, t=253.0, p=p, pb=783.0, rsb=121.8,
                   gas=1.1725, rs=rs, dead=third["dead_oil_viscosity_cp"], mu=by_gor[near])


# Bubblepoint and solution gas of oils of 16.5 degAPI or less.

def solubility_cases():
    """Laboratory bubblepoints of the De Ghetto and Mexican oils up to 16.5 degAPI."""
    for chosen, row in agip():
        sample, api, t, _, rs, pb, gas, *_ = row
        if api <= 16.5 and rs > 0 and pb > 14.7 and gas > 0:
            yield dict(oil=f"De Ghetto {sample}", part=part(chosen), api=api, t=t, rs=rs,
                       pb=pb, gas=gas)
    for sample, api, t, pb, rs, gas, *_ in CASES["mexico"]["rows"]:
        if api <= 16.5 and rs and pb and gas:
            yield dict(oil=f"Mexican {sample}", part=part(sample % 2 == 1), api=api, t=t, rs=rs,
                       pb=pb, gas=gas)


def methane_bitumen_cases():
    """Saturation states that are not bubblepoints of field oils: bitumen holding one gas."""
    for oil in CASES["coates"]:
        for t, kpa, gor, *_, state in oil["live"]:
            if state == "saturated" and kpa > 0:
                yield dict(oil=oil["oil"], api=oil["stock_tank_api"], t=degf(t),
                           gas=METHANE_GRAVITY, rs=gor * SCF_STB_PER_M3_M3, pb=psia(kpa))
    for oil in CASES["motahhari"]:
        api, gor, gas = blend(oil)
        yield dict(oil=oil["oil"], api=api, t=68.0, gas=gas, rs=gor, pb=MOTAHHARI_PB_PSIA)


def standing_pb(api, t, gas, rs):
    return 18.2 * ((rs / gas) ** 0.83 * 10 ** (0.00091 * t - 0.0125 * api) - 1.4)


def de_ghetto_pb(api, t, gas, rs):
    """De Ghetto, Paone and Villa (1995), extra-heavy to 10 degAPI and heavy above.

    El-Banbi (2018) prints 0.00169 in the extra-heavy equation; its own inverse for the gas,
    on a later page, has 0.01694, which is what fits the oils and is used here.
    """
    if api <= 10:
        return 10.7025 * (rs / gas) ** 0.8986 * 10 ** (0.00156 * t - 0.01694 * api)
    return (56.434 * rs / (gas * 10 ** (10.9267 * api / (t + 459.67)))) ** 0.8294


def vazquez_beggs_pb(api, t, gas, rs):
    return (27.64 * rs / gas * 10 ** (-11.172 * api / (t + 459.67))) ** 0.9143


def al_shammasi_pb(api, t, gas, rs):
    oil = 141.5 / (131.5 + api)
    return oil ** 5.527215 * (gas * rs * (t + 459.67)) ** 0.783716 / exp(1.841408 * gas * oil)


def al_marhoun_pb(api, t, gas, rs):
    oil = 141.5 / (131.5 + api)
    return 5.38088e-3 * rs ** 0.715082 * oil ** 3.1437 * (t + 459.67) ** 1.32657 / gas ** 1.87784


def valko_mccain_pb(api, t, gas, rs):
    """Valko and McCain (2003) as printed by El-Banbi (2018)."""
    rows = ((-5.48, -0.0378, 0.281, -0.0206), (1.27, -0.0449, 4.36e-4, -4.76e-6),
            (4.51, -10.84, 8.39, -2.34), (-0.7835, 6.23e-3, -1.22e-5, 1.03e-8))
    z = sum(a + b * x + c * x * x + d * x ** 3
            for (a, b, c, d), x in zip(rows, (log(rs), api, gas, t)))
    return exp(7.475 + 0.713 * z + 0.0075 * z * z)


BUBBLEPOINT = {"standing_1947": standing_pb, "de_ghetto_1995": de_ghetto_pb,
               "vazquez_beggs_1980": vazquez_beggs_pb, "al_shammasi_1999": al_shammasi_pb,
               "al_marhoun_1988": al_marhoun_pb, "valko_mccain_2003": valko_mccain_pb}


def gas_at(method, api, t, gas, pressure):
    """The gas-oil ratio whose bubblepoint is ``pressure``, by bisection."""
    low, high = 1.1, 5000.0
    for _ in range(80):
        middle = (low + high) / 2
        value = method(api, t, gas, middle)
        below = isinstance(value, complex) or value < pressure
        low, high = (middle, high) if below else (low, middle)
    return middle


def bubblepoint_errors(method, rows):
    """Percent errors of the bubblepoint and of the gas-oil ratio, per case."""
    pressures, gases = [], []
    for c in rows:
        value = method(c["api"], c["t"], c["gas"], c["rs"])
        pressures.append((c["oil"], c.get("part", ""), error(value, c["pb"])))
        found = gas_at(method, c["api"], c["t"], c["gas"], c["pb"])
        gases.append((c["oil"], c.get("part", ""), error(found, c["rs"])))
    return pressures, gases


def compare_solubility(chosen_part):
    for label, rows in (
            ("<=16.5", [c for c in solubility_cases() if c["part"] == chosen_part]),
            ("<=10", [c for c in solubility_cases()
                      if c["part"] == chosen_part and c["api"] <= 10]),
            ("methane and other single-gas bitumen", list(methane_bitumen_cases()))):
        for name, method in BUBBLEPOINT.items():
            pressures, gases = bubblepoint_errors(method, rows)
            one, two = summary(pressures), summary(gases)
            print(f"{label:38} {name:20} oils {one[0]:3} Pb median {one[2]:6} "
                  f"mean {mean(abs(e) for *_, e in pressures):6.1f} | gas median {two[2]:6} "
                  f"mean {mean(abs(e) for *_, e in gases):6.1f}")


def solubility_tables():
    """What wellkit.heavy_oil states of its bubblepoint correlation, through the public call."""
    pressures, gases, extremes = defaultdict(list), defaultdict(list), defaultdict(list)
    ratios = defaultdict(lambda: ([], []))
    for c in solubility_cases():
        gravity = 0 if c["api"] <= 10 else 1
        for name in ("t", "rs", "gas", "pb"):
            extremes[name].append(c[name])
        oil = dict(stock_tank_api=c["api"], temperature_f=c["t"], gas_specific_gravity=c["gas"],
                   correlation="valko_mccain_2003")
        pb = heavy_oil.solubility(**oil, solution_gor_scf_stb=c["rs"]).bubblepoint_pressure_psia
        rs = heavy_oil.solubility(**oil, pressure_psia=c["pb"]).solution_gor_scf_stb
        pressures[gravity].append((c["oil"], c["part"], error(pb, c["pb"])))
        gases[gravity].append((c["oil"], c["part"], error(rs, c["rs"])))
        ratios[gravity][0].append(c["pb"] / pb)
        ratios[gravity][1].append(c["rs"] / rs)

    def eighty(values):
        ordered = sorted(values)
        cuts = quantiles(ordered, n=10, method="inclusive")
        return round(cuts[0], 2), round(cuts[-1], 2)

    return dict(
        bubblepoint={key: summary(values) for key, values in sorted(pressures.items())},
        solution_gor={key: summary(values) for key, values in sorted(gases.items())},
        bubblepoint_band={key: eighty(v[0]) for key, v in sorted(ratios.items())},
        solution_gor_band={key: eighty(v[1]) for key, v in sorted(ratios.items())},
        ranges={name: (min(v), max(v)) for name, v in extremes.items()})


# Methane dissolved in bitumen.

METHANE = json.loads((Path(__file__).resolve().parents[1] / "specs/cases/methane-solubility.json")
                     .read_text(encoding="utf-8"))
MOLAR_VOLUME_M3 = 8.314462618 * 288.7056 / 101325  # 60 degF, 14.696 psia


def methane_points():
    """Every point as gas dissolved: oil, lab, degF, psia and scf/STB."""
    def scf(api, per_kg):
        return per_kg * MOLAR_VOLUME_M3 * 141.5 / (131.5 + api) * 999.016 * SCF_STB_PER_M3_M3

    for oil, lab, t, p, kind, value, molar in METHANE["rows"]:
        if oil == "Athabasca" and value < 0.5:
            continue  # printed to 0.1 weight percent: too coarse
        ratio = value * 16.043 / ((1 - value) * molar) if kind == "x" else value / (100 - value)
        yield dict(oil=oil, lab=lab, t=degf(t), p=p * PSI_PER_MPA,
                   rs=scf(METHANE["api"][oil], ratio / 16.043 * 1000))
    for c in methane_bitumen_cases():
        if c["gas"] == METHANE_GRAVITY:
            # Coates reports gauge pressure and m3 of gas per m3 of oil.
            yield dict(oil=c["oil"], lab="Coates 2005", t=c["t"], p=c["pb"], rs=c["rs"])


def coates_fit(t, p, a2=-0.085048):
    """The form of Mehrotra and Svrcek (1982) with the constants of Coates et al., scf/STB."""
    kelvin, mpa = (t - 32) / 1.8 + 273.15, p / PSI_PER_MPA
    return SCF_STB_PER_M3_M3 * (-0.018931 + a2 * mpa + 827.26 * mpa / kelvin
                                - 635.26 * (mpa / kelvin) ** 2)


def published_law(t, p):
    """With the second constant ten times larger, which reproduces Coates' own calculations,
    and the gas taken from 0 degC to 60 degF."""
    return 23.645 / 22.414 * coates_fit(t, p, -0.85048)


def richardson_henry(a, b):
    """Richardson (2017), Table 5.9, for an oil of 530 g/mol; needs the oil's gravity."""
    def gor(t, p, api=8.0):
        kelvin, kpa = (t - 32) / 1.8 + 273.15, p / PSI_PER_MPA * 1000
        x = kpa / exp(a + b / kelvin + 0.093 * kpa / (8.314 * kelvin))
        ratio = x / (1 - x) / 530.0 * 1000
        return ratio * MOLAR_VOLUME_M3 * 141.5 / (131.5 + api) * 999.016 * SCF_STB_PER_M3_M3
    return gor


def inverse(function, value, low, high):
    """Where a rising function reaches value, by bisection."""
    for _ in range(80):
        middle = (low + high) / 2
        low, high = (middle, high) if function(middle) < value else (low, middle)
    return middle


def methane_laws():
    yield "coates_2005_methane_bitumen", lambda c: coates_fit(c["t"], c["p"])
    yield "mehrotra_svrcek_1982_inferred", lambda c: published_law(c["t"], c["p"])
    for name, a, b in (("richardson_henry_ms_data", 11.57, -475.2),
                       ("richardson_henry_all", 11.27, -375.9)):
        law = richardson_henry(a, b)
        yield name, lambda c, law=law: law(c["t"], c["p"], METHANE["api"][c["oil"]])
    for name, method in BUBBLEPOINT.items():
        yield name, lambda c, method=method: gas_at(
            method, METHANE["api"][c["oil"]], c["t"], METHANE_GRAVITY, c["p"])


def compare_methane():
    for label in ("choosing", "reporting", "other_oils"):
        rows = [c for c in methane_points() if c["oil"] in METHANE[label]]
        for name, law in methane_laws():
            by_oil = defaultdict(list)
            for c in rows:
                by_oil[c["oil"]].append(abs(error(law(c), c["rs"])))
            each = {oil: round(mean(values), 1) for oil, values in by_oil.items()}
            print(f"{label:10} {name:26} points {len(rows):3} mean of oils "
                  f"{mean(each.values()):6.1f} {each}")


def methane_by_oil():
    """(computed/measured) of the public call for every point, by oil: gas and bubblepoint."""
    gases, pressures = defaultdict(list), defaultdict(list)
    for c in methane_points():
        oil = dict(stock_tank_api=8.3, temperature_f=c["t"],
                   gas_specific_gravity=METHANE_GRAVITY,
                   correlation="coates_2005_methane_bitumen")
        rs = heavy_oil.solubility(**oil, pressure_psia=c["p"]).solution_gor_scf_stb
        pb = heavy_oil.solubility(**oil, solution_gor_scf_stb=c["rs"]).bubblepoint_pressure_psia
        gases[c["oil"]].append(rs / c["rs"])
        pressures[c["oil"]].append(pb / c["p"])
    return gases, pressures


def methane_tables():
    """What wellkit.heavy_oil states of the methane fit: one value for each oil, not point."""
    rows = list(methane_points())
    gases, pressures = methane_by_oil()

    def row(ratios):
        each = {oil: 100 * mean(abs(r - 1) for r in values) for oil, values in ratios.items()}
        held = [each[oil] for oil in METHANE["reporting"]]
        return (len(each), sum(map(len, ratios.values())), round(median(each.values()), 1),
                round(max(each.values()), 1), len(held), round(median(held), 1))

    def span(ratios):
        """Lowest and highest, over oils, of the median measured over computed."""
        each = [median(1 / r for r in values) for values in ratios.values()]
        return round(min(each), 2), round(max(each), 2)

    return dict(bubblepoint=row(pressures), solution_gor=row(gases),
                bubblepoint_band=span(pressures), solution_gor_band=span(gases),
                bias={oil: (round(100 * (mean(gases[oil]) - 1)),
                            round(100 * (mean(pressures[oil]) - 1))) for oil in gases},
                points=len(rows),
                ranges={name: (min(c[name] for c in rows), max(c[name] for c in rows))
                        for name in ("t", "p", "rs")})


def compare_faja():
    """The fit and the inferred published law beside published Orinoco live oils."""
    for c in METHANE["faja"]:
        t, p = degf(c["temperature_c"]), c["bubblepoint_mpa"] * PSI_PER_MPA
        measured = c["gas_m3_m3"] * SCF_STB_PER_M3_M3
        for name, law in (("fit", coates_fit), ("published", published_law)):
            gas = law(t, p)
            pb = inverse(lambda x: law(t, x), measured, 15.0, 4000.0)
            print(f"{c['sample'][:34]:34} {c['read']:11} {name:9} gas {100 * (gas / measured - 1):+4.0f} % "
                  f"bubblepoint {100 * (pb / p - 1):+4.0f} %")


def one_measurement():
    """Scale a law by one factor from the point of each oil and lab nearest 122 degF and 580 psia."""
    groups = defaultdict(list)
    for c in methane_points():
        if c["oil"] in METHANE["choosing"] + METHANE["reporting"]:
            groups[c["oil"], c["lab"].removesuffix(" high T")].append(c)
    for name, law in methane_laws():
        plain, scaled = [], []
        for rows in groups.values():
            anchor = min(rows, key=lambda c: abs(c["t"] - 122) / 54 + abs(c["p"] - 580) / 145)
            factor = anchor["rs"] / law(anchor)
            for c in rows:
                if c is not anchor:
                    plain.append(abs(error(law(c), c["rs"])))
                    scaled.append(abs(error(factor * law(c), c["rs"])))
        print(f"{name:26} points {len(plain)} none mean {mean(plain):5.1f} median "
              f"{median(plain):5.1f} | one measurement mean {mean(scaled):5.1f} median "
              f"{median(scaled):5.1f}")


# Viscosity above the bubblepoint.

def undersaturated_equations():
    """Candidates as printed by El-Banbi (2018): viscosity at p from the one at Pb."""
    def vazquez(ub, p, pb, rs):
        return ub * (p / pb) ** (2.6 * p ** 1.187 * exp(-11.513 - 8.98e-5 * p))

    def petrosky(ub, p, pb, rs):
        x = log10(ub)
        return ub + 1.3449e-3 * (p - pb) * 10 ** (-1.0146 + 1.3322 * x - 0.4876 * x * x
                                                   - 1.15036 * x ** 3)

    def bergman(ub, p, pb, rs):
        x = log(ub)
        a = 6.5698e-7 * x * x - 1.48211e-5 * x + 2.27877e-4
        return ub * exp(a * (p - pb) ** (2.24623e-2 * x + 0.873204))

    return {
        "vazquez_beggs_1980": vazquez,
        "beal_standing": lambda ub, p, pb, rs: ub + 0.001 * (p - pb) * (
            0.024 * ub ** 1.6 + 0.038 * ub ** 0.56),
        "khan_1987": lambda ub, p, pb, rs: ub * exp(9.6e-5 * (p - pb)),
        "kartoatmodjo_schmidt_1991": lambda ub, p, pb, rs: 1.00081 * ub + 1.127e-3 * (p - pb) * (
            -6.517e-3 * ub ** 1.8148 + 0.038 * ub ** 1.59),
        "petrosky_farshad_1995": petrosky,
        "bergman_2004": bergman,
        "almehaideb_1997": lambda ub, p, pb, rs: ub * (p / pb) ** (
            0.134819 + 1.94345e-4 * rs - 1.93106e-9 * rs ** 2),
    }


def compare_undersaturated():
    rows = [(part(chosen), row) for chosen, row in agip()
            if row[3] > row[5] > 14.7 and row[9] > 0 and row[10] > 0]
    for label, wanted in (("choose >2000 psi", lambda h, r: h == "choose" and r[3] - r[5] > 2000),
                          ("confirm >2000 psi", lambda h, r: h == "confirm" and r[3] - r[5] > 2000),
                          ("choose <=2000 psi", lambda h, r: h == "choose" and r[3] - r[5] <= 2000),
                          ("confirm <=2000 psi", lambda h, r: h == "confirm" and r[3] - r[5] <= 2000),
                          (">=16.5 API >2000 psi", lambda h, r: r[1] >= 16.5 and r[3] - r[5] > 2000)):
        chosen = [r for half, r in rows if wanted(half, r)]
        for name, method in undersaturated_equations().items():
            errors = [error(method(r[9], r[3], r[5], r[4]), r[10]) for r in chosen]
            print(f"{label:22} {name:28} oils {len(chosen):2} median "
                  f"{median(map(abs, errors)):5.1f} mean {mean(map(abs, errors)):5.1f}")


def summary(errors):
    """(oils, points, median and worst over oils of the mean absolute error, held-out)."""
    by_oil = defaultdict(list)
    held = defaultdict(list)
    for oil, chosen_part, error in errors:
        by_oil[oil].append(abs(error))
        if chosen_part == "confirm":
            held[oil].append(abs(error))
    each = [mean(values) for values in by_oil.values()]
    held_each = [mean(values) for values in held.values()]
    return (len(each), sum(map(len, by_oil.values())), round(median(each), 1),
            round(max(each), 1), len(held_each),
            round(median(held_each), 1) if held_each else None)


def cell(api, t, gor):
    gravity = next(i for i, limit in enumerate((10.0, 16.5, 22.3)) if api <= limit)
    return gravity, t > 160.0, gor > 150.0


def state_of(case, gor, **extra):
    """The public call. Gas gravity and dead viscosity only need to be in range where unused."""
    return heavy_oil.state(
        stock_tank_api=case["api"], temperature_f=case["t"],
        dead_oil_viscosity_cp=case.get("dead", 100.0), gas_specific_gravity=case.get("gas", 1.0),
        solution_gor_scf_stb=gor, pressure_psia=case["p"],
        bubblepoint_pressure_psia=case.get("pb"), **extra)


def error(found, measured):
    return 100.0 * (found / measured - 1.0)


def tables():
    """The error tables of wellkit.heavy_oil and the extremes of the data behind them."""
    saturated, volume = defaultdict(list), defaultdict(list)
    unpressured = defaultdict(list)
    below, gas_below = [], []
    extremes = defaultdict(lambda: defaultdict(list))
    for case in viscosity_cases():
        if case["p"] and case["p"] - case["pb"] > MOST_ABOVE_PSI:
            continue
        key = cell(case["api"], case["t"], case["gor"])
        found = state_of(case, case["gor"])
        saturated[key].append((case["oil"], case["part"], error(found.viscosity_cp,
                                                               case["measured"])))
        for name in ("t", "dead", "gor"):
            extremes[key[0]][name].append(case[name])
        extremes[key[0]]["p"].append(case["p"] or 0.0)
    for case in volume_cases():
        key = cell(case["api"], case["t"], case["gor"])
        bubble = case["p"] if case["oil"].startswith(("De Ghetto", "Mexican")) else MOTAHHARI_PB_PSIA
        for table, p, pb in ((volume, case["p"], bubble), (unpressured, None, None)):
            found = state_of(dict(case, p=p, pb=pb, dead=100.0), case["gor"])
            value = (found.formation_volume_factor_rb_stb if case["kind"] == "volume_factor"
                     else found.density_lbm_ft3)
            table[key].append((case["oil"], case["part"], error(value, case["measured"])))
        extremes[key[0]]["t"].append(case["t"])
        extremes[key[0]]["gor"].append(case["gor"])
        extremes[key[0]]["p"].append(bubble)
    for case in rs_cases():
        found = state_of(case, case["rsb"])
        below.append((case["oil"], case["part"], error(found.viscosity_cp, case["mu"])))
        gas_below.append((case["oil"], case["part"], error(found.solution_gor_scf_stb,
                                                           case["rs"])))
    ranges = {gravity: {name: (min(values), max(values)) for name, values in found.items()}
              for gravity, found in sorted(extremes.items())}
    return dict(
        viscosity={key: summary(values) for key, values in sorted(saturated.items())},
        volume={key: summary(values) for key, values in sorted(volume.items())},
        volume_without_pressure={key: summary(values)
                                 for key, values in sorted(unpressured.items())},
        viscosity_below=summary(below), gas_below=summary(gas_below), ranges=ranges)


# Candidates, for the choice.

def beggs_robinson(dead, rs):
    return 10.715 * (rs + 100) ** -0.515 * dead ** (5.44 * (rs + 150) ** -0.338)


def kartoatmodjo_schmidt(dead, rs):
    f = ((0.2001 + 0.8428 * 10 ** (-0.000845 * rs))
         * dead ** (0.43 + 0.5165 * 10 ** (-0.00081 * rs)))
    return -0.06821 + 0.9824 * f + 0.0004034 * f * f


def bergman_sutton(dead, rs):
    a = 1 / (1 + (rs / 344.198) ** 0.855344)
    return a * dead ** (0.382323 + 0.617677 / (1 + (rs / 567.953) ** 0.819326))


def vazquez_beggs(mu_b, pb, p):
    m = 2.6 * p ** 1.187 * exp(-11.513 - 8.98e-5 * p)
    return mu_b * (p / pb) ** m


def velarde(case):
    """Velarde, Blasingame and McCain reduced solution gas curve."""
    coefficients = ((9.73e-7, 1.672608, 0.929870, 0.247235, 1.056052),
                    (0.022339, -1.004750, 0.337711, 0.132795, 0.302065),
                    (0.725167, -1.485480, -0.164741, -0.091330, 0.047094))
    gauge = case["pb"] - 14.7
    a1, a2, a3 = (c0 * case["gas"] ** c1 * case["api"] ** c2 * case["t"] ** c3 * gauge ** c4
                  for c0, c1, c2, c3, c4 in coefficients)
    reduced = (case["p"] - 14.7) / gauge
    return case["rsb"] * (a1 * reduced ** a2 + (1 - a1) * reduced ** a3)


def mccain_hill(case):
    """McCain and Hill oil density, lbm/ft3."""
    rs, gas, api = case["gor"], case["gas"], case["api"]
    oil = 141.5 / (131.5 + api)
    rho = 52.8 - 0.01 * rs
    for _ in range(200):
        apparent = (-49.8930 + 85.0149 * gas - 3.70373 * gas * rho + 0.047981 * gas * rho ** 2
                    + 2.98914 * rho - 0.035688 * rho ** 2)
        rho = 0.5 * (rho + (rs * gas + 4600 * oil) / (73.71 + rs * gas / apparent))
    p = case["p"] / 1000
    rho += ((0.167 + 16.181 * 10 ** (-0.0425 * rho)) * p
            - 0.01 * (0.299 + 263 * 10 ** (-0.0603 * rho)) * p * p)
    degrees = case["t"] - 60
    return rho - ((0.00302 + 1.505 * rho ** -0.951) * degrees ** 0.938
                  - (0.0216 - 0.0233 * 10 ** (-0.0161 * rho)) * degrees ** 0.475)


def oil_mass(case):
    """lbm per ft3 of stock-tank oil, with its gas."""
    return 62.368 * 141.5 / (131.5 + case["api"]) + 0.01357 * case["gor"] * case["gas"]


def volume_candidate(name, case):
    oil = 141.5 / (131.5 + case["api"])
    rs, t, gas = case["gor"], case["t"], case["gas"]
    if name == "al_shammasi":
        bo = (1 + 5.53e-7 * rs * (t - 60) + 0.000181 * rs / oil + 0.000449 * (t - 60) / oil
              + 0.000206 * rs * gas / oil)
    elif name == "standing":
        bo = 0.9759 + 0.00012 * (rs * (gas / oil) ** 0.5 + 1.25 * t) ** 1.2
    else:
        bo = oil_mass(case) / mccain_hill(case)
    return bo if case["kind"] == "volume_factor" else oil_mass(case) / bo


def show(label, rows, predict, measured):
    by_oil = defaultdict(list)
    for case in rows:
        by_oil[case["oil"]].append(abs(error(predict(case), case[measured])))
    each = [mean(values) for values in by_oil.values()]
    if each:
        print(f"{label:45} oils {len(each):3} points {sum(map(len, by_oil.values())):4} "
              f"median {median(each):6.1f} mean {mean(each):6.1f}")


def compare(chosen_part):
    live = {"dead_unchanged": lambda dead, rs: dead, "beggs_robinson": beggs_robinson,
            "kartoatmodjo_schmidt": kartoatmodjo_schmidt, "bergman_sutton": bergman_sutton}
    rows = [case for case in viscosity_cases()
            if case["part"] == chosen_part and not case["added"]]
    for name, method in live.items():
        for above, correct in (("none", False), ("vazquez_beggs", True)):
            def predict(case):
                value = method(case["dead"], case["gor"])
                if correct and case["p"] and case["p"] > case["pb"]:
                    value = vazquez_beggs(value, case["pb"], case["p"])
                return value
            for label, chosen in (("<=16.5", [r for r in rows if r["api"] <= 16.5]),
                                  ("all", rows)):
                show(f"viscosity {name} + {above} {label}", chosen, predict, "measured")
    gas = {"proportional": lambda c: c["rsb"] * c["p"] / c["pb"],
           "standing": lambda c: c["rsb"] * (c["p"] / c["pb"]) ** 1.2048, "velarde": velarde}
    below = [case for case in rs_cases() if case["part"] == chosen_part]
    for name, method in gas.items():
        show(f"gas below Pb {name}", below, method, "rs")
    volumes = [case for case in volume_cases() if case["part"] == chosen_part]
    for name in ("al_shammasi", "mccain_hill", "standing"):
        for label, chosen in (("<=16.5", [r for r in volumes if r["api"] <= 16.5]),
                              ("all", volumes)):
            for kind in ("volume_factor", "density"):
                show(f"{kind} {name} {label}", [r for r in chosen if r["kind"] == kind],
                     lambda case: volume_candidate(name, case), "measured")


if __name__ == "__main__":
    if sys.argv[1:2] == ["methane"]:
        compare_methane()
        compare_faja()
        one_measurement()
        print(methane_tables())
    elif sys.argv[1:2] == ["undersaturated"]:
        compare_undersaturated()
    elif sys.argv[1:2] == ["solubility"]:
        compare_solubility(sys.argv[2])
    elif sys.argv[1:2] == ["compare"]:
        compare(sys.argv[2])
    else:
        for name, table in (*tables().items(), *solubility_tables().items()):
            print(name)
            for key, value in (table.items() if isinstance(table, dict) else [("", table)]):
                print("   ", key, value)
