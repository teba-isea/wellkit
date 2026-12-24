"""How far wrong a straight p/z line can be, and how often its limits hold the true gas.

The histories come from a reservoir model written here, stepped in time. It shares no code
with the function: gas balance, an aquifer that lags behind, an infinite linear aquifer,
rock and water expansion, and shut-ins too short to reach the average pressure. The function
sees pressures with errors and Z at those pressures.
Run: python evaluation/evaluate_gas_material_balance.py [histories per case] [seed]
"""
import sys

import numpy as np

from wellkit import WellkitError, fluids, reservoir

PSI = 6894.757293168
STEPS = 240
GRAVITY, TEMPERATURE = 0.65, 200.0     # dry gas, degF
PRESSURES = np.linspace(200, 9500, 400)
FACTORS = np.array([fluids.gas_from_gravity(
    gas_specific_gravity=GRAVITY, pressure_psia=float(p), temperature_f=TEMPERATURE).z_factor
    for p in PRESSURES])
CASES = ("volumetric", "lagging aquifer", "linear aquifer", "rock and water, constant",
         "rock and water, fading", "short shut-ins")


def z_at(pressure):
    return np.interp(pressure, PRESSURES, FACTORS)


def simulate(case, count, rng):
    """True pressures at every step for a unit of gas in place, constant rate, unit time."""
    initial = np.full(count, 9000.0 if case.startswith("rock") else 5000.0)
    final = rng.uniform(0.05, 0.7, count)
    start = initial / z_at(initial)
    size = 10 ** rng.uniform(-0.5, 0.5, count)
    lag = 10 ** rng.uniform(-1.3, 0.5, count)
    strength = rng.uniform(0.2, 1.5, count)
    compressibility = rng.uniform(5e-6, 2.5e-5, count)      # 1/psi, over the pore volume
    fade = rng.uniform(1000, 4000, count)                   # psi
    pressure = np.empty((STEPS + 1, count))
    pressure[0] = initial
    water = np.zeros(count)
    for step in range(1, STEPS + 1):
        produced = final * step / STEPS
        fall = 1 - pressure[step - 1] / initial
        if case == "lagging aquifer":
            water += (size * fall - water) / lag / STEPS
        elif case == "linear aquifer":
            falls = np.diff(1 - pressure[:step] / initial, axis=0)
            ages = (step - np.arange(1, step)) / STEPS
            water = strength * (np.sqrt(ages)[:, None] * falls).sum(axis=0)
        low, high = np.full(count, 200.0), initial.copy()
        for _ in range(36):
            middle = (low + high) / 2
            drop = initial - middle
            lost = {"rock and water, constant": compressibility * drop,
                    "rock and water, fading":
                        compressibility * fade * (1 - np.exp(-drop / fade))}.get(case, 0.0)
            gas_left = middle / z_at(middle) / start * (1 - lost - water)
            above = gas_left > 1 - produced
            high = np.where(above, middle, high)
            low = np.where(above, low, middle)
        pressure[step] = (low + high) / 2
    return pressure, final


def answer(pressure, final, count, error, case, rng):
    """The result for ``count`` points evenly spaced after the initial one, or None, and the
    R2 and gas in place of an ordinary line with a free intercept."""
    steps = np.rint(np.linspace(0, STEPS, count + 1)).astype(int)
    seen = pressure[steps] + rng.normal(0, error, count + 1)
    if case == "short shut-ins":
        seen[1:] -= rng.uniform(0.01, 0.04) * pressure[0]
    gas = final * steps / STEPS * (1 + rng.normal(0, 0.01))
    z = z_at(seen)
    z[1:] *= 1 + rng.normal(0, 0.005)
    ratio = seen / z
    points = [reservoir.GasMaterialBalancePoint(
        pressure_pa=float(p) * PSI, z_factor=float(factor),
        cumulative_gas_m3=float(produced) * 1e9)
        for p, factor, produced in zip(seen, z, gas)]
    try:
        result = reservoir.gas_material_balance(
            points, pressure_error_pa=error * PSI, initial_pressure_error_pa=error * PSI,
            production_relative_error=0.01, z_relative_error=0.005)
    except WellkitError as refused:
        assert refused.code == "no_depletion"
        result = None
    slope, intercept = np.polyfit(gas, ratio, 1)
    straight = np.corrcoef(gas, ratio)[0, 1] ** 2
    return result, straight, -intercept / slope if slope < 0 else np.inf


def percent(part, whole):
    return f"{100 * part / whole:5.1f} %" if whole else "    -  "


def main(histories=1000, seed=20261224):
    rng = np.random.default_rng(seed)
    print(f"{histories} histories per case, 1 to 20 points after the initial one, 5 to 70 % of "
          "the gas produced,\npressure errors of 10 to 50 psi. Errors are of G against the "
          "true one.\n")
    plain = []
    for case in CASES:
        pressure, final = simulate(case, histories, rng)
        errors, inside, tight, opened, refused = [], 0, 0, 0, 0
        bent = tested = 0
        for index in range(histories):
            points = int(rng.integers(1, 21))
            result, straight, drawn = answer(pressure[:, index], final[index], points,
                                             rng.uniform(10, 50), case, rng)
            plain.append((case, points, final[index], straight, drawn - 1))
            if result is None:
                refused += 1
                continue
            errors.append(result.gas_in_place_m3 / 1e9 - 1)
            low, high = result.gas_in_place_interval_m3
            holds = low <= 1e9 and (high is None or 1e9 <= high)
            inside += holds
            opened += high is None
            tight += not holds and result.r_squared >= 0.99
            if result.trend_probability is not None:
                tested += 1
                bent += result.trend_probability < 0.05
        spread = np.percentile(errors, (5, 50, 95)) * 100
        print(f"{case}\n  error of G, 5th, 50th and 95th percentile: {spread[0]:+.0f} "
              f"{spread[1]:+.0f} {spread[2]:+.0f} %\n  limits hold the true G "
              f"{percent(inside, len(errors))}, no upper limit {percent(opened, len(errors))}, "
              f"refused {refused}\n  limits miss G with r_squared of 0.99 or more "
              f"{percent(tight, len(errors))}, trend_probability below 0.05 "
              f"{percent(bent, tested)}")

    print("\nThe ordinary p/z line, no rule applied, three points or more after the initial one."
          "\nCells: share with R2 of 0.99 or more; of those, median and 95th percentile error")
    bands = ((0.05, 0.15), (0.15, 0.3), (0.3, 0.5), (0.5, 0.7))
    print(" " * 28 + "".join(f"{f'{100 * a:.0f}-{100 * b:.0f} % produced':>24}"
                             for a, b in bands))
    for case in CASES:
        for low, high in ((3, 6), (7, 20)):
            cells = []
            for start, end in bands:
                rows = [row for row in plain if row[0] == case and low <= row[1] <= high
                        and start <= row[2] < end]
                good = [row[4] for row in rows if row[3] >= 0.99]
                cells.append(f"{percent(len(good), len(rows))} " + (
                    f"{100 * np.median(good):+4.0f} {100 * np.percentile(good, 95):+5.0f}"
                    if good else " " * 10))
            print(f"{case:24}{low}-{high:<3}" + "".join(f"{cell:>24}" for cell in cells))


if __name__ == "__main__":
    main(*map(int, sys.argv[1:3]))
