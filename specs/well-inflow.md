# well-inflow

## Status and scope

Stable `wellkit.well`. It estimates the pressure at a true vertical depth of a pumping well from casing pressure and acoustic fluid levels, and from a dated test the inflow of the oil well. It does not size or diagnose a pump, compute tubing flow, choose fluid properties or interpret a transient test. Geometric productivity in SI stays in `wellkit.reservoir.productivity`; this contract calibrates an index from measured tests in field units.

## Inputs

Depths are true vertical, in ft, below one named datum. An acoustic survey measures length along the hole and the caller converts it. Pressures are in psi with the basis declared, `gauge` or `absolute`, and the atmospheric pressure in psia has no default. A survey carries its date. Tubing pressure may be recorded; it enters no annular calculation.

The annular gas is declared with its specific gravity to air, from 0.57 to 1.68, the temperature in degF at depth 0 and the temperature at one true vertical depth. That depth must reach the liquid, or the requested depth if it is above. None of the four has a default and a call without them is refused. The gas is dry hydrocarbon gas at rest.

Gradients are in psi/ft and are fluid properties the caller supplies. The effective oil fraction is in (0, 1] and has no default. A test carries its date, the surface liquid rate in STB/d, the water cut as a fraction and the flowing bottomhole pressure in psia. Calibration also takes the average reservoir pressure and bubblepoint pressure in psia, an uncertainty in psi for each of the two pressures and a relative uncertainty of the rate.

## Rules

The gas column is a gas at rest (ERCB 1975, Eq. B-3), with p in psia, T in degR and D in ft:

```text
dp/dD = G * p / (53.35 * Z * T)      p(0) = Pc_abs
Pgc(L) = p(L) - Pc_abs
```

The constant is R/(g M) for air of 28.9647 g/mol; the source prints 53.34. T is a straight line between the two declared temperatures. Z is that of `fluids.gas_z_kareem` with the pseudocriticals of `fluids.gas_pseudocritical_mccain`, both stable, for reduced temperatures of 1.15 to 3 and reduced pressures of 0.2 to 15. A declared temperature or a pressure outside them is rejected.

Below a reduced pressure of 0.2, about 105 to 136 psia, that correlation has no data, and a well with low casing pressure works there. Z is then a straight line in pressure from 1 at zero pressure to the correlation at 0.2. This is the virial equation cut after its second coefficient. The comparison below covers it from 0 psig.

The integral uses the classical fourth-order Runge-Kutta method in 64 equal steps. It agrees with an adaptive eighth-order method that shares its Z within 0.001 % of the column. The check covers gravities 0.57 to 1.68, both ends of the reduced temperature and casing pressures from 0 psig up to the one whose column ends just below a reduced pressure of 15. Lengths are 100 to 15,000 ft; a longer column is calculated but was not checked. This measures the integration and not Z.

This replaces the field rule Pc * L / 30000 of McCoy and coauthors (1987), with Pc in psig. At 800 psig and 6,000 ft that rule was 48 psi above an equation of state for a gas of gravity 0.61, 10 psi below it for one of gravity 0.80 and 46 psi below it for a gas with 40 percent of CO2. At 0 psig it gives no column, where 10,000 ft of gas weigh 3 to 5 psi.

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

`annulus_pressure` returns the pressure in psia, the gas, oil and below-intake parts, the gas-free pressure and the change in psi per foot of level. `annulus_pressure_two_levels` returns both interface pressures, the gradient, the pressure and the change per foot of each level. `calibrate_inflow` returns the index and maximum liquid rate with their ranges, the water cut and each test against the fit. `inflow_rate` returns liquid, oil and water rates for 0 <= Pwf <= Pr, and refuses with `invalid_inflow` a record whose pressures, index or water cut are out of range. Records are frozen.

## Doubtful data

`Inflow.diagnostics` names reasons to doubt an answer. They change no number.

