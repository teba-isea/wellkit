# Relative permeability curves: `wellkit.relative_permeability`

You have end points and exponents, or a few laboratory rows, and need the table that [`waterflood.linear_waterflood`](waterflood.md) takes. Every function and record is stable in Python and through [`wellkit.call`](serialization.md#call-with-json-values). The equations, domain and sources are in the [specification](../../specs/relative-permeability.md); [`examples/relative_permeability.py`](../../examples/relative_permeability.py) runs it.

Wellkit does not predict end points or exponents from rock or oil. They come from you.

## Functions

The four end values are always `connate_water_saturation`, `residual_oil_saturation`, `water_end_point` and `oil_end_point`. None has a default.

- `corey(water_saturations=, ..., water_exponent=, oil_exponent=)` returns rows of `waterflood.RelativePermeabilityPoint`.
- `let(water_saturations=, ..., water=, oil=)` does the same with one `LetShape(l=, e=, t=)` per phase.
- `fit_curve(rows, model=, ...)` returns `RelativePermeabilityFit`. `model` is `"corey"` or `"let"`.

## Results of a fit

- `water` and `oil` (`PhaseFit`): `parameters`, each a `FittedParameter` with `value`, `standard_error`, `low` and `high` (95 %); `water_saturations` and `residuals` of the rows used; `degrees_of_freedom`, `residual_standard_error` and `largest_correlation`.
- `curve`: 21 `CurveInterval` rows over the whole mobile range, with `water_low`, `water_high`, `oil_low` and `oil_high`.
- `points`: the central curve, ready for `linear_waterflood`. For a fine table, pass the fitted parameters to `corey` or `let`.
- `measured_range`: outside it the curve is the form, not a measurement.

A fit needs 3 distinct saturations inside the mobile range for Corey and 5 for LET. With so few LET rows the fit is often refused; use Corey or measure more.

The intervals cover only the scatter of the rows about the form. They do not cover the end points, the laboratory method, or whether the core stands for the reservoir. LET parameters trade against each other, so read the curve interval and not each parameter alone.

## Rejections

| `code` | When |
| --- | --- |
| `invalid_end_point` | an end value outside its domain, or no mobile saturation |
| `invalid_shape_parameter` | an exponent or L, E, T outside its range |
| `invalid_saturations`, `invalid_relative_permeability` | not increasing values, or not rows |
| `saturation_outside_curve` | a saturation outside the mobile range |
| `end_point_mismatch` | a row at an end that disagrees with the end points, or a row inside the range more than 5 % above its end point, as swapped end points give |
| `unknown_model` | `model` is not one of the two |
| `too_few_points` | fewer distinct saturations than parameters plus 2 |
| `fit_at_limit` | the best parameter is a limit of its range |
| `parameters_not_determined` | the rows leave a parameter free or its interval too wide |
| `fit_not_converged` | the search did not converge |
