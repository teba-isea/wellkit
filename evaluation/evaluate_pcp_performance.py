"""The interpolation of ``wellkit.pcp`` on a bench.

Run against the installed package: ``python evaluation/evaluate_pcp_performance.py``.
The operating check is in ``wellkit-preview``: ``preview/evaluation/evaluate_operating_check.py``.
"""

import json
from pathlib import Path
import warnings

from wellkit import ExperimentalWarning, WellkitError

warnings.filterwarnings("ignore", category=ExperimentalWarning)
from wellkit import pcp  # noqa: E402



# Leave a tested speed, or one pressure reading, out of the bench table and interpolate it.
cases = json.loads((Path(__file__).resolve().parents[1] / "specs/cases/pcp-performance.json")
                   .read_text(encoding="utf-8"))["bench"]["points"]
table = {(c["speed_rpm"], c["differential_pressure_psi"]): c["rate_bbl_day"] for c in cases}
for axis, name in ((0, "speed"), (1, "pressure")):
    errors = []
    for (speed, difference), measured in table.items():
        same = sorted(key[axis] for key in table if key[1 - axis] == (difference, speed)[axis])
        here = (speed, difference)[axis]
        i = same.index(here)
        if not 0 < i < len(same) - 1:
            continue
        others = tuple(pcp.CurvePoint(n, dp, q) for (n, dp), q in table.items()
                       if (n, dp) != (speed, difference) and (axis == 1 or n != speed))
        read = pcp.curve_rate(
            (pcp.PumpCurve(1.0, others),), displacement_bbl_day_per_rpm=3.98, speed_rpm=speed,
            differential_pressure_psi=difference, viscosity_cp=1.0).rate_low_bbl_day
        errors.append(100 * abs(read / measured - 1))
    print(f"{name} left out: largest error {max(errors):.1f} %, {len(errors)} readings")

# The measured extract: do the neighbouring viscosity curves enclose a tested one, and how does
# the rate lost to pressure at 200 rpm compare with inverse viscosity?
measured = json.loads((Path(__file__).resolve().parents[1] / "specs/cases/pcp-performance.json")
                      .read_text(encoding="utf-8"))["measured_bench"]
pump = measured["displacement_bbl_day_per_rpm"]
curves = {c["viscosity_cp"]: pcp.PumpCurve(c["viscosity_cp"], tuple(
    pcp.CurvePoint(r["speed_rpm"], r["differential_pressure_psi"], r["rate_bbl_day"])
    for r in c["readings"])) for c in measured["curves"]}


def rate(viscosity, difference):
    return pcp.curve_rate(
        (curves[viscosity],), displacement_bbl_day_per_rpm=pump, speed_rpm=200,
        differential_pressure_psi=difference, viscosity_cp=viscosity).rate_low_bbl_day


for low, middle, high in ((0.5, 68, 180), (68, 180, 600)):
    outside = []
    compared = 0
    for point in curves[middle].points:
        if point.speed_rpm != 200:
            continue
        try:
            ends = (rate(low, point.differential_pressure_psi),
                    rate(high, point.differential_pressure_psi))
        except WellkitError:
            continue
        compared += 1
        gap = max(min(ends) - point.rate_bbl_day, point.rate_bbl_day - max(ends))
        if gap > 0:
            outside.append(100 * gap / point.rate_bbl_day)
    print(f"{middle} cP between {low} and {high}: {len(outside)} of {compared} readings outside,"
          f" by up to {max(outside, default=0):.1f} %")
for low, high in ((68, 180), (180, 600)):
    ratios = [(rate(low, 0) - rate(low, p)) / (rate(high, 0) - rate(high, p))
              for p in (400, 800, 1180, 1590)]
    print(f"rate lost to pressure at {low} cP over {high} cP: {min(ratios):.2f} to "
          f"{max(ratios):.2f}, inverse viscosity {high / low:.2f}")

# Water at three speeds: the loss to pressure, and interpolation with readings left out.
water = curves[0.5].points


def on_water(points, speed, difference):
    return pcp.curve_rate(
        (pcp.PumpCurve(0.5, points),), displacement_bbl_day_per_rpm=pump, speed_rpm=speed,
        differential_pressure_psi=difference, viscosity_cp=0.5).rate_low_bbl_day


print("water loss at 1180 psi by speed: " + ", ".join(
    f"{on_water(water, n, 0) - on_water(water, n, 1180):.0f}" for n in (100, 200, 300)))
for name in ("speed", "pressure"):
    errors = []
    for point in water:
        speed, difference = point.speed_rpm, point.differential_pressure_psi
        others = tuple(p for p in water if (p.speed_rpm != speed if name == "speed"
                                            else p is not point))
        try:
            read = on_water(others, speed, difference)
        except WellkitError:
            continue
        errors.append(100 * abs(read / point.rate_bbl_day - 1))
    print(f"measured, {name} left out: largest error {max(errors):.1f} %, {len(errors)} readings")
