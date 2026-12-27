# viscosity

## Status and scope

`wellkit.viscosity`, stable in Python and `wellkit.call`. It reads the dead viscosity of a crude at one temperature from viscosities measured at two or more others. It covers dead, water-free, Newtonian oil. Not covered: solution gas, emulsions, blends (see [diluent](diluent.md)), pressure, shear-dependent viscosity and any estimate without measurements.

## Inputs

| Field | Unit | Domain |
| --- | --- | --- |
| `ViscosityPoint.temperature_f` | degF | above -459.67 |
| `ViscosityPoint.viscosity_cp` | cP, dynamic | above 0; kinematic from 2 to 2e7 cSt |
| `ViscosityPoint.density_lbm_ft3` | lbm/ft3 at that temperature | 40 to 75 |
| `viscosity_at.temperature_f`, `density_lbm_ft3` | as above, at the target | as above |
| `viscosity_at.outside` | | `"refuse"` or `"extrapolate"`, no default |

At least 2 points, spanning at least 10 degF, with the kinematic viscosity falling as temperature rises (points at one temperature are not compared with each other).

## Rules

The line is Walther's with the constant 0.7:

    log10(log10(v + 0.7)) = A - B log10(T),   v = mu / rho in cSt, T in kelvin

with `rho` in g/cm3, 0.016018463 times lbm/ft3, and `T = (degF + 459.67) / 1.8`. `A` and `B` come from least squares of the left side on `log10(T)`, exact through two points. The residual of a point is 100 (line / measured - 1).

`viscosity_at` refits the points of the line and refuses a line whose `A` or `B` differ from that fit (relative 1e-9). The result is `mu = v rho` with the target density.

- From the lowest to the highest measured temperature it answers with either choice of `outside`.
- Beyond them, `"refuse"` raises `outside_measured_temperatures`. `"extrapolate"` answers only where an error was measured: at most 225 degF beyond the nearest point, on a line spanning at least 36 degF.
- The line is refused below 2 cSt and above 2e7 cSt.

Validation order: line, temperature, density, `outside`, position, measured error, range of the form.

## Outputs

`ViscosityLine`: `intercept` (A), `slope` (B), the points and `residuals_percent`. `ViscosityAtTemperature`: the viscosity in cP and cSt, `position` (`between`, `below`, `above`), `distance_beyond_f`, `measured_error` and `outside_evaluated`.

## Measured error

Published dead viscosities of 7 heavy oils and bitumens of 5 fields or reservoirs (7.2 to 10.4 degAPI, 68 to 347 degF, 9.9 to 674,000 cSt). Every pair of temperatures at least 20 degC apart predicts the others. Absolute error in percent; the predictions reuse the same oils and are not independent. The 95 % intervals resample whole oils.

| Predicted | Predictions | Median | 90 % within | Worst | 95 % of median | 95 % of the 90 % value |
| --- | --- | --- | --- | --- | --- | --- |
| Between the two | 288 | 2.3 | 7.3 | 17.4 | 1.1 to 4.6 | 5.4 to 11.9 |
| Colder, up to 45 degF | 128 | 4.7 | 13.0 | 41.0 | 2.4 to 7.2 | 8.4 to 33.0 |
| Colder, 45 to 90 degF | 73 | 13.3 | 32.1 | 51.6 | 7.8 to 16.2 | 18.0 to 48.7 |
| Colder, 90 to 225 degF | 31 | 37.0 | 63.1 | 73.5 | 20.6 to 51.3 | 47.4 to 70.9 |
| Hotter, up to 45 degF | 128 | 2.3 | 7.1 | 19.8 | 1.1 to 4.7 | 4.3 to 9.9 |
| Hotter, 45 to 90 degF | 73 | 6.2 | 12.7 | 35.3 | 3.8 to 8.0 | 7.7 to 14.8 |
| Hotter, 90 to 225 degF | 31 | 8.9 | 20.1 | 45.4 | 7.9 to 10.3 | 10.7 to 43.1 |

`measured_error` is the row of the prediction asked for. It describes these oils and is not a bound for yours. It does not include the error of your two measurements. `outside_evaluated` names what differs from the evaluated cases: `point_spread` (under 36 degF), `point_count` (more than 2), `residuals` (a point more than 20 % off the line), `temperature_f` (target outside 68 to 347 degF) and `kinematic_viscosity_cst` (outside 9.9 to 674,000).

The rival, a straight line of ln(v) against 1/T (Andrade) through the same pairs, has a median error of 22.6 % between them and 36.5 % beyond, and is worse in every row.

## Rejections

`invalid_points`, `too_few_points`, `invalid_temperature`, `invalid_viscosity`, `invalid_density`, `temperatures_too_close`, `viscosity_not_falling`, `outside_viscosity_form`, `invalid_line`, `inconsistent_line`, `unknown_outside_choice`, `outside_measured_temperatures`, `outside_measured_error`.

## Cases and acceptance

[`cases/viscosity.json`](cases/viscosity.json) holds two lines solved in the 2002 thesis (slope to 1e-8, intercept to 1e-8, ten viscosities each to 0.2 %), the published viscosities behind the table above and the table itself. The table was computed first by a separate script and then reproduced through the public API by [`evaluate_viscosity.py`](../evaluation/evaluate_viscosity.py). [`tests/test_viscosity.py`](../tests/test_viscosity.py) adds a line written by hand, a three-point least squares from the standard library and the rejections.

The thesis computes its table at the Fahrenheit column (its Celsius column is rounded), with a Celsius offset near 273.16, and prints as intercept the left side at 310.94 K.

## Sources and decisions

Opened:

- C. A. Sanchez Marin (2002), thesis, Central University of Venezuela, Table 2.1.2, [PDF](https://saber.ucv.ve/jspui/bitstream/10872/233/1/Tesis.pdf).
- Wikipedia, [Temperature dependence of viscosity](https://en.wikipedia.org/wiki/Temperature_dependence_of_viscosity): the Walther form and the constant 0.7 for lubricants specified at two temperatures.
- Technical Toolboxes, [ASTM D 341 viscosity-temperature relations](https://help.technicaltoolboxes.com/?p=13661): adds correction terms when data fall below 2.0 cSt. The 2 cSt limit here is read from that; no opened page states it as a range.
- The measured viscosities: H. R. Motahhari (2013) and F. Ramos-Pallares (2017), PhD theses, University of Calgary, and R. Coates, G. Pierce and H. Fung (2005), Alberta Research Council, as cited in [diluent](diluent.md) and the case file. The case rows were taken from the repository's earlier transcriptions.

Not opened: ASTM D341. Its own limits, including the upper one of 2e7 cSt used here, were not checked against the standard.

A density outside 40 to 75 lbm/ft3 cannot be a dead oil of this range and is refused with `invalid_density`; the message names the likely unit (g/cm3 or specific gravity, API gravity, kg/m3). An API gravity of 40 or more reads as a density and is not detected. The published oils have 55.8 to 63.2 lbm/ft3. A wrong value among 3 or more points is flagged, not refused: the published oils fitted on all their points stay under 13 %, and the 20 % limit is a choice.

Decisions of this contract: the 10 degF least spread; interpolation by default and extrapolation only on request with the measured error; no answer beyond the distances and spreads evaluated; the error stated by side because predicting colder is much worse than hotter. For the Coates bitumens the density was not transcribed, so their cP were used as cSt.
