# Gas in place from p/z

## Status and scope

`reservoir.gas_material_balance` is experimental. It estimates the gas originally in place, G,
of a volumetric reservoir of dry gas from average reservoir pressures, Z and cumulative
production, with limits from the errors you declare, and says when the points cannot tell such
a reservoir from another. `oil_material_balance` has no gas reservoir.

The line is an exact method with a printed case. The rules that decide what it proves are
Wellkit's own and have been tried on simulations only, so the
[stability policy](../docs/stability.md#promotion-to-stable) keeps it experimental. Histories
of fields whose gas in place was later known would promote it. `wellkit.call` does not offer it.

**Missing, for lack of a readable worked case:** G with water influx, and G of an abnormally
pressured reservoir. The published cases that were read print neither the pressures nor the
compressibilities behind their answers. Out of scope: condensate and wet gas, several tanks in
communication, adsorbed gas, and forecasts.

## Inputs

All inputs are SI. No argument has a default.

| Field of `GasMaterialBalancePoint` | Unit | Domain |
| --- | --- | --- |
| `time_s` | s since the initial state | first 0, increasing |
| `pressure_pa` | Pa, absolute, **average of the reservoir** at its datum | above 0 |
| `z_factor` | dimensionless, at that pressure and reservoir temperature | above 0 |
| `cumulative_gas_m3` | m³ at standard conditions, produced minus injected | first 0, not falling |

A flowing pressure, a wellhead pressure or a shut-in too short is not the average reservoir
pressure. The function cannot detect it.

| Argument | Meaning, as a standard deviation |
| --- | --- |
| `pressure_error_pa` | of each average pressure after the first, above 0 |
| `initial_pressure_error_pa` | of the initial pressure, at least 0 |
| `production_relative_error` | of one factor common to all the volumes, at least 0 |
| `z_relative_error` | of Z relative to the initial Z, common to all later points, at least 0 |

A constant relative error of every Z cancels. What moves G is the error of Z at low pressure
against Z at the initial one, and it matters most with little depletion: 1 % of it at 10 % of
depletion moves G by about 10 %.

## Rules

With r = (p/z)/(pᵢ/zᵢ), a volumetric reservoir gives 1 − r = Gp/G. A reservoir volume of water
influx or of rock and water expansion, W, as a fraction of the initial gas volume, gives
Gp/G = 1 − r (1 − W).

**The line** goes through the initial point. 1 − r is fitted by least squares on Gp, so the
errors of pressure stay in the fitted variable. The opposite regression, Gp on 1 − r, gave G
8 % too low on the median at 5 % of depletion with pressure errors of 1 % in a trial, and the
form used gave less than 1 %.

**Limits.** They cover the declared errors and no other. The covariance joins the error of each pressure, with Z along its local slope, and
the three shared errors. The limits of 1/G are 1.96 standard deviations, and those of G their
inverses. The declared errors are taken as known, so two points are enough for limits. If the
scatter refutes them at 1 % (χ²), Student's t and the Birge ratio widen the limits.

**Lower limit when a drive is missing**, `lowest_gas_in_place_m3`. It is the smallest G for
which the points still fit with any non-negative mix of the aquifers of
[oil in place](oil-material-balance.md). An aquifer in equilibrium has the same shape as rock
and water with a constant compressibility, so the search covers abnormal pressure of that
kind. It is None when G could be as low as the gas produced, and with one point after the first.

**No number** (`"not_determined"`) when any of these holds:

| Reason | Condition |
| --- | --- |
| `small_pressure_drop` | p/z fell less than 5 times the combined error of two values of it |
| `wide_interval` | the upper limit is over half of G above it |
| `unphysical_estimate` | p/z does not fall, or G is not above the gas produced |
| `residual_trend` | a term in Gp² is significant at 1 %, or at 10 % when the scatter also exceeds the declared errors at 1 % |

**A number with a condition** (`"conditional"`):

| Reason | Condition |
| --- | --- |
| `missing_drive_not_excluded` | G is over 1.25 times the lower limit, or there is none |
| `too_few_points` | fewer than four points after the initial one |
| `residual_trend` | the term is significant at 10 % only |

`scatter_above_errors` goes with any status when χ² exceeds the declared errors at 1 %. The
limits of these rules are those of `oil_material_balance`.

**Always**, whatever the status, `diagnostics` holds `pressures_not_verified_as_reservoir_average`.
The function takes the pressures as averages of the reservoir and nothing in the points can
confirm it. When the shortfall of short shut-ins grows with the gas produced, the points stay on a straight
line: if every fall of p/z reads half as much again as the true one, G is 33 % low, without any reason.

Without refusals or conditions the status is `"consistent_with_volumetric"`. It claims no more
than its name: a drive that was left out could lower G by a fifth at most, if the pressures are right.

## Outputs

`GasMaterialBalance` has `status`, `reasons`, `diagnostics`, G, its limits for a volumetric reservoir, the
lower limit when a drive is missing, the probabilities of the two tests, and one
`GasMaterialBalanceRow` per point with p/z, the line and the residual. The estimates and the
line are None with `"not_determined"`. A probability is None where too few points are left to
test: two after the first for the scatter, three for the trend.

## Rejections

`invalid_observation`, `invalid_time`, `insufficient_observations` (fewer than two points),
`history_limit` (over 1024), `invalid_error`, and `model_range` when the balance leaves
floating-point range. Each names the `field`.

## Cases and acceptance

[Published cases](cases/gas-material-balance.json), run by `tests/test_gas_material_balance.py`
through the public API.

**Bell Gas Field**, volumetric (Craft and Hawkins, example 1.6): 3250 psia and Z 0.910 at the
start, 2864 psia and 0.888 after 1.00 × 10⁹ SCF, 213 °F. The book prints a pore volume of 56.17
MM cu ft. The G here, 10.316 × 10⁹ SCF at 15.025 psia and 60 °F, fills the same volume to
the last printed digit. With 10 psi and 1 % of production, the limits are 9.63 to 11.11.
With one point it is conditional. No volumetric case with several points and a
printed answer was found, so several points are checked on exact and simulated histories only.

**Offshore Louisiana**, abnormally pressured (Ramagost and Farshad, data as printed in a Texas A&M
exercise). Published G: 470, 497.5 and 441.6 Bscf, from methods that include the
expansion. The exercise prints p/z only, without p, z or dates. The case therefore uses p/z as
the pressure with Z = 1, and the order of the points as time, so the 50 psi of error is
an error of p/z:

| Points after the first | Gas produced, Bscf | G, Bscf | Limits | Status |
| --- | --- | --- | --- | --- |
| 3 | 53.6 | 571 | 474 to 718 | conditional |
| 5 | 101.4 | 619 | 557 to 696 | conditional |
| 8 | 160.6 | 631 | 592 to 676 | conditional |
| 10 | 197.7 | 618 | 588 to 652 | conditional |
| 11 | 215.7 | none | | not determined, trend |
| 13 | 245.9 | none | | not determined, trend |

A third of the gas had been produced, on a line with R² of 0.998, and G was still 34 %
above 470. No lower limit was given at any stage. This is the case for which the condition exists.

**Simulated histories** come from `evaluation/evaluate_gas_material_balance.py`, a model that
shares no code with the function. 2000 histories per case, 1 to 20 points after the first, 5 to
70 % of the gas produced, pressure errors of 10 to 50 psi, 1 % in production and 0.5 % in Z,
with a seed not used to choose anything:

| True reservoir | Consistent | Conditional | No number | Error of G, 5th, 50th, 95th percentile | Limits hold G |
| --- | --- | --- | --- | --- | --- |
| Volumetric | 9.6 % | 87.7 % | 2.8 % | −6, 0, +6 % | 95.0 % |
| Lagging aquifer | 0.8 % | 69.6 % | 29.6 % | +6, +39, +250 % | 4.8 % |
| Infinite linear aquifer | 0.0 % | 78.5 % | 21.6 % | +12, +52, +107 % | 1.8 % |
| Rock and water, constant compressibility | 0.6 % | 47.5 % | 51.9 % | +3, +17, +42 % | 15.8 % |
| Rock and water, fading compressibility | 3.4 % | 48.8 % | 47.9 % | 0, +7, +32 % | 43.1 % |
| Volumetric, short shut-ins | 7.0 % | 85.8 % | 7.1 % | −24, −8, −2 % | 19.4 % |

In these 12 000 histories no `"consistent_with_volumetric"` answer was over 25 % wrong, and no lower limit was
above the true G. The short shut-ins drawn miss by 1 to 4 % of the initial pressure, and larger ones
do go over 25 %. **`"consistent_with_volumetric"` does not mean that the limits hold G.** Of its 427 answers, G was
outside `gas_in_place_interval_m3` in 180: 10 of 191 in volumetric reservoirs, 14 of 16 with
a lagging aquifer, 10 of 12 and 21 of 67 with rock and water, and 125 of 141 with short shut-ins.
The price is that a right answer is seldom more than conditional.

**A straight line is not proof.** The ordinary line, without any rule, on the same histories
with three points or more after the first. Share of lines with R² of 0.99 or more, and the median
and 95th percentile error of their G:

| True reservoir | 5 to 15 % produced | 15 to 30 % | 30 to 50 % | 50 to 70 % |
| --- | --- | --- | --- | --- |
| Lagging aquifer, 3 to 6 points | 22 %: +38, +143 % | 54 %: +43, +206 % | 84 %: +39, +185 % | 89 %: +38, +227 % |
| Lagging aquifer, 7 to 20 points | 6 %: +19, +144 % | 35 %: +31, +110 % | 74 %: +36, +225 % | 86 %: +33, +188 % |
| Linear aquifer, 3 to 6 points | 20 %: +51, +125 % | 50 %: +61, +119 % | 91 %: +63, +105 % | 100 %: +42, +84 % |
| Linear aquifer, 7 to 20 points | 6 %: +40, +99 % | 42 %: +49, +115 % | 80 %: +52, +107 % | 99 %: +41, +87 % |
| Rock and water, constant, 3 to 6 points | 86 %: +25, +44 % | 100 %: +22, +35 % | 100 %: +14, +25 % | 100 %: +9, +16 % |
| Rock and water, constant, 7 to 20 points | 69 %: +23, +40 % | 100 %: +19, +34 % | 100 %: +14, +26 % | 100 %: +8, +17 % |
| Volumetric, 3 to 6 points | 56 %: −1, +3 % | 97 %: 0, +5 % | 100 %: 0, +3 % | 100 %: 0, +2 % |

Once 30 % of the gas is out, at least 74 % of the lines with an aquifer are straight, and their G is
typically one to two thirds too high. More points lower that share only early on. The shares depend on the aquifers and compressibilities drawn, which are
written in the script, and are not a frequency of real fields.

**pyResToolbox 3.10.3**, in its own environment: `gas_matbal` fits a line with a free
intercept (with 6 points of Offshore Louisiana it leaves out the initial one), gives no limits and no verdict, and returns R², a curvature and a Cole plot to judge
by eye. It gives the same 10.316 for Bell. For Offshore Louisiana it gives 652 Bscf with 9
points in all and 583 with 14, 24 % above 470, where this function gives no number. It
accepts a known influx, which this function does not.

## Limits

- G is the gas in pressure communication with the wells, not the recoverable gas.
- Influx and rock and water expansion make G too high. Short shut-ins make it too low, and
  neither the status nor `lowest_gas_in_place_m3` covers that. `diagnostics` says so on every result.
- A compressibility that fades as pressure falls is not among the shapes of the search.
- Produced water, condensate and gas dissolved in water are not in the balance.

## Sources and decisions

Read:

- B. C. Craft and M. F. Hawkins, example 1.6 and figure 1.9, as pages in an open
  [case file of the State of New Mexico](https://ocdimage.emnrd.nm.gov/Imaging/FileStore/SantaFeAdmin/CF/ADA-03-00398%20Case%20Files/ADA-03-00398%2010001-20000/12017_13805.pdf).
- T. A. Blasingame, Petroleum Engineering 324, Texas A&M University,
  [exercise 7](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_09A/P324_09A_Exercises/P324_09A_ExPr_07_%5BGas_MBE%5D.pdf):
  the data of Offshore Louisiana, without an answer.
- F. E. Gonzalez, thesis, Texas A&M University (2003),
  [Table D.1](https://oaktrust.library.tamu.edu/bitstream/1969.1/1631/1/etd-tamu-2003C-PETE-Gonzalez-1.pdf):
  the three published G of that reservoir.
- M. J. Fetkovich, D. E. Reese and C. H. Whitson, *Application of a General Material Balance for
  High-Pressure Gas Reservoirs*, and its discussion by Walsh: the equation with rock and water
  expansion. Its cases are plots, without a table of pressures and production.

Not read: Ramagost and Farshad (1981), behind a paywall. A worked exam solution that states it was
drafted by a language model was found and not used.

Decisions of this project: the direction of the regression, the shared error of Z, the lower limit
for missing drives, the reasons and their limits.
