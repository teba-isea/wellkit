"""Error propagation of ``wellkit.pcp`` on a synthetic well, and its interpolation on a bench.

Run against the installed package: ``python evaluation/evaluate_pcp_performance.py``.
The truth is computed here with its own arithmetic, so the script also checks the library.
"""

import json
from math import isclose
from pathlib import Path
import warnings

from wellkit import ExperimentalWarning, WellkitError

warnings.filterwarnings("ignore", category=ExperimentalWarning)
from wellkit import pcp  # noqa: E402


DISPLACEMENT = 4.0
SPEED = 200.0
OIL = WATER = 200.0
CASING_PSIG = 60.0
LEVEL = 2900.0
INTAKE_DEPTH = 3500.0
GRADIENT = 0.7 * 0.42
DISCHARGE = 1600.0
SLIP_PER_PSI = 0.1


def intake_pressure(level):
    """psia: casing, gas column Pc*L/30000 and the gaseous oil column."""
    return CASING_PSIG + 14.7 + CASING_PSIG * level / 30000 + GRADIENT * (INTAKE_DEPTH - level)


def oil_fvf(pressure):
    return 1.05 + 0.0001 * (pressure - 100)


def free_gas(pressure):
    return 1.0 - 0.001 * (pressure - 100)


def volumes(pressure, factor=1.0):
    return factor * OIL * oil_fvf(pressure), factor * WATER, factor * OIL * free_gas(pressure)


def intake_efficiency(*, level=LEVEL, speed=SPEED, factor=1.0, gas_shift=0.0):
    oil, water, gas = volumes(intake_pressure(level), factor)
    fraction = gas / (oil + water + gas) + gas_shift
    return (oil + water) / (1 - fraction) / (DISPLACEMENT * speed)


def check(level_error, speed_error, rate_error, gas_error):
    fluid = tuple(pcp.IntakeFluid(p, oil_fvf(p), 1.0, free_gas(p)) for p in (100.0, 900.0))
    bench = pcp.PumpCurve(1.0, tuple(
        pcp.CurvePoint(n, dp, DISPLACEMENT * n - SLIP_PER_PSI * dp)
        for n in (100.0, 300.0) for dp in (0.0, 2000.0)))
    return pcp.operating_check(
        intake_pressure_psia=intake_pressure(LEVEL), intake_psi_per_ft_of_level=(
            CASING_PSIG / 30000 - GRADIENT), displacement_bbl_per_d_per_rpm=DISPLACEMENT,
        speed_rpm=SPEED, oil_rate_stb_per_d=OIL, water_rate_stb_per_d=WATER, fluid=fluid,
        minimum_intake_pressure_psia=150.0, maximum_intake_gas_fraction=0.4,
        level_uncertainty_ft=level_error, speed_uncertainty_rpm=speed_error,
        rate_uncertainty_fraction=rate_error, gas_fraction_uncertainty=gas_error,
        curves=(bench,), discharge_pressure_psia=DISCHARGE, viscosity_cp=1.0)


result = check(100.0, 5.0, 0.1, 0.05)
base = intake_efficiency()
assert isclose(result.efficiency.intake_efficiency, base, rel_tol=1e-12)
ends = {
    "level": ({"level": LEVEL + 100}, {"level": LEVEL - 100}),
    "speed": ({"speed": SPEED + 5}, {"speed": SPEED - 5}),
    "rate": ({"factor": 0.9}, {"factor": 1.1}),
    "gas_fraction": ({"gas_shift": -0.05}, {"gas_shift": 0.05}),
}
print(f"intake efficiency as read: {base:.3f}")
for effect in result.effects:
    truth = sorted(intake_efficiency(**change) for change in ends[effect.source])
    assert isclose(effect.intake_efficiency_low, truth[0], rel_tol=1e-12), effect.source
    assert isclose(effect.intake_efficiency_high, truth[1], rel_tol=1e-12), effect.source
    print(f"  {effect.source:12} {100 * (truth[0] - base):+5.1f} to "
          f"{100 * (truth[1] - base):+5.1f} points")

pressure = intake_pressure(LEVEL)
slip = SLIP_PER_PSI * (DISCHARGE - pressure)
unexplained = DISPLACEMENT * SPEED - sum(volumes(pressure)) - slip
assert isclose(result.balance.unexplained_low_bbl_per_d, unexplained, rel_tol=1e-9)
assert result.balance.status == "closed_by_reading_errors_together"
print(f"shortfall beyond the curve: {unexplained:.1f} bbl/d, {result.balance.status}")
assert check(10.0, 1.0, 0.02, 0.01).balance.status == "open_after_reading_errors"
wider = check(100.0, 5.0, 0.2, 0.15).balance
assert wider.closes_alone == ("rate", "gas_fraction")
print(f"with 20 % rate and 0.15 gas errors: {wider.status} {wider.closes_alone}")

# Leave a tested speed, or one pressure reading, out of the bench table and interpolate it.
cases = json.loads((Path(__file__).resolve().parents[1] / "specs/cases/pcp-performance.json")
                   .read_text(encoding="utf-8"))["bench"]["points"]
table = {(c["speed_rpm"], c["differential_pressure_psi"]): c["rate_bbl_per_d"] for c in cases}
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
            (pcp.PumpCurve(1.0, others),), displacement_bbl_per_d_per_rpm=3.98, speed_rpm=speed,
            differential_pressure_psi=difference, viscosity_cp=1.0).rate_low_bbl_per_d
        errors.append(100 * abs(read / measured - 1))
    print(f"{name} left out: largest error {max(errors):.1f} %, {len(errors)} readings")

# The measured extract: do the neighbouring viscosity curves enclose a tested one, and how does
# the rate lost to pressure at 200 rpm compare with inverse viscosity?
measured = json.loads((Path(__file__).resolve().parents[1] / "specs/cases/pcp-performance.json")
                      .read_text(encoding="utf-8"))["measured_bench"]
pump = measured["displacement_bbl_per_d_per_rpm"]
curves = {c["viscosity_cp"]: pcp.PumpCurve(c["viscosity_cp"], tuple(
    pcp.CurvePoint(r["speed_rpm"], r["differential_pressure_psi"], r["rate_bbl_per_d"])
    for r in c["readings"])) for c in measured["curves"]}


def rate(viscosity, difference):
    return pcp.curve_rate(
        (curves[viscosity],), displacement_bbl_per_d_per_rpm=pump, speed_rpm=200,
        differential_pressure_psi=difference, viscosity_cp=viscosity).rate_low_bbl_per_d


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
        gap = max(min(ends) - point.rate_bbl_per_d, point.rate_bbl_per_d - max(ends))
        if gap > 0:
            outside.append(100 * gap / point.rate_bbl_per_d)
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
        (pcp.PumpCurve(0.5, points),), displacement_bbl_per_d_per_rpm=pump, speed_rpm=speed,
        differential_pressure_psi=difference, viscosity_cp=0.5).rate_low_bbl_per_d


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
        errors.append(100 * abs(read / point.rate_bbl_per_d - 1))
    print(f"measured, {name} left out: largest error {max(errors):.1f} %, {len(errors)} readings")
