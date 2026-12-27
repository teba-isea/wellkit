# Methods for monthly production forecasts

[Methods by task](methods.md)

Start with surface oil totals per calendar month. Set the cutoff and retain
the data available at the forecast cutoff. Track missing reports, measured zeros and
partial reporting periods separately. Run the [synthetic example](../examples/production_methods.py)
to try multiple methods on a shared history.

| Question | Wellkit method | What to check |
| --- | --- | --- |
| What happens if the last average daily rate continues? | `production.persist_monthly` | Data age, interruptions and zeros. |
| How does a chosen decline curve project? | `production.forecast_monthly` with exponential, hyperbolic, harmonic or FreeB | Fit domain, window and diagnostics. `decline.forecast` also projects Duong, SEPD and PLE with known parameters; `decline.fit_rate_time` and `decline.fit_monthly_rate_window` [fit them](python-api/decline.md#duong-sepd-and-ple-fits). |
| How does emphasizing recent history change the forecast? | `decline.WeightedExponential` | Declare a half-life in months and evaluate on reserved data. |
| How does matching the last volume change the forecast? | `production.compare_monthly` | Keep the fitted, rescaled and persistence projections. Check the last month's residual. |
| How can I fit after a documented restart? | Set `start` in `production.forecast_monthly` | Use operating evidence available at the cutoff. A single zero or jump has an unknown cause. |
| What if production jumped recently and the fit is refused? | `production.forecast_monthly_with_fallback` | With `source="assumed_decline"` it assumes a decline and fits nothing. Read the [rule and its limits](../specs/monthly-assumed-decline.md#evidence-and-limits). |
| How do I forecast many wells, including those whose fit is refused? | `production.forecast_monthly_with_fallback` | Read `source` and `diagnostics` before using the volumes, and [where it is weak](#which-monthly-forecast-to-use). |
| What volume does a declared uptime imply? | `production.forecast_monthly_with_availability` | Fit equivalent volumes, declare future availability and check the quality of the hours. |
| How can I apply coefficients learned on comparable wells? | `production.project_monthly_from_recent_rates` | Declare a triple per month. Record the origin, well age and horizon of the coefficients. |
| How can I estimate variation using past errors? | `production.volume_prediction_interval` | Use comparable expired forecasts and check coverage on a separate sample. Calibrate totals directly. |

To compare windows, use the same fit with each preselected `start`. To average
forecasts, check that dates match and apply explicit weights to the volumes.
Evaluate the combination as a separate method. If a fit is rejected,
`production.compare_monthly_or_persistence` can retain the baseline together
with its review code.

## Compare forecasts

In Wellkit Lab's final comparison on Texas oil leases, the fallback policy
forecast 12 % below reported production at 6 months and 14 % below at
12 months. Recipe P fit coverage was 82 %. These figures belong to
Recipe P as the only fit and not to [the current default](#which-monthly-forecast-to-use). The policy does not forecast
added wells. These are aggregate results from one field comparison, and its
inputs and runner are not in this repository. See the [policy and result fields](python-api/production.md#monthly-forecast-with-fallback).

Use the same forecast cutoffs, inputs available at each cutoff and observed
volumes for each method. Compare predictions of reported production with
later reports. An operating-hours scenario describes volume for the future
availability you supplied.

## Which monthly forecast to use

Use `forecast_monthly_with_fallback` with its default, `"recommended"`. Today that is `"blended_decline"`, the
mean of the fitted decline curve and the recent rate, which declines as similar leases did. A minor release
may move `"recommended"` to a better method, with a changelog entry. `"lease_scaled"` keeps the same calculation
in every release.

One sealed test of Wellkit Lab, run on 24 December 2026 on Texas oil leases that no study had used, with
19,516, 19,859 and 19,771 leases scored:

| Months ahead | Median error of a lease | Total error | Total forecast | `lease_scaled`: median / total / bias |
|---:|---:|---:|---:|---:|
| 6 | 29.06 % | 28.65 % | 2.5 % too little | 31.61 / 30.89 / -6.15 % |
| 12 | 34.58 % | 34.05 % | 9.0 % too little | 36.86 / 36.02 / -12.42 % |
| 24 | 40.55 % | 36.36 % | 10.5 % too little | 42.77 / 37.59 / -12.79 % |

The published figures at 6 and 12 months used a table that falls up to 2.2 points a year faster. Wellkit
ships the table of the 24-month test.

It speaks for leases with 24 or more reported months that still reported near the cut-off. The leases
were new, the period was not. Not tested: beyond 24 months, shorter histories, cut-offs other than
December, gas, offshore. It gives no range of error and does not know if a well will stop.

- **It forecasts too little in total** at the three horizons.
- **The test stops at 24 months.** Beyond 24 months nothing is claimed. This rule failed its own
  confirmation at 60 months. Expect a low total. The declining rate fades, so far ahead the forecast tends
  to half of the fitted curve. Do not use it for reserves. The result has the code `beyond_tested_horizon`.
- **A file that is cut makes an old well look new.** If an old well arrives with only its last 30 months,
  Wellkit cannot know it and declines the recent rate 36 % a year instead of 8.5 %. Suppose the cut changes
  neither the curve nor the fallback, the fallback starts from a flat rate, and curve and fallback give the
  same volume in every month once the right row has declined the fallback. Then 24 months come out 15 % lower in total and month 24 comes out 26 % lower.
  Without a curve they come out 29 % and 51 % lower. Send at least the last
  60 months of each well. `recent_start_assumed` means: check that the well really started there. If the file
  is cut, send all 60 months or use `lease_scaled`.
- **A new well steps up.** When it reaches its 36th and 48th report its row changes. If the new report changes
  nothing else, month 24 of a well without a curve then rises 33 % and 55 %. With a curve it rises half as
  much, about 16 % and 28 %, where curve and fallback give the same volume in month 24 before the change.
  This is the tested rule.

On the same leases, at 24 months, pyResToolbox with Wellkit's fallback had a median of 45.80 % and a total
error of 45.62 %. [Exact rules](../specs/monthly-blended-decline.md).

> **`"recommended"` is now `"blended_decline"`, so default forecasts change.** Pass `method="lease_scaled"`
> to keep the former numbers, to the last bit on the same platform, NumPy and SciPy. Another build of them can stop
> a curve fit at a slightly different point: in our tests volumes then differed by up to 0.023 %.
> **If you calibrated `volume_prediction_interval` with the former default, that calibration does not
> describe the new forecasts.** Do one of two things. Keep `method="lease_scaled"` in the forecast and keep
> your calibration. Or rebuild it: for each past cut-off, run `method="blended_decline"` with only the reports
> available then, for the same number of months, and replace `forecast_bbl`. `observed_bbl` stays.
> `scale_bbl` stays unless you took it from the forecast. Never mix methods in one calibration.
> `result.method` says which one made each forecast, and saving it with the calibration avoids this next time.
> Wellkit cannot detect the mix.

**Coming from 0.7.0?** Its default, `starting_rate_range="auto"`, is not in 0.8.0. `method="lease_scaled"` gives the
numbers of `starting_rate_range="lease_scaled"`, not those of that default. A calibration made with the default of
0.7.0 has to be rebuilt. See the [changelog](../CHANGELOG.md#080).

### Earlier test of `lease_scaled`

This test ran while `"lease_scaled"` was the default.

The tables below name two methods that Wellkit no longer has. `"auto"` used the starting-rate range
of `"lease_scaled"` only for leases that had passed 10,000 bbl/d, and 10 to 10,000 bbl/d for the
others. `"average"` was the mean, month by month, of the `"lease_scaled"` curve and the fallback. It was a
little closer at six months. In recent cut-offs its total error was higher from 24 months on.

Wellkit Lab compared the three in one sealed test on 30,000 Texas oil leases that no study had used.
The rules, the forecasts and their hashes were fixed before the reported volumes were opened.
The history ended in October 2025 and the forecast months were January to June 2026. The data
and the runner are not public.

| Six months, 26,855 leases | Median error per lease | Total error | Bias |
| --- | ---: | ---: | ---: |
| `"auto"`, the default in 0.7.0 | 36.40 % | 30.59 % | -8.23 % |
| `"lease_scaled"`, the default then | 31.78 % | 30.46 % | -7.98 % |
| `"average"` | 29.96 % | 29.52 % | -3.20 % |

The error of a lease is the sum of its absolute monthly errors over its reported oil. The
total error does the same over all leases. A negative bias is a forecast below reported
production. The median covers the 21,293 leases that reported oil in those months. On the same leases the
median of pyResToolbox 3.10.3 was 34.16 % when it repeats the last rate after a failed fit, and 33.42 % when it
takes Wellkit's fallback.

### Longer horizons

A later exploratory study compared the choices on 7,200 other Texas leases, with cut-offs from 2005 to 2023 (Wellkit Lab, records not public).

| Months ahead | `"lease_scaled"` against `"auto"` | `"average"` against `"lease_scaled"` |
| --- | --- | --- |
| 6 | Better in median and total | Better in both. Supported by the study's rule |
| 12 | Better in both | Undecided. Lower median, but in months 7 to 12 up to 0.8 points more total error |
| 24 | Better in both | Contradicted. 2.2 points more total error in months 13 to 24, cut-off 2023 |
| 60 | Better in both | Contradicted. 4.6 points more total error, cut-off 2020 |
| 120 | Better in both | Contradicted. 5.2 points more total error and 3.0 in the median, cut-off 2015 |

The comparison with `"auto"` was made after the other results were known. Its gain is large in
the median, 3.9 to 8.9 points, and small in the total, 0.1 to 0.7. The fallback has a flat
base, so it ends too high at long horizons and takes the average with it.

These leases were all still reporting in 2021 or later. Such survivors decline more slowly
than leases in general, so the figures probably favour the average and make the curves look
too low. A request to `lease_scaled` for more than six months gets the code `beyond_tested_horizon`. The method never changes with `months`: a month has the same volume whatever horizon
you ask for.

### Where `lease_scaled` is weak

- **Beyond six months.** This test does not cover it. The error was larger in the exploratory study above, and the
  result has the code `beyond_tested_horizon`.
- **It has no range of error.** Ranges built from past errors failed their own test, so none is offered.
- **It forecasts too little.** The bias was -8 % at six months. At 60 and 120 months the total
  ended 18 to 27 % below reported production, on leases that survived.
- **Under 1 bbl/d.** The median error was 74.9 %, and Equinor DCA had 73.5 %. A quarter of these
  leases were not scored, because they missed a report.
- **10 to 100 bbl/d.** There is no gain: the median was 24.5 % with `"auto"` and with `"lease_scaled"`.
- **2023-2024.** In an exploratory study its median error was above that of pyResToolbox with this same
  fallback, by 0.3 points at 6 months and 2.2 at 12. That test covers the first
  half of 2026.
- **Twelve months in Brazil.** On onshore wells its median error was 1.6 and 2.2 points above
  that of the same rival, in two periods.
- **Gas and offshore wells.** The sealed test had neither.
- **After a zero or a low last month.** Of the 6,514 scored leases whose last report was zero, 81 %
  produced no oil in the six months. After a low last month the median error was 59.5 %, against 24.8 % after
  an even one. The codes `last_report_zero` and `last_month_low` mark these histories.
- **Leases that stop reporting.** 3,145 of the 30,000 missed at least one of the six months and
  were left out. The forecast assumes that production continues.
- **Pumped heavy oil and wells that receive diluent.** These studies did not separate them.

## Starting-rate range for small oil leases

This earlier study compared the `"lease_scaled"` curve with Recipe P, whose starting rate lies
between 10 and 10,000 bbl/d. The first of them became `"lease_scaled"`. The study defined small as under
10 bbl/d on average across the last three reported months, and it gives no reason to
prefer the scaled range on large leases.

A six-month test drew 5,000 Texas oil leases, scored 4,469, and dropped
531 because a month was missing. Among the scored leases with production,
median error per lease fell from 37.1 % to 32.6 %. Total
absolute error divided by observed oil for the small leases fell from
62.1 % to 59.1 %. Overall total error was practically equal, at 32.43 %
and 32.29 %. Forecasts for the small leases still came out 21 % low in total.

A rehearsal on earlier leases failed the total-bias condition because two
very large leases moved the total further below reported production. The
test covered six months of Texas oil leases, with simulated reporting delays.
[Method and result fields](python-api/production.md#monthly-forecast-with-fallback).

[Python reference](python-api/production.md) · [Contract and synthetic cases](../specs/monthly-forecast-methods.md)
