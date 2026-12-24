"""Mixing rules against measured blends, and how input errors move the net crude.

Run against the installed package: ``python evaluation/evaluate_diluent.py``.
The measurements are in ``specs/cases/diluent.json``. The rules were published before the
2013 and 2017 measurements, and none was fitted here. The Monte Carlo of the net crude uses its
own arithmetic.
"""
import json
import random
from collections import defaultdict
from math import exp, log
from pathlib import Path
from statistics import fmean, median, stdev

from wellkit import WellkitError, diluent

CASES = json.loads((Path(__file__).resolve().parents[1] / "specs/cases/diluent.json")
                   .read_text(encoding="utf-8"))
RULES = ("refutas", "shu")
LBM_FT3 = 16.018463
WATER = 999.016


def api(kg_m3):
    return 141.5 * WATER / kg_m3 - 131.5


def estimates(temperature_c, crude_cp, crude_kg_m3, diluent_cp, diluent_kg_m3, mass_fraction):
    """{rule: cP}, without the rules that Wellkit refuses for these fluids."""
    found = {}
    for rule in RULES:
        try:
            found[rule] = diluent.blend_viscosity(
                temperature_f=temperature_c * 1.8 + 32, crude_viscosity_cp=crude_cp,
                diluent_viscosity_cp=diluent_cp, crude_density_lbm_ft3=crude_kg_m3 / LBM_FT3,
                diluent_density_lbm_ft3=diluent_kg_m3 / LBM_FT3,
                diluent_mass_fraction=mass_fraction, rule=rule).viscosity_cp
        except WellkitError as error:
            if error.code != "rule_not_applicable":
                raise
    return found


def viscosity_errors(crude_factor=None):
    """{(crude, diluent, mass fraction): {rule: [(temperature C, relative error)]}}.

    ``crude_factor`` multiplies the viscosity of the crudes it names.
    """
    errors = {}
    for blend in CASES["blends"]:
        by_rule = defaultdict(list)
        factor = (crude_factor or {}).get(blend["crude"], 1)
        for temperature, _, crude, *others, measured, _ in blend["rows"]:
            for rule, value in estimates(temperature, factor * crude, *others,
                                         blend["mass_fraction"]).items():
                by_rule[rule].append((temperature, value / measured - 1))
        errors[blend["crude"], blend["diluent"], blend["mass_fraction"]] = dict(by_rule)
    return errors


def errors_by_diluent(crude_factor=None):
    """{(diluent, rule): [relative error]} over the blends of each diluent."""
    found = defaultdict(list)
    for (_, light, _), by_rule in viscosity_errors(crude_factor).items():
        for rule, values in by_rule.items():
            found[light, rule].extend(error for _, error in values)
    return dict(found)


def second_laboratory_errors():
    """Kinematic errors at 30 C. Equal densities make cP and cSt proportional.

    The densities are not printed, so only the double-log rule can be scored.
    """
    case = CASES["second_laboratory"]
    return [estimates(case["temperature_c"], case["crude_cst"], 1000.0, case["diluent_cst"],
                      999.9999, fraction)["refutas"] / measured - 1
            for fraction, measured in case["rows"]]


def light_crude_errors():
    case = CASES["light_crude"]
    found = estimates(case["temperature_c"], case["crude_cp"], case["crude_kg_m3"],
                      case["diluent_cp"], case["diluent_kg_m3"], case["mass_fraction"])
    return {rule: value / case["blend_cp"] - 1 for rule, value in found.items()}


def simple_rule_errors():
    """Rules left out of the library, on the condensate blends."""
    errors = {"arrhenius_volume": [], "cragoe_0.0005_as_cP": [], "cragoe_0.0005_as_poise": []}
    for blend in CASES["blends"]:
        if blend["diluent"] != "condensate":
            continue
        w = blend["mass_fraction"]
        for _, _, crude, crude_kg, light, light_kg, measured, _ in blend["rows"]:
            v = w / light_kg / (w / light_kg + (1 - w) / crude_kg)
            errors["arrhenius_volume"].append(crude ** (1 - v) * light ** v / measured - 1)
            for name, constant in (("cragoe_0.0005_as_cP", 0.0005),
                                   ("cragoe_0.0005_as_poise", 0.05)):
                liquidity = (1 - w) / log(crude / constant) + w / log(light / constant)
                errors[name].append(constant * exp(1 / liquidity) / measured - 1)
    return errors


