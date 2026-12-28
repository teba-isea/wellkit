# `wellkit.production`

Use [the multiphase module](multiphase.md) to compose associated
phases from the projected oil volumes.


## Several horizons and scores

`back_forecast_horizons(histories, as_of=, horizons=(6, 12))` returns one `BackForecast` per horizon and computes each curve once. `score_back_forecast(records, as_of=)` compares the curve, the leave-one-well-out weight, the default weight, the last rate and the three-month average: median and total error and bias.
## Daily volumes to months

`monthly_volumes_from_daily(days, *, through, absent_day="unknown") -> MonthlyTotals` sums
`(date, volume)` pairs by calendar month and gives the forecast only the months in which every
day is known. It never estimates a day. One call is one well or lease and one phase, in one unit.
The [spec](../../specs/daily-to-monthly.md) states the whole rule and the refusals.

```python
from datetime import date, timedelta
from wellkit import production

first = date(2024, 1, 1)
days = [(first + timedelta(n), 100) for n in range(91)]  # January to March
del days[44]                                             # 14 February has no row
days += [(date(2024, 4, n), 90) for n in range(1, 11)]

totals = production.monthly_volumes_from_daily(days, through=date(2024, 4, 10))
assert [row.exclusion for row in totals.months] == [None, "missing_days", None, "in_progress"]
assert totals.as_of == date(2024, 3, 31)
forecast = production.forecast_monthly_with_fallback(totals.history, as_of=totals.as_of, months=12)
assert forecast.fit_failure_code == "missing_month"
```

**Leaving out a month after the peak makes the forecast with fallback use the recent rate instead of
a curve.** `forecast_monthly_with_fallback` reports `missing_month` as its `fit_failure_code`. You have two honest ways out. Declare
`absent_day="closed"` when an absent day really was a closed well. Or add a row for the day with
your own estimate, which is then your data:

```python
closed = production.monthly_volumes_from_daily(days, through=date(2024, 4, 10), absent_day="closed")
assert [row.exclusion for row in closed.months] == [None, None, None, "in_progress"]
estimated = days + [(date(2024, 2, 14), 100)]
assert production.monthly_volumes_from_daily(estimated, through=date(2024, 4, 10)).months[1].exclusion is None
```

- `through` is the last day whose report should have arrived. Later rows are ignored.
- A volume of 0 is a measurement. `None` is unknown; turn a pandas NaN into `None`.
- With `"closed"`, an absent day adds 0 only between the first and last row, in a month with a row.
- Each row of `months` holds `reported_days`, `zero_days`, `null_days`, `absent_days`,
  `reported_volume` and `exclusion`: `in_progress`, `no_reports`, `missing_days` or `None`.
- `history` is for oil or water in bbl. For gas do not use it; take
  `[multiphase.GasMonthlyVolume(row.month, row.reported_volume) for row in totals.months if row.exclusion is None]`.
- `wellkit.call` does not send the properties `history` and `as_of`: keep the rows whose `exclusion` is null.
- Send all the history. With `blended_decline`, the default, the forecast with fallback reads 60 months
  and treats a cut file as a new well. `lease_scaled` reads every reported month.

The function does not tell you whether a reported volume is right, or whether an absent day was
a closed well or a lost report. A well that started mid-month loses that month unless you send
zeros for the earlier days.

## How much surface oil will a well produce after the cutoff?

`forecast_monthly(history, model, *, as_of, months, start=None) -> MonthlyForecast`
fits one explicit Arps model and integrates the fitted rate over future calendar months.

```python
from datetime import date
from wellkit import decline, production

history = [
    decline.MonthlyVolume(date(2024, 1, 1), 310),
    decline.MonthlyVolume(date(2024, 2, 1), 290),
    decline.MonthlyVolume(date(2024, 3, 1), 310),
    decline.MonthlyVolume(date(2024, 4, 1), 275),
]
result = production.forecast_monthly(
    history, decline.Exponential(), as_of=date(2024, 3, 31), months=2
)
assert result.excluded_months == (date(2024, 4, 1),)
assert result.forecast[-1].cumulative_bbl == 610
```

