# Oil in place from the straight-line material balance

## Status and scope

`reservoir.oil_material_balance` is stable in Python and in `wellkit.call`. It estimates the oil
originally in place, N, and the share of each drive from cumulative volumes, average reservoir
pressures and fluid properties. It covers oil with dissolved gas, a gas cap, rock and
connate water expansion, water influx, and injection of water or gas.

The equation is an exact method with published solved cases. The function returns the fitted
line, its 95 % limits and its fit statistics. **It does not judge the line.** Whether a drive is
missing is for the reader to settle, with a volumetric estimate and the geology.

Out of scope: volatile oil and gas condensate, gas p/z, the search for aquifer
parameters, finite aquifers, several tanks in communication, and forecasts.

## Inputs

All inputs are SI. No argument has a default.

| Field of `MaterialBalancePoint` | Unit | Domain |
| --- | --- | --- |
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
covariance (Birge ratio). Limits use Student's t at 95 %, and those of m a linear expansion of the
ratio of two coefficients. The own error of a point is taken as at least a tenth of the root mean
square of all of them, so that no point gets an infinite weight in the statistics.

**The limits take the declared drives as right.** They cover no missing drive.

**Points.** The fit needs the initial point and three more points than unknowns after it.

**Fit statistics.**

| Field | Definition |
| --- | --- |
| `degrees_of_freedom` | points after the first, minus unknowns |
| `r_squared` | 1 − Σ residual² / Σ (F − We)², because the line is fixed at the initial point |
| `error_probability` | probability that χ² is this large when the declared errors are right |
| `trend_probability` | two-sided probability of the added term expansion times Np, by Student's t on the drop of χ², with the scatter above the declared errors allowed for. None when the term is dependent on the others |

The added term is the slope of the plot of F/E against Np that Campbell proposed. No limit on
any of these numbers is applied.

## Outputs

`OilMaterialBalance` has the three estimates with their intervals, the four statistics,
`diagnostics` and one `MaterialBalanceRow` per point after the first, with F, Eo, Eg and Efw to
plot. A given `gas_cap_ratio` is returned without an interval.

| Code in `diagnostics` | When |
| --- | --- |
| `undeclared_drives_not_excluded` | always. The points cannot show that no drive is missing |
| `unphysical_estimate` | N is not above the oil produced, or a fitted m or multiplier is negative |

Shares are the parts of F that each drive explains. They do not add to 1 where a residual
remains, and are None where F is not positive.

## Limits

- **Undeclared drives.** An aquifer or a gas cap left out makes N too high, by two times or more in
  the simulations below, and the limits leave the true N out. R² does not show it, and the bend
  often does not. The result cannot tell, so `diagnostics` says so every time.
- **The form of the influx.** The limits take the shape as right.
- **m and the influx fitted together.** The points seldom separate them. With both free, N was
  negative in almost all the simulated histories that had both.
- **Properties.** Errors in Bo, Rs, Bg, cf, cw, Swi and a given m are not in the intervals.
  Above the bubble point N is inversely proportional to the total compressibility, so an
  error in cf passes almost whole to N.
- **Pressure.** One average pressure describes the reservoir. Compartments and large
  gradients break that.
- N is the oil in pressure communication with the wells. It is not the recoverable oil.

## Rejections

`invalid_observation` (a point or a field of it), `insufficient_observations`,
`history_limit` (over 1024 points), `invalid_gas_cap`, `invalid_rock_water`,
`invalid_influx`, `invalid_error`, `dependent_terms` when the points cannot tell the free terms
apart or nothing expands, and `model_range` when the balance leaves floating-point
range. Each names the `field`.

## Cases and acceptance

[Published cases](cases/oil-material-balance.json), run by `tests/test_oil_material_balance.py`
through the public API with pressure errors of 10 psi and a production error of 1 %.
Values are in million STB.

| Case | Paper | Wellkit | 95 % limits | R² | Scatter, bend |
| --- | --- | --- | --- | --- | --- |
| Virginia Hills, Main Zone (Table 3) | 270.6 | 269.9 | 249.8 to 290.0 | 0.9994 | 0.98, 0.80 |
| Virginia Hills, Hope Creek (Table 4) | 72.6 | 71.3 | 67.0 to 75.6 | 0.9990 | 0.68, 0.14 |
| Guico, D4 sand (Tables 1 and 2) | about 27 | 29.9 | 24.0 to 35.8 | 0.9999 | 0.0003, 0.60 |

**What agrees and what does not.** The terms agree with the printed columns to their rounding. N does
not have to: the paper read its answers from lines drawn by hand, and Wellkit fits them. The
tests therefore ask two things. N must equal the least squares worked out from the printed columns of F
and expansion within 0.5 %, and the printed answer must be inside the limits.

