# Connectivity API

**Not in wellkit because** it was checked only against simulated fields, never against a field where tracers show which wells are connected. **It would come back with** at least 36 months of injection and liquid rates by well, with tracer results that show both connected and unconnected pairs, from a waterflood operator or a published tracer study.

`wellkit_preview.connectivity` estimates, from water injection and total liquid
production, which injectors support which producers. The method, sources and refusal rules are in
the [specification](connectivity-method.md). Run the
[example](../examples/connectivity.py) with `python preview/examples/connectivity.py`.

## `fit_connectivity`

```python
from wellkit_preview import connectivity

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

Read `connectivity` together with `reasons`. None means the data do not support a value, and the
reasons say why: `injector_not_varying`, `injectors_move_together`, `too_few_periods`,
`short_history` or `wide_interval`. A value can also come with the reason `slow_response`, with
limits 0 and 1: see [slow responses](#slow-responses). `lower` and `upper` are always given.

**A value marked `slow_response` suggests where to look. It is not a basis for changing an
injection rate.** On the simulated homogeneous field with 2 % noise it was more than 0.1 from the
truth in 12.1 % of cases at 5 times the reference storage with 36 months, and in up to 41 % in slower
fields. On the two-streak field at 5 times the storage it was 20 % to 40 %, on a handful of values.

Pairs come in the order of the producers, then of the injectors. They are not ranked and not added
up. Do not rank or add marked values with unmarked ones as if they were as good.

`result.diagnostics` always holds `bottomhole_pressure_not_checked`. The model assumes constant
producer bottomhole pressures, takes no pressure or pump speed data and cannot tell from the rates
that they changed. A change biases the connectivities, as
[measured below](#changes-of-bottomhole-pressure-or-pump-speed).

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

These results come from [evaluate_connectivity.py](../evaluation/evaluate_connectivity.py). The
truth is the steady-state allocation of an independent finite-difference reservoir with 5 injectors,
4 producers and monthly data. Fields with other geometry, heterogeneity or fluids can behave
differently. Nothing here is validated on field data.

### The 95 % limits

Over 40 histories for each of 18 combinations of field, length and noise, they
contained the truth for 96.8 % to 99.6 % of all pairs. A pair without a value has wide or 0 to 1
limits, so read the share among returned values too: 94.3 % to 99.9 %. Where the truth is exactly 0
or 1 (a sealing barrier), the limits contained it for 98.9 % to 99.8 %.

### Values that are withheld

From the two-streak field, 36 months return a value for 46 % to
55 % of the pairs and 100 months for 72 % to 82 %. About a third of all pairs there have a value
marked `slow_response`. The homogeneous and sealed fields return 80 % to 100 %, except 36
homogeneous months at 10 % noise, which return 52 %.

### Returned values can still be wrong

Among values with limits, up to 9.3 % were more than 0.1
from the truth at the reference storage (two-streak field, 36 months). On the two-streak field with
2 to 5 times the storage, where few pairs keep limits, up to 43 % were.

### Slow responses

This is the main limit of the method. The limits leave out the error of one lag per producer, and
that error grows as the response slows against the sampling. So when the upper 95 % limit of a time
constant is over 3 periods, about 3 months for monthly data, the pairs of that producer keep their
value, marked `slow_response`, with limits 0 and 1. The other reasons still withhold the value.

Homogeneous field, 2 % noise, with more storage than the reference. "Weekly" is 240 weeks with the
injection changing every week or every 4 weeks. The last column is what the limits would contain
without the rule, as a share of the values that would have had limits, which is why the rule hides
them.

| Case | With limits: pairs / truth inside | Marked: pairs / over 0.1 off / mean error | Inside limits without the rule |
| --- | --- | --- | --- |
| Monthly x2, 36 months | 100 % / 92.0 % | 0 % | 92.0 % |
| Monthly x2, 100 months | 100 % / 97.0 % | 0 % | 97.0 % |
| Monthly x3, 36 months | 82.5 % / 88.5 % | 17 % / 0 % / 0.032 | 89.4 % |
| Monthly x3, 100 months | 100 % / 93.0 % | 0 % | 93.0 % |
| Monthly x5, 36 months | 0 % | 87 % / **12.1 %** / 0.047 | 84.5 % |
| Monthly x5, 100 months | 0 % | 100 % / 0 % / 0.023 | 86.0 % |
| Monthly x8, 36 months | 0 % | 58.5 % / **17.9 %** / 0.060 | 78.6 % |
| Monthly x8, 100 months | 0 % | 100 % / 2.5 % / 0.035 | 76.0 % |
| Monthly x16, 36 months | 0 % | 11 % / **40.9 %** / 0.095 | 59.1 % |
| Monthly x16, 100 months | 0 % | 92.5 % / **17.3 %** / 0.061 | 68.1 % |
| Monthly x22, 36 months | 0 % | 2 % / **25 %** / 0.079 | 50.0 % |
| Monthly x22, 100 months | 0 % | 69.5 % / **28.1 %** / 0.075 | 59.7 % |
| Weekly x1, every 1 week | 67.5 % / 85.2 % | 32.5 % / 0 % / 0.013 | 87.0 % |
| Weekly x1, every 4 weeks | 55 % / 91.8 % | 45 % / 0 % / 0.007 | 94.0 % |
| Weekly x3, every 1 week | 0 % | 100 % / 0.5 % / 0.032 | 62.5 % |
| Weekly x3, every 4 weeks | 0 % | 100 % / 0 % / 0.019 | 81.5 % |

The marked values of the two-streak field, as pairs marked / over 0.1 off / mean error. Rows with
few marked pairs rest on a handful of values.

| Storage, months | 2 % noise | 10 % noise |
| --- | --- | --- |
| x1, 36 | 38.5 % / 1.3 % / 0.024 | 27.5 % / 0 % / 0.024 |
| x1, 100 | 30 % / 0 % / 0.020 | 35 % / 0 % / 0.023 |
| x2, 36 | 23.5 % / 0 % / 0.025 | 21.5 % / 2.3 % / 0.023 |
| x2, 100 | 44.5 % / 0 % / 0.019 | 45 % / 1.1 % / 0.023 |
| x3, 36 | 12 % / **12.5 %** / 0.039 | 9 % / 0 % / 0.025 |
| x3, 100 | 42 % / 0 % / 0.021 | 41.5 % / 1.2 % / 0.023 |
| x5, 36 | 2.5 % / **20 %** / 0.045 | 2.5 % / **40 %** / 0.065 |
| x5, 100 | 32.5 % / 3.1 % / 0.028 | 27.5 % / 1.8 % / 0.025 |

### Size and time

At most 400 injector-producer pairs, 64 wells of each kind and 1200 periods. One fit took
3.4 s for 10 injectors by 8 producers over 120 months and about 45 s for 25 by 16. Over 300 months it
took 62 s for 64 by 6, 137 s for 6 by 64 and 125 to 150 s for 25 by 16 with 10 % noise. At 1200
periods it took 13 s for 5 by 4, 141 s for 25 by 16 and 212 s for 6 by 64. These are times on a
laptop that was busy with other work.

### Injectors that move together

With one injector following another at 80 % to 100 %, the pairs of
those two were withheld and no returned value was off by more than 0.1. With every injector
constant, or 12 months for 5 injectors, nothing is returned.

### A shut-in treated as missing months

A producer that was off must be given as 0, which is
refused. Replacing those zeros by None is wrong. On a homogeneous field with 60 months:

| Months off, dropped | Mean error, all pairs | Mean error, that producer | Values returned |
| --- | --- | --- | --- |
| 0 | 0.009 | 0.009 | 100 % |
| 1 | 0.009 | 0.009 | 100 % |
| 3 | 0.015 | 0.023 | 70 % |
| 6 | 0.033 | 0.062 | 8.3 % |

### Changes of bottomhole pressure or pump speed

The model assumes each producer's bottomhole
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

### Held-out months

Mean error of the last 20 of 100 months, in reservoir m3/d. The model and the
distance allocation are given the injection really made in those months; repeating the last rate has
no such information. A real forecast needs an injection plan.

| Field, noise | Model | Last rate | Distance allocation |
| --- | --- | --- | --- |
| Homogeneous, 0 % | 4.2 | 64.5 | 27.6 |
| Homogeneous, 10 % | 26.2 | 81.8 | 37.0 |
| Two streaks, 0 % | 21.1 | 79.1 | 45.2 |
| Two streaks, 10 % | 34.0 | 93.7 | 53.5 |

## Compared with other libraries

[compare_connectivity.py](../evaluation/compare_connectivity.py) runs pywaterflood 0.4.0 and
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