- `single_test`: nothing checks the only test.
- `no_declared_uncertainty`: every declared uncertainty is zero. The equal low, middle and high values then say that no error was declared, not that the rate is known.
- `tests_disagree`: no single index lies inside every test's range. A test's range is the index from that test alone at the low and high ends of the declared errors. This is a Wellkit rule, not a statistical test. Each test takes its own end of the reservoir pressure error, so the rule flags less often than one shared value would.
- `water_cut_above_97_percent`: a test has a water cut above 0.97 and the bubblepoint is above zero. No source read supports the curve for total liquid there.

An empty tuple does not say that the tests are good. A test that is wrong but alone, or wrong within the declared errors, is not detected. A test carries no mark of being representative: every test passed is used, so leave out those you do not trust.

The bubblepoint is used as declared and compared with no fluid correlation. To check it, compare it with `bubblepoint_pressure_psia` from [heavy oil](pvt-heavy-oil.md) or another correlation for the same oil and calibrate with each. The correlation has its own error and does not replace a measurement.

## Rejections

`ambiguous_water_cut`, `depth_above_level`, `gas_outside_range`, `gas_temperature_not_covered`, `gradient_below_intake_required`, `inconsistent_levels`, `invalid_atmosphere`, `invalid_casing_pressure`, `invalid_date`, `invalid_datum`, `invalid_depth`, `invalid_gas`, `invalid_gas_gravity`, `invalid_gradient`, `invalid_inflow`, `invalid_level`, `invalid_oil_fraction`, `invalid_pressure`, `invalid_pressure_basis`, `invalid_rate`, `invalid_temperature`, `invalid_test`, `invalid_tubing_pressure`, `invalid_uncertainty`, `invalid_water_cut`, `level_below_intake`, `numeric_range`, `unconstrained_test`. Each carries the field, and the value, unit and limit where they apply.

## How wrong can the pressure still be

The arithmetic is checked. The pressure of a real well also depends on what the caller supplies, and none of these errors is detected.

**Gas column.** The error of the column against an equation of state (CoolProp, HEOS mixture model), for three hydrocarbon gases of gravity 0.61, 0.69 and 0.80 at lengths of 3,000, 6,000 and 10,000 ft, 80 degF at surface and 1.5 degF per 100 ft:

| Casing pressure, psig | Largest error, percent of the column | Largest error, psi |
| --- | --- | --- |
| 0 to 100 | 0.9 | 0.3 |
| 300 | 2.4 | 1.9 |
| 800 | 5.5 | 12 |
| 1500 | 10.8 | 51 |

The largest errors are of the richest gas and on the low side. At 1500 psig and 80 degF that gas is one phase, about 2 degF above its highest dew point, where Z from gravity alone is weakest. Impurities are not corrected: with 10 percent of CO2 the column was 2 percent high at 800 psig and 4 percent at 1500, and with 40 percent it was 1 percent high at 100 psig, 3 at 300, 16 at 800 and 20 at 1500. The error grows with gravity and was not measured for hydrocarbon gas above 0.80, which the function accepts up to 1.68. Above 1500 psig only the two printed wells below check it. Condensing gas, flowing gas and temperatures that are not a straight line were not compared.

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

[The acceptance check](../evaluation/evaluate_well_promotion.py) runs through `wellkit.call`, and its expected values were fixed before the gas column changed. The error limits against the equation of state are the measured error rounded up, not a target from a source. One was corrected after its result was seen: 11 percent at 1500 psig, first written as 10 percent from a trial that did not list the case at 3,000 ft. [Its gas cases](cases/annulus-gas-column.json) hold:

- Two printed deep gas wells, 3388 psia at 10,000 ft from 2500 psia (ERCB, Example D-9) and 4887 psia from 4000 psia (Al-Ayen lecture, Example 5-2). Wellkit gives 3384 and 4877. The tolerance is 2 percent of the column, the error McCain reports for Z from gravity.
- The hand solution of ERCB Example B-1, which checks the equation with the printed Z.
- The equation of state above.
- Six pumping cases that McCoy and coauthors printed with their rule and no gas gravity. Their totals can no longer be matched to the printed unit. Three wells full of gas and three pairs of levels lie between the answers for gravity 0.6 and 1.0.
- The example of Vogel: 65 STB/d at 1500 psi with 2000 psi of reservoir pressure gives 162 STB/d at most and 146 at 500 psi.

