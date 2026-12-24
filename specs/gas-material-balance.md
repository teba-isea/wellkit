# Gas in place from p/z

## Status and scope

`reservoir.gas_material_balance` is stable in Python and in `wellkit.call`. It estimates the gas
originally in place, G, of a volumetric reservoir of dry gas from average reservoir pressures, Z
and cumulative production. It returns the line, its 95 % limits from the errors you declare
and its fit statistics. `oil_material_balance` has no gas reservoir.

The line is an exact method with a printed case. **The function does not judge the line.** Whether
the reservoir is volumetric is for the reader to settle, with a volumetric estimate.

**Missing, for lack of a readable worked case:** G with water influx, and G of an abnormally
pressured reservoir. The published cases that were read print neither the pressures nor the
compressibilities behind their answers. Out of scope: condensate and wet gas, several tanks in
communication, adsorbed gas, and forecasts.

## Inputs

All inputs are SI. No argument has a default.

| Field of `GasMaterialBalancePoint` | Unit | Domain |
| --- | --- | --- |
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
inverses. The declared errors are taken as known, so two points are enough for limits. When the
χ² per degree of freedom is above 1, its square root widens the limits (Birge ratio). The upper
limit is None when the lower limit of 1/G is not above 0. The own error of a point is taken as at least a
tenth of the root mean square of all of them.

**Fit statistics.**

| Field | Definition |
| --- | --- |
| `degrees_of_freedom` | points after the first, minus 1 |
| `r_squared` | 1 − Σ residual² / Σ (fall of p/z)², because the line is fixed at the initial point. It is the definition of the NIST data sets below, not that of a line with a free intercept |
| `error_probability` | probability that χ² is this large when the declared errors are right. None with one point after the first |
| `trend_probability` | two-sided probability of an added term in Gp², by Student's t on the drop of χ², with the scatter above the declared errors allowed for. None with fewer than three points after the first |

No limit on any of these numbers is applied.

## Outputs

`GasMaterialBalance` has G, its limits, the four statistics, `diagnostics`, and one
`GasMaterialBalanceRow` per point with p/z, the line and the residual.

| Code in `diagnostics` | When |
| --- | --- |
| `undeclared_drives_not_excluded` | always. Influx, or rock and water expansion, can leave a straight line whose G is too high |
| `pressures_not_verified_as_reservoir_average` | always. When the shortfall of short shut-ins grows with the gas produced, the points stay on a straight line: if every fall of p/z reads half as much again as the true one, G is 33 % low |
| `unphysical_estimate` | G is not above the gas produced |

## Rejections

`invalid_observation`, `insufficient_observations` (fewer than two points),
`history_limit` (over 1024), `invalid_error`, `no_depletion` when p/z does not fall along the line, and `model_range` when the balance leaves
floating-point range. Each names the `field`.

## Cases and acceptance

[Published cases](cases/gas-material-balance.json), run by `tests/test_gas_material_balance.py`
through the public API.

**Bell Gas Field**, volumetric (Craft and Hawkins, example 1.6): 3250 psia and Z 0.910 at the
start, 2864 psia and 0.888 after 1.00 × 10⁹ SCF, 213 °F. The book prints a pore volume of 56.17
MM cu ft. The G here, 10.316 × 10⁹ SCF at 15.025 psia and 60 °F, fills the same volume to
the last printed digit. With 10 psi and 1 % of production, the limits are 9.63 to 11.11.


**Several points.** No volumetric field with several printed points and a printed answer was found in a
source that could be opened. The fit is therefore checked on two sets of the NIST Statistical Reference Datasets,
NoInt1 and NoInt2: certified least squares of a line through a fixed point. The falls of p/z take the
values of y and the gas those of x. The slope, R² and the residual standard deviation agree with the certified
values to 11 digits.

**Offshore Louisiana**, abnormally pressured (Ramagost and Farshad, data as printed in a Texas A&M
exercise). Published G: 470, 497.5 and 441.6 Bscf, from methods that include the
expansion. The exercise prints p/z only, without p or z. The case therefore uses p/z as
the pressure with Z = 1, so the 50 psi of error is an error of p/z:

| Points after the first | Gas produced, Bscf | G, Bscf | 95 % limits | R² | Bend |
| --- | --- | --- | --- | --- | --- |
| 3 | 53.6 | 571 | 468 to 733 | 0.9859 | 0.63 |
| 5 | 101.4 | 619 | 557 to 696 | 0.9952 | 0.51 |
| 8 | 160.6 | 631 | 592 to 676 | 0.9985 | 0.97 |
| 10 | 197.7 | 618 | 585 to 656 | 0.9987 | 0.06 |
| 11 | 215.7 | 611 | 575 to 651 | 0.9985 | 0.009 |
| 13 | 245.9 | 590 | 544 to 645 | 0.9971 | 0.00007 |

A third of the gas had been produced, on a line with R² of 0.9985 and no bend, and G was still 34 %
above 470, with limits that leave all three published answers out.

**Simulated histories** come from `evaluation/evaluate_gas_material_balance.py`, a model that
shares no code with the function. 2000 histories per case, 1 to 20 points after the first, 5 to
70 % of the gas produced, pressure errors of 10 to 50 psi, 1 % in production and 0.5 % in Z:

| True reservoir | Limits hold G | Error of G, 5th, 50th, 95th percentile | Bend below 0.05 | Limits miss G with R² ≥ 0.99 |
| --- | --- | --- | --- | --- |
| Volumetric | 96.5 % | −6, 0, +6 % | 1.9 % | 3.1 % |
| Lagging aquifer | 6.8 % | +7, +48, +271 % | 23.0 % | 76.8 % |
| Infinite linear aquifer | 3.8 % | +12, +55, +119 % | 20.0 % | 83.0 % |
| Rock and water, constant compressibility | 18.1 % | +4, +16, +39 % | 58.1 % | 80.3 % |
| Rock and water, fading compressibility | 51.3 % | +1, +8, +29 % | 55.8 % | 47.3 % |
| Volumetric, short shut-ins | 21.1 % | −25, −8, −3 % | 7.8 % | 71.8 % |

**A straight line is not proof.** With an aquifer, the limits missed the true G in more than nine of ten
histories, and four of five showed no bend. The shares depend on the aquifers and compressibilities
drawn, which are written in the script, and are not a frequency of real fields.

**pyResToolbox 3.10.3**, in its own environment: `gas_matbal` fits a line with a free
intercept (with 6 points of Offshore Louisiana it leaves out the initial one), gives no limits, and returns R², a curvature and a Cole plot to judge
by eye. It gives the same 10.316 for Bell. For Offshore Louisiana it gives 652 Bscf with 9
points in all and 583 with 14, 24 % above 470, against 590 here with the line held at the initial point. It
accepts a known influx, which this function does not.

## Limits

- G is the gas in pressure communication with the wells, not the recoverable gas.
- Influx and rock and water expansion make G too high. Short shut-ins make it too low. The limits
  cover neither, and `diagnostics` says so on every result.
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

- NIST/ITL, [Statistical Reference Datasets](https://www.itl.nist.gov/div898/strd/lls/lls.shtml), linear
  regression, NoInt1 and NoInt2.

Not read: Ramagost and Farshad (1981), behind a paywall. A worked exam solution that states it was
drafted by a language model was found and not used.

Decisions of this project: the direction of the regression, the shared error of Z, and the codes of
`diagnostics`.
