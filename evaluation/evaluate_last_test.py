"""Coverage of the learned range of wellkit.last_test on simulated wells, through the public API.

Each draw learns from simulated wells and asks about others. The simulator knows the answer, so
coverage is counted, not assumed. Run: python evaluation/evaluate_last_test.py
"""

import math
import random
from datetime import date, timedelta

from wellkit import last_test as lt
from wellkit.pumped_test import PumpedWellTest

START, GAP, LEVEL = date(2025, 1, 1), 10, 0.8


def history(rng, tests, sigma, *, trend=0.0, exponent=1.0, speed_change=0.0):
    """One well: independent skewed log steps, a trend per day and a speed law N**exponent."""
    rows, level, speed = [], math.log(200), 100.0
    for k in range(tests):
        if k:
            level += sigma * (rng.gauss(0, 1) if rng.random() < 0.9 else rng.gauss(-1, 3))
            level += trend * GAP
            if rng.random() < speed_change:
                new = speed * rng.choice((0.8, 1.25))
                level += exponent * math.log(new / speed)
                speed = new
        rows.append(PumpedWellTest(date=START + timedelta(GAP * k), speed_rpm=speed,
                                liquid_without_diluent_stb_day=math.exp(level)))
    return rows


def coverage(seed, *, learn, ask, wells=60, draws=40, targets=200):
    """Mean, 10th and 90th percentile over draws of the share of next tests inside the range."""
    rng, shares = random.Random(seed), []
    for _ in range(draws):
        misses = lt.learn_misses({f"w{i}": history(rng, 9, **learn(rng)) for i in range(wells)},
                                 quantity="liquid_without_diluent", age_limits_days=(GAP,))
        # The range factors are the same for every well: ask once, then count.
        unit = PumpedWellTest(date=START, speed_rpm=100, liquid_without_diluent_stb_day=1)
        now = lt.rate_now([unit], misses=misses, well="asked", as_of=START + timedelta(GAP),
                          speed_rpm=100, level=LEVEL)
        hits = 0
        for _ in range(targets):
            before, after = history(rng, 2, **ask(rng))
            expected = before.liquid_without_diluent_stb_day * after.speed_rpm / before.speed_rpm
            hits += expected * now.low <= after.liquid_without_diluent_stb_day <= expected * now.high
        shares.append(hits / targets)
    shares.sort()
    return sum(shares) / draws, shares[draws // 10], shares[-1 - draws // 10]


def fixed(**settings):
    return lambda rng: settings


def mixed(rng):
    return {"sigma": rng.choice((0.04, 0.16))}


SCENARIOS = {
    "exchangeable, 60 wells": dict(learn=fixed(sigma=0.08), ask=fixed(sigma=0.08)),
    "exchangeable, 10 wells": dict(learn=fixed(sigma=0.08), ask=fixed(sigma=0.08), wells=10),
    "quiet and noisy wells, all": dict(learn=mixed, ask=mixed),
    "quiet and noisy wells, the quiet ones": dict(learn=mixed, ask=fixed(sigma=0.04)),
    "quiet and noisy wells, the noisy ones": dict(learn=mixed, ask=fixed(sigma=0.16)),
    "drift: noise doubles after learning": dict(learn=fixed(sigma=0.08), ask=fixed(sigma=0.16)),
    "drift: 1 %/d decline starts after learning":
        dict(learn=fixed(sigma=0.08), ask=fixed(sigma=0.08, trend=-0.01)),
    "speed exponent 0.5, a change before the test":
        dict(learn=fixed(sigma=0.08, exponent=0.5, speed_change=0.1),
             ask=fixed(sigma=0.08, exponent=0.5, speed_change=1.0)),
}


def run():
    return {name: coverage(3, **settings) for name, settings in SCENARIOS.items()}


if __name__ == "__main__":
    print(f"{'scenario':46s} coverage of the {LEVEL:.0%} range: mean [10 %, 90 % of draws]")
    results = run()
    for name, (mean, low, high) in results.items():
        print(f"{name:46s} {mean:.3f} [{low:.3f}, {high:.3f}]")
    assert 0.78 <= results["exchangeable, 60 wells"][0] <= 0.82
    assert results["drift: noise doubles after learning"][0] < 0.65
    assert results["drift: 1 %/d decline starts after learning"][0] < 0.72
