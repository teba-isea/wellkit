# well-inflow

## Status and scope

Stable `wellkit.well`. It estimates the pressure at a true vertical depth of a pumping well from casing pressure and acoustic fluid levels, and from a dated test the inflow of the oil well. It does not size or diagnose a pump, compute tubing flow, choose fluid properties or interpret a transient test. Geometric productivity in SI stays in `wellkit.reservoir.productivity`; this contract calibrates an index from measured tests in field units.

## Inputs

Depths are true vertical, in ft, below one named datum. An acoustic survey measures length along the hole and the caller converts it. Pressures are in psi with the basis declared, `gauge` or `absolute`, and the atmospheric pressure in psia has no default. A survey carries its date. Tubing pressure may be recorded; it enters no annular calculation.

The annular gas is declared with its specific gravity to air, from 0.55 to 1.68, the temperature in degF at depth 0 and the temperature at one true vertical depth. That depth must reach the liquid, or the requested depth if it is above. None of the four has a default and a call without them is refused. The gas is hydrocarbon gas at rest. The sum of the mole fractions of CO2, H2S and nitrogen, from 0 to 1, is optional. It enters no equation and decides only which accepted range applies.

Gradients are in psi/ft and are fluid properties the caller supplies. The effective oil fraction is in (0, 1] and has no default. A test carries its date, the surface liquid rate in STB/d, the water cut as a fraction and the flowing bottomhole pressure in psia. Calibration also takes the average reservoir pressure and bubblepoint pressure in psia, an uncertainty in psi for each of the two pressures and a relative uncertainty of the rate.

## Rules

The gas column is a gas at rest (ERCB 1975, Eq. B-3), with p in psia, T in degR and D in ft:

```text
dp/dD = G * p / (53.35 * Z * T)      p(0) = Pc_abs
Pgc(L) = p(L) - Pc_abs
```

The constant is R/(g M) for air of 28.9647 g/mol; the source prints 53.34. T is a straight line between the two declared temperatures. Z is that of `fluids.gas_z_kareem`, with pseudocriticals from the equations of `fluids.gas_pseudocritical_mccain`. That function starts at gravity 0.57. The column takes the same equations down to 0.55 to admit methane, 0.554, whose error was measured below.

Below a reduced pressure of 0.2, about 105 to 136 psia, the correlation of Z has no data, and a well with low casing pressure works there. Z is then a straight line in pressure from 1 at zero pressure to the correlation at 0.2. This is the virial equation cut after its second coefficient. The comparison below covers it from 0 psig.

**Accepted range.** Both declared temperatures must give a reduced temperature from 1.15 to 3, and the gas must be inside one of two ranges:

| Range | The gas | Limit | Largest error found, percent of the gas column |
| --- | --- | --- | --- |
| Any gas | gravity 0.55 to 1.68 | 0.010 psi/ft anywhere in the column | 6 for casing gases, 10 for any gas tried |
| Lean gas | gravity up to 0.62, `co2_h2s_n2_mole_fraction` declared and up to 0.02, no temperature below 65 °F | reduced pressure of 15, about 10,100 psia, anywhere in the column | 5 |

The rest is rejected with `gas_outside_range`, which carries the value and its limit. A gas rejected for its gradient or its pressure also carries `tier`, `any_gas` or `lean_gas`: the range that was applied.

For any gas the limit is on the gradient because the error of Z from gravity follows the density of the gas, and neither its pressure nor its gravity alone. The gradient rises with pressure, so a gas cannot pass the limit and come back. At the limit an error of 10 percent is 1 psi per 1,000 ft, so over 6,000 ft it is about what a level wrong by 30 ft costs. At 0.015 psi/ft the largest error found rises to 16 percent. The highest casing pressure it allows, rounded, for a gas that warms by 1.5 degF per 100 ft over a column of 3,000 ft:

| Gas gravity | 80 degF at surface | 120 degF at surface |
| --- | --- | --- |
| 0.554 | 477 psig | 518 psig |
| 0.65 | 402 psig | 437 psig |
| 0.80 | 320 psig | 349 psig |
| 1.00 | 246 psig | 270 psig |
| 1.20 | too cold | 215 psig |

