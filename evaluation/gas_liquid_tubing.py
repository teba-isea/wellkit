"""Error of ``tubing.gas_liquid_pressure`` on published flowing wells, through the public API.

The measured tables are not in this repository. Give the folder that holds
``aziz1972_table1.csv`` and ``chierici1974_tables.csv`` as transcribed in
github.com/andrefellipe/rodlift-well-study (data/): Aziz, Govier and Fogarasi (1972),
J. Can. Pet. Technol. 11(3), Table 1; Chierici, Ciucci and Sclocchi (1974), J. Pet. Technol. 26(8),
Tables 1 and 2. specs/gas-liquid-tubing.md states the assumptions.

    uv run python evaluation/gas_liquid_tubing.py FOLDER
"""
import csv
import math
import random
import sys
from pathlib import Path

from wellkit import WellkitError, fluids, tubing

_FIELD = {8.3: "C08", 9.0: "C09", 11.8: "C11", 12.5: "C12", 16.7: "C17", 17.2: "C17", 19.2: "C17",
          25.0: "C25", 31.3: "C31", 32.2: "C31", 32.8: "C33", 40.3: "C40", 46.0: "C46"}
_INNER_IN = {"2.875": 2.441, "3.5": 2.992, "5": 4.276}
_DOUBTED = {1, 11, 16, 48}  # Aziz et al., p. 42


def _rows(path):
    with open(path) as handle:
        return list(csv.DictReader(line for line in handle if not line.startswith("#")))


def wells(folder):
    out = []
    for r in _rows(Path(folder) / "aziz1972_table1.csv"):
        number, depth = int(r["no"]), float(r["depth_ft"])
        if number in _DOUBTED:
            continue
        oil = float(r["oil_bpd"])
        out.append(dict(id=f"A{number}", group=f"A{number}", api=float(r["api"]), gas=0.75,
                        water=1.07, oil=oil, brine=oil * float(r["wor"] or 0),
                        gor=float(r["gor_scf_bbl"]), depth=depth, inner=float(r["id_ft"]) * 12,
                        head=float(r["p_top_psi"]), bottom=float(r["p_bottom_psi"]),
                        top_t=100.0, bottom_t=100.0 + 0.012 * depth, pb=None))
    for r in _rows(Path(folder) / "chierici1974_tables.csv"):
        if r["tubing_in"] == "A":  # flow up an annulus
            continue
        api, oil, cut = float(r["api"]), float(r["qo_m3d"]) * 6.28981, float(r["wc_pct"]) / 100
        kg = 14.2233
        out.append(dict(id="C" + r["case"], group=_FIELD[api], api=api, gas=float(r["gas_sg"]),
                        water=1 + 0.695e-3 * float(r["tds_gpl"] or 0), oil=oil,
                        brine=oil * cut / (1 - cut), gor=float(r["gor"]) * 5.6146,
                        depth=float(r["depth_m"]) * 3.28084, inner=_INNER_IN[r["tubing_in"]],
                        head=float(r["pwh_kgcm2a"]) * kg, bottom=float(r["bhp_kgcm2a"]) * kg,
                        top_t=float(r["twh_c"]) * 1.8 + 32, bottom_t=float(r["tbh_c"]) * 1.8 + 32,
                        pb=float(r["pb_kgcm2a"]) * kg, rs_pb=float(r["rs_pb"]) * 5.6146,
                        bo_pb=float(r["bo_pb"]), mu_pb=float(r["muo_pb_cp"])))
    return out


def _standing_rs(p, t, api, gas):
    return gas * ((p / 18.2 + 1.4) * 10 ** (0.0125 * api - 0.00091 * t)) ** 1.2048


def _standing_bo(rs, t, api, gas):
    return 0.9759 + 0.00012 * (rs * math.sqrt(gas / (141.5 / (131.5 + api))) + 1.25 * t) ** 1.2


def _live_viscosity(api, t, rs):
    """Beggs and Robinson (1975)."""
    dead = 10 ** (10 ** (3.0324 - 0.02023 * api) * t ** -1.163) - 1
    return 10.715 * (rs + 100) ** -0.515 * dead ** (5.44 * (rs + 150) ** -0.338)


def _z(p, t, gas):
    reduced_p = p / (756.8 - 131.0 * gas - 3.6 * gas * gas)
    reduced_t = min(max((t + 459.67) / (169.2 + 349.5 * gas - 74.0 * gas * gas), 1.15), 3.0)
    z = fluids.gas_z_kareem(pressure_reduced=min(max(reduced_p, 0.2), 15.0),
                            temperature_reduced=reduced_t)
    return z if reduced_p >= 0.2 else 1 + (z - 1) * reduced_p / 0.2


def _gas_viscosity(p, t, gas, z):
    """Lee, Gonzalez and Eakin (1966)."""
    mass, rankine = 28.97 * gas, t + 459.67
    density = mass * p / (z * 10.732 * rankine)
    k = (9.4 + 0.02 * mass) * rankine ** 1.5 / (209 + 19 * mass + rankine)
    x = 3.5 + 986 / rankine + 0.01 * mass
    return 1e-4 * k * math.exp(x * (density / 62.428) ** (2.4 - 0.2 * x))


