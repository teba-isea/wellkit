"""Errors of ``fluids.sour_gas`` against printed adjustments and published measurements.

Every number goes through ``wellkit.call`` of the installed package, so a gas outside the measurements the
function accepts is refused and counted, not extrapolated.
Run: python evaluation/evaluate_sour_gas.py
"""
import json
import statistics
from math import log
from pathlib import Path

from wellkit import call, from_dict

DATA = json.loads((Path(__file__).resolve().parents[1] / "specs/cases/pvt-sour-gas.json")
                  .read_text(encoding="utf-8"))
AIR, METHANE = 28.9647, 16.0428
MOLAR_MASS = {"co2": 44.0098, "h2s": 34.08088, "n2": 28.01348}
# A printed Z this much above the reference equation is a typing error, and is left out.
SHIFT, SHIFT_WIDTH = 0.1, 0.02
# Others are far from that equation without an explanation. They stay in every range.
SCREEN = 0.04


def state(gravity, co2, h2s, n2, temperature, pressure):
    reply = json.loads(json.dumps(call("fluids.sour_gas", dict(
        gas_specific_gravity=gravity, co2_mole_fraction=co2, h2s_mole_fraction=h2s,
        n2_mole_fraction=n2, pressure_psia=pressure, temperature_f=temperature)),
        allow_nan=False))
    if reply["ok"]:
        return from_dict(reply["result"])
    # Any other refusal is a defect, not a gas outside the measurements.
    assert reply["error"]["code"] == "invalid_domain", reply
    return None


def compare(rows):
    """Rows with the state and the error in percent; None and None where refused."""
    result = []
    for row in rows:
        answer = state(*(row[name] for name in (
            "gravity", "co2", "h2s", "n2", "temperature", "pressure")))
        result.append(row | {"state": answer, "error": None if answer is None
                             else 100 * (answer.z_factor / row["z"] - 1)})
    return result


