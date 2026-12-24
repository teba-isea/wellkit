# chan-water-oil-ratio

## Status and scope

Stable contract of `diagnostics.chan_diagnostic`, in Python and `wellkit.call`. It returns the water-oil ratio (WOR) of a producing well and its time derivative against producing time, the two series of Chan's diagnostic plot. It does not draw the plot and it names no mechanism.

The method is a ratio of two volumes and its derivative by the stable Bourdet stencil, a simple definition under the [stability policy](../docs/stability.md#promotion-to-stable). Chan's paper was not read, and the published check is one digitised simulation figure: it checks the definition and its size, not any field. The period midpoint, the gap rules and the exclusions are conventions that Wellkit defines; `gaps` and `smoothing_decades` have no default.

## Inputs

- `oil_history`, `water_history`: rows of `production_clock.prepare_monthly_history` or `prepare_interval_history`, over the same periods, in one volume unit. No period may be removed from a history. Ages count from its start, so it should start at first production. For the calendar clock, periods before the first known data can be left without reports. The producing clock cannot be recovered that way: without exposure from the first day it is unknown.
- `clock`: `"calendar"` or `"productive"`. Required.
- `gaps`: `"split"` or `"bridge"`. Required.
- `smoothing_decades`: smoothing length of the derivative in log10 cycles of age, 0 or more. Required.

Rates enter through the history: a rate over a period is its volume over its exposure.

## Rules

WOR is water volume over oil volume in one period. Both share the exposure, so the ratio does not depend on the clock. The age is the midpoint of the period: `calendar_age_days` or `productive_age_days` of the history row.

A period is excluded, with the first reason that applies, in this order: `missing_report`, `closed`, `incomplete_coverage`, `missing_volume`, `zero_oil`, `unknown_clock`. The producing clock is unknown from the first period whose active days are unknown. A period with zero water and positive oil is kept with WOR 0.

The derivative is dWOR/dt = (dWOR/dln t) / t, per day. dWOR/dln t comes from `series.bourdet_derivative` (contract [log-time-derivative](log-time-derivative.md)). `"split"` differentiates each run of consecutive kept periods on its own. `"bridge"` differentiates all kept periods as one run. A run of one period has no derivative. The sign is kept: a falling ratio gives a negative derivative, which a logarithmic axis cannot show.

`window_complete` is true when the point is inside its run and the run holds data at least `smoothing_decades` before and after it. Otherwise the stencil is shorter than requested.

## Outputs

`ChanDiagnostic(clock, gaps, smoothing_decades, points, excluded)`. Each `ChanPoint` has `elapsed_days`, `age_days`, `water_oil_ratio`, `water_oil_ratio_derivative_per_day` (or None) and `window_complete`. Each `ExcludedPeriod` has `elapsed_days` (days from the history start to the end of the period) and `reason`.

## Rejections

`invalid_clock`, `invalid_gap_policy`, `invalid_smoothing`, `invalid_history` (not prepared rows, empty, or a period removed), `shape_mismatch` (the histories cover different periods), `conflicting_history` (different active days for oil and water), `numeric_range`. An excluded period is a result, not a rejection.

## Cases and acceptance

[Cases](cases/chan-water-oil-ratio.json):

- Hand-worked periods with zero water, zero oil, a missing report and unknown exposure.
- Seright 1997, Fig. 14: WOR and WOR' digitised from the figure. The WOR readings, interpolated in log-log coordinates onto 10-day periods with smoothing 0.05 decades, give the plotted WOR' within 25 %. The measured median ratio is 1.03 and the range 0.90 to 1.13. The reading error of a value is 5 %, and a derivative from two readings carries about 20 %.

`evaluation/evaluate_water_diagnostics.py` checks a power law against its analytic derivative, within 1 % for WOR proportional to t squared on 10-day periods. A synthetic well with four shut-in periods and two choke changes recovers the same derivative on the producing clock.

## When the derivative stops being informative

Measured with the script above on a power law WOR with exponent b, 3650 days of equal periods, and independent lognormal noise of the given size on every oil and water volume. Median absolute relative error and fraction of points with the wrong sign, over 20 seeds, at points older than 100 days with a complete window:

| b | Period | Noise | Smoothing 0 | Smoothing 0.1 | Smoothing 0.2 | Smoothing 0.4 |
| --- | --- | --- | --- | --- | --- | --- |
| 0.5 | 1 day | 5 % | 9852 %, 50 % | 30 %, 1 % | 15 %, 0 % | 9 %, 0 % |
| 0.5 | 30 days | 5 % | 342 %, 39 % | 30 %, 1 % | 16 %, 0 % | 9 %, 0 % |
| 0.5 | 30 days | 20 % | 1377 %, 48 % | 117 %, 28 % | 64 %, 14 % | 35 %, 1 % |
| 2 | 1 day | 5 % | 2464 %, 49 % | 9 %, 0 % | 15 %, 0 % | 67 %, 0 % |
| 2 | 30 days | 5 % | 86 %, 23 % | 9 %, 0 % | 17 %, 0 % | 72 %, 0 % |
| 2 | 30 days | 20 % | 344 %, 39 % | 35 %, 1 % | 28 %, 0 % | 72 %, 0 % |

Without smoothing, noisy data give a sign that is close to a coin toss. Smoothing also biases a curved ratio: for a power law and data on both sides a distance L decades away, the relative bias is sinh(x)/x − 1 with x = b L ln 10, about 67 % for b = 2 and L = 0.4. No single smoothing length is right for every well. The table is synthetic and says nothing about correlated errors such as allocated production or well tests held over several periods.

## What the plot cannot distinguish

Seright (1997) simulated water coning and multilayer channeling and found that the WOR and WOR' curves of one can be mistaken for those of the other. In that study a coning case with a low ratio of vertical to horizontal permeability and a small drainage area gave a rapidly rising WOR with positive derivative slope, which Chan's method reads as channeling. Multilayer channeling gave negative derivative slopes, which it reads as coning. The report concludes that the plots should not be used by themselves to diagnose the cause.

A change of choke, pump speed or lift changes drawdown and can change the ratio with no change in the reservoir. Back-allocated volumes repeat a test ratio and then step. Neither can be told apart from reservoir behavior in these two series.

## Sources and decisions

- Seright, R. S. (1997), Improved Methods for Water Shutoff, annual technical progress report, U.S. DOE, [OSTI 555333](https://www.osti.gov/servlets/purl/555333). Read: the water/oil ratio diagnostic section of chapter 2 in part and its Figs. 11 to 14, by OCR of the scan. No formula for its WOR' was found, so its differencing scheme is unknown.
- Chan, K. S. (1995), Water Control Diagnostic Plots, SPE 30775, doi:10.2118/30775-MS. Not read (paywalled). The method is taken as Seright reports it: WOR and its time derivative against time on logarithmic axes.
- Wellkit decisions: the period midpoint as age, the Bourdet stencil and its smoothing, the gap rules and the exclusions.
- Open code checked on 2026-12-24. pyResToolbox 3.10.3 (ratio fits of WOR in its decline and CRM modules) and pywaterflood 0.4.0 (capacitance-resistance, Buckley-Leverett) have no Chan series. [wellcast](https://github.com/olaflaitinen/wellcast) (MPL-2.0, commit ce324eb) has one: calendar days, medians in 40 logarithmic bins and a central difference, dropping periods without both oil and water; it also names a mechanism. On daily WOR proportional to t squared with 5 % noise its median error was 2 %, because each bin takes the median of many days.
