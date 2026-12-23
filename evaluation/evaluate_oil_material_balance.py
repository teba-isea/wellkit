"""Synthetic histories of known oil in place against reservoir.oil_material_balance.

Production is made from the true pressures. The fit then sees pressures with error, fluid
properties and influx evaluated at those wrong pressures, and volumes with a common error.
Run: python evaluation/evaluate_oil_material_balance.py [histories per case]
"""
import sys
import warnings

import numpy as np

from wellkit import ExperimentalWarning, reservoir

warnings.simplefilter("ignore", ExperimentalWarning)

OIL, WATER_FACTOR, SATURATION = 5e6, 1.02, 0.22
WATER_COMPRESSIBILITY, ROCK_COMPRESSIBILITY = 4.5e-10, 6e-10
ROCK_WATER = (WATER_COMPRESSIBILITY * SATURATION + ROCK_COMPRESSIBILITY) / (1 - SATURATION)
DISSOLVED = 120.0


def fluid(pressure, bubblepoint):
    """Smooth synthetic Bo, Rs and Bg in m3/m3."""
    ratio = DISSOLVED * np.minimum(pressure / bubblepoint, 1) ** 1.1
    factor = (1.05 + 0.0024 * ratio) * (1 - 1.5e-9 * np.maximum(pressure - bubblepoint, 0))
    return factor, ratio, 101325 * 0.85 * 360 / (288.7 * pressure)


def expansions(pressure, bubblepoint):
    factor, ratio, gas = fluid(pressure, bubblepoint)
    return (factor - factor[0] + (ratio[0] - ratio) * gas, factor[0] * (gas / gas[0] - 1),
            factor[0] * ROCK_WATER * (pressure[0] - pressure))


def influx_shape(aquifer, time, pressure, permeability):
    """Influx per unit constant of an aquifer, from a finely sampled true pressure."""
    drop = pressure[0] - pressure
    if aquifer == "equilibrium":
        return drop
    if aquifer == "steady":
        return np.concatenate(([0], np.cumsum(np.diff(time) * (drop[1:] + drop[:-1]) / 2)))
    since = np.maximum(time[:, None] - (time[1:] + time[:-1]) / 2, 0)
    if aquifer == "linear":
        return np.sqrt(since) @ np.diff(drop)
    if aquifer == "sealed":
        # Linear aquifer closed at its far end. Its slowest relaxation goes with 1/permeability.
        slowest = time[-1] * 10**-13.5 / permeability
        return sum((1 - np.exp(-since * odd**2 / slowest)) @ np.diff(drop) / odd**2
                   for odd in range(1, 60, 2))
    result = reservoir.aquifer_influx(
        time.tolist(), pressure.tolist(), initial_pressure_pa=float(pressure[0]),
        aquifer=reservoir.InfiniteRadialAquifer(
            permeability_m2=permeability, porosity=0.2, viscosity_pa_s=4e-4,
            total_compressibility_per_pa=1e-9, thickness_m=10, inner_radius_m=1500,
            circle_fraction=1))
    return np.array([sample.cumulative_influx_m3 for sample in result.samples])


def history(rng, *, saturated, drop, count, gas_cap=0.0, water=0.0, aquifer="steady", noise=1.0,
            curve=0.8, years=8.0, permeability=1e-13, extra_gas=0.6, uneven=False):
    """Points seen by the engineer, and the true influx at them.

    ``water`` is the influx at the end over the expansion of the reservoir. The drop follows
    time to the power ``curve``.
    """
    initial = 24e6 if saturated else 32e6
    bubblepoint = 24e6 if saturated else 14e6
    part = np.linspace(0, 1, count + 1)
    if uneven:
        part[1:-1] = np.sort(rng.uniform(0.03, 0.99, count - 1))
    time = part * years * 3.15576e7
    true = initial - drop * part**curve
    factor, ratio, gas = fluid(true, bubblepoint)
    oil, cap, rock = expansions(true, bubblepoint)
    expansion = OIL * (oil + gas_cap * cap + (1 + gas_cap) * rock)
    influx = np.zeros(count + 1)
    if water:
        fine = np.linspace(0, 1, 31 if aquifer == "radial" else 121)
        shape = influx_shape(aquifer, fine * time[-1], initial - drop * fine**curve,
                             permeability)
        influx = np.interp(part, fine, shape) * water * expansion[-1] / shape[-1]
    producing = DISSOLVED * (1 + (extra_gas * part if saturated else 0 * part))
    produced = np.maximum.accumulate((expansion + influx) / (factor + (producing - ratio) * gas))
    pressure_error, production_error = 5e4 * noise, 0.02 * noise
    seen = true + rng.normal(0, pressure_error, count + 1)
    volume = 1 + rng.normal(0, production_error)
    factor, ratio, gas = fluid(seen, bubblepoint)
    points = [reservoir.MaterialBalancePoint(
        time_s=float(time[i]), pressure_pa=float(seen[i]),
        cumulative_oil_m3=float(produced[i] * volume),
        cumulative_net_gas_m3=float(produced[i] * producing[i] * volume),
        cumulative_net_water_m3=0.0, oil_volume_factor_m3_m3=float(factor[i]),
        solution_gas_ratio_m3_m3=float(ratio[i]), gas_volume_factor_m3_m3=float(gas[i]))
        for i in range(count + 1)]
    # The engineer computes the influx from the pressures seen, with the right constant.
    if water and aquifer == "steady":
        exact = influx_shape("steady", time, true, None)
        influx = influx[-1] / exact[-1] * influx_shape("steady", time, seen, None)
    return points, influx, pressure_error, production_error


