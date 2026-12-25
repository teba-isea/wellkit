"""Error propagation of the operating check on a synthetic well.

Run against the installed packages: ``python preview/evaluation/evaluate_operating_check.py``.
The truth is computed here with its own arithmetic, so the script also checks the library.
"""

from math import isclose

from wellkit import pcp
from wellkit_preview.pcp import operating_check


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
    return operating_check(
        intake_pressure_psia=intake_pressure(LEVEL), intake_psi_per_ft_of_level=(
            CASING_PSIG / 30000 - GRADIENT), displacement_bbl_day_per_rpm=DISPLACEMENT,
        speed_rpm=SPEED, oil_rate_stb_day=OIL, water_rate_stb_day=WATER, fluid=fluid,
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
assert isclose(result.balance.unexplained_low_bbl_day, unexplained, rel_tol=1e-9)
assert result.balance.status == "closed_by_reading_errors_together"
print(f"shortfall beyond the curve: {unexplained:.1f} bbl/d, {result.balance.status}")
assert check(10.0, 1.0, 0.02, 0.01).balance.status == "open_after_reading_errors"
wider = check(100.0, 5.0, 0.2, 0.15).balance
assert wider.closes_alone == ("rate", "gas_fraction")
print(f"with 20 % rate and 0.15 gas errors: {wider.status} {wider.closes_alone}")
