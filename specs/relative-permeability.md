# Water and oil relative permeability curves, Corey and LET

The contract is stable, in Python and `wellkit.call`, and implemented as `relative_permeability.corey`, `let` and `fit_curve`. No table of laboratory measurements with its end points has checked the fit.

## Inputs

- `connate_water_saturation` (`Swi`) and `residual_oil_saturation` (`Sor`), fractions from 0 to 1, with `1 - Sor > Swi`. Required.
- `water_end_point` (`krw°`, at `1 - Sor`) and `oil_end_point` (`kro°`, at `Swi`), above 0 and at most 10, both on one base permeability. Required. The limit of 10 is that of [linear waterflood](linear-waterflood.md).
- For the curves, `water_saturations`: 1 to 2000 increasing values from `Swi` to `1 - Sor`.
- For Corey, `water_exponent` and `oil_exponent`, above 0 and at most 20. For LET, one `LetShape(l=, e=, t=)` per phase with `1 ≤ L ≤ 20`, `0 < E ≤ 1000` and `0.5 ≤ T ≤ 20`.
- For the fit, `rows` of `waterflood.RelativePermeabilityPoint` and `model`, `"corey"` or `"let"`.

## Equations

Water saturation is normalized over the mobile range:

```text
S = (Sw - Swi) / (1 - Swi - Sor)
```

Corey:

```text
krw = krw° S^nw
kro = kro° (1 - S)^no
```

LET, Lomeland, Ebeltoft and Thomas (2005), equations 1 to 3:

```text
krw = krw° S^Lw / (S^Lw + Ew (1 - S)^Tw)
kro = kro° (1 - S)^Lo / ((1 - S)^Lo + Eo S^To)
```

## Fit

Each phase is fitted alone by nonlinear least squares on relative permeability, not on its logarithm, with equal weights. The search is over the logarithms of the parameters (`scipy.optimize.least_squares`, several starts for LET). The end points are held: they have a physical meaning and are measured. Only rows with `0 < S < 1` count. A row at `S = 0` or `S = 1` must agree with the end points within 1e-6.

With `m` counted rows, `p` parameters, residual sum of squares `R` and `J` the derivatives of the fitted curve with respect to `ln θ`, the covariance of `ln θ` is `R / (m - p) (J'J)^-1`. Each parameter has the interval `θ exp(± t σ)`, with `σ` the standard error of `ln θ`, with `t` Student's value at 97.5 % and `m - p` degrees of freedom. Corey's curve is monotonic in its exponent, so its interval is that of the exponent. The LET interval is the delta method on `ln(k / (k° - k))`. All are approximate intervals of the mean curve, not of a new measurement, and are not simultaneous.

## Rejections

- `invalid_end_point`, `invalid_shape_parameter`, `invalid_saturations`, `unknown_model`, `invalid_relative_permeability`.
- `saturation_outside_curve`: a saturation below `Swi` or above `1 - Sor`.
- `end_point_mismatch`: a row at an end of the mobile range that disagrees with the end points, or a row inside it with a value more than 5 % above its end point. The curves are monotonic; the 5 % margin for noise is a Wellkit decision. Swapped end points are refused only when a row reaches that far.
- `too_few_points`: fewer than `p + 2` distinct saturations inside the range, 3 for Corey and 5 for LET.
- `fit_at_limit`: the best value of a parameter is a limit of its range. No interval would mean anything there.
- `parameters_not_determined`: the derivatives are not independent (smallest singular value at most 1e-7 of the largest), or a 95 % interval spans more than a factor of 100 on each side.
- `fit_not_converged`.

## Cases and acceptance

[Cases](cases/relative-permeability.json): closed forms in `Decimal`, a Corey fit of noisy synthetic rows solved by golden section, and a published waterflood. Curves agree within 1e-12 and the fit within 1e-6, relative.

The published case is a worked example with Corey exponents of 2. Its front saturation, front water cut and breakthrough volume agree within 6e-4 with `linear_waterflood` on a table of 2000 rows from `corey`, for oil of 2 and 20 cP. With 201 rows the front water cut at 20 cP is 0.002 low, because the front falls between rows.

LET has no published numeric case. It is checked against its closed form and its symmetric case (`E = 1`, `T = L`, half the end point at `S = 0.5`).

pyResToolbox 3.10.3 (GPL-3.0, only called) gives the same Corey and LET tables within 2e-12, and the same two Corey exponents from the noisy rows within 1e-8. It was not compared for uncertainty.

## How far to trust the intervals

[The evaluation](../evaluation/evaluate_relative_permeability.py) adds Gaussian noise of 0.01 to synthetic curves, 400 times, and counts how often the 95 % interval holds the true value. It is the best case: the form is exact and the noise equal at every saturation.

| Form | Rows | Parameter intervals | Curve intervals | Refused |
| --- | --- | --- | --- | --- |
| Corey | 3 to 12 | 92 to 96 % | 92 to 96 % | none |
| LET | 5 | 91 to 95 % | 92 to 93 % | 33 % |
| LET | 8 | 92 to 97 % | 93 to 94 % | 7 % |
| LET | 15 | 93 to 95 % | 93 to 94 % | 2 % |

LET coverage counts only the fits that were not refused. Real rows that come from one flood are not independent, and neither form is exact for a rock, so real intervals are too narrow by an unmeasured amount.

## Limits

- No capillary pressure, hysteresis, temperature dependence, gas or immobile water above `Swi`.
- A rock whose water starts to move above `Swi` needs that saturation as `Swi` for the water curve, which changes the oil curve too. There is no separate critical water saturation.
- Outside the measured saturations the curve is the form and nothing else. `measured_range` says where the rows were.
- End points are not fitted and their error is not carried into the intervals.

## Sources and decisions

- F. Lomeland, E. Ebeltoft and W. H. Thomas (2005), A new versatile relative permeability correlation, [SCA2005-32](https://www.jgmaas.com/SCA/2005/SCA2005-32.pdf). Read. It gives `L ≥ 1`, `E > 0` and `T ≥ 0.5` as experience; Wellkit makes them limits.
- A. T. Corey (1954), Producers Monthly 19, 38-41. Not read; the power form is taken as the paper above describes it, a power law with one parameter.
- [OILANY](https://www.oilany.com/en/oilknowledge/buckley-leverett-theory.html), the worked example. It names no author, so it supports a numeric case and no formula.
- Decisions of Wellkit: the upper limits of the parameters, `p + 2` rows, the factor of 100, equal weights on relative permeability, and fitting the phases apart.