For lean gas no limit of pressure is needed below the end of Z, because each of its three conditions holds one part of the error. Gravity: a methane and ethane gas of 0.65 is 7 percent low at 1,500 psig over 20,000 ft at 65 degF. Impurities: methane with 23 percent of undeclared nitrogen also has a gravity of 0.65, and its density is 22 percent high at 1,500 psia and 35 degF. Temperature: gases of gravity up to 0.65 with up to 3 percent of impurities reach about 10 percent at 0 degF. With 3 percent of nitrogen instead of 2, methane passes 5 percent over 30,000 ft. A gas without a declared fraction stays in the range for any gas.

The declared fraction is trusted and cannot be checked. Methane with 16 percent nitrogen, declared as 0.02, reads 15 percent high, 68 psi at the bottom of 10,000 ft at 1,500 psig and a constant 65 degF. The range is for hydrocarbon gas: hydrogen was not among the measured gases, and a gas rich in it can read about 13 percent high.

**Condensation.** `gas_may_condense` is added to `diagnostics` when, somewhere in the column:

```text
Tpr < 1.395 + 0.098 * ln(min(Ppr, 1))
```

This is a Wellkit rule that changes no number. It was fitted to the dew points of the Peng-Robinson equation for gases whose amounts fall by one ratio from methane to n-hexane, of gravity 0.68 to 1.54, from 30 to 300 psia. Above a reduced pressure of 1 it stays flat, near the highest temperature at which those gases condense. For lean gas the line is below 40 degF, so the code never appears there. That does not rule out condensation of a heavier tail. It is at most 6 degF below those dew points and up to 39 degF above them. A gas with more pentane than those can condense without the code: with 3 percent of n-pentane in a gas of gravity 0.75 the dew point is about 15 degF above the line.

The integral uses the classical fourth-order Runge-Kutta method in 64 equal steps. It agrees with an adaptive eighth-order method that shares its Z within 0.001 % of the column. The check covers gravities 0.55 to 1.68, both ends of the reduced temperature, casing pressures from 0 psig to the limit for any gas and lengths of 3,000 and 30,000 ft. For lean gas it goes to a reduced pressure of 15, with the same lengths. This measures the integration and not Z.

This replaces the field rule Pc * L / 30000 of McCoy and coauthors (1987), with Pc in psig. Over 6,000 ft at 80 degF the new column is 2 to 3 psi above that rule at 0 psig and 6 psi below to 5 above at 100 psig, for gravities of 0.6 to 1.0. At 300 psig it is 20 psi below at gravity 0.6 and 4 below at 0.8, and gravity 1.0 is refused. At 800 psig the rule was 48 psi above an equation of state for a gas of gravity 0.61 and 10 below it for one of 0.80.

The pressure at depth D with level L, intake Di, oil gradient go, effective oil fraction fo and gradient gb below the intake is:

```text
P = Pc_abs + Pgc(min(D, L)) + fo * go * max(min(D, Di) - L, 0) + gb * max(D - Di, 0)
```

A depth at or above the level is in the gas column: the intake does not enter. A depth below the level and the intake without gb is rejected, and so is a depth below a level that is itself below the intake. The library does not estimate fo: the published correlation that gives it is a graph.

Two stabilized surveys at different casing pressures and the same production rates give the gradient of the gaseous column. With interface pressures P1 and P2 at levels L1 and L2:

```text
g = (P2 - P1) / (L2 - L1)
P = P2 + g * (min(D, Di) - L2) + gb * max(D - Di, 0)
```

L2 must be deeper than L1 and not below the intake, g must be positive and D must be at or below L2. With X = min(D, Di) and c the gas gradient dp/dD at each interface, the sensitivities to the two level depths are:

```text
dP/dL1 = (g - c1) * (X - L2) / (L2 - L1)
dP/dL2 = (c2 - g) * (X - L1) / (L2 - L1)
```

The inflow uses the reservoir pressure Pr, the bubblepoint Pb taken as Pk = min(Pb, Pr), and the flowing pressure Pwf:

```text
q = J * (Pr - Pwf)                                                       Pwf >= Pk
q = J * (Pr - Pk) + J * Pk / 1.8 * (1 - 0.2 * Pwf/Pk - 0.8 * (Pwf/Pk)^2)   Pwf < Pk
```

