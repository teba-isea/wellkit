# hall-plot

## Status and scope

Stable contract of `diagnostics.hall_plot` and `diagnostics.hall_slope`, in Python and `wellkit.call`: Hall's cumulative pressure-time against cumulative injection for one injector, the slope over a window the caller chooses, and the derivative of Izgec and Kabir. It draws nothing and names no cause.

The method is a sum, a least-squares line and a derivative by the stable Bourdet stencil, simple definitions under the [stability policy](../docs/stability.md#promotion-to-stable). Hall's and Izgec and Kabir's papers were not read, the published checks are coarse digitised figures and the field case needs one fitted constant: they check the definition and its size, not the fidelity of any field. The period sums, the handling of missing data and the window are conventions that Wellkit defines.

## Inputs

- `injection_history`: rows of `production_clock.prepare_monthly_history` or `prepare_interval_history` of the injected volume. `active_days` are the days of injection. No period may be removed.
- `pressures_psi`: one value per row, the average injection pressure over the days of injection, or None.
- `reservoir_pressure_psi`: a pressure of 0 or more, or the string `"omitted"`. Required. It shares the reference, absolute or gauge, of the injection pressures.
- `prior_volume`: volume injected before the first row, in the history's unit, 0 or more. Required.
- `smoothing_decades`: smoothing length of the derivative in log10 cycles of cumulative volume, 0 or more. Required.

## Rules

For each period with data the integral adds (p − pe) × injecting days, and the cumulative volume adds the period's volume. p is the injection pressure and pe the reservoir pressure. With `"omitted"` it adds p × injecting days.

For steady radial single-phase flow with constant pressure at the outer radius, the integral of (pwf − pe) over time equals the cumulative injection times 141.2 B μ ln(re/rwa) / (k h), in field units: psi, days, barrels, cp, md and ft. So the slope is (pwf − pe)/q, the inverse of the injectivity index. Under `"omitted"` the slope is pwf/q = 1/J + pe/q, with J the injectivity index, so a change of rate bends the curve with no change of the well. With wellhead pressure the slope also carries friction and hydrostatic head.

A period is excluded, with the first reason that applies: `missing_report`, `closed`, `incomplete_coverage`, `missing_volume`, `missing_exposure`, `missing_pressure`. A closed period injects nothing and adds zero. The other reasons hide data: the period adds to neither axis, later points carry `after_omitted_data`, and their cumulative values are lower than the true ones. Slopes between kept points are unaffected. A negative pressure difference is kept and lowers the integral.

The derivative is d(integral)/dln(W), with W the cumulative volume including `prior_volume`, from `series.bourdet_derivative`. Periods that add no volume have none. It depends on `prior_volume` and, after omitted data, on the understated W. At constant injectivity with `prior_volume` 0 and complete data it equals the integral. The integral starts at the first row, so the two are comparable only when the history starts at first injection.

A history in which no period can be used is refused, so an empty plot is never returned.

`hall_slope` reports `nonpositive_pressure_difference` in `diagnostics` when a period inside the fitted line injected for some days at a pressure not above the reservoir pressure. The first point of the window only sets the level of the line and is not counted. Nothing is reported when the reservoir pressure is `"omitted"`. The slope is still returned. This is a Wellkit decision: the steady radial relation above needs the injection pressure to exceed the reservoir pressure.

`hall_slope` fits integral = intercept + slope × volume by ordinary least squares to the points with `start_volume ≤ cumulative volume ≤ stop_volume`. It returns the range of data used and extrapolates nothing.

## Outputs

`HallPlot(reservoir_pressure_psi, prior_volume, smoothing_decades, points, excluded)`. Each `HallPoint` has `elapsed_days`, `injecting_days`, `cumulative_volume`, `pressure_difference_psi`, `pressure_integral_psi_days`, `derivative_psi_days` (or None), `window_complete` and `after_omitted_data`. `HallSlope(slope_psi_days_per_volume, intercept_psi_days, rms_residual_psi_days, point_count, first_volume, last_volume, spans_omitted_data, diagnostics)`.

## Rejections

`invalid_pressure`, `invalid_volume`, `invalid_smoothing`, `invalid_history`, `shape_mismatch`, `invalid_window`, `insufficient_points` (fewer than two distinct volumes in the window, or no usable period in the history), `numeric_range`.

## Cases and acceptance

[Cases](cases/hall-plot.json):

- Hand-worked periods with a shut-in, a missing report and a missing pressure.
- The least-squares line over three of those points, worked by hand: slope 45/38, intercept 1000/19, RMS residual sqrt(114e6)/38.
- A field case, Milne Point polymer injector J-23A. Daily rate and tubing pressure were digitised from one figure and the Hall plot from another of the same DOE report. The report does not state the reservoir pressure or its bottomhole pressure, so one constant is added to the tubing pressure to match the curve at 2,200,000 bbl (241 psi). The level there is therefore fitted. What is checked: from 1,500,000 bbl the integral is within 3 % of the published curve, and the slope from 1,500,000 to 2,200,000 bbl within 4 %. Perturbing the digitised inputs (rates scaled to the axis volume or 8 % down, 100 psi of pressure noise) moves these by up to 2.3 % and 4 %. About a quarter of that slope is the fitted constant over the rate.
- The same case does not agree at middle volumes. With the constant above the integral is 46 % high at 100,000 bbl (about 8,000 psi-days, inside the reading error of the curve), within 1 % at 200,000 bbl, and up to 14 % low between 400,000 and 900,000 bbl. Scaling the rates to the axis volume, which sum to 3.8 % more than it, leaves up to 11 % there. The rest is unexplained: the report's pressure may include a term that changes with rate, which one constant cannot carry.
- The derivative, Arnold 2021, Fig. 5 (well TK-0195): HI and DHI are plotted together. d(HI)/dln(W) of the digitised HI, with smoothing 0.05 decades, is within 20 % of the median DHI marks from 1,000,000 to 5,000,000 bbl. HI is visible only in places and the marks scatter widely, so this checks the definition and its size, not local features.

It is also checked against the closed form at constant injectivity, within 1 %.

## Noise

Measured with `evaluation/evaluate_water_diagnostics.py`: 200 periods of 10 days at 500 bbl/d, injectivity 2.5 bbl/d/psi, independent normal noise on each pressure, 20 seeds. Median absolute relative error:

| Pressure noise | Derivative, smoothing 0 | Derivative, smoothing 0.1 | Derivative, smoothing 0.2 | Slope from 500,000 to 1,000,000 bbl |
| --- | --- | --- | --- | --- |
| 10 psi | 2 % | 1 % | 4 % | 0.4 % |
| 50 psi | 12 % | 3 % | 4 % | 2 % |
| 200 psi | 49 % | 12 % | 9 % | 9 % |

The pressure difference here is 200 psi. Errors in the reservoir pressure are not random noise: they shift every slope by the same error over the rate.

## What the plot cannot distinguish

A rising or falling slope does not identify skin damage, plugging, fracturing, fill-up, a change of injected fluid or viscosity, rising reservoir pressure around the injector or injection out of zone. The relation assumes steady radial single-phase flow.

## Sources and decisions

- Read for the equation: Dalimunthe and others, [J. Phys. Conf. Ser. 1402 055104](https://doi.org/10.1088/1742-6596/1402/5/055104) (2019), section 1.5, the integral of (pw − pe) dt and its slope.
- Read for the derivative: Arnold, [proceedings of the Joint Convention Bandung 2021](https://www.iagi.or.id/web/digital/52/JCB-2021-Paper-41.pdf), Eqs. 6 and 7: the integral of (pbhi − pr) dt, its slope, and the derivative d(HI)/dln(Winj), attributed to Izgec and Kabir. Its Eq. 6 is pseudosteady: the pressure is the average reservoir pressure and the slope has ln(re/rw) − 0.75 + s, while the relation above, from Dalimunthe and others, takes the pressure at the outer radius and ln(re/rwa). Give the pressure that matches the relation you use to read the slope. Eq. 7 approximates the derivative by a forward difference; Wellkit uses the Bourdet stencil.
- Field case: Dandekar, A. and others (2023), final report for award FE0031606, [OSTI 1916626](https://www.osti.gov/servlets/purl/1916626), Figs. 5.4.9 and 5.4.11.
- Not read (paywalled or refused): Hall, H. N. (1963), World Oil; Izgec, B. and Kabir, C. S. (2009), SPE Res. Eval. Eng. 12, 116-123; Silin and others (2005), SPE 93879 and SPE 95685.
- Wellkit decisions: period sums, the handling of missing data, the Bourdet stencil for the derivative and the least-squares window.
- Open code checked on 2026-12-24. pyResToolbox 3.10.3 and pywaterflood 0.4.0 have no Hall plot. [wellcast](https://github.com/olaflaitinen/wellcast) (MPL-2.0, commit ce324eb) has one, with a two-slope breakpoint search: on a four-day constant case with one missing pressure it counts that day's volume and adds no pressure, without saying so. GEA-Program (MPL-2.0) has one that takes the first pressure as reservoir pressure when none is given and words a reading from the ratio of two half-record slopes (read, not run).
