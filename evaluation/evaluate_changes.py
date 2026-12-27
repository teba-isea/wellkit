"""Independent checks of ``wellkit.changes`` against the installed package.

Run ``python evaluation/evaluate_changes.py``. The oracle is this file's own 50-digit ``Decimal``
arithmetic; ``--write-cases`` rebuilds ``specs/cases/changes.json`` from it without Wellkit. The
additive LMDI formula is that of Al-lami and Torok (2025), equations 4 to 7. Every input is
synthetic.
"""
import json
import random
import sys
from datetime import date
from decimal import Decimal, getcontext
from itertools import permutations
from pathlib import Path
from statistics import stdev

getcontext().prec = 50
CASES = Path(__file__).resolve().parents[1] / "specs/cases/changes.json"
FIELDS = ("displacement_bbl_day_per_rpm", "speed_rpm", "liquid_with_diluent_stb_day", "water_fraction",
          "diluent_rate_stb_day")

# name: (before, after), each in the order of FIELDS, then uptime or None.
NOMINAL = {
    "hand": (("2", "100", "160", "0.2", "0", None), ("2", "150", "180", "0.4", "0", None)),
    "diluent_and_uptime": (("3", "120", "300", "0.25", "45", "0.9"),
                           ("3", "110", "250", "0.35", "40", "0.75")),
    "only_speed": (("2", "100", "160", "0.2", "0", None), ("2", "150", "240", "0.2", "0", None)),
    "pump_replaced": (("2", "200", "300", "0.1", "30", None), ("3", "150", "330", "0.1", "30", None)),
    "diluent_above_pump": (("2", "100", "180", "0.2", "30", None),
                           ("2", "120", "240", "0.3", "60", None)),
}
# Where the diluent enters in each case; below the pump unless named here.
ABOVE = {"diluent_above_pump"}
BASE = (("2", "100", "160", "0.2", "20", None), ("2", "110", "170", "0.25", "20", None))


def factors(state, injection="below_pump"):
    V, N, gross, water, diluent, uptime = (None if x is None else Decimal(x) for x in state)
    pumped = gross - diluent if injection == "above_pump" else gross
    water_share = water * gross / pumped
    diluent_share = 0 if injection == "above_pump" else diluent / (gross * (1 - water))
    result = {"pump_displacement": V, "speed": N, "efficiency": pumped / (V * N),
              "water": 1 - water_share, "diluent": Decimal(1) - diluent_share}
    if uptime is not None:
        result["downtime"] = uptime
    return result


def net(values):
    product = Decimal(1)
    for value in values.values():
        product *= value
    return product


def lmdi(before, after, injection="below_pump"):
    """Net rates and effects in 50 digits."""
    x0, x1 = factors(before, injection), factors(after, injection)
    n0, n1 = net(x0), net(x1)
    mean = n0 if abs(n1 - n0) < Decimal("1e-40") else (n1 - n0) / (n1.ln() - n0.ln())
    return n0, n1, {cause: mean * (x1[cause].ln() - x0[cause].ln()) for cause in x0}


def one_at_a_time(before, after):
    """The effects of changing one factor at a time, in every order."""
    x0, x1 = factors(before), factors(after)
    changing = [cause for cause in x0 if x0[cause] != x1[cause]]
    rows = []
    for order in permutations(changing):
        current, effects = dict(x0), {}
        for cause in order:
            start = net(current)
            current[cause] = x1[cause]
            effects[cause] = net(current) - start
        rows.append((order, effects))
    return rows


def as_input(state, day, injection="below_pump"):
    values = {name: float(value) for name, value in zip(FIELDS, state)}
    values["diluent_injection"] = injection
    values["uptime_fraction"] = None if state[-1] is None else float(state[-1])
    return {"date": day, **values}