The ratio below the bubblepoint is Pwf/Pk. Some course material prints Pwf/Pr there; its own printed numbers follow Pwf/Pb. With Pr <= Pb this is the curve of Vogel. With Pb = 0 it is the straight line. The least squares index over n tests with shapes s = q/J is:

```text
J = sum(q * s) / sum(s^2)
```

Water is included by applying the curve to total liquid, q/qmax with q = qo + qw, at the tested water cut. The Kirkuk notes state this substitution and, like Vincent, report it valid up to a water cut of 97 percent; the McCoy paper uses it in Fig. 11. Vogel himself says that the curve is not valid when oil, gas and water flow together. The library has not checked the 97 percent: a test above it, with a bubblepoint above zero, adds a diagnostic and changes no number. Oil and water at another pressure keep the water cut of the latest test.

Vogel fitted the curve to computed wells of 21 reservoir conditions with solution-gas drive. The bubblepoints were 2130 and 3000 psi, the oil about 0.5 to 3 cP at the bubblepoint and the solution gas about 300 to 1400 scf/STB, the last two read from his charts. He expects errors of the order of 20 percent, larger for viscous crude and damaged wells, excludes other drives and asks for field verification. The library cannot see the drive, the viscosity or the damage of a well, so it calculates outside those conditions without a warning. The caller judges them.

The low end of the range shifts every flowing pressure down, the reservoir pressure up and the rate down by the declared uncertainties; the high end does the opposite. The range covers only those declared errors: not the bubblepoint, the choice of curve or disagreement between tests. A test is rejected when its drawdown does not exceed the sum of the two pressure uncertainties, because the high end has no upper bound there.

## Outputs

`annulus_pressure` returns the pressure in psia, the gas, oil and below-intake parts, the gas-free pressure, the change in psi per foot of level and `diagnostics`, which holds `level_below_intake` when the level is deeper than the intake. The code changes no number. It often means a measured depth given as vertical. `annulus_pressure_two_levels` returns both interface pressures, the gradient, the pressure, the change per foot of each level and `diagnostics`. `calibrate_inflow` returns the index and maximum liquid rate with their ranges, the water cut and each test against the fit. `inflow_rate` returns liquid, oil and water rates for 0 <= Pwf <= Pr, and refuses with `invalid_inflow` a record whose pressures, index or water cut are out of range. Records are frozen.

## Doubtful data

`Inflow.diagnostics` names reasons to doubt an answer. They change no number.

- `single_test`: nothing checks the only test.
- `no_declared_uncertainty`: every declared uncertainty is zero. The equal low, middle and high values then say that no error was declared, not that the rate is known.
- `tests_disagree`: no single index lies inside every test's range. A test's range is the index from that test alone at the low and high ends of the declared errors. This is a Wellkit rule, not a statistical test. Each test takes its own end of the reservoir pressure error, so the rule flags less often than one shared value would.
- `water_cut_above_97_percent`: a test has a water cut above 0.97 and the bubblepoint is above zero. No source read supports the curve for total liquid there.

An empty tuple does not say that the tests are good. A test that is wrong but alone, or wrong within the declared errors, is not detected. A test carries no mark of being representative: every test passed is used, so leave out those you do not trust.

The bubblepoint is used as declared and compared with no fluid correlation. To check it, compare it with `bubblepoint_pressure_psia` from [heavy oil](../preview/docs/heavy-oil.md) or another correlation for the same oil and calibrate with each. The correlation has its own error and does not replace a measurement.

## Rejections

`ambiguous_water_cut`, `depth_above_level`, `gas_outside_range`, `gas_temperature_not_covered`, `gradient_below_intake_required`, `inconsistent_levels`, `invalid_atmosphere`, `invalid_casing_pressure`, `invalid_date`, `invalid_datum`, `invalid_depth`, `invalid_fraction`, `invalid_gas`, `invalid_gas_gravity`, `invalid_gradient`, `invalid_inflow`, `invalid_level`, `invalid_oil_fraction`, `invalid_pressure`, `invalid_pressure_basis`, `invalid_rate`, `invalid_temperature`, `invalid_test`, `invalid_tubing_pressure`, `invalid_uncertainty`, `invalid_water_cut`, `level_below_intake`, `numeric_range`, `unconstrained_test`. Each carries the field, and the value, unit and limit where they apply.

