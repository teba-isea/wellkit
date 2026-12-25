# connectivity-crm

**Not in wellkit because** it was checked only against simulated fields. **It would come back with** the field measurements named in the [guide](connectivity.md).

## Status and scope

The contract is implemented as `wellkit_preview.connectivity.fit_connectivity`. It is not in Wellkit
for two reasons. The limits, the refusal thresholds and the joint fit are Wellkit's choices, checked
only on simulated fields. No open case was found that prints both the rate history and the fitted
answer.

From water injection and total liquid production by period, it estimates for each injector and
producer the share of the injected water that supports the producer, with the producer-based
capacitance-resistance model (CRMP): one time constant per producer. It does not split oil from
water, optimise injection, model bottomhole pressure changes or decide anything.

## Inputs

- `period_days`: the lengths of consecutive periods in days, greater than 0, at least 2 and at most 1200.
- At most 400 injector-producer pairs.
- `injectors`: 1 to 64 `Injector(name, water_rm3_per_day, x_m, y_m)`. One average rate per period
  in reservoir m3 per calendar day, finite and at least 0. 0 means the well did not inject. No
  value may be missing.
- `producers`: 1 to 64 `Producer(name, liquid_rm3_per_day, x_m, y_m)`. Average oil plus water rate
  per period in reservoir m3 per calendar day. None marks a month with no measurement while the
  well was on.
- `holdout_periods`: an integer from 0 to the number of periods less 2. Required.
- `x_m`, `y_m` are optional and used only for the distance comparison.

Surface volumes must be converted to reservoir volumes by the caller with formation volume factors.

## Rules

The model (Holanda et al., 2018, Eq. 7, with constant bottomhole pressure) is, for producer j,

```text
tau_j dq_j/dt + q_j = sum_i f_ij w_i
```

with `f_ij ≥ 0` and `sum_j f_ij ≤ 1` for each injector i (Eq. 19). `w_i` is constant in each
period, so (Eq. 5) with `a = exp(-Δt/tau)`

```text
q_k = a q_(k-1) + (1 - a) u_k,  u_k = sum_i f_ij w_ik
```

and the average over the period, which is what a monthly volume measures, is

```text
qbar_k = u_k + (q_(k-1) - u_k) (tau/Δt) (1 - a)
```

It is the integral of Eq. 3 over the period, the material balance of Eq. 23. `q_0`, the rate at the
start of the history, is fitted and not negative. It carries all earlier injection and the primary
decline.

Estimation is unweighted least squares on the period rates of the fitted periods, all but the last
`holdout_periods`. For a fixed `tau_j` the problem of one producer is linear; `tau_j` is searched
between 0.1 of the shortest period and 5 times the history. When the separate fits give an injector
a sum above 1, all producers are solved again together under that constraint.

Missing production periods are skipped. A producer with a rate of 0 in any period, or with no rate
at the start or end of the history, is refused: a shut-in, a late start or an abandonment changes the
connectivities of the other producers too (Eq. 26). The message names the longest window with every
producer on. A name in both lists, a conversion, is refused.

### Limits

The 95 % limits of each `f_ij` are a profile likelihood (Wieland et al., 2021, Eq. 7): every value
that some `tau_j` (searched on the grid and on 25 points between the two crossings nearest the fit), `q_0` and other non-negative connectivities of the same producer reach with

```text
RSS ≤ RSS_min (1 + c F(0.95; 1, n - p) / (n - p))
```

where `p` is the number of injectors plus 2 and `c = (1 + r)/(1 - r)` for a positive lag-one
residual correlation r, limited to 0.9. The F quantile in place of the chi-square quantile, the
factor `c` and ignoring the other producers are Wellkit's choices. With `n - p < 1` the limits are
0 and 1. They are also 0 and 1 for an injector that did not vary: the fit would assign it any
constant support.

The limits are statistical. They leave out the error of the model itself, one first-order lag per
producer. When a response is slow against the sampling, a distant producer answers late in a way
that lag cannot follow. On a simulated field with 22 times the storage (time constants near 440
days) and 100 monthly periods, the profile limits contained the truth for 65.5 % of all pairs, and for 59.7 % of those that would have
been given a value. So when
the upper limit of a time constant is over 3 periods, the limits of that producer are 0 and 1.

The value is still given, marked `slow_response`: an estimate the data do not bound. On a simulated
homogeneous field with 2 % noise it was more than 0.1 from the truth in 12.1 % of cases at 5 times
the reference storage with 36 months, and in up to 41 % in slower fields; on a field with two
high-permeability streaks, 20 % to 40 % at 5 times, on a handful of values. It suggests where to look and is not a basis for
changing an injection rate. The function does not rank or add connectivities.

### When no value is given

`connectivity` is None, with `reasons`, in the cases below, except that `slow_response` on its own
keeps the value. The thresholds are Wellkit's, except the 4 periods per parameter.

| Reason | Condition |
| --- | --- |
| `injector_not_varying` | standard deviation of the injection rate at most 0.01 of its mean |
| `injectors_move_together` | variance inflation factor above 10 among the lagged injection rates |
| `too_few_periods` | fewer than 4 observed periods per parameter, injectors + 1 (Eq. 28) |
| `short_history` | fitted history shorter than 3 time constants |
| `slow_response` | upper 95 % limit of the time constant over 3 median periods; the value is kept, the limits are 0 and 1 |
| `wide_interval` | 95 % limits more than 0.3 apart |