The curve that joins the straight line and Vogel at the bubblepoint is checked against Kirkuk Problems 1-4 and 1-5 and the pengtools case.

[Published cases](cases/well-inflow.json) hold printed inputs and answers, with a tolerance of half a unit of the last printed digit unless the case gives its reason. [The tests](../tests/test_well.py) run them. [The sensitivity evaluation](../evaluation/evaluate_well_inflow.py) computes synthetic wells with its own arithmetic and checks the installed package against them.

Not verified: the pressure against a downhole gauge in a case with every input printed. No heavy oil and no progressing cavity pump case with printed inputs and answer was read. Checked for one without finding it: Bikbulatov and coauthors, arXiv physics/0504083 (pumped well from fluid level). Refused automated access: a Montanuniversitaet Leoben thesis on transient fluid level analysis and an SPE design page with a 12 degrees API PCP example.

## Sources and decisions

- J. N. McCoy, A. L. Podio and K. L. Huddleston, "Analyzing Well Performance XV", SPE Artificial Lift Workshop, 1987: gas column, gradients, gaseous example, Table 2, two-level Fig. 9 and water-cut example of Fig. 11. [Published by Echometer](https://www.echometer.com/technical-papers).
- J. N. McCoy, A. L. Podio and K. L. Huddleston, "Acoustic Determination of Producing Bottomhole Pressure", SPE 14254, 1988: effective oil fraction, Eqs. 1, 5 and 6, Table 1 and Fig. 7. [Published by Echometer](https://www.echometer.com/technical-papers).
- R. Vincent, "Inflow Performance Estimation", Southwestern Petroleum Short Course, 2023: Eqs. 1 to 3 and a worked case.
- J. V. Vogel, "Inflow Performance Relationships for Solution-Gas Drive Wells", SPE 1476, JPT, January 1968: curve, conditions, stated errors and example.
- Energy Resources Conservation Board, Theory and Practice of the Testing of Gas Wells, 3rd ed., 1975, now Directive 034 of the Alberta Energy Regulator: Eq. B-3, Examples B-1 and D-9.
- Al-Ayen University, gas production notes, lecture 6: Example 5-2.
- A. L. Podio, J. N. McCoy and O. L. Rowlan, pump intake pressure comparison, Southwestern Petroleum Short Course, 2009: errors of level, liquid fraction and water.
- J. N. McCoy and coauthors, "Acoustic Foam Depression Tests", Petroleum Society of CIM, 1997: Table 1 and Table 3.
- The sources of Z and the pseudocriticals are in [gas gravity](pvt-gas-gravity.md) and [gas Z](pvt-gas-explicit-z.md).
- University of Kirkuk, Petroleum Department, Production Engineering II, inflow performance notes: Problems 1-3, 1-4 and 1-5.
- [pengtools, Vogel's IPR](https://wiki.pengtools.com/index.php?title=Vogel%27s_IPR): an above-bubblepoint case after K. E. Brown.

Not opened: K. E. Brown, The Technology of Artificial Lift Methods, cited through pengtools.

Left out. The effective oil fraction curve of SPE 14254 has no equation; its data are 32 to 43 degrees API, McCoy and coauthors report that it underestimates the liquid by about 10 points below 15 degrees API (Podio, McCoy and Rowlan, pump intake pressure comparison, 2009), and a later short course paper (2018) shows a well calculated at 640 psi against 1737 psi measured with the industry method. The Petrobras composite water-cut curve is left out because no printed numeric answer was read: the pengtools page and a Texas A&M thesis give the formulation without one, and an LSU dissertation refused automated access. Estimating an unknown reservoir pressure from two tests is left out because no printed case was found.