## How wrong can the pressure still be

The arithmetic is checked. The pressure of a real well also depends on what the caller supplies, and none of these errors is detected.

**Gas column.** In the range for any gas, the error against an equation of state (CoolProp, HEOS mixture model), up to 20,000 ft with 1.5 degF per 100 ft, in percent of the column. The last column is the largest over single states at the coldest accepted temperature, 40, 80, 120, 160, 200 and 300 degF and the hottest, just below 0.010 psi/ft:

| Gas | Gravity | 0 psig | 100 psig | 200 psig | 300 psig | At the limit |
| --- | --- | --- | --- | --- | --- | --- |
| Methane | 0.554 | 0.0 | 0.2 | 0.3 | 0.3 | 1.2 |
| Lean | 0.61 | 0.1 | 0.3 | 0.6 | 0.8 | 1.4 |
| Medium | 0.69 | 0.1 | 0.6 | 1.2 | 1.6 | 2.6 |
| Rich | 0.80 | 0.1 | 1.1 | 2.2 | 2.4 | 4.0 |
| Heavy | 1.04 | 0.2 | 2.2 | 4.4 | refused | 6.0 |
| Ethane | 1.04 | 0.3 | 2.5 | 5.2 | refused | 7.0 |
| Propane | 1.52 | 0.5 | 4.9 | refused | refused | 8.8 |
| 10 % CO2 | 0.71 | 0.0 | 0.1 | 0.2 | 0.4 | 1.2 |
| 40 % CO2 | 0.99 | 0.1 | 0.9 | 1.8 | refused | 2.9 |
| CO2 | 1.52 | 0.3 | 2.3 | refused | refused | 4.0 |
| H2S | 1.18 | 0.2 | 1.6 | 3.3 | refused | 3.7 |
| 20 % N2 | 0.70 | 0.1 | 0.4 | 0.9 | 1.5 | 2.9 |
| Nitrogen | 0.97 | 0.4 | 3.1 | 6.1 | refused | 9.5 |

Hydrocarbon gas is read low, and CO2 and nitrogen high. The composition is not declared, so the caller cannot be warned: 10 percent is the error to expect at worst from a gas near the limit whose composition is unknown. [The cases](cases/annulus-gas-column.json) hold the 486 comparisons with each error. The acceptance check reproduces every one within 0.1 point. Flowing gas and temperatures that are not a straight line were not compared.

In the range for lean gas, the largest error over 3,000, 10,000 and 30,000 ft, at a constant 65 degF and with 1.5 degF per 100 ft from 65 and 80 degF, and over 60,000 ft at a constant 65 degF:

| Lean gas | Gravity | 300 psig | 800 psig | 1,250 psig | 1,500 psig | 2,000 psig | 6,000 psig |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Methane | 0.55 | 0.3 | 2.0 | 2.1 | 2.1 | 2.1 | 1.1 |
| Methane and ethane | 0.62 | 2.5 | 4.4 | 4.1 | 4.5 | 4.2 | 1.1 |
| Methane and butane | 0.62 | 1.1 | 1.0 | 1.4 | 1.5 | 1.3 | 0.6 |
| C1 to C5 | 0.62 | 2.2 | 3.7 | 3.4 | 3.8 | 3.6 | 0.8 |
| Methane, ethane, 2 % H2S | 0.62 | 1.8 | 3.8 | 3.7 | 4.0 | 4.1 | 1.6 |
| Methane, 2 % N2 | 0.56 | 1.1 | 4.2 | 4.0 | 3.6 | 3.0 | 1.3 |
| Methane, 2 % CO2 | 0.57 | 1.0 | 3.2 | 3.3 | 3.0 | 2.5 | 0.3 |

The cases hold twelve lean gases, with gravity just below 0.62 or 2 percent of impurities, and pure methane: 699 accepted columns, 21 refused ones, and 768 single states. The states go from 65 degF to a reduced temperature of 3, and from 500 psia to a reduced pressure of 15. The largest error is 4.5 percent. In psi it grows with the column: 4.1 percent at 2,000 psig over 10,000 ft is 30 psi. Near 65 degF gas rich in ethane or propane is read low, and methane is read high, alone or with nitrogen or CO2.

