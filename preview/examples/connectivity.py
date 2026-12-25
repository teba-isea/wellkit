"""Which injector supports which producer, from 36 synthetic months.

The producer rates are built from shares chosen here (P1 takes 70 % of I1, P2 takes 60 %
of I2), a lag of 40 days and 2 % noise, so the answer is known.
"""
import math
import random

from wellkit_preview import connectivity

random.seed(1)
days = (30.0,) * 36
water = {name: [random.uniform(100.0, 300.0) for _ in days] for name in ("I1", "I2")}
shares = {"P1": {"I1": 0.7, "I2": 0.2}, "P2": {"I1": 0.3, "I2": 0.6}}
liquid = {}
for producer, share in shares.items():
    rate, rates = 150.0, []
    for k, length in enumerate(days):
        supply = sum(share[name] * water[name][k] for name in water)
        kept = math.exp(-length / 40.0)
        average = supply + (rate - supply) * 40.0 / length * (1 - kept)
        rates.append(average * (1 + 0.02 * random.gauss(0.0, 1.0)))
        rate = kept * rate + (1 - kept) * supply
    liquid[producer] = rates

injectors = [connectivity.Injector(name=name, water_rm3_per_day=tuple(rates))
             for name, rates in water.items()]
producers = [connectivity.Producer(name=name, liquid_rm3_per_day=tuple(rates))
             for name, rates in liquid.items()]
result = connectivity.fit_connectivity(days, injectors, producers, holdout_periods=6)

for pair in result.pairs:
    value = "withheld" if pair.connectivity is None else f"{pair.connectivity:.2f}"
    print(f"{pair.injector} -> {pair.producer}: {value} "
          f"({pair.lower:.2f} to {pair.upper:.2f}) {', '.join(pair.reasons)}")
for row in result.holdout:
    print(f"{row.producer} held out: model {row.model_rmse_rm3_per_day:.1f}, "
          f"last rate {row.last_rate_rmse_rm3_per_day:.1f} rm3/d")
