# Connectivity API

`wellkit.connectivity` is experimental. It estimates, from water injection and total liquid
production, which injectors support which producers. The method, sources and refusal rules are in
the [specification](../../specs/connectivity-crm.md). Run the
[example](../../examples/connectivity.py) with `python examples/connectivity.py`.

## `fit_connectivity`

```python
from wellkit import connectivity

water = (220.0, 120.0, 300.0, 180.0, 90.0, 260.0, 140.0, 280.0, 160.0, 240.0, 110.0, 200.0)
liquid = (190.0, 150.0, 222.0, 192.0, 133.0, 200.0, 165.0, 222.0, 184.0, 212.0, 154.0, 175.0)
result = connectivity.fit_connectivity(
    (30.0,) * 12,
    [connectivity.Injector(name="I1", water_rm3_per_day=water)],
    [connectivity.Producer(name="P1", liquid_rm3_per_day=liquid)],
    holdout_periods=0)
pair = result.pairs[0]
print(pair.connectivity, pair.lower, pair.upper, pair.reasons)
```

| Argument | Content |
| --- | --- |
| `period_days` | Lengths of consecutive periods in days, usually months |
| `injectors` | `Injector(name, water_rm3_per_day, x_m=None, y_m=None)`; 0 when not injecting; no gaps |
| `producers` | `Producer(name, liquid_rm3_per_day, x_m=None, y_m=None)`; None for an unmeasured month, 0 is refused |
| `holdout_periods` | Last periods left out of every estimate, for the comparison; 0 for none |

Rates are averages over the calendar days of the period, in reservoir m3 per day. Convert surface
water and oil with their formation volume factors before calling. Using surface volumes instead
assumes factors of 1 and biases the connectivities of oil-rich producers low.

Read `connectivity` first. None means the data do not support a value, and `reasons` says why:
`injector_not_varying`, `injectors_move_together`, `too_few_periods`, `short_history`,
`slow_response` or `wide_interval`. `lower` and `upper` are still given; they are 0 and 1 for
`injector_not_varying` and `slow_response`.

The held-out rows compare with repeating the last rate and with sharing by inverse distance. Without
coordinates on every well, `distance_rmse_rm3_per_day` is None and `distance_reason` is
`missing_coordinates`.

## Rejections

| Code | Cause |
| --- | --- |
| `invalid_period`, `history_limit` | Period lengths not positive, fewer than 2 or more than 1200 |
| `invalid_well`, `duplicate_well` | Not an `Injector` or `Producer`, no name, more than 64 or more than 400 pairs, repeated name |
| `invalid_rate`, `invalid_coordinate`, `length_mismatch` | Negative or non-finite value, or wrong number of values |
| `injection_gap` | A missing injection rate |
| `converted_well` | One name is both injector and producer |
| `producer_shut_in`, `producer_history_incomplete` | A producer off, or starting late or stopping early; the message names the longest window with every producer on |
| `invalid_holdout` | `holdout_periods` outside 0 to periods less 2 |
| `fit_failed` | The constrained fit did not converge |

## How far to trust it

Against the published tables of a simulated 5 by 4 field, with Wellkit's own simulator and
injection rates, the homogeneous case is reproduced within 0.011. The case with two high-permeability
streaks is matched only approximately: the fit differs by 0.049 on average and up to 0.147.

These results come from [evaluate_connectivity.py](../../evaluation/evaluate_connectivity.py). The
truth is the steady-state allocation of an independent finite-difference reservoir with 5 injectors,
4 producers and monthly data. Fields with other geometry, heterogeneity or fluids can behave
differently. Nothing here is validated on field data.

**The 95 % limits.** Over 40 histories for each of 18 combinations of field, length and noise, they
contained the truth for 96.8 % to 99.6 % of all pairs. A pair without a value has wide or 0 to 1
limits, so read the share among returned values too: 94.3 % to 99.9 %. Where the truth is exactly 0
or 1 (a sealing barrier), the limits contained it for 98.9 % to 99.8 %.

**Values are often withheld.** From the two-streak field, 36 months return about 15 % to 22 % of the
pairs and 100 months about 32 % to 48 %. The homogeneous and sealed fields return 80 % to 100 %,
except 36 homogeneous months at 10 % noise, which return 52 %.

**Returned values can still be wrong.** Among returned values, up to 9.3 % were more than 0.1 from
the truth (two-streak field, 36 months).

**Slow responses.** This is the main limit of the method. The limits leave out the error of one lag
per producer, and that error grows as the response slows against the sampling. So no value is given
when the upper 95 % limit of a time constant is over 3 periods, which is about 3 months for monthly
data. Fields that respond more slowly than that get no connectivity from this function. Just under
the threshold the limits are already optimistic. The table shows returned values on the homogeneous
field, 2 % noise, with more storage, and what they would be without this refusal. "Weekly" is 240
weeks with the injection changing every week or every 4 weeks.

