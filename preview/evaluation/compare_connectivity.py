"""Compare wellkit_preview.connectivity with pywaterflood and pyResToolbox on the same cases.

Run it in an environment that has Wellkit and the two libraries, which Wellkit does not
depend on:

    uv run --with pywaterflood==0.4.0 --with pyrestoolbox==3.10.3 \
        python evaluation/compare_connectivity.py

pyResToolbox is GPL-3.0 and is only called here. Each library gets the same monthly average
rates, timed at the end of each month, which is how both read their input.
"""
import sys
import time
from pathlib import Path

import numpy as np
from pyrestoolbox.crm import crm_fit
from pywaterflood import CRM

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate_connectivity import DAYS, case, fit, fitted_values
from wellkit_preview._kernels.connectivity import responses
from wellkit_preview.connectivity import Injector, Producer, fit_connectivity

PERIODS, HELD_OUT = 100, 20


def with_wellkit(data):
    start = time.perf_counter()
    result = fit(data, holdout=HELD_OUT)
    elapsed = time.perf_counter() - start
    gains = fitted_values(type(data)(data.truth, data.water[:-HELD_OUT], data.liquid[:-HELD_OUT]))
    fitted = np.array([p.fitted_rm3_per_day for p in result.producers]).T
    predicted = np.array([h.predicted_rm3_per_day for h in result.holdout]).T
    return gains, [p.time_constant_days for p in result.producers], fitted, predicted, elapsed


def with_pywaterflood(data):
    days = DAYS * np.arange(1, len(data.water) + 1)
    n = len(days) - HELD_OUT
    start = time.perf_counter()
    model = CRM(primary=True, tau_selection="per-producer", constraints="up-to one")
    model.fit(data.liquid[:n], data.water[:n], days[:n])
    elapsed = time.perf_counter() - start
    every = model.predict(data.water, days)
    return (model.gains.T, model.tau[:, 0], model.predict(data.water[:n], days[:n]), every[n:],
            elapsed)


def with_pyrestoolbox(data):
    days = DAYS * np.arange(1, len(data.water) + 1)
    n = len(days) - HELD_OUT
    start = time.perf_counter()
    model = crm_fit(days[:n], data.water[:n], data.liquid[:n])
    elapsed = time.perf_counter() - start
    every = model.predict(days, data.water)
    return model.f, model.tau, model.predict(days[:n], data.water[:n]), every[n:], elapsed


def rmse(a, b):
    return float(np.sqrt(np.mean((a - b) ** 2)))


def sizes():
    """Seconds for one fit of synthetic first-order fields where the injector sums bind."""
    for injectors, producers, periods in ((10, 8, 120), (25, 16, 120), (25, 16, 240)):
        rng = np.random.default_rng(1)
        shares = rng.random((injectors, producers)) ** 3
        shares /= shares.sum(axis=1, keepdims=True)
        water = np.clip(200 * (1 + 0.5 * rng.standard_normal((periods, injectors))), 0, None)
        design = responses(np.full(periods, DAYS), water, [20.0])[0]
        liquid = design[:, :-1] @ shares + 150 * design[:, -1:]
        liquid *= 1 + 0.05 * rng.standard_normal(liquid.shape)
        start = time.perf_counter()
        fit_connectivity((DAYS,) * periods, [Injector(
            name=f"I{i}", water_rm3_per_day=tuple(water[:, i].tolist())) for i in range(injectors)],
            [Producer(name=f"P{j}", liquid_rm3_per_day=tuple(liquid[:, j].tolist()))
             for j in range(producers)], holdout_periods=0)
        print(f"{injectors} by {producers} wells, {periods} months: "
              f"{time.perf_counter() - start:.1f} s")


def main(seeds=5):
    print(f"{PERIODS} months, last {HELD_OUT} held out, {seeds} histories per case")
    print("case                library        |f-truth| mean   max  max sum  fit RMSE  held out"
          "  seconds   tau of P01..P04 (days)")
    for kind in ("homogeneous", "streaks"):
        for noise in (0.0, 0.05):
            histories = [case(kind, PERIODS, seed, noise=noise) for seed in range(seeds)]
            for label, run in (("wellkit", with_wellkit), ("pywaterflood", with_pywaterflood),
                               ("pyrestoolbox", with_pyrestoolbox)):
                rows, taus = [], []
                for data in histories:
                    gains, tau, fitted, predicted, elapsed = run(data)
                    gap = np.abs(gains - data.truth)
                    rows.append((gap.mean(), gap.max(), gains.sum(axis=1).max(),
                                 rmse(fitted, data.liquid[:-HELD_OUT]),
                                 rmse(predicted, data.liquid[-HELD_OUT:]), elapsed))
                    taus.append(tau)
                mean = np.mean(rows, axis=0)
                print(f"{kind + ' ' + str(noise):20s}{label:15s}{mean[0]:13.3f}{mean[1]:8.3f}"
                      f"{mean[2]:8.3f}{mean[3]:10.1f}{mean[4]:10.1f}{mean[5]:9.2f}   "
                      f"{np.round(np.mean(taus, axis=0), 1)}")


if __name__ == "__main__":
    main()
    sizes()