### Held-out periods

The model is run with the injection of the held-out periods. It is compared with repeating the last
measured fitted rate, and with sharing each injector among producers by inverse distance, scaled by
one factor per producer fitted on the fitted periods. The last-rate forecast does not see the held-out
injection, so the comparison favours the other two. A forecast needs an injection plan.

## Outputs

`ConnectivityFit(pairs, producers, holdout, fitted_periods, diagnostics)`. `diagnostics` always holds
`bottomhole_pressure_not_checked`: constant bottomhole pressures are assumed and cannot be checked. Pairs are ordered by producer, then
injector. Each pair has `connectivity` or None, `lower`, `upper` and `reasons`. Each producer has its
time constant with limits in days, the fitted starting rate, the root mean square error and the fitted
rates of every fitted period. `holdout` is None without held-out periods; its
`distance_rmse_rm3_per_day` is None when any well lacks coordinates, and then `distance_reason`
is `missing_coordinates`.

Distances under 1 m count as 1 m in the comparison by distance.

The result does not say where the injected water flows, how much oil it moves or when it breaks
through. It assumes constant bottomhole pressures, no aquifer and no unlisted well.

## Rejections

All are `WellkitError` with a code, a field and, where a number is at fault, its value and limit:
`invalid_period`, `history_limit`, `invalid_well`, `duplicate_well`, `invalid_rate`,
`invalid_coordinate`, `length_mismatch`, `injection_gap`, `converted_well`, `producer_shut_in`,
`producer_history_incomplete`, `invalid_holdout`, `fit_failed`.

## Cases and acceptance

[Cases](../specs/cases/connectivity-crm.json) holds:

- An exact case of two injectors and one producer. Its rates come from the closed form above in
  `Decimal` arithmetic, not from the code under test.
- The connectivity tables (and streak time constants) of two published synthetic cases, a 5 injector and 4
  producer field, homogeneous and with two high-permeability streaks.
- Rejections.

No open source was found that prints both the rate history and the fitted answer. The published
report prints well positions, permeabilities, compressibilities and answers, and only plots its
injection rates. So
Wellkit's own finite-difference reservoir
([connectivity_reservoir.py](../evaluation/connectivity_reservoir.py)) and its own injection rates
are compared with the published connectivities. The homogeneous case is reproduced. The streak case
is matched only approximately. The report's text gives 40 ft cells and 800 ft between the
nearest wells, but its figure has them 10 cells apart; the 800 ft is kept. Porosity, viscosity and
saturations are not printed. Storage is therefore a tuning number: it was set so that fitted time
constants match the printed streak ones, and is several times the printed compressibilities. The
printed connectivities were not used to choose it. The homogeneous table was fitted with one time
constant per pair, the streak table with one per producer. Differences are over every pair,
including those the function withholds.

| Comparison | Largest difference | Mean difference |
| --- | --- | --- |
| Homogeneous: steady state of the simulator against the printed table | 0.0009 | - |
| Homogeneous: fit against the printed table, 3 injection histories | 0.0102 | 0.0041 |
| Streaks: steady state of the simulator against the printed table | 0.2174 | - |
| Streaks: fit against the printed table, 3 injection histories | 0.147 | 0.0494 |

The printed tables came from another simulator with five layers and other rates, so the tests hold the
homogeneous fit to 0.02, and the streak fit to a mean of 0.06 with the same strongest producer for
injectors I01, I03, I04 and I05.

[evaluate_connectivity.py](../evaluation/evaluate_connectivity.py) measures the limits against the
steady-state connectivities of the simulator, never against a capacitance-resistance model. The
[guide](connectivity.md) gives the results.

## Sources and decisions

- R. W. Holanda, E. Gildin, J. L. Jensen, L. W. Lake and C. S. Kabir, "A State-of-the-Art
  Literature Review on Capacitance Resistance Models for Reservoir Characterization and Performance
  Forecasting", Energies 11 (2018) 3368, [doi:10.3390/en11123368](https://doi.org/10.3390/en11123368):
  Eqs. 3, 5, 7, 19, 23, 26 and 28.
- F.-G. Wieland, A. L. Hauber, M. Rosenblatt, C. Tönsing and J. Timmer, "On structural and practical
  identifiability", [arXiv:2102.05100](https://arxiv.org/abs/2102.05100): Eq. 7.
- US DOE report [OSTI 891069](https://www.osti.gov/servlets/purl/891069), "Interwell Connectivity
  and Diagnosis Using Correlation of Production and Injection Rate Data in Hydrocarbon Production":
  chapter 1, Tables 1 and 2 (homogeneous); chapter 2, Tables 1 and 2 and Figure 1 (streaks).
- Not opened: the primary SPE papers (paywalled) and the University of Texas and Texas Tech theses
  (their repositories refused automated access).
- Producer-based rather than pair-based: it has one time constant per producer instead of one per
  pair, and it is the form of the published streak table.
- No bottomhole pressure input: no open worked case with that term was found.