**Level reading.** A level wrong by 30 ft, in 30 degrees API oil with half of the column liquid, is about 6 psi (Podio, McCoy and Rowlan, 2009). `psi_per_ft_of_level` gives it for each well.

**Gassy liquid.** Ten points of effective oil fraction over 1,000 ft of oil are about 38 psi, a quarter of the pressure in that paper's example. The same paper says that the usual correlation reads about 10 points low below 15 degrees API.

**Water above the intake.** With the oil and water interface halfway up a 587 ft column, taking it all as oil was 17 to 32 psi low, 6 to 11 percent (same paper).

**Foam.** McCoy and coauthors (1997) compared two-level estimates with the sensors of submersible pumps in foaming wells of CO2 floods. The eight wells whose sensor reading did not change during the test:

| Well | Two levels, psi | Sensor, psi | Difference, percent |
| --- | --- | --- | --- |
| 4314 | 307 | 308 | 0 |
| 5507 | 858 | 886 | -3 |
| 5510 | 528 | 519 | +2 |
| 5512 | 950 | 664 | +43 |
| 5515 | 349 | 441 | -21 |
| 5523 | 1123 | 1308 | -14 |
| 5527 | 507 | 614 | -17 |
| 5529 | 936 | 882 | +6 |

Wells 5518 and 5520 are left out because their sensor reading changed during the test. The wells were not fully stabilized, the depth of the sensors is not printed and some sensors disagreed with a wireline gauge. That of 5510 read 1199 psi against 2006 and that of 5523 read 2612 against 2731, so their rows say little. The table is evidence of the size of the error and not an acceptance case. The paper reports foam columns more than five times as high as the liquid without gas.

**A single level in a gassy well.** The same foam paper prints three single-level pressures against the sensor: 698 against 664 psi in well 5512, 1279 against 1522 in 5601 and 270 against 208 in I17B. A short course paper (2018) shows a well calculated at 640 psi against 1737 psi measured. Podio and coauthors report agreement within 5 percent of downhole recorders when their recommendations are followed.

## Cases and acceptance

[The acceptance check](../evaluation/evaluate_well_promotion.py) runs through `wellkit.call`. [Its gas cases](cases/annulus-gas-column.json) hold:

- Well V11 of McCoy, Podio, Drake and Becker (1995): gravity 0.85, 114 psig, liquid at 2,793 ft. It prints 125 psig at the liquid and Wellkit gives 125.2. The print is to 1 psi, so it holds the column of 11 psi to 5 percent. The old field rule gives 124.6 and also rounds to 125.
- The equation of state above, and the dew points of the condensation rule.
- The hand solution of ERCB Example B-1, which checks the equation with the printed Z.
- Two printed deep gas wells, 3388 psia at 10,000 ft from 2500 psia (ERCB, Example D-9) and 4887 psia from 4000 psia (Al-Ayen lecture, Example 5-2). The second has gravity 0.6 and 70 to 220 degF. It is a lean gas and Wellkit gives 4876 psia. Its source prints no composition, so the check assumes a fraction of zero. The first has gravity 0.75 and starts at 35 degF. It is outside both ranges and Wellkit refuses it, and the separate integration of the check, with the same equation and Z, gives 3384. The tolerance is 2 percent of the column, the error McCain reports for Z from gravity.
- The example of Vogel: 65 STB/d at 1500 psi with 2000 psi of reservoir pressure gives 162 STB/d at most and 146 at 500 psi.

One printed case is not matched. Well No102 of Podio and McCoy (1998) has gravity 0.72, 146 psi of casing pressure and liquid at 2,751.56 ft, from 75 to 140 degF at 4,710 ft. It prints 151.76 psi at the liquid, a column of 5.76 psi. Wellkit and the separate integration give 11.45. Pure methane would give 8.7 and the old field rule 13.4. The cause of the difference is not known.

McCoy and coauthors (1987, 1988) print pumping wells without a gas gravity. Only their liquid part is held to the print.

The curve that joins the straight line and Vogel at the bubblepoint is checked against Kirkuk Problems 1-4 and 1-5 and the pengtools case.

