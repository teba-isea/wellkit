"""Measure wellkit_preview.connectivity against cases whose connectivities are known.

The truth is the steady-state allocation of the independent finite-difference reservoir in
connectivity_reservoir.py, never a capacitance-resistance model. Run all studies with
``python evaluation/evaluate_connectivity.py``; name studies to run some of them.
"""
import sys
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

import wellkit_preview.connectivity as library

sys.path.insert(0, str(Path(__file__).resolve().parent))
from connectivity_reservoir import (INJECTORS, PRODUCERS, STORAGE_PER_PA, Reservoir, injection_rates,
                                    permeability_md, position_m)
from wellkit_preview._kernels.connectivity import Producer as Fit, joint_fit, responses, tau_grid
from wellkit_preview.connectivity import Injector, Producer, fit_connectivity

DAYS = 30.0
SHAPE = (len(INJECTORS), len(PRODUCERS))
#: Table 1 of DOE report OSTI 891069, chapter 2: producer-based CRM on the streak field.
PUBLISHED_STREAKS = np.array([
    [0.9374, 0.0145, 0.0084, 0.0397], [0.2920, 0.0135, 0.2632, 0.4313],
    [0.0316, 0.0057, 0.0044, 0.9584], [0.1024, 0.1607, 0.0074, 0.7295],
    [0.0395, 0.0107, 0.2168, 0.7330]])
#: Table 2 of the same chapter, months.
PUBLISHED_STREAK_TAUS_MONTHS = (0.2372, 1.4813, 2.4180, 1.0438)
#: Table 1 of chapter 1 (and of OSTI 924621): homogeneous field.
PUBLISHED_HOMOGENEOUS = np.array([
    [0.33, 0.33, 0.17, 0.17], [0.33, 0.17, 0.33, 0.17], [0.25, 0.25, 0.25, 0.25],
    [0.17, 0.33, 0.17, 0.33], [0.17, 0.17, 0.33, 0.33]])


@lru_cache(maxsize=None)
def reservoir(kind, storage=STORAGE_PER_PA):
    return Reservoir(permeability_md(kind), storage)


@dataclass
class Case:
    truth: np.ndarray
    water: np.ndarray
    liquid: np.ndarray


def case(kind, periods, seed, *, noise=0.0, correlation=0.0, water=None, storage=STORAGE_PER_PA,
         **simulate):
    """A simulated history; noise is a relative standard deviation on the measured liquid."""
    field = reservoir(kind, storage)
    water = injection_rates(periods, seed) if water is None else water
    liquid = field.simulate(water, **simulate)
    if noise:
        rng = np.random.default_rng(10_000 + seed)
        error = rng.standard_normal(liquid.shape)
        for k in range(1, len(error)):
            error[k] = correlation * error[k - 1] + np.sqrt(1 - correlation ** 2) * error[k]
        liquid = np.clip(liquid * (1 + noise * error), 1e-9, None)
    return Case(field.connectivity(), water, liquid)


def wells(water, liquid):
    """The public records for arrays [period, well]; NaN liquid becomes a missing month."""
    injectors = [Injector(name=name, water_rm3_per_day=tuple(water[:, i].tolist()),
                          x_m=position_m(cell)[0], y_m=position_m(cell)[1])
                 for i, (name, cell) in enumerate(INJECTORS.items())]
    producers = [Producer(name=name, liquid_rm3_per_day=tuple(
                     None if np.isnan(v) else v for v in liquid[:, j].tolist()),
                     x_m=position_m(cell)[0], y_m=position_m(cell)[1])
                 for j, (name, cell) in enumerate(PRODUCERS.items())]
    return injectors, producers


def fit(data, holdout=0):
    injectors, producers = wells(data.water, data.liquid)
    return fit_connectivity((DAYS,) * len(data.water), injectors, producers,
                            holdout_periods=holdout)


def matrix(result, name):
    """[injector, producer] array of one field of the pairs; None becomes NaN."""
    values = [getattr(p, name) for p in result.pairs]
    values = np.array([np.nan if v is None else v for v in values])
    return values.reshape(SHAPE[1], SHAPE[0]).T


def published():
    print("published cases (own injection rates, printed geometry and permeability)")
    for kind, table in (("homogeneous", PUBLISHED_HOMOGENEOUS), ("streaks", PUBLISHED_STREAKS)):
        truth = reservoir(kind).connectivity()
        print(f"  {kind}: steady state vs printed: max {np.abs(truth - table).max():.4f}")
        for seed in (1, 2, 3):
            result = fit(case(kind, 100, seed))
            value = matrix(result, "connectivity")
            gap = np.abs(fitted_values(case(kind, 100, seed)) - table)
            months = [round(p.time_constant_days / DAYS, 2) for p in result.producers]
            print(f"    seed {seed}: fit vs printed, every pair, max {gap.max():.4f} mean "
                  f"{gap.mean():.4f}, withheld {int(np.isnan(value).sum())}/20, tau {months}")


