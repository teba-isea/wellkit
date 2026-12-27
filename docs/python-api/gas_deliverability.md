# Gas well tests: `wellkit.gas_deliverability`

What open flow and what rate at a given flowing sandface pressure does a multi-rate test give? Every function and record is stable in Python and through [`wellkit.call`](serialization.md#call-with-json-values). The method, domain and sources are in the [specification](../../specs/gas-deliverability.md); [`examples/gas_deliverability.py`](../../examples/gas_deliverability.py) runs it.

Pressures are at the sandface. A wellhead or line pressure is not converted.

## Records and functions

- `FlowPoint(gas_rate_mscf_day=, flowing_pressure_psia=, shut_in_pressure_psia=)`: one flow period. For a modified isochronal test the shut-in pressure is the one before the period.
- `PseudoPressurePoint(gas_rate_mscf_day=, flowing_pseudo_pressure_psia2_cp=, shut_in_pseudo_pressure_psia2_cp=)`: the same in real gas pseudo-pressure, which you compute for your gas.
- `fit_back_pressure(points, stabilized_point=)` returns `BackPressureFit`, `q = C (pr² - pwf²)^n`.
- `fit_laminar_turbulent(points, stabilized_point=)` returns `LaminarTurbulentFit`, `drawdown = a q + b q²`, on either kind of point.
- `rate_at_pressure(fit, flowing_pressure_psia=)` and `rate_at_pseudo_pressure(fit, flowing_pseudo_pressure_psia2_cp=)` return `DeliverabilityRate`.

`stabilized_point` has no default. Pass `None` for stabilized rates of a flow-after-flow test. For an isochronal or modified isochronal test pass the extended flow, with the reservoir pressure as its shut-in value.

## Reading the answer

The open flow is at 0 psia and usually lies beyond the test: `open_flow_over_largest_rate` says by how much. No error is stated, because no independently measured open flow is available. Fit both forms: on the three published examples their open flows differ by up to 18 %.

## Rejections

| `code` | When |
| --- | --- |
| `too_few_points`, `invalid_points` | fewer than two, or not records of one kind |
| `invalid_rate`, `invalid_pressure`, `invalid_pseudo_pressure`, `flowing_not_below_shut_in` | a value outside its domain |
| `shut_in_values_differ` | no `stabilized_point`, and the points have different shut-in values |
| `drawdowns_not_distinct`, `rates_not_distinct` | the line has no slope |
| `exponent_outside_range` | `n` outside 0.5 to 1 |
| `negative_laminar_coefficient`, `negative_turbulent_coefficient` | the rates do not follow `a q + b q²` |
| `invalid_fit`, `inconsistent_fit`, `wrong_drawdown_basis` | a reading of something that is not a matching fit |
