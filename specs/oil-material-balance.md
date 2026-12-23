# Oil in place from the straight-line material balance

## Status and scope

`reservoir.oil_material_balance` is experimental. It estimates the oil originally in
place, N, and the share of each drive from cumulative volumes, average reservoir
pressures and fluid properties. It covers oil with dissolved gas, a gas cap, rock and
connate water expansion, water influx, and injection of water or gas.

The equation is an exact method with published solved cases. The rules that decide when
to give no number are Wellkit's own. The
[stability policy](../docs/stability.md#promotion-to-stable) asks field data for such
rules, so the function is not stable and `wellkit.call` does not offer it.

Out of scope: volatile oil and gas condensate, gas p/z, the search for aquifer
parameters, finite aquifers, several tanks in communication, and forecasts.

## Inputs

All inputs are SI. No argument has a default.

| Field of `MaterialBalancePoint` | Unit | Domain |
| --- | --- | --- |
| `time_s` | s since the initial state | first 0, increasing |
| `pressure_pa` | Pa, absolute, average of the reservoir | above 0 |
| `cumulative_oil_m3` | m³ at standard conditions | first 0, not falling |
| `cumulative_net_gas_m3` | m³ at standard conditions, produced minus injected | first 0, any sign |
| `cumulative_net_water_m3` | m³ at standard conditions, produced minus injected | first 0, any sign |
| `oil_volume_factor_m3_m3` | reservoir m³ per standard m³, equal to RB/STB | above 0 |
| `solution_gas_ratio_m3_m3` | m³/m³, scf/STB times 0.178108 | at least 0 |
| `gas_volume_factor_m3_m3` | reservoir m³ per standard m³, equal to rcf/scf, RB/scf times 5.614583 | above 0 |

The three gas fields can be None in every point. That states that all the gas stayed
dissolved, and it needs `gas_cap_ratio=0`.

| Argument | Unit | Meaning |
| --- | --- | --- |
| `water_volume_factor_m3_m3` | m³/m³ | Bw, one value for produced and injected water |
| `connate_water_saturation` | fraction | Swi, at least 0 and below 1 |
| `water_compressibility_per_pa`, `rock_compressibility_per_pa` | 1/Pa | cw and cf, at least 0 |
| `gas_cap_ratio` | m³/m³ | m, reservoir volume of gas cap over oil at the start. None fits it |
| `influx` | record or None | `KnownInflux` in reservoir m³, or `ScaledInflux` with a fitted multiplier. None states no aquifer |
| `pressure_error_pa` | Pa | standard deviation of each average pressure after the first, above 0 |
| `initial_pressure_error_pa` | Pa | standard deviation of the initial pressure, at least 0 |
| `production_relative_error` | fraction | standard deviation of one factor common to all the volumes, at least 0 |

Fluid properties can come from the laboratory or from `wellkit.fluids`. Published cases
often print the total factor Bt = Bo + (Rsi − Rs) Bg. Pass it as the oil volume factor
and hold the solution gas ratio at Rsi: both forms give the same terms.

## Rules

With subscript i for the initial point, and Δp the drop from it:

- F = Np (Bo − Rs Bg) + Gp Bg + Wp Bw, with Gp and Wp net of injection.
- Eo = Bo − Boi + (Rsi − Rs) Bg.
- Eg = Boi (Bg/Bgi − 1).
- Efw = Boi (cw Swi + cf) Δp/(1 − Swi).
- F = N [Eo + m Eg + (1 + m) Efw] + We.

F − We is fitted by ordinary least squares on the free columns, without an intercept.
The columns are N, N m when m is free, and the influx multiplier. This is Eq. 3c of
Havlena and Odeh multiplied by its denominator. It gives the late points, with more
expansion, more weight than the plot of ratios does.

**Intervals.** The covariance of F − We joins four errors. The pressure of each point
moves its fluid properties along their local slope, taken between its neighbours in
pressure. The initial pressure, the common production factor and the relative error of a
known influx move all the points together. The covariance passes through the least-squares
solution. When the generalized χ² per degree of freedom is above 1, it multiplies the
covariance (Birge ratio). Limits use Student's t at 95 %.

**Lower limit of N.** Any drive left out makes N too high, so the lower limit also allows for
drives nobody declared. It is the smallest N for which the balance still fits with any
non-negative mix of these added to the declared drives:

- Aquifers that see the reservoir pressure. After a step of pressure, an aquifer gives
  1 − exp(−t/τ) of its final influx. The values of τ are 0 (equilibrium), 17 from a
  thousandth to ten times the length of the history, and infinity (steady flow). The step
  response of any aquifer that obeys linear diffusion, whether linear, radial, infinite or
  closed, is a non-negative mix of such terms, so the search does not depend on a list of shapes.
- A gas cap, when the points have gas properties.

A fit is accepted while its generalized χ² exceeds that of the best mix by at most t² times
the scatter, or t² when the scatter is within the declared errors. The limit is also never
above the ordinary one. When N could be as low as the oil produced, the lower limit is None.

The upper limit and the limits of m and the multiplier take the declared drives as right.
The upper limit is as far above N as the ordinary lower limit is below it, so 2N minus the
upper limit is the lower limit for a reader who can exclude other drives.

**Points.** The fit needs the initial point and three more points than unknowns after it.

**No number** (`status` `"not_determined"`) when any of these holds:

| Reason | Condition |
| --- | --- |
| `small_pressure_drop` | the largest Δp is below 5 times the combined error of two pressures |
| `wide_interval` | the upper 95 % limit is over half of N above it |
| `inseparable_terms` | the same, and N is correlated above 0.9 with m or the multiplier; or the columns are dependent |
| `unphysical_estimate` | N is not above the oil produced, or m or the multiplier is negative |
| `residual_trend` | an added term, expansion times Np, is significant at 1 %, or at 10 % when the scatter also exceeds the declared errors at 1 % |

The added term is the slope of the plot of F/E against Np that Campbell proposed.

**A number with a condition** (`"conditional"`) when any of these holds:

| Reason | Condition |
| --- | --- |
| `missing_drive_not_excluded` | N is over 1.25 times its lower limit, or there is no lower limit |
| `residual_trend` | the added term is significant at 10 % only |

The first rule is measured from the lower limit, not from N, because N is what a missing
drive inflates.

`scatter_above_errors` accompanies any status when χ² exceeds the declared errors at 1 %.
The intervals are then already widened.

## Outputs

`OilMaterialBalance` has `status`, `reasons`, the three estimates with their intervals, the
probabilities of the two residual tests, and one `MaterialBalanceRow` per point after the
first. A given `gas_cap_ratio` is returned without an interval. With `"not_determined"` the
estimates, residuals and shares are None. The terms F, Eo, Eg and Efw are always there to plot.

Shares are the parts of F that each drive explains. They do not add to 1 where a residual
remains, and are None where F is not positive.

## Limits

- **Undeclared drives.** Pressures and production can seldom exclude an aquifer, so almost
  every answer is `"conditional"`. Its number can be far too high: see the cases below.
- **The form of the influx.** N and its upper limit take the shape as right. The lower limit
  allows for more influx than declared, not for less. In the Guico case two aquifers other
  than the accepted one are refused by their trend, but a milder mismatch can pass as conditional.
- **Properties.** Errors in Bo, Rs, Bg, cf, cw, Swi and a given m are not in the intervals.
  Above the bubble point N is inversely proportional to the total compressibility, so an
  error in cf passes almost whole to N.
- **Pressure.** One average pressure describes the reservoir. Compartments and large
  gradients break that.
- N is the oil in pressure communication with the wells. It is not the recoverable oil.

## Rejections

`invalid_observation` (a point or a field of it), `invalid_time`, `insufficient_observations`,
`history_limit` (over 1024 points), `invalid_gas_cap`, `invalid_rock_water`,
`invalid_influx`, `invalid_error`, and `model_range` when the balance leaves floating-point
range. Each names the `field`.

## Cases and acceptance

[Published cases](cases/oil-material-balance.json), run by `tests/test_oil_material_balance.py`
through the public API with pressure errors of 10 psi and a production error of 1 %.
Values are in million STB. The limits are those with the declared drives taken as right. None of
the three cases sets a lower limit once a missing drive is allowed.

| Case | Paper | Wellkit | Limits, declared drives only | Status |
| --- | --- | --- | --- | --- |
| Virginia Hills, Main Zone (Table 3) | 270.6 | 269.9 | 249.8 to 290.0 | conditional |
| Virginia Hills, Hope Creek (Table 4) | 72.6 | 71.3 | 67.0 to 75.6 | conditional |
| Guico, D4 sand (Tables 1 and 2) | about 27 | 29.9 | 24.0 to 35.8 | conditional |

**Virginia Hills** is undersaturated, without influx. F agrees with the printed column, and
so does the expansion within 0.2 % or one unit of its last figure, when Bo follows from
the printed oil compressibility. The paper drew its lines, and Wellkit fits them. The
printed Bo has four decimals and grows less than that compressibility says: with it, N is
282.7 and 72.1. One printed
expansion, 37771 at 3470 psig, has a figure too many. With errors of 5 psi, Hope Creek is
refused, because F/E climbs from 57 to 72 as it is produced. The rows of the paper before any
drop are left out, and the volumes keep their origin. Counting the volumes from the last of
those rows would lower Hope Creek by 1.4 %.

**Guico** has a gas cap of m = 0.0731, water influx and water injection. The influx sums
of Table 2 are supplied and their multiplier is fitted.

- The answer of the paper is the intercept of a drawn line, and it says that no statistical
  criterion was applied to this case. It lies inside the interval.
- Two rows of Table 1 do not give the F of Table 2. In each, exchanging two digits gives it:
  Wp 0.103 for 0.013 on 4-30-48, and Np 14.018 for 14.081 on 11-30-52. This reading is
  Wellkit's. Without it N is 29.6.
- The paper compares three aquifers and accepts one, because the plots of the other two bend.
  `oil_material_balance` refuses those two with `residual_trend`.
- Without influx, or with m and the influx both free, it gives no number.
- `aquifer_influx` reproduces the printed sums for a radius ratio of 75 within 0.5 %, with
  t in days. The row of 4-30-48 is the exception: its sum is that of 30 November 1948. The
  sums for a ratio of 15 need a finite aquifer, so they are used as printed.

**Exact histories** made from the balance return N, m and the multiplier within 1e-5.

**Synthetic histories with errors** come from `evaluation/evaluate_oil_material_balance.py`.
Production follows the true pressures. The fit sees pressures with error, and properties at
those pressures. Each row has 1000 random histories of 6 to 20 points. They were run once, with
a seed not used to choose the rules. "Declared" rows give an influx with a fitted multiplier, and
the others declare oil and dissolved gas only.

| True drives | Estimated | Conditional | No number | No lower limit |
| --- | --- | --- | --- | --- |
| Oil and dissolved gas only | 0.9 % | 98.8 % | 0.3 % | 93.5 % |
| Aquifer in equilibrium | 0.0 % | 57.1 % | 42.9 % | 57.1 % |
| Aquifer in steady flow | 0.0 % | 8.2 % | 91.8 % | 8.0 % |
| Infinite linear aquifer | 0.0 % | 33.3 % | 66.7 % | 33.3 % |
| Infinite radial aquifer | 0.0 % | 18.9 % | 81.1 % | 18.0 % |
| Closed linear aquifer | 0.0 % | 35.5 % | 64.5 % | 35.5 % |
| Gas cap | 0.0 % | 40.3 % | 59.7 % | 40.3 % |
| Radial aquifer and gas cap | 0.0 % | 34.2 % | 65.8 % | 34.2 % |
| Radial, declared right | 0.0 % | 81.7 % | 18.3 % | 80.8 % |
| Radial, declared with 10 times the permeability | 0.1 % | 78.1 % | 21.8 % | 77.0 % |
| Radial, declared as steady flow | 0.0 % | 60.4 % | 39.6 % | 60.1 % |

In these 11 000 histories no `"estimated"` answer was over 25 % wrong, and no lower limit was
above the true N.

With the right drives declared, in 200 histories per case, the limits held the true N in 98 % to
100 % of the answers. The exception is a pressure drop of only 0.3 MPa: 70 % of those
histories get no number, and the upper limit was below N in 8 % of the rest. Most of these
answers have no lower limit, so this mainly tests the upper one.

A conditional number can be far too high when a drive is missing. In an undersaturated reservoir
with an ignored equilibrium aquifer, every history got an N about 50 % too high, and the
limits said so by having no lower one. Fitting m alone gave a number in 31 % of the histories,
always conditional, and fitting m with an influx multiplier gave none.

The cost is visible in the first row: almost every right answer comes as conditional. Trying one drive
at a time instead of a mix left about 13 % as estimated in trial histories, but with an aquifer
and a gas cap together its lower limit was above the true N in 27 % of the answers.

## Sources and decisions

- D. Havlena and A. S. Odeh (1964), *The Material Balance as an Equation of a Straight Line,
  Part II, Field Cases*, J. Pet. Tech., July, 815-822,
  [DOI](https://doi.org/10.2118/869-PA). Read in full, in an
  [archived copy](https://web.archive.org/web/2022/https://www.ipt.ntnu.no/~curtis/courses/Reservoir-Recovery/2018-TPG4150/Handouts/Material-Balance/Optional/1964-SPE869-Havlena-Odeh-MB.pdf)
  of a course page. Source of Eq. 3c and of the three cases.
- PetroWiki, *Material balance in waterdrive reservoirs*, archived text read, its table images
  not available. It describes the plot of Campbell and reports that estimates of N with
  unknown influx are very sensitive to pressure errors.
- Not read: Havlena and Odeh (1963), Part I; van Everdingen, Timmerman and McMahon (1953);
  Campbell; Dake; Craft and Hawkins. A lecture of Missouri S&T repeats the Virginia Hills
  data, so it is not another case.
- Decisions of this project: least squares on F, the propagation of declared errors, the
  reasons and their limits, and the search for the lower limit of N.
