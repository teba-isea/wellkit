"""Compare multiphase.PowerRatio with petbox-dca and pyResToolbox on the hand-worked cases.

Run it in an environment that has Wellkit and the two libraries, which Wellkit does not
depend on:

    uv run --with petbox-dca==2.3.1 --with pyrestoolbox==3.10.3 \
        python evaluation/compare_power_ratio.py

petbox-dca (MIT) has the same law, with both slopes, up to 1, and both limits. It integrates it
numerically. pyResToolbox (GPL-3.0, only called here) has one slope and no limits. It multiplies
the primary volume of each step by the mean of the ratio at the two ends of the step.
"""
import json
from datetime import date
from math import log
from pathlib import Path

import numpy as np
from petbox import dca
from pyrestoolbox import dca as toolbox

from wellkit import decline, multiphase

HAND = json.loads((Path(__file__).resolve().parents[1]
                   / "specs/cases/power-ratio.json").read_text(encoding="utf-8"))
WINDOW = HAND["window"]
AGES = WINDOW["start_age_days"], WINDOW["end_age_days"]
START, STOP, ORIGIN = (date.fromisoformat(WINDOW[key])
                       for key in ("start", "horizon", "ratio_origin"))
NO_DECLINE = 1e-13  # per day: neither library accepts a constant rate as such


def with_wellkit(rate, decline_per_day, row):
    result = multiphase.forecast_oil_continuous(
        multiphase.PrimaryCurve(decline.Arps(START, rate, decline_per_day, 0), "STB/day"),
        start=START, horizon=STOP, gas_basis=multiphase.GasStandard(14.73, 60),
        gor=multiphase.PowerRatio("GOR", ORIGIN, row["anchor_days"], row["value"],
                                  row["early_slope"], row["late_slope"], row["minimum"],
                                  row["maximum"]),
        wor=multiphase.ConstantRatio("WOR", 0))
    return result.rows[0].gas.volume


def rate_at_origin(rate, decline_per_day):
    """Both libraries keep one time axis, so their primary starts at the ratio origin."""
    return rate * np.exp(decline_per_day * AGES[0])


def with_petbox(rate, decline_per_day, row):
    if max(row["early_slope"], row["late_slope"]) > 1:
        return None
    # Di is the effective decline of a year of 365.25 days, and must be above 0.
    primary = dca.MH(qi=rate_at_origin(rate, decline_per_day),
                     Di=-np.expm1(-max(decline_per_day, NO_DECLINE) * 365.25), bi=0.0, Dterm=0.0)
    primary.add_secondary(dca.PLYield(
        c=row["value"], m0=row["early_slope"], m=row["late_slope"], t0=row["anchor_days"],
        min=row["minimum"] or None, max=row["maximum"]))
    first, last = primary.secondary.cum(np.array(AGES, dtype=float))
    return last - first


def with_pyrestoolbox(rate, decline_per_day, row, step):
    if row["early_slope"] != row["late_slope"] or row["minimum"] or row["maximum"]:
        return None
    slope = row["late_slope"]
    curve = toolbox.DeclineResult(method="exponential", qi=rate_at_origin(rate, decline_per_day),
                                  di=max(decline_per_day, NO_DECLINE), b=0)
    ratio = toolbox.RatioResult(method="power", a=row["value"] / row["anchor_days"] ** slope,
                                b=slope, domain="time")
    result = toolbox.forecast(curve, AGES[1], dt=step, ratios={"gas": ratio})
    volume = np.interp(AGES, result.t, result.secondary["gas"]["cum"])
    return volume[1] - volume[0]


def cases():
    flat = HAND["constant_rate"]
    for row in flat["cases"]:
        expected = row.get("volume") or row["volume_over_ln_16_9"] * log(16 / 9)
        yield row["name"], flat["primary_rate"], 0.0, row, expected
    halving, time = HAND["halving_rate"], 28 / log(2)
    slope = halving["slope"]
    yield "straight line, rate that halves", halving["primary_rate"], 1 / time, {
        "anchor_days": halving["anchor_days"], "value": halving["value"], "early_slope": slope,
        "late_slope": slope, "minimum": 0, "maximum": None}, 900 * time * (4 + time / 2)


def main():
    print("Relative difference from the value worked by hand")
    print(f"{'case':52}{'by hand':>12}{'Wellkit':>10}{'petbox':>10}{'pyRes 1 d':>11}{'pyRes 4 d':>11}")
    for name, rate, decline_per_day, row, expected in cases():
        results = (with_wellkit(rate, decline_per_day, row),
                   with_petbox(rate, decline_per_day, row),
                   with_pyrestoolbox(rate, decline_per_day, row, 1.0),
                   with_pyrestoolbox(rate, decline_per_day, row, 4.0))
        print(f"{name:52}{expected:12.1f}" + "".join(
            f"{'no option':>{width}}" if value is None else f"{value / expected - 1:{width}.1e}"
            for value, width in zip(results, (10, 10, 11, 11))))


if __name__ == "__main__":
    main()