@dataclass
class Tally:
    pairs: int = 0
    covered: int = 0
    given: int = 0
    given_covered: int = 0
    given_far: int = 0
    edge: int = 0
    edge_covered: int = 0
    marked: int = 0
    marked_far: int = 0
    marked_error: float = 0.0

    def add(self, result, truth):
        low, high = matrix(result, "lower"), matrix(result, "upper")
        value = matrix(result, "connectivity")
        # 0.001 is far below any use of a connectivity and above the simulator's leakage.
        inside = (truth >= low - 1e-3) & (truth <= high + 1e-3)
        slow = np.array(["slow_response" in p.reasons for p in result.pairs])
        slow = slow.reshape(SHAPE[1], SHAPE[0]).T
        marked = ~np.isnan(value) & slow              # a value without trusted limits
        given = ~np.isnan(value) & ~slow              # a value with limits
        gap = np.abs(value - truth)
        self.marked += int(marked.sum())
        self.marked_far += int((gap[marked] > 0.1).sum())
        self.marked_error += float(gap[marked].sum())
        edge = (truth < 1e-6) | (truth > 1 - 1e-6)
        self.pairs += truth.size
        self.covered += int(inside.sum())
        self.given += int(given.sum())
        self.given_covered += int(inside[given].sum())
        self.given_far += int((np.abs(value - truth)[given] > 0.1).sum())
        self.edge += int(edge.sum())
        self.edge_covered += int(inside[edge].sum())

    def row(self, label):
        share = lambda a, b: f"{a / b:6.1%}" if b else "     -"
        mean = f"{self.marked_error / self.marked:.3f}" if self.marked else "    -"
        print(f"  {label:44s} covered {share(self.covered, self.pairs)}  with limits "
              f"{share(self.given, self.pairs)}  covered among them "
              f"{share(self.given_covered, self.given)}  off>0.1 "
              f"{share(self.given_far, self.given)}  covered at 0 or 1 "
              f"{share(self.edge_covered, self.edge)}  marked slow {share(self.marked, self.pairs)}"
              f"  off>0.1 {share(self.marked_far, self.marked)}  mean error {mean}")


def fitted_values(data):
    """[injector, producer] least-squares values, including those the function withholds."""
    days = np.full(len(data.water), DAYS)
    grid = tau_grid(days)
    lagged = responses(days, data.water, grid)
    fits = [Fit(days, data.water, rates, grid, lagged) for rates in data.liquid.T]
    joint_fit(fits)
    return np.array([f.theta[:-1] for f in fits]).T


@contextmanager
def without_slow_rule():
    """The limits and values as they would be without the slow_response rule."""
    threshold = library._SLOW_RESPONSE_PERIODS
    library._SLOW_RESPONSE_PERIODS = float("inf")
    try:
        yield
    finally:
        library._SLOW_RESPONSE_PERIODS = threshold


def study(label, seeds, make, errors=False):
    tally = Tally()
    gaps = []
    for seed in range(seeds):
        data = make(seed)
        tally.add(fit(data), data.truth)
        if errors:
            gaps.append(np.abs(fitted_values(data) - data.truth))
    tally.row(label)
    if errors:
        gaps = np.array(gaps)
        print(f"      fitted value minus truth, withheld included: mean {gaps.mean():.3f}, "
              f"95th percentile {np.quantile(gaps, 0.95):.3f}, P01 pairs mean "
              f"{gaps[:, :, 0].mean():.3f}")
    return tally


def coverage(seeds=40):
    print(f"95 % limits, {seeds} histories per row, 20 pairs each")
    for kind in ("homogeneous", "streaks", "sealed"):
        for periods in (36, 100):
            for noise, correlation in ((0.02, 0.0), (0.1, 0.0), (0.05, 0.6)):
                study(f"{kind} n={periods} noise={noise} ar={correlation}", seeds,
                      lambda s: case(kind, periods, s, noise=noise, correlation=correlation))