def cases():
    nominal = []
    for name, (before, after) in NOMINAL.items():
        injection = "above_pump" if name in ABOVE else "below_pump"
        n0, n1, effects = lmdi(before, after, injection)
        nominal.append({
            "id": name, "before": as_input(before, "2026-01-10", injection),
            "after": as_input(after, "2026-02-10", injection),
            "expected": {"before_net_stb_day": float(n0), "after_net_stb_day": float(n1),
                         "effects_bbl_day": {cause: float(v) for cause, v in effects.items()}}})
    rejections = [
        ("no_net_crude", "after", {"water_fraction": 1.0}, "after"),
        ("no_net_crude", "diluent_equals_water_free", {"diluent_rate_stb_day": 127.5}, "after"),
        ("dates_out_of_order", "same_day", {"date": "2026-01-10"}, "after.date"),
        ("unknown_uptime", "one_uptime", {"uptime_fraction": 0.9}, "before.uptime_fraction"),
        ("invalid_option", "unknown_injection", {"diluent_injection": "bottom"},
         "after.diluent_injection"),
        ("invalid_speed", "stopped_pump", {"speed_rpm": 0.0}, "after.speed_rpm"),
    ]
    return {
        "schema": 1,
        "sources": {
            "al_lami_torok_2025": "M. Al-lami and A. Torok (2025), Periodica Polytechnica "
            "Transportation Engineering 53(1) 7-15, equations 4 to 7, "
            "https://doi.org/10.3311/PPtr.37552"},
        "oracle": "Products and logarithms in 50-digit Decimal, evaluation/evaluate_changes.py. "
        "All inputs are synthetic; no published solved case of this use was found.",
        "relative_tolerance": 1e-12,
        "nominal": nominal,
        "base": {"before": as_input(BASE[0], "2026-01-10"), "after": as_input(BASE[1], "2026-02-10")},
        "rejections": [{"id": key, "after_changes": change, "code": code, "field": field}
                       for code, key, change, field in rejections],
    }


def first_order_against_draws(draws=20000, relative=0.02, seed=20261226):
    """Standard deviation of each effect over random inputs, to set beside Wellkit's."""
    before, after = NOMINAL["diluent_and_uptime"]
    rng = random.Random(seed)

    def perturbed(state, shared_pump):
        values = [float(x) * (1 + rng.gauss(0, relative)) for x in state]
        values[0] = shared_pump
        return [repr(v) for v in values]

    samples = {}
    getcontext().prec = 20
    for _ in range(draws):
        pump = float(before[0]) * (1 + rng.gauss(0, relative))
        n0, n1, effects = lmdi(perturbed(before, pump), perturbed(after, pump))
        for cause, value in {**effects, "total": n1 - n0}.items():
            samples.setdefault(cause, []).append(float(value))
    getcontext().prec = 50
    return {cause: stdev(values) for cause, values in samples.items()}


def main():
    from wellkit import changes

    stored = json.loads(CASES.read_text(encoding="utf-8"))
    assert stored == cases(), "specs/cases/changes.json differs from the oracle"
    for case in stored["nominal"]:
        states = [changes.RateState(**(case[key] | {"date": date.fromisoformat(case[key]["date"])}))
                  for key in ("before", "after")]
        errors = {name: 0.02 for name in FIELDS}
        if case["before"]["uptime_fraction"] is not None:
            errors["uptime_fraction"] = 0.02
        result = changes.explain_change(*states, relative_errors=errors)
        print(f"{case['id']}: net {result.before_net_stb_day:.6g} -> {result.after_net_stb_day:.6g}")
        for effect in result.effects:
            expected = case["expected"]["effects_bbl_day"][effect.cause]
            assert abs(effect.change_stb_day - expected) <= 1e-12 * max(
                result.before_net_stb_day, result.after_net_stb_day)
            print(f"  {effect.cause:18} {effect.change_stb_day:10.4f} +- {effect.error_stb_day:.4f}")
        if case["id"] == "diluent_and_uptime":
            drawn = first_order_against_draws()
            found = {e.cause: e.error_stb_day for e in result.effects} | {
                "total": result.error_stb_day}
            for cause, value in drawn.items():
                # The pump constant is one shared value, so its effect has no error at all.
                if found[cause] or value > 1e-9:
                    print(f"  error of {cause:12} first order {found[cause]:.4f}, "
                          f"20000 draws {value:.4f}")
                    assert abs(found[cause] / value - 1) < 0.05

    print("\nRival: one factor at a time on the hand case")
    before, after = NOMINAL["hand"]
    rows = one_at_a_time(before, after)
    for order, effects in rows:
        print("  " + " > ".join(order) + ": "
              + ", ".join(f"{k} {float(v):.2f}" for k, v in effects.items()))
    for cause in rows[0][1]:
        values = [float(effects[cause]) for _, effects in rows]
        print(f"  {cause}: {min(values):.2f} to {max(values):.2f}, "
              f"LMDI {float(lmdi(before, after)[2][cause]):.2f}")


if __name__ == "__main__":
    if "--write-cases" in sys.argv:
        CASES.write_text(json.dumps(cases(), indent=1) + "\n", encoding="utf-8")
    else:
        main()