[Published cases](cases/well-inflow.json) hold printed inputs and answers, with a tolerance of half a unit of the last printed digit unless the case gives its reason. [The tests](../tests/test_well.py) run them. [The sensitivity evaluation](../evaluation/evaluate_well_inflow.py) computes synthetic wells with its own arithmetic and checks the installed package against them.

Not verified: the pressure against a downhole gauge in a case with every input printed. No heavy oil and no progressing cavity pump case with printed inputs and answer was read. Checked for one without finding it: Bikbulatov and coauthors, arXiv physics/0504083 (pumped well from fluid level). Refused automated access: a Montanuniversitaet Leoben thesis on transient fluid level analysis and an SPE design page with a 12 degrees API PCP example.

## Sources and decisions

- J. N. McCoy, A. L. Podio and K. L. Huddleston, "Analyzing Well Performance XV", SPE Artificial Lift Workshop, 1987: gas column, gradients, gaseous example, Table 2, two-level Fig. 9 and water-cut example of Fig. 11. [Published by Echometer](https://www.echometer.com/technical-papers).
- J. N. McCoy, A. L. Podio and K. L. Huddleston, "Acoustic Determination of Producing Bottomhole Pressure", SPE 14254, 1988: effective oil fraction, Eqs. 1, 5 and 6, Table 1 and Fig. 7. [Published by Echometer](https://www.echometer.com/technical-papers).
- R. Vincent, "Inflow Performance Estimation", Southwestern Petroleum Short Course, 2023: Eqs. 1 to 3 and a worked case.
- J. V. Vogel, "Inflow Performance Relationships for Solution-Gas Drive Wells", SPE 1476, JPT, January 1968: curve, conditions, stated errors and example.
- J. N. McCoy, A. L. Podio, B. Drake and D. Becker, "Total Well Management", SPE symposium, Calgary, 1995: well V11, Figs. 1 and 3. [Published by Echometer](https://www.echometer.com/technical-papers).
- A. L. Podio and J. N. McCoy, "Analyzing Well Performance 98", Southwestern Petroleum Short Course, 1998: well No102. [Published by Echometer](https://www.echometer.com/technical-papers).
- Energy Resources Conservation Board, Theory and Practice of the Testing of Gas Wells, 3rd ed., 1975, now Directive 034 of the Alberta Energy Regulator: Eq. B-3, Examples B-1 and D-9.
- Al-Ayen University, gas production notes, lecture 6: Example 5-2.
- A. L. Podio, J. N. McCoy and O. L. Rowlan, pump intake pressure comparison, Southwestern Petroleum Short Course, 2009: errors of level, liquid fraction and water.
- J. N. McCoy and coauthors, "Acoustic Foam Depression Tests", Petroleum Society of CIM, 1997: Table 1 and Table 3.
- The sources of Z and the pseudocriticals are in [gas gravity](pvt-gas-gravity.md) and [gas Z](pvt-gas-explicit-z.md).
- University of Kirkuk, Petroleum Department, Production Engineering II, inflow performance notes: Problems 1-3, 1-4 and 1-5.
- [pengtools, Vogel's IPR](https://wiki.pengtools.com/index.php?title=Vogel%27s_IPR): an above-bubblepoint case after K. E. Brown.

Not opened: K. E. Brown, The Technology of Artificial Lift Methods, cited through pengtools, and SPE 13810 (McCoy and coauthors, 1985), whose copies refused automated access.

Left out. The effective oil fraction curve of SPE 14254 has no equation; its data are 32 to 43 degrees API, McCoy and coauthors report that it underestimates the liquid by about 10 points below 15 degrees API (Podio, McCoy and Rowlan, pump intake pressure comparison, 2009), and a later short course paper (2018) shows a well calculated at 640 psi against 1737 psi measured with the industry method. The Petrobras composite water-cut curve is left out because no printed numeric answer was read: the pengtools page and a Texas A&M thesis give the formulation without one, and an LSU dissertation refused automated access. Estimating an unknown reservoir pressure from two tests is left out because no printed case was found.

The three uncertainties of `calibrate_inflow` may be left out. They are then zero: no range is given, and `diagnostics` holds `no_declared_uncertainty`.
