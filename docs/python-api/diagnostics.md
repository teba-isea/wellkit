# `wellkit.diagnostics`

Two series used to watch a waterflood: Chan's water-oil ratio and its time derivative for a producer, and Hall's pressure integral for an injector. The module is stable, in Python and through [`wellkit.call`](serialization.md#call-with-json-values): see [API stability](../stability.md). It returns numbers and what was left out. It does not say why water is produced or why injectivity changes, and it draws nothing.

| Operation | Computes | Specification |
| --- | --- | --- |
| `chan_diagnostic` | WOR and dWOR/dt against calendar or producing time | [chan-water-oil-ratio](../../specs/chan-water-oil-ratio.md) |
| `hall_plot` | Cumulative pressure-time, cumulative injection and the derivative | [hall-plot](../../specs/hall-plot.md) |
| `hall_slope` | Least-squares slope over a window of cumulative volume | [hall-plot](../../specs/hall-plot.md) |

Both take the rows of [`production_clock.prepare_monthly_history` or `prepare_interval_history`](production-clock.md), so releases, gaps and shut-ins follow that module's rules. [`examples/water_diagnostics.py`](../../examples/water_diagnostics.py) runs both.

## `chan_diagnostic(oil_history, water_history, *, clock, gaps, smoothing_decades) -> ChanDiagnostic`

Give oil and water histories over the same periods, in one volume unit, starting at first production. No argument has a default.

- `clock`: `"calendar"` or `"productive"` age at the middle of each period.
- `gaps`: `"split"` differentiates each run of consecutive usable periods on its own. `"bridge"` differentiates across excluded periods.
- `smoothing_decades`: Bourdet smoothing length in log10 cycles of age.

Each point has `age_days`, `water_oil_ratio`, `water_oil_ratio_derivative_per_day` (signed, or None for a run of one period) and `window_complete`. `excluded` lists each period left out with its reason: `missing_report`, `closed`, `incomplete_coverage`, `missing_volume`, `zero_oil` or `unknown_clock`.

## `hall_plot(injection_history, pressures_psi, *, reservoir_pressure_psi, prior_volume, smoothing_decades) -> HallPlot`

`active_days` of the history are the days of injection. `pressures_psi` has one average injection pressure per row, or None. Use bottomhole pressure: the library does not convert wellhead pressure.

- `reservoir_pressure_psi`: the pressure subtracted from the injection pressure, or `"omitted"`. Omitted, the slope also moves with the injection rate.
- `prior_volume`: volume injected before the first row. It matters to the derivative.

A history in which no period can be used raises `insufficient_points`, and `context["excluded"]` counts the periods by reason. `missing_exposure` means `active_days` is missing.

Each point has `cumulative_volume`, `pressure_integral_psi_days`, `derivative_psi_days` = d(integral)/dln(volume), `window_complete` and `after_omitted_data`.

## `hall_slope(plot, *, start_volume, stop_volume) -> HallSlope`

Fits a line to the points inside the window and returns the slope in psi·days per volume unit, intercept, RMS residual, point count, the volumes actually used and whether data were left out between them. With a reservoir pressure and bottomhole pressures, the slope is the inverse of the average injectivity index. `diagnostics` holds `nonpositive_pressure_difference` when a period inside the fitted line injected at a pressure not above the reservoir pressure: check that both pressures are at one depth and on one reference before reading the slope.

## What these results do not tell you

- The WOR curves of coning and of layer channeling can look alike. Do not diagnose a cause from them alone: see [what the plot cannot distinguish](../../specs/chan-water-oil-ratio.md#what-the-plot-cannot-distinguish).
- Choke, pump and allocation changes move both series with no change in the reservoir.
- The derivative of noisy data carries no information without smoothing, and smoothing biases curved trends. There is no automatic noise estimate: see [the measured limits](../../specs/chan-water-oil-ratio.md#when-the-derivative-stops-being-informative).
- A Hall slope change does not identify skin, fracturing, fill-up, another fluid or a change of reservoir pressure.

## Rejections

Both raise `wellkit.WellkitError` with `invalid_history`, `shape_mismatch`, `invalid_smoothing` or `numeric_range`. `chan_diagnostic` also raises `invalid_clock`, `invalid_gap_policy` and `conflicting_history`; the Hall functions `invalid_pressure`, `invalid_volume`, `invalid_window` and `insufficient_points`.

## Other records

Results and parts of results that the text above does not name.

| Record | What it holds | Fields |
| --- | --- | --- |
| `ChanPoint` | Water-oil ratio of one period at its midpoint age and the ratio's time derivative. | `elapsed_days`, `age_days`, `water_oil_ratio`, `water_oil_ratio_derivative_per_day`, `window_complete` |
| `ExcludedPeriod` | A period left out, identified by the days from the history start to its end. | `elapsed_days`, `reason` |
| `HallPoint` | Cumulative volume and pressure integral at the end of one injection period. | `elapsed_days`, `injecting_days`, `cumulative_volume`, `pressure_difference_psi`, `pressure_integral_psi_days`, `derivative_psi_days`, `window_complete`, `after_omitted_data` |