def poor_data(seeds=20):
    print("data that cannot tell injectors apart (homogeneous field, 2 % noise)")

    def together(seed, share, periods=60):
        water = injection_rates(periods, seed)
        water[:, 1] = share * water[:, 0] + (1 - share) * water[:, 1]
        return case("homogeneous", periods, seed, noise=0.02, water=water)

    def constant(seed):
        water = injection_rates(60, seed)
        water[:, 2] = 200.0
        return case("homogeneous", 60, seed, noise=0.02, water=water)

    for share in (0.8, 0.95, 1.0):
        study(f"I02 = {share} I01 + {1 - share:.2f} own", seeds, lambda s: together(s, share))
    study("I03 constant", seeds, constant)
    study("every injector constant", seeds, lambda s: case(
        "homogeneous", 60, s, noise=0.02, water=np.full((60, 5), 200.0)))
    study("12 periods (too few for 5 injectors)", seeds,
          lambda s: case("homogeneous", 12, s, noise=0.02))
    study("24 periods", seeds, lambda s: case("homogeneous", 24, s, noise=0.02))


def holdout(seeds=5):
    print("held-out RMSE in rm3/d, last 20 of 100 periods, mean over producers and histories")
    for kind in ("homogeneous", "streaks"):
        for noise in (0.0, 0.05, 0.1):
            errors = []
            for seed in range(seeds):
                rows = fit(case(kind, 100, seed, noise=noise), holdout=20).holdout
                errors.append(np.mean([[h.model_rmse_rm3_per_day, h.last_rate_rmse_rm3_per_day,
                                        h.distance_rmse_rm3_per_day] for h in rows], axis=0))
            model, last, distance = np.mean(errors, axis=0)
            print(f"  {kind:12s} noise={noise:4}: model {model:6.1f}  last rate {last:6.1f}  "
                  f"distance {distance:6.1f}")


def shut_in(seeds=20):
    print("a producer shut-in passed off as missing months (homogeneous, 60 periods, 2 % noise)")
    for months in (0, 1, 3, 6):
        def make(seed):
            on = np.ones((60, 4), bool)
            on[30:30 + months, 0] = False
            data = case("homogeneous", 60, seed, noise=0.02, on=on)
            data.liquid[~on] = np.nan
            return data
        study(f"P01 off {months} periods, dropped", seeds, make, errors=True)


def pressure(seeds=20):
    print("producer bottomhole pressure changes the model is not told of (60 periods, 2 % noise)")
    field = reservoir("homogeneous")
    # Drawdown of a producer at the mean injection: its rate over its well index.
    drawdown = 250.0 / 86400.0 / field.well_index[0]
    for share in (0.05, 0.2, 0.5):
        for shape in ("step", "ramp"):
            def make(seed):
                bhp = np.zeros((60, 4))
                bhp[:, 0] = share * drawdown * (
                    np.r_[np.zeros(30), np.ones(30)] if shape == "step" else np.linspace(0, 1, 60))
                return case("homogeneous", 60, seed, noise=0.02, bhp_pa=bhp)
            study(f"P01 pressure {shape} of {share:.0%} of drawdown", seeds, make, errors=True)


def weekly(factor, hold, seed):
    """240 weeks with the injection changing every ``hold`` weeks, 2 % noise."""
    field = reservoir("homogeneous", factor * STORAGE_PER_PA)
    water = np.repeat(injection_rates(240 // hold, seed), hold, axis=0)
    liquid = field.simulate(water, days_per_period=7)
    liquid = liquid * (1 + 0.02 * np.random.default_rng(seed).standard_normal(liquid.shape))
    injectors, producers = wells(water, liquid)
    result = fit_connectivity((7.0,) * len(water), injectors, producers, holdout_periods=0)
    return result, field.connectivity()


def slow(seeds=10):
    print("slower responses (storage times the reference), 2 % noise unless stated; first as "
          "the function answers, then the limits it would report without the slow_response rule")
    for rule in (True, False):
        print(f"  slow_response rule {'on' if rule else 'off'}")
        with nullcontext() if rule else without_slow_rule():
            for factor in (1, 2, 3, 5, 8, 16, 22):
                for periods in (36, 100):
                    study(f"monthly x{factor} n={periods}", seeds, lambda s: case(
                        "homogeneous", periods, s, noise=0.02, storage=factor * STORAGE_PER_PA))
            for factor in (1, 3):
                for hold in (1, 4):
                    tally = Tally()
                    for seed in range(seeds):
                        tally.add(*weekly(factor, hold, seed))
                    tally.row(f"weekly x{factor}, injection held {hold}")
            for factor in (1, 2, 3, 5):
                for noise in (0.02, 0.1):
                    for periods in (36, 100):
                        study(f"streaks x{factor} n={periods} noise={noise}", seeds,
                              lambda s: case("streaks", periods, s, noise=noise,
                                             storage=factor * STORAGE_PER_PA))


STUDIES = {f.__name__: f for f in (published, holdout, coverage, poor_data, shut_in, pressure,
                                   slow)}

if __name__ == "__main__":
    for name in sys.argv[1:] or STUDIES:
        STUDIES[name]()