def balance(points, influx, pressure_error, production_error, *, ratio=0.0, water=None, rng=None):
    if water == "known":
        given = influx * (1 + rng.normal(0, 0.1))
        aquifer = reservoir.KnownInflux(cumulative_m3=tuple(map(float, given)), relative_error=0.1)
    elif water == "scaled":
        aquifer = reservoir.ScaledInflux(cumulative_shape=tuple(map(float, influx)))
    else:
        aquifer = None
    return reservoir.oil_material_balance(
        points, water_volume_factor_m3_m3=WATER_FACTOR, connate_water_saturation=SATURATION,
        water_compressibility_per_pa=WATER_COMPRESSIBILITY,
        rock_compressibility_per_pa=ROCK_COMPRESSIBILITY, gas_cap_ratio=ratio, influx=aquifer,
        pressure_error_pa=pressure_error, initial_pressure_error_pa=pressure_error,
        production_relative_error=production_error)


FULL = dict(drop=8e6, count=12)
# name, true history, assumed model
CASES = {
    "right model": [
        ("undersaturated", dict(saturated=False, **FULL), {}),
        ("solution gas", dict(saturated=True, **FULL), {}),
        ("solution gas, errors x3", dict(saturated=True, noise=3, **FULL), {}),
        ("known gas cap 0.4", dict(saturated=True, gas_cap=0.4, **FULL), dict(ratio=0.4)),
        ("known influx", dict(saturated=True, water=0.5, **FULL), dict(water="known")),
        ("scaled influx", dict(saturated=True, water=0.5, **FULL), dict(water="scaled")),
        ("undersaturated, scaled influx", dict(saturated=False, water=0.5, **FULL),
         dict(water="scaled")),
        ("fitted gas cap 0.4", dict(saturated=True, gas_cap=0.4, **FULL), dict(ratio=None)),
        ("fitted gas cap and influx", dict(saturated=True, gas_cap=0.4, water=0.5, **FULL),
         dict(ratio=None, water="scaled")),
    ],
    "too little data": [
        ("drop of 0.3 MPa", dict(saturated=True, drop=3e5, count=12), {}),
        ("drop of 0.8 MPa", dict(saturated=True, drop=8e5, count=12), {}),
        ("drop of 0.8 MPa, fitted gas cap", dict(saturated=True, gas_cap=0.4, drop=8e5, count=12),
         dict(ratio=None)),
        ("4 points", dict(saturated=True, drop=8e6, count=4), {}),
    ],
    "wrong model": [
        ("influx 0.2 ignored", dict(saturated=True, water=0.2, **FULL), {}),
        ("influx 0.5 ignored", dict(saturated=True, water=0.5, **FULL), {}),
        ("influx 1.0 ignored", dict(saturated=True, water=1.0, **FULL), {}),
        ("influx 0.5 ignored, undersaturated", dict(saturated=False, water=0.5, **FULL), {}),
        ("influx 0.5 ignored, errors x3", dict(saturated=True, water=0.5, noise=3, **FULL), {}),
        ("influx 0.5 fitted as gas cap", dict(saturated=True, water=0.5, **FULL),
         dict(ratio=None)),
        ("gas cap 0.4 ignored", dict(saturated=True, gas_cap=0.4, **FULL), {}),
        ("gas cap 1.0 ignored", dict(saturated=True, gas_cap=1.0, **FULL), {}),
        ("radial influx 0.6 ignored, steady decline",
         dict(saturated=True, water=0.6, aquifer="radial", curve=1.05, permeability=5e-14,
              drop=6.4e6, count=8), {}),
        ("equilibrium aquifer 0.5 ignored, undersaturated",
         dict(saturated=False, water=0.5, aquifer="equilibrium", **FULL), {}),
    ],
}


# name, aquifer, gas cap, form of the influx declared and its error in permeability
HIDDEN = {
    "nothing": (None, False, None, 1),
    "equilibrium": ("equilibrium", False, None, 1),
    "steady": ("steady", False, None, 1),
    "linear": ("linear", False, None, 1),
    "radial": ("radial", False, None, 1),
    "sealed": ("sealed", False, None, 1),
    "gas cap": (None, True, None, 1),
    "radial and gas cap": ("radial", True, None, 1),
    "declared radial": ("radial", False, "radial", 1),
    "declared radial, k x10": ("radial", False, "radial", 10),
    "declared steady, is radial": ("radial", False, "steady", 1),
}


