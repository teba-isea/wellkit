"""Sensitivity of the maximum rate to field errors, on synthetic wells of known answer.

Run against the installed package: ``python evaluation/evaluate_well_inflow.py``.
The truth is computed here with its own arithmetic, so the script also checks the library.
"""

from dataclasses import replace
from datetime import date
from math import isclose
import warnings

from wellkit import ExperimentalWarning, WellkitError, fluids, well


ATMOSPHERE = 14.7
RESERVOIR = 1500.0
BUBBLEPOINT = 1100.0
INDEX = 0.8
INTAKE = 3500.0
GRADIENT = 0.42
FRACTION = 0.7
CASING_PSIG = 60.0
# Gas of gravity 0.8 at 80 F and 1.5 F per 100 ft.
GAS_GRAVITY, SURFACE_F, F_PER_FT = 0.8, 80.0, 0.015
WELLS = (("large drawdown", 2900.0), ("small drawdown", 800.0))


def true_pressure(level_ft):
    """psia at the intake: casing, integrated gas column and the gaseous oil column."""
    return true_interface(CASING_PSIG + ATMOSPHERE, level_ft) + (
        FRACTION * GRADIENT * (INTAKE - level_ft))


def true_interface(casing_psia, level_ft, steps=2000):
    """Midpoint rule on dp/p = G dD / (53.353 Z T), with Z linear in pressure below 0.2 reduced."""
    critical = fluids.gas_pseudocritical_mccain(gas_specific_gravity=GAS_GRAVITY)
    pressure, step = casing_psia, level_ft / steps
    for index in range(steps):
        rankine = SURFACE_F + 459.67 + F_PER_FT * (index + 0.5) * step
        slope = 0.0
        for _ in range(2):
            middle = pressure + slope * step / 2
            reduced = middle / critical.pseudocritical_pressure_psia
            z = 1 - (1 - fluids.gas_z_kareem(
                pressure_reduced=max(reduced, 0.2),
                temperature_reduced=rankine / critical.pseudocritical_temperature_r
            )) * min(reduced / 0.2, 1)
            slope = GAS_GRAVITY * middle / (53.35290 * z * rankine)
        pressure += slope * step
    return pressure


def true_shape(pressure):
    if pressure >= BUBBLEPOINT:
        return RESERVOIR - pressure
    ratio = pressure / BUBBLEPOINT
    return RESERVOIR - BUBBLEPOINT + BUBBLEPOINT / 1.8 * (1 - 0.2 * ratio - 0.8 * ratio**2)


GAS = well.AnnulusGas(
    gas_specific_gravity=GAS_GRAVITY, surface_temperature_f=SURFACE_F,
    deep_temperature_f=SURFACE_F + F_PER_FT * INTAKE, deep_temperature_tvd_ft=INTAKE)


def estimate(level_ft, *, casing=CASING_PSIG, fraction=FRACTION, gravity=GAS_GRAVITY, rate):
    survey = well.FluidLevel(
        date=date(2026, 1, 1), level_tvd_ft=level_ft, depth_datum="wellhead",
        casing_pressure_psi=casing, casing_pressure_basis="gauge",
        atmospheric_pressure_psia=ATMOSPHERE)
    pressure = well.annulus_pressure(
        survey, gas=replace(GAS, gas_specific_gravity=gravity), depth_tvd_ft=INTAKE, intake_tvd_ft=INTAKE, oil_gradient_psi_per_ft=GRADIENT,
        effective_oil_fraction=fraction)
    test = well.WellTest(date=date(2026, 1, 1), liquid_rate_stb_day=rate, water_cut=0,
                         bottomhole_pressure_psia=pressure.pressure_psia)
    inflow = well.calibrate_inflow(
        (test,), reservoir_pressure_psia=RESERVOIR, bubblepoint_pressure_psia=BUBBLEPOINT,
        reservoir_pressure_uncertainty_psi=0, bottomhole_pressure_uncertainty_psi=0,
        rate_uncertainty_fraction=0)
    return pressure, inflow


def main():
    warnings.simplefilter("ignore", ExperimentalWarning)
    truth_max = INDEX * true_shape(0.0)
    for name, level in WELLS:
        pressure = true_pressure(level)
        rate = INDEX * true_shape(pressure)
        base_pressure, base = estimate(level, rate=rate)
        assert isclose(base_pressure.pressure_psia, pressure, rel_tol=1e-6)
        assert isclose(base.max_liquid_rate_stb_day, truth_max, rel_tol=1e-6)
        print(f"\n{name}: level {level:g} ft, pwf {pressure:.1f} psia, "
              f"drawdown {RESERVOIR - pressure:.1f} psi, rate {rate:.1f} STB/d, "
              f"true maximum {truth_max:.1f} STB/d")
        errors = [(f"level {e:+d} ft", dict(level_ft=level + e)) for e in (-100, -30, 30, 100)]
        errors += [(f"rate {e:+.0%}", dict(rate=rate * (1 + e))) for e in (-0.1, -0.05, 0.05, 0.1)]
        errors += [(f"oil fraction {e:+.1f}", dict(fraction=FRACTION + e)) for e in (-0.1, 0.1)]
        errors += [(f"casing {e:+d} psi", dict(casing=CASING_PSIG + e)) for e in (-10, 10)]
        errors += [(f"gas gravity {e:+.1f}", dict(gravity=GAS_GRAVITY + e)) for e in (-0.1, 0.1)]
        for label, change in errors:
            arguments = dict(level_ft=level, rate=rate)
            arguments.update(change)
            try:
                moved_pressure, moved = estimate(arguments.pop("level_ft"), **arguments)
            except WellkitError as error:
                print(f"  {label:<20} refused: {error.code}")
                continue
            print(f"  {label:<20} pwf {moved_pressure.pressure_psia - pressure:+7.1f} psi   "
                  f"maximum {moved.max_liquid_rate_stb_day / truth_max - 1:+7.1%}")

    two_level_errors()


def two_level_errors():
    """Pressure error at the intake from the second level, wide and narrow spacing."""
    def survey(level_ft, casing):
        return well.FluidLevel(
            date=date(2026, 1, 1), level_tvd_ft=level_ft, depth_datum="wellhead",
            casing_pressure_psi=casing, casing_pressure_basis="gauge",
            atmospheric_pressure_psia=ATMOSPHERE)

    pressure = true_pressure(800.0)
    for name, second_level in (("wide", 2400.0), ("narrow", 950.0)):
        # The casing pressure that holds the second level with the same intake pressure.
        column = FRACTION * GRADIENT * (INTAKE - second_level)
        low, high = 0.0, 600.0
        while high - low > 1e-9:
            casing = (low + high) / 2
            if true_interface(casing + ATMOSPHERE, second_level, 200) + column < pressure:
                low = casing
            else:
                high = casing
        first = survey(800.0, CASING_PSIG)
        base = well.annulus_pressure_two_levels(
            first, survey(second_level, casing), gas=GAS, depth_tvd_ft=INTAKE, intake_tvd_ft=INTAKE)
        assert isclose(base.pressure_psia, pressure, rel_tol=1e-4)
        for error in (-30, 30):
            moved = well.annulus_pressure_two_levels(
                first, survey(second_level + error, casing), gas=GAS, depth_tvd_ft=INTAKE,
                intake_tvd_ft=INTAKE)
            print(f"two levels, {name}, second level {error:+d} ft: "
                  f"pressure {moved.pressure_psia - pressure:+.0f} psi")


if __name__ == "__main__":
    main()