| Case | Truth inside limits / values returned | The same without the refusal |
| --- | --- | --- |
| Monthly, storage x2, 36 / 100 months | 92.0 % / 100 %, 97.0 % / 100 % | the same |
| Monthly, storage x3, 36 / 100 months | 88.5 % / 82.5 %, 93.0 % / 100 % | 89.4 % / 99.5 %, 93.0 % / 100 % |
| Monthly, storage x5, 36 / 100 months | none returned | 84.5 % / 87 %, 86.0 % / 100 % |
| Monthly, storage x8, 36 / 100 months | none returned | 78.6 % / 58.5 %, 76.0 % / 100 % |
| Monthly, storage x22, 36 / 100 months | none returned | 50.0 % / 2 %, 59.7 % / 69.5 % |
| Weekly, storage x1, every 1 / 4 weeks | 85.2 % / 67.5 %, 91.8 % / 55 % | 87.0 % / 100 %, 94.0 % / 100 % |
| Weekly, storage x3, every 1 / 4 weeks | none returned | 62.5 % / 100 %, 81.5 % / 100 % |

The refusal also withholds good values: on the two-streak field it lowers the returned share from
49 % to 78 % down to 22 % to 48 %, where the values it removes were mostly right.

**Size.** At most 400 injector-producer pairs and 64 wells of each kind. One fit took 3.4 s for 10
injectors by 8 producers over 120 months and about 45 s for 25 by 16. Over 300 months it took 62 s
for 64 by 6, 137 s for 6 by 64 and 125 to 150 s for 25 by 16 with 10 % noise. These are times on a
laptop that was busy with other work.

**Injectors that move together.** With one injector following another at 80 % to 100 %, the pairs of
those two were withheld and no returned value was off by more than 0.1. With every injector
constant, or 12 months for 5 injectors, nothing is returned.

**A shut-in treated as missing months.** A producer that was off must be given as 0, which is
refused. Replacing those zeros by None is wrong. On a homogeneous field with 60 months:

| Months off, dropped | Mean error, all pairs | Mean error, that producer | Values returned |
| --- | --- | --- | --- |
| 0 | 0.009 | 0.009 | 100 % |
| 1 | 0.009 | 0.009 | 100 % |
| 3 | 0.015 | 0.023 | 70 % |
| 6 | 0.033 | 0.062 | 7.8 % |

**Changes of bottomhole pressure or pump speed.** The model assumes each producer's bottomhole
pressure is constant. Changing one producer's pressure halfway (step) or steadily (ramp), as a share
of its drawdown, with 60 months and 2 % noise:

| Change | Limits contain truth, step / ramp | Mean error on that producer, step / ramp |
| --- | --- | --- |
| 5 % | 96.5 % / 96.8 % | 0.010 / 0.009 |
| 20 % | 93.2 % / 93.0 % | 0.026 / 0.017 |
| 50 % | 89.8 % / 87.0 % | 0.066 / 0.040 |

A large change also leaves confident wrong values (4.2 % of returned values off by more than 0.1 for
the 50 % step). The result gives no sign of it. For pumped wells whose speed changes, fit a window
between changes.

**Held-out months.** Mean error of the last 20 of 100 months, in reservoir m3/d. The model and the
distance allocation are given the injection really made in those months; repeating the last rate has
no such information. A real forecast needs an injection plan.

| Field, noise | Model | Last rate | Distance allocation |
| --- | --- | --- | --- |
| Homogeneous, 0 % | 4.2 | 64.5 | 27.6 |
| Homogeneous, 10 % | 26.2 | 81.8 | 37.0 |
| Two streaks, 0 % | 21.1 | 79.1 | 45.2 |
| Two streaks, 10 % | 34.0 | 93.7 | 53.5 |

## Compared with other libraries

[compare_connectivity.py](../../evaluation/compare_connectivity.py) runs pywaterflood 0.4.0 and
pyResToolbox 3.10.3 on the same monthly data: 100 months, the last 20 held out, 5 histories per case.
Error is the absolute difference from the true connectivity. Seconds are for one fit on one laptop;
Wellkit's include the limits.

| Case | Library | Mean / max error | Largest injector sum | Fit / held-out RMSE | Seconds | Time constants of P01 to P04, days |
| --- | --- | --- | --- | --- | --- | --- |
| Homogeneous, 5 % | Wellkit | 0.011 / 0.027 | 1.000 | 12.4 / 13.8 | 0.63 | 20, 20, 19, 18 |
| | pywaterflood | 0.018 / 0.042 | 1.047 | 14.1 / 15.3 | 0.45 | 38, 37, 37, 36 |
| | pyResToolbox | 0.015 / 0.034 | 1.000 | 13.5 / 15.1 | 0.27 | 37, 37, 36, 36 |
| Two streaks, 5 % | Wellkit | 0.031 / 0.111 | 1.000 | 29.5 / 32.4 | 0.91 | 8, 66, 75, 29 |
| | pywaterflood | 0.052 / 0.192 | 1.273 | 28.7 / 32.5 | 0.25 | 22, 0, 0, 46 |
| | pyResToolbox | 0.036 / 0.138 | 1.000 | 29.0 / 31.3 | 0.28 | 24, 92, 197, 48 |

Errors are over every pair, including those Wellkit would withhold.

Both libraries read a rate as the value at an instant, and Wellkit reads it as the average of the
period. With monthly averages this makes their time constants about half a month longer on the
homogeneous field (37 days against 19). On the streaks pywaterflood returned 0 for two producers. pywaterflood's `up-to one` limits each gain, not the sum of
an injector's gains. Neither gives limits for the connectivities or withholds a value.
pyResToolbox is GPL-3.0 and pywaterflood is BSD-2-Clause; neither is a dependency and no code was
copied from them.