**Virginia Hills** is undersaturated, without influx. F agrees with the printed column, and
so does the expansion within 0.2 % or one unit of its last figure, when Bo follows from
the printed oil compressibility. The paper drew its lines, and Wellkit fits them. The
printed Bo has four decimals and grows less than that compressibility says: with it, N is
282.7 and 72.1. One printed
expansion, 37771 at 3470 psig, has a figure too many. With errors of 5 psi, the
scatter of Hope Creek has a probability of 0.002 and its bend of 0.05, because F/E climbs from 57 to 72
as it is produced. The rows of the paper before any
drop are left out, and the volumes keep their origin. Counting the volumes from the last of
those rows would lower Hope Creek by 1.4 %.

**Guico** has a gas cap of m = 0.0731, water influx and water injection. The influx sums
of Table 2 are supplied and their multiplier is fitted.

- The answer of the paper is the intercept of a drawn line, and it says that no statistical
  criterion was applied to this case. It lies inside the interval.
- Two rows of Table 1 do not give the F of Table 2. In each, exchanging two digits gives it:
  Wp 0.103 for 0.013 on 4-30-48, and Np 14.018 for 14.081 on 11-30-52. This reading is
  Wellkit's. Without it N is 29.6.
- The paper compares three aquifers and accepts one, because the plots of the other two bend. The
  bends of those two have probabilities of 1e-8 and 0.004, against 0.60 for the accepted one.
- Without influx N is 118 and the bend has a probability of 1e-8. With m and the influx both free N is
  negative.
- `aquifer_influx` reproduces the printed sums for a radius ratio of 75 within 0.5 %, with
  t in days. The row of 4-30-48 is the exception: its sum is that of 30 November 1948. The
  sums for a ratio of 15 need a finite aquifer, so they are used as printed.

**Exact histories** made from the balance return N, m and the multiplier within 1e-5.

**Synthetic histories with errors** come from `evaluation/evaluate_oil_material_balance.py`.
Production follows the true pressures. The fit sees pressures with error, and properties at
those pressures. Each row has 500 random histories of 6 to 20 points. "Declared" rows give an influx
with a fitted multiplier, and the others declare oil and dissolved gas only.

| True drives | Limits hold N | Error of N, 5th, 50th, 95th percentile | Bend below 0.05 | Limits miss N with R² ≥ 0.99 |
| --- | --- | --- | --- | --- |
| Oil and dissolved gas only | 98.0 % | −5, 0, +7 % | 1.8 % | 2.0 % |
| Aquifer in equilibrium | 0.6 % | +23, +121, +206 % | 46.6 % | 95.8 % |
| Aquifer in steady flow | 8.6 % | +23, +87, +164 % | 94.6 % | 55.8 % |
| Infinite linear aquifer | 0.8 % | +25, +102, +179 % | 70.6 % | 90.8 % |
| Infinite radial aquifer | 3.8 % | +21, +95, +175 % | 84.4 % | 74.8 % |
| Closed linear aquifer | 1.0 % | +25, +100, +188 % | 68.4 % | 92.2 % |
| Gas cap | 0.0 % | +99, +398, +743 % | 67.0 % | 99.2 % |
| Radial aquifer and gas cap | 0.0 % | +244, +854, +1848 % | 67.8 % | 91.8 % |
| Radial, declared right | 82.8 % | −30, +2, +27 % | 15.6 % | 17.2 % |
| Radial, declared with 10 times the permeability | 65.8 % | −11, +9, +42 % | 30.2 % | 34.2 % |
| Radial, declared as steady flow | 42.4 % | −3, +21, +76 % | 54.4 % | 57.6 % |

The sizes of the drives drawn are written in the script. They are not a frequency of real fields.

With the right drives declared, in 250 histories per case of 12 points and a drop of 8 MPa, the limits
held the true N in 96.8 % to 99.6 % of them. Two cases are different. A drop of only 0.3 MPa gives limits
46 % of N wide on each side, which held N in 97.2 %. With m and an influx multiplier both fitted, the
limits held N in 29 %, and 98.8 % of the results had `unphysical_estimate`. The influx in the random
"declared right" row is worked out from the few pressures seen, and that error is outside the limits.

**Other libraries.** pyResToolbox 3.10.3, in its own environment, fits the same line: 269.907 and 71.283 million
STB for the two zones of Virginia Hills, as here. It returns no limits, and neither does it say
that a drive could be missing. It can also fit cf, cw and Swi, which this function takes as given.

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
- Decisions of this project: least squares on F, the propagation of declared errors, and the
  two codes of `diagnostics`.

## Point by point, without errors (`oil_material_balance_by_point`)

For the hand calculation, when no uncertainties exist: at each point after the initial one N = (F - We) / [Eo + m Eg + (1 + m) Efw], with the terms above, m given and We given or zero. One point after the initial is enough. Nothing is fitted, `diagnostics` holds `no_range_given`, and a point without expansion is refused with `model_range`. The fitted function and its numbers are unchanged.
