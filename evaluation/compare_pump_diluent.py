"""Compare wellkit.diluent and wellkit.pcp with open libraries on the same published cases.

Run it in an environment that has Wellkit and the other libraries, which Wellkit does not
depend on:

    uv run --with pyrestoolbox==3.10.3 --with chemicals==1.5.2 --with petropt==1.0.1 \
        --with pvtlib==1.18.0 python evaluation/compare_pump_diluent.py

pyResToolbox is GPL-3.0 and is only imported here. The script first looks in the source of the
four packages for anything about diluent, viscosity blending or progressing cavity pumps. Only
chemicals has something to compare, a general logarithmic average. SciPy reads the same bench
table for ``curve_rate``.
"""
import json
import re
from importlib.util import find_spec
from pathlib import Path
from statistics import median

import numpy as np
from chemicals.utils import mixing_logarithmic
from scipy.interpolate import RegularGridInterpolator

from evaluate_diluent import estimates
from wellkit import diluent, pcp

CASES = Path(__file__).resolve().parents[1] / "specs/cases"
BLENDS = json.loads((CASES / "diluent.json").read_text(encoding="utf-8"))
PUMPS = json.loads((CASES / "pcp-performance.json").read_text(encoding="utf-8"))
SUBJECT = re.compile(r"diluent|refutas|viscosity.blend|blend\w*.viscosity|cavity.pump|"
                     r"moineau|net.crude", re.IGNORECASE)


def search_packages():
    print("files that mention the subject")
    for name in ("pyrestoolbox", "chemicals", "petropt", "pvtlib"):
        root = Path(find_spec(name).origin).parent
        files = [path for path in root.rglob("*.py")
                 if SUBJECT.search(path.read_text(encoding="utf-8", errors="replace"))]
        print(f"  {name:13} {len(files)} of {len(list(root.rglob('*.py')))}",
              *(str(path.relative_to(root)) for path in files))


def compare_blends():
    printed = BLENDS["shu_calculated"]
    crude, crude_kg = printed["crude_cp"], printed["crude_kg_m3"]
    print("calculated rows of US 10017698, cP: printed, Wellkit shu, Wellkit refutas,"
          " chemicals by mass")
    for row in printed["rows"]:
        light, light_kg = row["diluent_cp"], row["diluent_kg_m3"]
        found = estimates(printed["temperature_c"], crude, crude_kg, light, light_kg, 0.5)
        print(f"  {row['diluent']:8} {row['blend_cp']:6.2f} {found['shu']:7.3f}"
              f" {found.get('refutas', float('nan')):7.2f}"
              f" {mixing_logarithmic([0.5, 0.5], [crude, light]):8.1f}")

    case = BLENDS["double_log"]
    w = case["diluent_mass_fraction"]
    by_mass = mixing_logarithmic([1 - w, w], [case["crude_cst"], case["diluent_cst"]])
    own = diluent.blend_viscosity(
        temperature_f=212, crude_viscosity_cp=case["crude_cst"],
        diluent_viscosity_cp=case["diluent_cst"], crude_density_lbm_ft3=62.42796,
        diluent_density_lbm_ft3=62.42795, diluent_mass_fraction=w, rule="refutas").viscosity_cp
    print(f"Haverly, 2.4 % diluent, cSt: printed {case['target_cst']}, Wellkit refutas {own:.2f},"
          f" chemicals {by_mass:.2f}")

    errors = {"Wellkit shu": [], "Wellkit refutas": [], "chemicals by mass": [],
              "chemicals by volume": []}
    for blend in BLENDS["blends"]:
        if blend["diluent"] != "condensate":
            continue
        w = blend["mass_fraction"]
        for celsius, _, heavy, heavy_kg, light, light_kg, measured, _ in blend["rows"]:
            for rule, value in estimates(celsius, heavy, heavy_kg, light, light_kg, w).items():
                errors[f"Wellkit {rule}"].append(value / measured - 1)
            v = w / light_kg / (w / light_kg + (1 - w) / heavy_kg)
            for name, x in (("chemicals by mass", w), ("chemicals by volume", v)):
                errors[name].append(mixing_logarithmic([1 - x, x], [heavy, light]) / measured - 1)
    print("measured condensate blends: points, median absolute error and range, %")
    for name, values in errors.items():
        print(f"  {name:20} {len(values):3} {100 * median(map(abs, values)):4.0f}"
              f" {100 * min(values):+5.0f} to {100 * max(values):+.0f}")


def compare_curve():
    bench = PUMPS["bench"]
    table = {(p["speed_rpm"], p["differential_pressure_psi"]): p["rate_bbl_day"]
             for p in bench["points"]}
    speeds, pressures = (sorted({key[axis] for key in table}) for axis in (0, 1))
    other = RegularGridInterpolator(
        (speeds, pressures), np.array([[table[n, dp] for dp in pressures] for n in speeds]))
    curve = pcp.PumpCurve(1, tuple(pcp.CurvePoint(*key, rate) for key, rate in table.items()))

    def own(speed, pressure):
        return pcp.curve_rate((curve,), displacement_bbl_day_per_rpm=3.98, speed_rpm=speed,
                              differential_pressure_psi=pressure, viscosity_cp=1).rate_low_bbl_day

    gaps = [abs(own(n, dp) - other((n, dp)).item())
            for n in range(100, 301, 10) for dp in range(0, 2001, 125)]
    assert max(gaps) < 1e-9
    print(f"bench table, {len(gaps)} points: largest gap to SciPy {max(gaps):.1e} bbl/d")
    beyond = np.interp(2500, pressures, [table[100, dp] for dp in pressures])
    print(f"at 2500 psi, beyond the test: Wellkit refuses, numpy.interp repeats {beyond:.1f}")


if __name__ == "__main__":
    search_packages()
    compare_blends()
    compare_curve()
