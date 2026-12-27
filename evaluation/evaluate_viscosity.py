"""Errors of two-point viscosity lines on published heavy oils, through the installed API.

Run with python -I against an installed wheel. For each oil of specs/cases/viscosity.json, every
pair of measured temperatures at least 20 degC apart predicts the other temperatures. The rival
is a straight line of ln(viscosity) against 1/T (Andrade) through the same pair.
"""
import json
import random
from itertools import combinations
from math import exp, log
from pathlib import Path

from wellkit import viscosity

CASES = Path(__file__).resolve().parents[1] / "specs/cases/viscosity.json"
# lbm/ft3 of 1000 kg/m3: used where the density was not transcribed, so that cSt equals cP.
UNIT_DENSITY = 1000 / 16.018463


def predictions():
    """One row for each prediction: oil, side, distance in degF, measured error and position."""
    for oil in json.loads(CASES.read_text(encoding="utf-8"))["measured"]:
        points = {c: viscosity.ViscosityPoint(
            temperature_f=1.8 * c + 32, viscosity_cp=cp,
            density_lbm_ft3=UNIT_DENSITY if density is None else density / 16.018463)
            for c, cp, density in oil["rows"]}
        for a, b in combinations(sorted(points), 2):
            if b - a < 20:
                continue
            line = viscosity.fit_temperature((points[a], points[b]))
            v_a, v_b = (p.viscosity_cp / p.density_lbm_ft3 for p in (points[a], points[b]))
            andrade = log(v_a / v_b) / (1 / (a + 273.15) - 1 / (b + 273.15))
            for c, point in points.items():
                if c in (a, b):
                    continue
                found = viscosity.viscosity_at(
                    line, temperature_f=point.temperature_f,
                    density_lbm_ft3=point.density_lbm_ft3, outside="extrapolate")
                rival = (v_a * exp(andrade * (1 / (c + 273.15) - 1 / (a + 273.15)))
                         * point.density_lbm_ft3)
                yield {"oil": oil["oil"], "position": found.position,
                       "distance_f": found.distance_beyond_f,
                       "stated": found.measured_error,
                       "walther_percent": 100 * (found.viscosity_cp / point.viscosity_cp - 1),
                       "andrade_percent": 100 * (rival / point.viscosity_cp - 1)}


def summary(errors):
    """Count, median, 90th percentile and worst of the absolute errors."""
    ordered = sorted(map(abs, errors))
    count = len(ordered)
    return (count, round(ordered[count // 2], 1), round(ordered[int(0.9 * count)], 1),
            round(ordered[-1], 1))


def interval(rows, draws=2000):
    """95 % interval of the median and the 90th percentile, resampling whole oils."""
    by_oil = {}
    for row in rows:
        by_oil.setdefault(row["oil"], []).append(row["walther_percent"])
    names, rng = list(by_oil), random.Random(1)
    found = [summary([e for name in rng.choices(names, k=len(names)) for e in by_oil[name]])
             for _ in range(draws)]
    return tuple(tuple(sorted(f[i] for f in found)[int(q * draws)] for q in (0.025, 0.975))
                 for i in (1, 2))


def groups(rows):
    yield "between", [r for r in rows if r["position"] == "between"]
    yield "beyond", [r for r in rows if r["position"] != "between"]
    for side in ("below", "above"):
        for low, high in ((0, 45), (45, 90), (90, 225)):
            yield (f"{side} {low}-{high} degF", [r for r in rows if r["position"] == side
                   and low + 1e-9 < r["distance_f"] <= high + 1e-9])


def main():
    rows = list(predictions())
    print("group, n, median, p90, worst (%); Andrade the same; 95 % of median and p90")
    for name, chosen in groups(rows):
        print(name, summary(r["walther_percent"] for r in chosen),
              summary(r["andrade_percent"] for r in chosen), interval(chosen))


if __name__ == "__main__":
    main()
