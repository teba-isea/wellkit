# gas-deliverability

## Status and scope

`wellkit.gas_deliverability`, stable in Python and `wellkit.call`. It reads the stabilized deliverability of one gas well from a flow-after-flow, isochronal or modified isochronal test, on sandface pressures you supply. Not covered: conversion of wellhead or line pressure to the sandface, pseudo-pressure from gas properties, transient flow analysis, time to stabilization, skin, liquids in the wellbore and single-point tests.

## Inputs

| Field | Unit | Domain |
| --- | --- | --- |
| `gas_rate_mscf_day` | Mscf/d at your standard conditions | 0.001 to 1e9 |
| `FlowPoint.flowing_pressure_psia`, `shut_in_pressure_psia` | psia, sandface | 0 to 1e5, flowing below shut-in |
| `PseudoPressurePoint` flowing and shut-in pseudo-pressure | psia2/cP | 0 to 1e13, flowing below shut-in |
| `stabilized_point` | a record like the points, or `None` | no default |

The shut-in value of a point is the one its drawdown is measured from: the same for every point of a flow-after-flow or isochronal test, the preceding shut-in for a modified isochronal test. That of `stabilized_point` is the average reservoir pressure and gives the open flow.

`stabilized_point=None` declares the points stabilized rates from one shut-in value, and they must all have it. Wellkit cannot tell whether a rate is stabilized.

## Rules

With the drawdown `d = shut_in^2 - flowing^2`, or the difference of pseudo-pressures:

- Back pressure (Eq. 3-1): `q = C d^n`. `n` is the slope of the least squares line of `ln q` on `ln d` over the points. `C` is that line's, or the one through the stabilized point with the same `n`. Only `FlowPoint`.
- Laminar-inertial-turbulent (LIT): `d = a q + b q^2`. `a` and `b` are the intercept and slope of the least squares line of `d / q` on `q` over the points, as the Directive's formulas in Examples 3-1 to 3-3. With a stabilized point, `b` is kept, `a = (d - b q^2) / q` at that point and the intercept is `transient_a`.

The open flow is the rate at 0 psia (or zero pseudo-pressure), as in the Directive's examples, not at atmospheric pressure. The rate of the LIT form is `2 d / (a + sqrt(a^2 + 4 b d))`. Negative `a` or `b` and `n` outside 0.5 to 1 are refused; values beyond the limit only by rounding (relative 1e-9) are set to it. `n = 1` is laminar and `n = 0.5` fully turbulent flow.

No point is discarded: the Directive drops one point by eye in Examples 3-1 and 3-2. Leave a bad point out yourself and say so.

Validation order: records, kind, number of points, shut-in values, distinct rates or drawdowns, the fitted exponent or coefficients. The readings refit the points and refuse a fit whose numbers differ (relative 1e-9).

## Outputs

`BackPressureFit` and `LaminarTurbulentFit` hold the coefficients, the shut-in value, `open_flow_mscf_day`, `open_flow_over_largest_rate` (how far beyond the test the open flow lies), `rate_residuals_percent` (100 (line / measured - 1) for each point, on the line through the points) and the input records. `DeliverabilityRate` holds `gas_rate_mscf_day` and `rate_over_largest_tested`.

## Accuracy and uncertainty

No error is stated: the sources give no independently measured open flow. Two residuals are zero with two points and say nothing. The known sensitivities are:

- Form. On the Directive's three examples the back-pressure open flow differs from the pseudo-pressure LIT one by +18 %, 0 % and -4 %.
- Pressure squared instead of pseudo-pressure: -12 %, -1 % and -1 % on the same examples. The first is at 201 psia with pseudo-pressures printed to three figures, so it is not evidence about pressure squared alone.
- Taking the flow as laminar (`n = 1`) through the stabilized or largest rate gives +37 %, +7 % and +19 % against the printed LIT open flows.
- Rounding: in Example 3-3 a change of 0.3 % in the sum of squared rates moves `transient_a` by 5 %.

## Rejections

`invalid_points`, `too_few_points`, `invalid_rate`, `invalid_pressure`, `invalid_pseudo_pressure`, `flowing_not_below_shut_in`, `shut_in_values_differ`, `drawdowns_not_distinct`, `rates_not_distinct`, `exponent_outside_range`, `negative_laminar_coefficient`, `negative_turbulent_coefficient`, `invalid_fit`, `inconsistent_fit`, `wrong_drawdown_basis`.

## Cases and acceptance

[`cases/gas-deliverability.json`](cases/gas-deliverability.json) holds the inputs and printed results of Examples 3-1 to 3-3, with the errata of July 1978, and rejections. The printed `a` and open flow are reproduced within 2.5 % and 1 %, `b` within 5 %, `transient_a` within 6 %; the differences come from sums rounded in print, and the Directive's own formulas with those sums return its coefficients. The printed back-pressure lines were drawn by eye: `n` agrees within 0.04 and the open flow within 5.5 %. [`tests/test_gas_deliverability.py`](../tests/test_gas_deliverability.py) adds exact quadratic and power-law data. [`evaluate_gas_deliverability.py`](../evaluation/evaluate_gas_deliverability.py) prints the comparison and the laminar rival.

## Sources and decisions

Opened, as page images: Energy Resources Conservation Board, Alberta, [Directive 034](https://static.aer.ca/prd/documents/directives/Directive034-1975.pdf), *Theory and Practice of the Testing of Gas Wells*, 3rd edition (1975): page 3-4 (Eq. 3-1 and the range of `n`), page 3-21 (modified isochronal test, Eq. 3-12), Examples 3-1 to 3-3 (pages 3-18, 3-22 and 3-25) and the errata sheet of July 1978.

Not opened: Rawlins and Schellhardt (1936), and Houpeurt (1959), the origins of the two forms.

Decisions of this contract: least squares for `n` of `ln q` on `ln d`, the quantity read being the rate; no automatic removal of points; absolute zero for the open flow; pseudo-pressure as an input.