def ambient_shrinkage():
    """Condensate blends at 25 C and 0.1 MPa: measured shrinkage and the API equation, percent."""
    rows = []
    for blend in CASES["blends"]:
        temperature, _, _, crude, _, light, _, measured = blend["rows"][0]
        if blend["diluent"] != "condensate" or temperature != 25:
            continue
        w = blend["mass_fraction"]
        ideal = 1 / ((1 - w) / crude + w / light)
        x = ideal * w / light
        equation = (2.69e4 * 100 * x * (100 - 100 * x) ** 0.819
                    * (1 / light - 1 / crude) ** 2.28)
        rows.append((blend["crude"], w, crude, 100 * (1 - ideal / measured), equation))
    return rows


NET_CASES = (  # gross, water fraction, diluent, all per day
    ("little diluent", 1000.0, 0.30, 70.0),
    ("half the oil is diluent", 1000.0, 0.30, 350.0),
    ("mostly diluent", 1000.0, 0.30, 600.0),
    ("wet well", 1000.0, 0.80, 100.0),
)
NET_ERRORS = {"gross_liquid_relative_error": 0.02, "water_sediment_error": 0.02,
              "diluent_relative_error": 0.02}


def net(gross, water, light, basis="blend", method="ideal", **changes):
    arguments = dict(gross_liquid_stb=gross, water_sediment_fraction=water,
                     water_sediment_basis=basis, diluent_stb=light, interval_days=1,
                     crude_api=14, diluent_api=60, volume_method=method, **NET_ERRORS)
    return diluent.net_crude(**arguments | changes)


def monte_carlo(gross, water, light, basis, samples=200_000, seed=7):
    """Mean and deviation of the net crude, ideal volumes, by this file's own balance."""
    draw = random.Random(seed).gauss
    results = []
    for _ in range(samples):
        g, w, d = gross * draw(1, 0.02), water + draw(0, 0.02), light * draw(1, 0.02)
        results.append(g * (1 - w) - d if basis == "blend" else (g - d) * (1 - w))
    return fmean(results), stdev(results)


def main():
    print("viscosity error, %, by temperature in C")
    for (crude, light, fraction), by_rule in viscosity_errors().items():
        print(f"{crude} + {100 * fraction:.0f} wt% {light}")
        for rule, values in by_rule.items():
            print(f"  {rule:14}", " ".join(f"{t:.0f}:{100 * e:+.0f}" for t, e in values))
    print("by diluent: points, median absolute error, range, %")
    for (light, rule), errors in errors_by_diluent().items():
        print(f"  {light:12} {rule:8} {len(errors):3} {100 * median(map(abs, errors)):4.0f}"
              f" {100 * min(errors):+.0f} to {100 * max(errors):+.0f}")
    for name, errors in (("Lloydminster + toluene, 30 C", {"refutas": second_laboratory_errors()}),
                         ("left out, condensate blends", simple_rule_errors())):
        print(name)
        for rule, values in errors.items():
            print(f"  {rule:24} {100 * min(values):+.0f} to {100 * max(values):+.0f}")
    print("30 wt% light crude, 25 C", {k: round(100 * v) for k, v in light_crude_errors().items()})
    print("shrinkage at 25 C and 0.1 MPa, %: crude, mass fraction, kg/m3, measured, equation")
    for crude, fraction, density, measured, equation in ambient_shrinkage():
        print(f"  {crude} {fraction} {density} {measured:.2f} {equation:.2f}")
    print("net crude, 2 % errors: first order and Monte Carlo")
    for basis in ("blend", "crude"):
        for name, gross, water, light in NET_CASES:
            result = net(gross, water, light, basis)
            mean, deviation = monte_carlo(gross, water, light, basis)
            print(f"  {basis:5} {name:24} net {result.net_crude_stb_d:6.1f}"
                  f" +- {result.error_stb_d:5.1f} ({result.error_stb_d / result.net_crude_stb_d:.0%})"
                  f"  sampled {mean:6.1f} +- {deviation:5.1f}  parts",
                  " ".join(f"{part.error_stb_d:.1f}" for part in result.error_parts))


if __name__ == "__main__":
    main()