The synthetic history through March is exactly 10 bbl/d over 31, 29 and 31 days.
The April observation is held out. At constant rate the projection gives
300 bbl in April and 310 bbl in May. April's observed 275 bbl illustrates
the distinction between a projection and an observation.

- Supply complete calendar-month surface oil volumes in bbl, dated on the first day.
  Choose [Exponential, WeightedExponential, Hyperbolic or FreeB](decline.md#fit_monthly).
- `as_of` is a calendar month end. `start` is the optional first day of the fit
  window. The fit uses observations from that day through `as_of`, inclusive.
  Outside this window only record shape and month labels are checked. For a
  historical forecast use data and model settings available at that cutoff.
- `used_months` and `excluded_months` list the supplied month labels in chronological
  order. Missing months stay absent. Duplicate dates, partial months and measured
  zeros inside the fit window raise `wellkit.WellkitError`. The fit also enforces
  its model's observation count and identification limits. Use the
  [monthly rejection codes](decline.md#monthly-rejection-codes) to distinguish
  those failures from a calendar or numerical error.
- `fit` includes the fitted model and the sum of squared errors in bbl².
  `WeightedMonthlyFit` reports `weighted_sse_bbl2`. Inspect
  `fit.identification` for fixed models or `fit.free_b.b_interval` for FreeB.
- `forecast[0]` marks the cutoff with zero incremental and cumulative production.
  The next `months` rows contain full-month volume and cumulative volume since
  cutoff in bbl, and the instantaneous closing rate in bbl/d. A zero horizon
  returns only the cutoff row. Each interval needs a representable next day.
  The result labels these quantities with `volume_basis="surface"`,
  `volume_unit="bbl"` and `rate_unit="bbl/d"`.

## Wells that stop and restart

**Experimental:** the activity forecast, its back-forecasts and its learned weight are not validated on your kind of wells: on public data it ties with the default. Names, rules and defaults may change in any release. See [status](../status.md#experimental).

`forecast_monthly_with_activity(history, *, as_of, months, weight=0.25) -> ActivityForecast`
mixes the `blended_decline` forecast with the recent producing rate times the expected share of
producing months. A month at zero is a stop, and a missing month is refused.

```python
from datetime import date
from wellkit import decline, production

history = [decline.MonthlyVolume(date(2024, month, 1), 0 if month == 5 else 3000) for month in range(1, 13)]
result = production.forecast_monthly_with_activity(history, as_of=date(2024, 12, 31), months=6)
assert 0 < result.producing_share[-1] < 1
```

On public Texas and Brazilian data it ties with `forecast_monthly_with_fallback`, which stays the
recommended forecast. To decide, and to set the weight, use your own wells:
`back_forecast_activity(histories, *, as_of, months)` repeats past forecasts without reading later
months (`past.records`, with the cutoffs it could not score counted in `past.dropped`), and
`tune_activity_weight(past, *, as_of)` returns the weight for that horizon. The weight fades for a
well that is stopped at the cutoff: `result.applied_weight` is the one used. `step_months` sets the months between cutoffs: 3 by default, and 1 for the ranges of [forecast_range](forecast_range.md).

```python
wells = {"A": history, "B": history}
past = production.back_forecast_activity(
    {name: [decline.MonthlyVolume(date(year, row.month.month, 1), row.volume_bbl)
            for year in (2023, 2024) for row in rows] for name, rows in wells.items()},
    as_of=date(2024, 12, 31), months=3)
tuned = production.tune_activity_weight(past.records, as_of=date(2024, 12, 31))
assert tuned.months == 3 and tuned.wells == 2
```

Stops shared by many wells are not foreseen, and no range of error is given.
[Runnable synthetic example](../../examples/activity_forecast.py) ·
[Contract, assumptions and evidence](../../specs/monthly-activity-forecast.md)

## What the forecast cannot know about your months

A `MonthlyVolume` holds a month, a volume and `complete`. It holds no dates of coverage and no mark of how the volume was obtained.

- **A partial month.** `complete=True` is the default and your claim: nothing checks it, and a partial month passed as complete is fitted as a low month. If you know the dates each report covers, build the monthly rows with [`prepare_monthly_history`](production-clock.md) and pass `complete=not row.incomplete_coverage`. A `partial_month` refusal then tells you to leave that month out. A row with `missing_volume` has no volume to pass.
- **A shut-in month.** A measured zero inside the fit window raises `measured_zero`. The message does not name the month: list those inside your window with `[row.month for row in history if row.volume_bbl == 0 and row.month <= as_of]`, leaving out months before any `start` you pass. To fit what followed, pass `start` as the first day of the month after the last zero. That fit uses nothing before it. No `start` helps when the last month through `as_of` is zero.
- **An estimated month.** It is fitted like a measured one. Keep your own list of estimated months, compare it with `used_months`, and forecast again without them to see how much they decide. Missing months are allowed, and the fit still needs enough months to identify its model.

## How much does the last reported volume change the projection?

`compare_monthly(history, model, *, as_of, months, start=None) -> MonthlyComparison`
uses the same fit window and models as `forecast_monthly`. It returns three
projections from one fit. You choose how to use them.

```python
from datetime import date
from wellkit import decline, production

history = [
    decline.MonthlyVolume(date(2023, 8, 1), 405),
    decline.MonthlyVolume(date(2023, 10, 1), 180),
    decline.MonthlyVolume(date(2023, 12, 1), 120),
]
comparison = production.compare_monthly(
    history, decline.Exponential(), as_of=date(2024, 1, 31), months=1
)
print(comparison.last_observed.month, f"{comparison.last_residual_bbl:+.2f} bbl")
print(f"Scale {comparison.scale_factor:.2f}")
for row in comparison.rows:
    print(row.month_end, f"{row.fitted_bbl:.2f}", f"{row.rescaled_bbl:.2f}",
          f"{row.persistence_bbl:.2f}")
```

```text
2023-12-01 +20.00 bbl
Scale 1.20
2024-02-29 46.74 56.09 112.26
```

The last observation used in the fit is December's 120 bbl. The fitted
curve integrates to 100 bbl that month. January has no report and its
31 days still elapse. February has 29 days.

| Field | Meaning |
| --- | --- |
| `fitted` | Original `MonthlyForecast`, including the cutoff row, fit diagnostics and excluded dates |
| `last_observed`, `last_fitted_bbl` | Last `MonthlyVolume` used by the fit and the curve's integral for that same month |
| `last_residual_bbl` | Observed minus fitted bbl, positive when the fit is low |
| `scale_factor` | Observed divided by fitted volume, dimensionless |
| `rows` | Tuple of `MonthlyComparisonRow` for the projected months only, empty for a zero horizon |

Each row gives `month_end` and three surface oil volumes in bbl.
`fitted_bbl` copies the original forecast. `rescaled_bbl` integrates the
curve after [matching its last observed monthly total](decline.md#re-anchoring-and-scaling)
while preserving the decline shape. `persistence_bbl` carries the last
observed calendar-day average forward, here 120 × 29 / 31 bbl.

Check the age of the observation and whether downtime affected it.
The residual describes a month included in the fit. The spread between
scenarios has no calibrated probability or coverage. To assess predictive
skill, score later measurements that were unavailable at the cutoff.

All three scenarios must be calculable. A nonpositive or nonfinite fitted
reference volume or scale factor raises `WellkitError` with `numeric_range`,
even with a zero horizon. Each projection must also stay finite and positive.
An extreme extrapolation can round a positive Arps integral to zero. The
comparison rejects it with `numeric_range`. `forecast_monthly` remains
available independently and can return that rounded zero.
[Equations, assumptions and analytical controls](../../specs/monthly-comparison.md)

## Keep a reference when the fit fails

`compare_monthly_or_persistence(history, model, *, as_of, months, start=None) -> MonthlyComparison | PersistenceOnly`

Use this call when a batch should keep a reference for a well whose model
cannot be fitted. A successful call to `compare_monthly` gives the same
`MonthlyComparison` here. Check the type before reading any curve fields.

```python
from datetime import date
from wellkit import decline, production

history = [
    decline.MonthlyVolume(date(2023, 11, 1), 0),
    decline.MonthlyVolume(date(2023, 12, 1), 310),
]
result = production.compare_monthly_or_persistence(
    history, decline.Exponential(), as_of=date(2024, 1, 31), months=2
)
if isinstance(result, production.PersistenceOnly):
    print(result.fit_error_code, result.review_required)
    print(result.last_observed.month, result.months_since_last_observation)
for row in result.rows:
    print(row.month_end, row.persistence_bbl)
```

November's zero prevents the fit. December is the last observation, one
calendar month before `as_of`. The reference carries 310 / 31 = 10 bbl/d
into February and March, giving 290 and 310 bbl. January stays missing.

`PersistenceOnly` retains `as_of`, `last_observed`, `months_since_last_observation`
and the original [fit rejection code](decline.md#monthly-rejection-codes)
in `fit_error_code`. Each `PersistenceRow` holds just `month_end` and
`persistence_bbl`. The volume basis is `surface` and the unit is `bbl`.
With `months=0`, `rows` is empty and the rejection remains visible.

`review_required` is always true on this result. A recorded zero in the
last month gives a zero reference. Check downtime, reporting gaps and
changes in operations. A reference based on reported totals cannot tell
you what the well could produce under different operating conditions.

An empty window, malformed input or invalid model still raises `WellkitError`.
A numerical rejection during fitting can leave a valid reference. Failure
to project or rescale an accepted fit, or to represent the persistence
volume itself, still raises an error. Use `compare_monthly` when you
require all three scenarios.

## Check the result before use

1. If you specify `start`, count the months from that date up to the first
   used month, excluding the first observation. Then count calendar months
   from the first through the last used month and subtract the number of used months.
   This counts internal gaps. Check the months from the last used month to
   `as_of` separately. For example, observations ending in June 2023 with a
   June 2028 cutoff leave 60 months without measurements, even if
   `excluded_months` is empty. The [runnable example](../../examples/production_forecast.py)
   computes all three counts. Its requested window starts in December 2023,
   a month before the first report.
2. For a fixed exponent, `zero_boundary` means that the best allowed nominal
   decline is zero. Both a constant rate and a rising series can lead to this
   result because D cannot be negative. Review recent operations and residuals.
   An interior optimum does not establish a flow regime either. The FreeB
   interval describes b under an independent equal-variance error model. Neither
   diagnostic quantifies uncertainty in future volumes.
3. Compare like periods. April's predicted minus observed volume is
   300 − 275 = +25 bbl. One held-out month cannot establish predictive skill.
   Use [rolling forecasting origins](https://otexts.com/fpptr/tscv.html) and
   reserve observations for evaluation after choosing the model and window.
   Keep the forecast cutoffs fixed across methods when reports are delayed
   or missing.

The [own-data guide](../arps-monthly.md) uses a documented restart to set
`start` and exports the projected months to JSON.

The workflow composes the existing [monthly fit](../../specs/arps-monthly.md),
[fixed-b fit](../../specs/arps-general-fit.md), [free-b fit](../../specs/arps-free-b.md)
and [integrated curves](../../specs/arps-general.md).
[Arps (1945), Analysis of Decline Curves](https://doi.org/10.2118/945228-G)
· [Runnable example](../../examples/production_forecast.py)

## Choose an explicit method

### Calendar-rate persistence

`persist_monthly(history, *, as_of, months, start=None) -> PersistenceForecast`
carries the latest complete observed volume divided by its calendar days into
each future month. The result exposes `last_observed`,
`months_since_last_observation` and `rows`. One record is sufficient. A
reported zero produces a zero projection. Review gaps and downtime before use.

### Recency-weighted exponential

Pass `decline.WeightedExponential(half_life_months=12)` to the same fitting and
comparison calls. A 12-month separation halves the influence of the older
record on the least-squares objective. Choose the half-life before testing.
Each comparison keeps the weighted fit, its re-anchored alternative and
persistence available for review.

### Operating-hours scenario

`forecast_monthly_with_availability(history, *, as_of, months, future_fraction,
start=None) -> AvailabilityForecast` accepts
`AvailabilityVolume(observation=MonthlyVolume(...), on_stream_hours=...)`
records. It fits an exponential to full-availability equivalent volumes.
`None` hours and zero-hours zero-volume months are listed in `omitted_months`.
`full_availability` contains the fit and projection of those equivalents. Read
`rows` for the scenario volumes under the declared future fraction in [0, 1].
The adjustment assumes that volume scales with on-stream hours. It carries no
estimate of productivity under a different lift setting or drawdown.

### Recent rates with external coefficients

`project_monthly_from_recent_rates(previous, latest, *, last_on_stream_fraction,
coefficients) -> tuple[ScenarioVolume, ...]` uses two consecutive complete
months. The last month end is the cutoff. Each triple in `coefficients`
weights the latest calendar rate, the previous rate times the latest active
fraction, and the previous rate times the complement of that fraction.
Provide one triple per forecast month. The package provides the equation so
you can use independently calibrated coefficients with your own data.

### Intervals from expired forecasts

`volume_prediction_interval(calibration, *, forecast_bbl, scale_bbl, coverage)
-> VolumeInterval` takes `VolumeCalibration(forecast_bbl, observed_bbl,
scale_bbl)` records for a single comparable target. Build each record using a
forecast already made and its later observation. Choose the scale using
information available at the forecast cutoff. Use e.g. `coverage=0.8`. The interval uses
two signed-error ranks and needs at least nine records at this level. It returns
`lower_bbl`, `upper_bbl`, `nominal_coverage`, `observations` and
`tail_rank`. Aggregate each forecast and observation to the desired horizon
before calibrating an interval for the horizon total. Check coverage and width
on a separate sample that reflects the intended forecasting conditions.

[Runnable synthetic example](../../examples/production_methods.py) ·
[Equations and rejection codes](../../specs/monthly-forecast-methods.md) ·
[Method selection guide](../production-methods.md)

## Monthly forecast with fallback

`forecast_monthly_with_fallback(history, *, as_of, months, method="recommended") -> MonthlyFallbackForecast`
forecasts monthly surface oil. `"lease_scaled"` fits a decline curve. When Recipe P refuses the fit, it issues a fallback that fits
nothing: an assumed decline if at least three reported months through `as_of` have positive
volumes. It repeats the last rate if there are fewer positive months or if the
assumed decline runs outside the numeric range. Invalid input raises.

The function is stable with `method="recommended"`, `"blended_decline"` and `"lease_scaled"`, and so is every field of its result.
[`wellkit.call`](serialization.md#call-with-json-values) offers it with those three methods, as contract 2.
`"recommended"`, the default, is `"blended_decline"`: the mean of the fitted decline curve and the recent rate,
which declines as similar leases did.

```python
from datetime import date

from wellkit import decline, dumps, loads, production

rates = [90, 88, 86, 84, 82, 80, 78, 30]
history = [decline.MonthlyVolume(date(2024, month, 1), rate * 30) for month, rate in enumerate(rates, 1)]
result = production.forecast_monthly_with_fallback(history, as_of=date(2024, 8, 31), months=6)
assert (result.method, result.source) == ("blended_decline", "blend")
assert result.diagnostics == ("last_month_low",)
assert loads(dumps(result)) == result
```

Read `source` first. `blend` is the mean of a fitted curve and the declining rate, and `fit` is one fitted curve.
`assumed_decline`, `declining_rate` and `last_rate` have no curve, and
`fit_failure_code` and `fit_failure_message` then give the fit refusal. `forecast` holds month ends and surface bbl.

`diagnostics` names reasons to doubt the answer. A code reports, it does not act. `recent_level_used` and `recent_start_assumed` name a choice that the
method made.

| Code | What it means | What to do |
| --- | --- | --- |
| `last_report_zero` | The last reported volume is zero. The forecast can still be positive | Check whether the well is shut in before you add it to a total |
| `last_month_low` | The last daily rate is under the median of up to six reports before it, divided by 1.5 | Check whether that month is partial. If it is, leave it out. [`MonthlyReport.through`](production-clock.md#monthly-history) records how far a report covers its month |
| `last_report_old` | The last report is more than two months before `as_of` | Look for newer reports. No separate error is known for this delay |
| `beyond_tested_horizon` | You asked for more than 24 months, or more than six with `lease_scaled` | Treat it as untested. Expect a low total at long horizons. [What was measured](../production-methods.md#longer-horizons) |
| `kept_fixed_fit` | The lease-scaled fit failed and Recipe P supplied the curve | Check the well's rates. That curve can only start between 10 and 10,000 bbl/d, so it can be far off for a smaller or larger well |
| `recent_level_used` | The last rate is under half the median of the six before, so the declining rate starts from the median of the last six. Only `blended_decline` | Check the last report |
| `short_history` | Fewer than 24 reported months in the 60 read. Untested. Only `blended_decline` | Check the forecast by hand |
| `recent_start_assumed` | The well was read as a new one and declines faster. Only `blended_decline` | Check that the well really started there. If the file is cut, send all 60 months or use `lease_scaled` |

An empty tuple does not mean that the forecast is accurate. [Exact rules and evidence](../../specs/monthly-assumed-decline.md#diagnostics).

`curve_parameters` and `parameters_at_bound` describe the fitted curve only, and are empty without one.
They do not reproduce the volumes when `source` is `blend`.
`annual_secant` sets the initial decline and is [not the loss of the first year](../../specs/monthly-assumed-decline.md#output).
A parameter on a limit was set by Wellkit's range and not by the data.

The result does not tell you how wrong the forecast can be, whether the well will keep
producing, or why its rate changed. It does not forecast added wells.

### What is known about `blended_decline`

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

[Exact rules](../../specs/monthly-blended-decline.md)

### Upgrading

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
0.7.0 has to be rebuilt. See the [changelog](../../CHANGELOG.md#080).

The fields can be [saved as JSON](serialization.md) and load equal.
Results pickled with 0.7.0 do not load. Run the forecast again.

The function moves to the fallback on `missing_month`, and `fit_failure_message` states how many
months are missing. It never skips a gap.

[Runnable synthetic example](../../examples/monthly_fallback_forecast.py) ·
[Policy contract](../../specs/monthly-assumed-decline.md#monthly-forecast-with-fallback)

`method` chooses the calculation and the bounds of the fitted starting rate:

| `method` | Use it for | Bounds |
| --- | --- | --- |
| `"recommended"` (default) | New forecasts. It is `"blended_decline"` today. A minor release may move it to a better method, with a changelog entry | Those of the method it names |
| `"blended_decline"` | The same calculation in every release | Those of `"lease_scaled"` for its curve |
| `"lease_scaled"` | The same calculation in every release | 0.01 to 10 times the highest reported monthly calendar-day rate through `as_of` |

`result.method` names the method used, never `"recommended"`.

`"lease_scaled"` always runs Recipe P first, a fit whose starting rate lies between 10 and
10,000 bbl/d. If Recipe P is refused, the fallback issues the volumes. If it succeeds, a second
solve of up to 400 evaluations follows, without Recipe P's small random perturbation. If the second fit
fails, Recipe P supplies the curve, `diagnostics` has `kept_fixed_fit`.

If you calibrated `volume_prediction_interval` with past forecasts of another method,
those errors do not describe this one. Rebuild the calibration.

Read [what was measured and what is not proved](../production-methods.md#which-monthly-forecast-to-use)
before you use the default.

## Other records

Results and parts of results that the text above does not name.

| Record | What it holds | Fields |
| --- | --- | --- |
| `ActivityWeight` | A weight for `forecast_monthly_with_activity` learned for one horizon. | `as_of`, `weight`, `months`, `wells`, `cases`, `best_unshrunk` |
| `MonthlyTotal` | One calendar month of daily reports. reported_volume is in the unit supplied. | `month`, `reported_days`, `zero_days`, `null_days`, `absent_days`, `reported_volume`, `exclusion` |
| `PastActivityForecast` | One past forecast of one well over a horizon, with the volume observed afterwards. | `well`, `curve_bbl`, `path_bbl`, `observed_bbl`, `issued`, `last_target_month`, `last_rate_bbl`, `three_month_bbl` |
| `MethodScore` | Errors of one method over the past forecasts, as fractions. | `method`, `median_error`, `total_error`, `bias` |
| `ScoredForecast` | One past forecast as each method gave it, in bbl, and what was observed. | `well`, `issued`, `weight`, `curve_bbl`, `weighted_bbl`, `default_weight_bbl`, `last_rate_bbl`, `three_month_bbl`, `observed_bbl` |
| `BackForecastScore` | How each method did on one horizon. `zero_observed` cases are out of the medians. | `months`, `wells`, `cases`, `zero_observed`, `observed_bbl`, `methods`, `forecasts` |