def point(w, t, p):
    api, gas = w["api"], w["gas"]
    if w["pb"]:
        rs = min(w["rs_pb"] * ((p / 18.2 + 1.4) / (w["pb"] / 18.2 + 1.4)) ** 1.2048, w["rs_pb"])
        bo = 1 + (w["bo_pb"] - 1) * ((_standing_bo(rs, t, api, gas) - 1)
                                     / (_standing_bo(w["rs_pb"], w["bottom_t"], api, gas) - 1))
        oil_mu = (_live_viscosity(api, t, rs) * w["mu_pb"]
                  / _live_viscosity(api, w["bottom_t"], w["rs_pb"]))
    else:
        rs = min(_standing_rs(p, t, api, gas), w["gor"])
        bo, oil_mu = _standing_bo(rs, t, api, gas), _live_viscosity(api, t, rs)
    rs = min(rs, w["gor"])
    oil_density = (350.4 * 141.5 / (131.5 + api) + 0.0764 * gas * rs) / (5.615 * bo)
    stock = w["oil"] + w["brine"]
    volume = (w["oil"] * bo + w["brine"]) / stock
    share = w["brine"] / (w["oil"] * bo + w["brine"])
    water_mu = math.exp(1.003 - 1.479e-2 * t + 1.982e-5 * t * t)
    low, high = 39 - 0.2571 * api, 37.5 - 0.2571 * api
    dead = low if t <= 68 else high if t >= 100 else low + (high - low) * (t - 68) / 32
    tension = max(dead * (1 - 0.024 * p ** 0.45), 1.0)  # Baker and Swerdloff (1955)
    z = _z(p, t, gas)
    return tubing.GasLiquidPoint(
        t, p, rs * w["oil"] / stock, volume, (1 - share) * oil_density + share * 62.4 * w["water"],
        (1 - share) * oil_mu + share * water_mu, (1 - share) * tension + share * 60.0, z,
        _gas_viscosity(p, t, gas, z))


def calculate(w):
    low, high = sorted((w["top_t"], w["bottom_t"]))
    temperatures = [low - 0.01 + (high - low + 0.02) * i / 24 for i in range(25)]
    pressures = [14.7 * (5200 / 14.7) ** (i / 120) for i in range(121)]
    fluid = [point(w, t, p) for t in temperatures for p in pressures]
    stock = w["oil"] + w["brine"]
    return tubing.gas_liquid_pressure(
        [tubing.Station(0, 0, w["top_t"]), tubing.Station(w["depth"], w["depth"], w["bottom_t"])],
        [tubing.TubingSection(w["depth"], w["inner"], 0.0006)], fluid,
        liquid_rate_stb_day=stock, gas_liquid_ratio_scf_stb=w["gor"] * w["oil"] / stock,
        gas_specific_gravity=w["gas"], wellhead_pressure_psia=w["head"], step_tolerance_psi=1.0)


def report_half(rows):
    """The wells that took no part in the choice of the method."""
    chosen = set()
    for prefix in "AC":
        groups = sorted({w["group"] for w in rows if w["group"].startswith(prefix)},
                        key=lambda g: __import__("hashlib").md5(g.encode()).hexdigest())
        chosen.update(groups[1::2])
    return [w for w in rows if w["group"] in chosen]


def summary(name, rows, errors):
    held = [w for w in rows if w["id"] in errors]
    if not held:
        return
    groups = {}
    for w in held:
        groups.setdefault(w["group"], []).append(errors[w["id"]])
    keys, draw = sorted(groups), random.Random(7)
    means = []
    for _ in range(4000):
        sample = [e for key in (draw.choice(keys) for _ in keys) for e in groups[key]]
        means.append(sum(map(abs, sample)) / len(sample))
    means.sort()
    values = [errors[w["id"]] for w in held]
    absolute = sorted(map(abs, values))
    middle = (absolute[(len(absolute) - 1) // 2] + absolute[len(absolute) // 2]) / 2
    print(f"{name:28s} cases={len(values):2d} groups={len(keys):2d} "
          f"mean={sum(absolute) / len(values):.1f} [{means[100]:.1f}, {means[3899]:.1f}] "
          f"median={middle:.1f} signed={sum(values) / len(values):+.1f}  % of pressure drop")


def main(folder):
    rows, errors = wells(folder), {}
    for w in rows:
        try:
            result = calculate(w)
        except WellkitError as error:
            print(f"refused {w['id']} (API {w['api']}): {error.code} {error.field}")
            continue
        errors[w["id"]] = 100 * (result.bottom_pressure_psia - w["bottom"]) / (w["bottom"] - w["head"])
    summary("all", rows, errors)
    summary("held out from the choice", report_half(rows), errors)
    summary("API 20 or less", [w for w in rows if w["api"] <= 20], errors)
    summary("API 13 or less", [w for w in rows if w["api"] <= 13], errors)


if __name__ == "__main__":
    main(sys.argv[1])
