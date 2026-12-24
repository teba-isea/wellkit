# well-inflow

## Status and scope

Experimental `wellkit.well`. It estimates the pressure at a true vertical depth of a pumping well from casing pressure and acoustic fluid levels, and from a dated test the inflow of the oil well. It does not size or diagnose a pump, compute tubing flow, choose fluid properties or interpret a transient test. Geometric productivity in SI stays in `wellkit.reservoir.productivity`; this contract calibrates an index from measured tests in field units.

## Inputs

Depths are true vertical, in ft, below one named datum. An acoustic survey measures length along the hole and the caller converts it. Pressures are in psi with the basis declared, `gauge` or `absolute`, and the atmospheric pressure in psia has no default. A survey carries its date. Tubing pressure may be recorded; it enters no annular calculation.

Gradients are in psi/ft and are fluid properties the caller supplies. The effective oil fraction is in (0, 1] and has no default. A test carries its date, the surface liquid rate in STB/d, the water cut as a fraction and the flowing bottomhole pressure in psia. Calibration also takes the average reservoir pressure and bubblepoint pressure in psia, an uncertainty in psi for each of the two pressures and a relative uncertainty of the rate.

## Rules

The gas column uses the field approximation with casing pressure Pc in psig and length L in ft:

```text
Pgc = Pc * L / 30000
```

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

L2 must be deeper than L1 and not below the intake, g must be positive and D must be at or below L2. With X = min(D, Di) and c = Pc/30000 of each survey, the sensitivities to the two level depths are:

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

Water is included by applying the curve to total liquid, q/qmax with q = qo + qw, at the tested water cut. The Kirkuk notes state this substitution and, like Vincent, report it valid up to a water cut of 97 percent; the McCoy paper uses it in Fig. 11. It is an extension that the simulation behind the curve did not derive, and the library has not checked the 97 percent. Oil and water at another pressure keep the water cut of the latest test.

The low end of the range shifts every flowing pressure down, the reservoir pressure up and the rate down by the declared uncertainties; the high end does the opposite. The range covers only those declared errors: not the bubblepoint, the choice of curve or disagreement between tests. A test is rejected when its drawdown does not exceed the sum of the two pressure uncertainties, because the high end has no upper bound there.

## Outputs

`annulus_pressure` returns the pressure in psia, the gas, oil and below-intake parts, the gas-free pressure and the change in psi per foot of level. `annulus_pressure_two_levels` returns both interface pressures, the gradient, the pressure and the change per foot of each level. `calibrate_inflow` returns the index and maximum liquid rate with their ranges, the water cut and each test against the fit. `inflow_rate` returns liquid, oil and water rates for 0 <= Pwf <= Pr. Records are frozen.

## Doubtful data

`Inflow.diagnostics` names reasons to doubt an answer. They change no number.

- `single_test`: nothing checks the only test.
- `no_declared_uncertainty`: every declared uncertainty is zero. The equal low, middle and high values then say that no error was declared, not that the rate is known.
- `tests_disagree`: no single index lies inside every test's range. A test's range is the index from that test alone at the low and high ends of the declared errors. This is a Wellkit rule, not a statistical test. Each test takes its own end of the reservoir pressure error, so the rule flags less often than one shared value would.

An empty tuple does not say that the tests are good. A test that is wrong but alone, or wrong within the declared errors, is not detected. A test carries no mark of being representative: every test passed is used, so leave out those you do not trust.

The bubblepoint is used as declared and compared with no fluid correlation. To check it, compare it with `bubblepoint_pressure_psia` from [heavy oil](pvt-heavy-oil.md) or another correlation for the same oil and calibrate with each. The correlation has its own error and does not replace a measurement.

## Rejections

`ambiguous_water_cut`, `depth_above_level`, `gradient_below_intake_required`, `inconsistent_levels`, `invalid_atmosphere`, `invalid_casing_pressure`, `invalid_date`, `invalid_datum`, `invalid_depth`, `invalid_gradient`, `invalid_inflow`, `invalid_level`, `invalid_oil_fraction`, `invalid_pressure`, `invalid_pressure_basis`, `invalid_rate`, `invalid_test`, `invalid_tubing_pressure`, `invalid_uncertainty`, `invalid_water_cut`, `level_below_intake`, `numeric_range`, `unconstrained_test`. Each carries the field, and the value, unit and limit where they apply.

## Cases and acceptance

[Published cases](cases/well-inflow.json) hold printed inputs and answers, with a tolerance of half a unit of the last printed digit unless the case gives its reason. [The tests](../tests/test_well.py) run them. [The sensitivity evaluation](../evaluation/evaluate_well_inflow.py) computes synthetic wells with its own arithmetic and checks the installed package against them.

Not verified: field accuracy. No heavy oil and no progressing cavity pump case with printed inputs and answer was read. Checked for one without finding it: Bikbulatov and coauthors, arXiv physics/0504083 (pumped well from fluid level). Refused automated access: a Montanuniversitaet Leoben thesis on transient fluid level analysis and an SPE design page with a 12 degrees API PCP example.

## Sources and decisions

- J. N. McCoy, A. L. Podio and K. L. Huddleston, "Analyzing Well Performance XV", SPE Artificial Lift Workshop, 1987: gas column, gradients, gaseous example, Table 2, two-level Fig. 9 and water-cut example of Fig. 11. [Published by Echometer](https://www.echometer.com/technical-papers).
- J. N. McCoy, A. L. Podio and K. L. Huddleston, "Acoustic Determination of Producing Bottomhole Pressure", SPE 14254, 1988: effective oil fraction, Eqs. 1, 5 and 6, Table 1 and Fig. 7. [Published by Echometer](https://www.echometer.com/technical-papers).
- R. Vincent, "Inflow Performance Estimation", Southwestern Petroleum Short Course, 2023: Eqs. 1 to 3 and a worked case.
- University of Kirkuk, Petroleum Department, Production Engineering II, inflow performance notes: Problems 1-3, 1-4 and 1-5.
- [pengtools, Vogel's IPR](https://wiki.pengtools.com/index.php?title=Vogel%27s_IPR): an above-bubblepoint case after K. E. Brown.

Not opened: J. V. Vogel, "Inflow Performance Relationships for Solution-Gas Drive Wells", JPT, 1968, and K. E. Brown, The Technology of Artificial Lift Methods. Both are cited through the sources above.

Left out. The effective oil fraction curve of SPE 14254 has no equation; its data are 32 to 43 degrees API, McCoy and coauthors report that it underestimates the liquid by about 10 points below 15 degrees API (Podio, McCoy and Rowlan, pump intake pressure comparison, 2009), and a later short course paper (2018) shows a well calculated at 640 psi against 1737 psi measured with the industry method. The Petrobras composite water-cut curve is left out because no printed numeric answer was read: the pengtools page and a Texas A&M thesis give the formulation without one, and an LSU dissertation refused automated access. Estimating an unknown reservoir pressure from two tests is left out because no printed case was found.