def random_world(rng, name):
    """A history of random length, depth, shape and errors with the drives of one name."""
    aquifer, cap, _, _ = HIDDEN[name]
    saturated = cap or bool(rng.random() < 0.6)
    drive = dict(water=float(rng.uniform(0.15, 2)), aquifer=aquifer) if aquifer else {}
    if cap:
        drive["gas_cap"] = float(rng.uniform(0.15, 2))
    return dict(saturated=saturated, drop=float(rng.uniform(1.5e6, 10e6)),
                count=int(rng.integers(6, 21)), noise=float(rng.choice([0.4, 1, 2])),
                curve=float(rng.uniform(0.4, 1.6)), years=float(rng.uniform(3, 15)),
                permeability=float(10 ** rng.uniform(-14.5, -12.5)),
                extra_gas=float(rng.uniform(0, 1)), uneven=True, **drive)


def measure_random(histories=500, seed=20270115):
    """Shares of random histories by status, with no drive or a wrong influx declared.

    ``far`` is estimated and over 25 % wrong. ``above`` is a lower limit above the true N, and
    ``open`` an answer with no lower limit.
    """
    table = {}
    for name, (_, _, declared, factor) in HIDDEN.items():
        rng = np.random.default_rng([seed, len(table)])
        row = dict(estimated=0, conditional=0, not_determined=0, far=0, above=0, open=0)
        for _ in range(histories):
            world = random_world(rng, name)
            points, influx, *errors = history(rng, **world)
            if declared:
                influx = influx_shape(declared, np.array([point.time_s for point in points]),
                                      np.array([point.pressure_pa for point in points]),
                                      world["permeability"] * factor)
            result = balance(points, influx, *errors, water="scaled" if declared else None)
            row[result.status] += 1
            if result.status != "not_determined":
                low, _ = result.oil_in_place_interval_m3
                row["open"] += low is None
                row["above"] += low is not None and low > OIL
                row["far"] += (result.status == "estimated"
                               and abs(result.oil_in_place_m3 / OIL - 1) > 0.25)
        table[name] = {key: value / histories for key, value in row.items()}
    return table


def measure(histories=200, seed=20261223):
    """One row per case: how often it answers, covers the truth and answers wrongly."""
    table = {}
    for group, cases in CASES.items():
        for name, world, model in cases:
            rng = np.random.default_rng([seed, len(table)])
            answered = conditional = covered = wrong = 0
            widths, biases, reasons = [], [], {}
            for _ in range(histories):
                points, influx, *errors = history(rng, **world)
                result = balance(points, influx, *errors, rng=rng, **model)
                for reason in result.reasons:
                    reasons[reason] = reasons.get(reason, 0) + 1
                if result.status != "not_determined":
                    conditional += result.status == "conditional"
                    low, high = result.oil_in_place_interval_m3
                    inside = (low is None or low <= OIL) and OIL <= high
                    answered += 1
                    covered += inside
                    bias = result.oil_in_place_m3 / OIL - 1
                    wrong += result.status == "estimated" and not inside and abs(bias) > 0.1
                    widths.append(high / result.oil_in_place_m3 - 1)
                    biases.append(bias)
            table[name] = dict(
                group=group, answered=answered / histories, conditional=conditional / histories,
                covered=covered / answered if answered else None, wrong=wrong / histories,
                half_width=float(np.median(widths)) if widths else None,
                bias=float(np.median(biases)) if biases else None,
                reasons={key: value / histories for key, value in sorted(reasons.items())})
    return table


if __name__ == "__main__":
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    print("random histories, with nothing declared unless the name says so")
    print(f"{'true drives':28s}estimated conditional refused  estimated and over 25 % wrong  "
          "lower limit: none, above the true N")
    for name, row in measure_random(5 * count).items():
        print(f"{name:28s}{row['estimated']:8.3f}{row['conditional']:12.3f}"
              f"{row['not_determined']:8.3f}{row['far']:16.4f}{row['open']:27.3f}"
              f"{row['above']:9.4f}")
    rows = measure(count)
    shown = ""
    for name, row in rows.items():
        if row["group"] != shown:
            shown = row["group"]
            print(f"\n{shown}\n{'case':48s}answer  cond. covered wrong  +-N   bias  reasons")
        numbers = "".join("     - " if row[key] is None else f"{row[key]:7.2f}"
                          for key in ("answered", "conditional", "covered", "wrong",
                                      "half_width", "bias"))
        print(f"{name:48s}{numbers}  " + ", ".join(
            f"{key} {value:.2f}" for key, value in row["reasons"].items()))