def summary(errors):
    errors = [error for error in errors if error is not None]
    if not errors:
        return dict(n=0)
    sizes = sorted(map(abs, errors))
    return dict(n=len(errors), mean=statistics.mean(errors), mean_absolute=statistics.mean(sizes),
                ninety_percent=sizes[-(-9 * len(sizes) // 10) - 1], lowest=min(errors),
                highest=max(errors))


def wichert():
    names = ("gravity", "co2", "h2s", "n2")
    return compare([
        dict(zip(names, composition), gas=gas, temperature=temperature, pressure=pressure, z=z,
             screened=abs(z - reference) > SCREEN,
             shifted=abs(z - reference - SHIFT) < SHIFT_WIDTH)
        for gas, temperature, *composition, points in DATA["wichert"]["sets"]
        for pressure, z, reference in points])


def elsharkawy():
    return compare([dict(zip(("group", "number", "temperature", "pressure", "gravity", "co2",
                              "h2s", "n2", "z"), row))
                    for row in DATA["elsharkawy"]["rows"]])


def binary(other):
    rows = []
    for y, temperature, pressure, z, reference in DATA["binaries"][other]["rows"]:
        gravity = (y * MOLAR_MASS[other] + (1 - y) * METHANE) / AIR
        rows.append({"co2": 0.0, "h2s": 0.0, "n2": 0.0} | {other: y} | dict(
            fraction=y, gravity=gravity, temperature=temperature, pressure=pressure, z=z,
            reference_error=100 * (reference / z - 1)))
    return compare(rows)


def adjustments():
    """Wichert and Aziz epsilon in degR of the two printed examples: computed and printed.

    It depends only on CO2 and H2S. The gravity, pressure and temperature place the call.
    """
    return [(state(0.8, co2, h2s, 0.0, 180, 2000).wichert_aziz_adjustment_r, epsilon)
            for _, _, _, _, co2, h2s, epsilon, _, _ in DATA["adjustment"]["rows"]]


def compressibility(other):
    """Errors against the slope of measured Z along each isotherm, in percent.

    1/p - (dZ/dp)/Z is the slope of ln(p/Z), read by a parabola through three measurements at
    least 100 psi apart and at most 1200 in all.
    """
    isotherms = {}
    for y, temperature, pressure, z, _ in DATA["binaries"][other]["rows"]:
        isotherms.setdefault((y, round(temperature / 2)), []).append((pressure, z, temperature))
    errors = []
    for (y, _), points in isotherms.items():
        points.sort()
        for (p0, z0, _), (p1, z1, t), (p2, z2, _) in zip(points, points[1:], points[2:]):
            if min(p1 - p0, p2 - p1) < 100 or p2 - p0 > 1200:
                continue
            h, k = log(p1 / p0), log(p2 / p1)
            left, right = log(p1 * z0 / (p0 * z1)) / h, log(p2 * z1 / (p1 * z2)) / k
            measured = (k * left + h * right) / (h + k) / p1
            fractions = {"co2": 0.0, "h2s": 0.0, "n2": 0.0} | {other: y}
            answer = state((y * MOLAR_MASS[other] + (1 - y) * METHANE) / AIR,
                           fractions["co2"], fractions["h2s"], fractions["n2"], t, p1)
            if answer is not None:
                errors.append(100 * (answer.compressibility_per_psi / measured - 1))
    return errors


def ranges(rows, key, limits):
    """Summaries for low < key <= high."""
    return {f"{low:g} to {high:g}": summary([row["error"] for row in rows
                                              if low < key(row) <= high])
            for low, high in zip(limits, limits[1:])}


def show(title, result):
    print(f"\n{title}")
    for name, value in result.items():
        print(f"  {name}: " + "  ".join(
            f"{key} {number if key == 'n' else format(number, '+.2f')}"
            for key, number in value.items()))


def main():
    print("Percent, calculated minus measured over measured")
    for computed, printed in adjustments():
        assert abs(computed - printed) <= 0.0006, (computed, printed)
        print(f"  epsilon {computed:.4f} degR, printed {printed}")
    every = wichert()
    kept = [row for row in every if not row["shifted"]]
    near = [row for row in every if not row["screened"]]
    answered = [row for row in kept if row["state"]]
    show("Z, table of Wichert, not independent", {
        "every printed point": summary([row["error"] for row in every]),
        "without those shifted by 0.1": summary([row["error"] for row in kept]),
        "without any far from GERG-2008": summary([row["error"] for row in near])})
    print(f"  shifted {sum(row['shifted'] for row in every)} and otherwise far "
          f"{sum(row['screened'] and not row['shifted'] for row in every)} of {len(every)}; "
          f"refused {len(kept) - len(answered)} of the rest; "
          f"{len({row['gas'] for row in answered})} gases answered")
    show("by H2S", ranges(kept, lambda row: row["h2s"], (-1, 0, .05, .15, .3, .514)))
    show("by CO2, without H2S", ranges([row for row in kept if row["h2s"] == 0],
                                       lambda row: row["co2"], (-1, .05, .15, .3, .545)))
    show("by CO2 + H2S", ranges(kept, lambda row: row["co2"] + row["h2s"],
                                (-1, .1, .2, .3, .4, .557)))
    show("by Tpr", ranges(answered, lambda row: row["state"].temperature_reduced,
                          (1.1, 1.3, 1.5, 1.7, 3)))
    show("by pressure, psia", ranges(kept, lambda row: row["pressure"],
                                     (0, 1000, 2000, 3500, 7026)))
    show("by temperature, degF", ranges(kept, lambda row: row["temperature"],
                                        (0, 100, 200, 300)))

    groups = {}
    for row in elsharkawy():
        groups.setdefault(row["group"], []).append(row["error"])
    show("Z, measurements collected by Elsharkawy", {
        f"{name}, refused {errors.count(None)}": summary(errors)
        for name, errors in groups.items()})
    for other in ("co2", "n2", "h2s"):
        rows = binary(other)
        show(f"Z, methane with {other}", {
            f"{y:g}, refused {sum(row['state'] is None for row in rows if row['fraction'] == y)}":
            summary([row["error"] for row in rows if row["fraction"] == y])
            for y in sorted({row["fraction"] for row in rows})})
        print("  GERG-2008 on the same points: "
              f"{statistics.mean(abs(row['reference_error']) for row in rows):.2f}")
    show("Compressibility against the slope of measured Z", {
        f"methane with {other}": summary(compressibility(other)) for other in ("co2", "n2", "h2s")})


if __name__ == "__main__":
    main()
