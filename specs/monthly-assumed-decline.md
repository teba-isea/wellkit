# Assumed decline after a recent jump

## Status and scope

`production.forecast_monthly_assumed_decline(history, *, as_of, months,
first_year_loss=0.65, b=1.0, base_months=12)` is an experimental Python
fallback for a well or lease whose rate jumped recently and left too few
months to fit a curve. It assumes a decline and estimates no parameter from
the history. [The monthly forecast with fallback](#monthly-forecast-with-fallback)
can select this method. `wellkit.call` does not expose it. The function is deprecated, and the next
minor release removes it. The rule stays as part of that forecast.

The function does not test whether a jump exists or why it happened.

## Inputs

`history` contains complete `decline.MonthlyVolume` records in surface bbl,
labeled by month start. `as_of` is a month end and selects production months.
Records for later months are ignored. The function does not know when a volume
was published or revised. For a historical forecast, the caller must supply only
the volumes and revisions available at that cutoff.
`months` is the number of calendar months to forecast after `as_of`.
At least three months up to `as_of` need a positive volume.

| Parameter | Default | Domain | Origin of the default |
| --- | --- | --- | --- |
| `first_year_loss` | 0.65 | Fraction, 0 < loss < 1 | Middle of the 60 to 70 % first-year decline that EIA reported for Eagle Ford wells |
| `b` | 1 | 0 ≤ b ≤ 1 | Harmonic decline, the upper end of the domain |
| `base_months` | 12 | Integer, at least 1 | One year of reports |

None of the three defaults was tuned, and no other value was tested.

## Rules

Divide each volume by the calendar days of its month to get a daily rate.

1. The peak is the highest daily rate. The latest month wins a tie.
2. The base is the median daily rate of the last `base_months` reported months
   before the peak. Reported zeros count. With fewer months, use those there
   are. With none, the base is zero.
3. A missing month is never read as zero. It adds no rate to the base, and the
   base reaches further back to find its months.
4. Let q be the last reported daily rate. If q is at or below the base, repeat q.
5. Otherwise the base stays flat and the excess of q over the base declines.

```text
rate(t) = base + (q - base) * ((1 + b*D*tL) / (1 + b*D*t))**(1/b)
D = ((1 - first_year_loss)**(-b) - 1) / b
volume = rate(t) * days in the month
```

Here t is the time in years of 365.25 days from the middle of the peak month to
the middle of the forecast month, and tL is the same for the last reported
month. D is the nominal decline per year at the peak. At b = 0 use the limits
`exp(-D*(t - tL))` and `D = -ln(1 - first_year_loss)`. With the defaults,
D is 0.65/0.35 per year and the excess loses 65 % in one year from the peak.

The curve passes through the last reported rate, not through the peak rate. Months
between the last report and `as_of` count as elapsed time. The volume uses the
rate at the middle of the month. It is not an integral of the curve.

## Outputs

`AssumedDeclineForecast` returns `peak_month`, `peak_rate_bbl_day`,
`base_rate_bbl_day`, `base_used_months`, `excess_rate_bbl_day` (last rate minus
base), the three parameters, `last_observed` and `months_since_last_observation`.
`forecast` holds one `ScenarioVolume` per month with `month_end` and
`volume_bbl`. Volumes are surface bbl and rates are bbl/d.

`fitted` is always false and `notice` says that the result is not a fitted
curve. `status` is `assumed_decline` or `persistence`. With `persistence`,
`reason` is `last_rate_at_or_below_base` and the excess is zero or negative.
The result carries no uncertainty band.

## Rejections

| Code | Condition |
| --- | --- |
| `insufficient_data` | Fewer than three positive months up to `as_of` |
| `invalid_effective` | `first_year_loss` outside its domain |
| `invalid_b` | `b` outside its domain |
| `invalid_window` | `base_months` is not a positive integer |
| `numeric_range` | A rate, a volume or an intermediate value leaves the floating-point range. A forecast that is itself representable can be refused at extreme volumes and horizons |

Calendar, volume, duplicate and partial-month rejections are those of the
[monthly preparation](arps-monthly.md).

## Synthetic cases and acceptance

[Synthetic cases](cases/monthly-assumed-decline.json) evaluate the rule with
exact fractions on calendar midpoints, outside the library. The exponential
case uses 40-digit decimals. The relative tolerance is 1e-12. The cases cover
no month before the peak, a short base, a last rate at and below the base, a
tied peak, reported zeros, missing months and unpublished months.

## Evidence and limits

The lab chose this rule among three candidates on Texas leases of one half of
the operators. The figures below come from its single confirmation on the other
half. They cover requests where Wellkit's four-curve rule failed and the lease
had at least three positive months. The error is total absolute error divided by
oil produced, with leases weighted to their natural mix. Repeating
the last rate gave 0.703 at 6 months and 0.816 at 12. This rule gave 0.384
and 0.461, which is 45 % and 44 % lower. The study did not test failures of
`THMRecipeP`.

- The cause of the jumps was not checked. A workover, a return to production or
  a late report may behave differently from the assumption.
- The first-year loss comes from one shale play. The leases covered all of Texas.
- The three cutoffs were 6 to 12 months apart and share market conditions.
- The rule does not act when a fit succeeds, even on very few points after a
  jump. Leases with a jump and a successful fit kept an error of 0.622 at
  6 months and 0.715 at 12.

## Sources and decisions

- [Arps (1945)](https://doi.org/10.2118/945228-G) gives the exponential,
  hyperbolic and harmonic rate equations.
- [EIA, 29 September 2014](https://www.eia.gov/todayinenergy/detail.php?id=18171)
  reports that first-year decline rates in the Eagle Ford fluctuated between
  60 % and 70 %.
- The flat base, its median, the anchor at the last rate and the limit of three
  positive months are Wellkit decisions.

## Monthly forecast with fallback

### Status and inputs

`production.forecast_monthly_with_fallback(history, *, as_of, months, method="recommended")` is
stable with `method="recommended"` and `method="lease_scaled"`, in Python and `wellkit.call`. It joins three existing methods under the policy that
passed Wellkit Lab's sealed test on Texas oil leases.

Supply complete `decline.MonthlyVolume` records in surface bbl, dated on
month starts. `as_of` is a month end and `months` is a nonnegative count of
subsequent calendar months. Only production months up to the cutoff count.
For a historical cutoff, supply the reports and revisions available then.
The forecast represents continued production from the supplied history.
Added wells are outside its scope.

### Selection and equations

1. Try [Recipe P](monthly-segmented-thm.md#recipe-p) with seed 20261220,
   perturbation standard deviation 0.000001 and up to 400 solver evaluations.
   The recipe rejects gaps in the fitted window.
2. If the fit raises `insufficient_data`, `fit_failed`, `numeric_range`
   or `missing_month`, count the positive months through `as_of`. With
   at least three, try the [assumed decline](#rules)
   with a 65 % first-year loss of the excess, harmonic exponent 1 and a
   12-report base window.
3. With fewer than three positive months, or if the assumed decline raises
   `numeric_range`, use [persistence](monthly-forecast-methods.md). Each
   forecast volume is the latest reported volume in bbl multiplied by the
   ratio of forecast-month days to report-month days.

Each method supplies its own volumes. The policy estimates no uncertainty
intervals. Steps 2 and 3 are the fallback. The assumed decline uses a fixed loss and the last-rate fallback
uses an unchanged average rate. Errors other than the specified refusals
propagate. Persistence can itself raise, for example when no observation is
available through the cutoff.

### Average

This method is experimental and deprecated. With `method="average"`:

1. Try the fit of step 1. If it is refused, the fallback of steps 2 and 3
   supplies the volumes, with the refusal code. Nothing is averaged.
2. Otherwise make the `lease_scaled` curve below. If its second fit fails, the
   fixed fit takes its place and is averaged too.
3. Make the fallback from the same history, as if the fit had been refused.
4. For each month, issue `(curve + fallback) / 2`, in surface bbl.

The equal weights are those of the sealed test and were not tuned. The mean of
two forecasts is a combination of volumes, not a decline curve: no rate-time
equation with fitted parameters describes it, and the function reports no
ultimate recovery for it. The method does not depend on the number of months.
The sealed test covers six. The other choices issue the curve alone.

### Method and starting-rate range

`method="recommended"` is the default and means `lease_scaled` today. A later release
may give it another method, with a changelog entry and a higher contract number. A named method keeps its
calculation. For `lease_scaled` that covers Recipe P as the first fit, the second fit, the order of the
fallback and its three constants. `average`, `auto` and `fixed` are experimental and deprecated:
they emit a `DeprecationWarning`, and `wellkit.call` refuses them with `experimental_operation`.
The former option `starting_rate_range` takes the same four names, gives the same
result, emits a `DeprecationWarning` and is refused by `wellkit.call` in the same way.

The methods of a curve use one of the two ranges below.

| `method` | Range of the starting rate |
| --- | --- |
| `fixed` | Recipe P's 10 to 10000 bbl/d, in every history |
| `lease_scaled` | The range below, in every history whose fixed fit succeeds |
| `auto` | `lease_scaled` if the highest reported rate is over 10000 bbl/d, otherwise `fixed` |

For `auto`, divide the surface oil volume in bbl of each reported month through
`as_of` by its calendar days, as the fit does, and take the highest rate.

- The comparison is strict. A highest rate of exactly 10000 bbl/d uses `fixed`.
- Every reported month through `as_of` counts, including months before a gap.
  Later months do not count.
- A reported zero is a rate of zero. It never triggers the change and stays in
  either fit. A missing month has no rate.
- The choice comes after the fixed fit. If that fit is refused, for a missing
  month or another reason, the fallback supplies the volumes at any rate and
  no range is used.

The limit is Recipe P's upper bound. A starting rate cannot be fitted above it,
so the fit of a well that reported more is forced below its own rates or into a
flatter decline. Its forecast can be far too low or too high. Following the
well's own rates is a Wellkit decision. The step at 10000 bbl/d is too: a well
just under the limit keeps the fixed range, even if its fit ends near the bound.

`method="fixed"` uses the original policy. With
`method="lease_scaled"`, first require a successful fixed fit.
For each reported month through the cutoff, divide its surface oil volume in
bbl by its calendar days. Let q_peak be the largest resulting rate in bbl/d.
The second fit bounds its starting rate to `[0.01 * q_peak, 10 * q_peak]`.
It uses the first-peak window, retains reported zeros, and uses the same
non-rate bounds and log soft L1 objective as Recipe P. It starts at the
midpoint of each bound and omits Recipe P's random perturbation.

Each solve can use up to 400 evaluations. Matching starting-rate bounds
alone cannot remove the second solve because the perturbation also differs.
A failed fixed fit follows the original fallback rules. A refused or crashed
second fit, or one returning a negative or nonfinite volume, keeps the fixed
fit. An unexpected second-fit calendar raises `invalid_forecast_calendar`.
An unknown method raises `invalid_method`. An unknown value of the former option
raises `invalid_starting_rate_range`.

The lease-scaled range follows a six-month experiment on Texas oil leases. It does not
provide an uncertainty interval or project changes in the lease's well count.

### Output

`MonthlyFallbackForecast` is a frozen record with these fields.

| Field | Meaning |
| --- | --- |
| `as_of` | Month end given by the caller |
| `method` | The method used: `lease_scaled`, `average` or `fixed`. `recommended` and `auto` never appear, because the record names what they chose |
| `source` | What issued the volumes: `fit`, `average`, `assumed_decline` or `last_rate` |
| `last_observed` | The last reported month through `as_of`, with its volume |
| `months_since_last_observation` | Calendar months from that month to `as_of` |
| `forecast` | One `ScenarioVolume` per month, with its month end and surface bbl |
| `fit_failure_code`, `fit_failure_message` | Refusal of the first fit, or `None`. The wording may change |
| `diagnostics` | [Codes](#diagnostics) in the order of their table |
| `curve_parameters` | Name and value of each parameter of the fitted curve, with units in the names. `annual_secant` sets only the [initial decline](monthly-segmented-thm.md). It is the fraction that the curve would lose in 365.25 days if its first exponent, b = 2, lasted all that time. The fitted curve leaves b = 2 earlier and can lose more |
| `parameters_at_bound` | Name of each of those parameters that rests on a limit of its range, with `lower` or `upper` |

`source`, `curve_parameters` and `parameters_at_bound` stay true when the forecast is
not one curve. `source` describes the volumes. The other two describe only the
fitted curve and are empty without one. With `average`, that curve is one of two
parts and its parameters do not reproduce the volumes. The record does not hold the
date of age zero, which is in `detail`. A new method, source or code needs no new field,
so programs must handle a value that they do not know.

If the assumed-decline function repeats the last rate, `source` is `last_rate`.

`detail` is an experimental, deprecated Python member outside the fields. It holds the original record of
the method that supplied the volumes. For an average it is an `AverageParts` record
whose `fit` and `fallback` are complete results. The first equals the result of
`lease_scaled`. The second has no refusal code, because no fit was refused.
`kept_fixed_fit_reason` is a second experimental Python member. It gives the refusal code of the lease-scaled
fit, `wellkit_error` for a refusal without a code, `crash_<type>` for an unexpected
exception, or `invalid_forecast` for invalid volumes. Neither member takes part in equality.

The JSON functions store and load the fields. The function always sets `detail`, so a `detail` of
`None` means that the result was loaded from JSON. The code `kept_fixed_fit` survives
and its reason does not.
A result pickled by Wellkit 0.7.0 raises `unsupported_serialization`. It lacks the rates that
`last_month_low` needs, so it cannot be converted.

The former members `fitted`, `starting_rate_range` and `notice` still answer, with a
`DeprecationWarning`.

### Diagnostics

A code changes no volume. The absence of codes does not mean that the forecast is
accurate. The first three describe the history, whatever the method did about it.
"Reported" means reported through `as_of`.

| Code | Exact rule |
| --- | --- |
| `last_report_zero` | The volume of the last reported month is 0 |
| `last_month_low` | `rate < median(previous) / 1.5`, where `rate` is the last reported volume divided by the days of its month and `previous` holds the same rate of the six reported months before it, or of those there are. A missing month is skipped. With no earlier report the code is absent |
| `last_report_old` | `months_since_last_observation > 2` |
| `beyond_tested_horizon` | `months > 6` |
| `kept_fixed_fit` | The lease-scaled fit was attempted, alone or for an average, and was refused, crashed or gave an invalid volume. The curve is Recipe P's |

The limits 1.5, six reports, two months and six months are Wellkit decisions. The
first two are the grouping rule that Wellkit Lab fixed before its sealed test. The
other two are the conditions of that test. A zero after producing months raises both
`last_report_zero` and `last_month_low`, as in the test's groups.

`last_month_low` cannot tell a partial month from a real drop. If you know that the
last month is partial, leave it out. `as_of` can stay. `MonthlyVolume` with `complete=False` is
refused. [`MonthlyReport.through`](../docs/python-api/production-clock.md#monthly-history) records
the exclusive end of the coverage of each report, so `prepare_monthly_history` can show which month is partial.

### Evidence and limits

One sealed test covers the default. Wellkit Lab drew 30,000 Texas oil leases that no study had
used, with at least 24 reported months. It fixed the rules, the forecasts and their hashes before it opened
the volumes. The history window ended in October 2025, the cut-off was 31 December 2025
and the targets were January to June 2026. The error of a lease is the sum of its
absolute monthly errors over its reported oil.

| Group, `lease_scaled` | Leases scored | With oil in the six months | Median error |
| --- | ---: | ---: | ---: |
| All | 26,855 | 21,293 | 31.8 % |
| Last report zero | 6,514 | 1,224 | 100.0 % |
| Last month low, zeros included | 3,820 | 3,491 | 59.5 % |
| Last month neither low nor high | 20,641 | 15,498 | 24.8 % |

- `last_report_zero`: 5,290 of the 6,514 leases, 81 %, produced no oil in the six months.
  The forecast can still be positive.
- `last_month_low`: it flags 16 % of the leases with oil. Their median error was 2.4 times that of
  the leases with an even last month.
- `last_report_old`: the history window ended two months before the cut-off. A lease could have an
  older last report, and the test published no separate error for those. The code marks a condition
  without its own evidence, not a known error.
- `beyond_tested_horizon`: longer horizons have only exploratory data, on leases that
  were still reporting years later. There the total ended 18 to 27 % low at 60 and 120 months.
- `kept_fixed_fit`: one lease of the 30,000. That says nothing about its error.
- `parameters_at_bound` has no field evidence. In 60 synthetic hyperbolic histories of
  36 months with noise, 41 fits had a parameter on a limit, so it is common and is not a code.

Limits of the test:

- The bias over all leases was -8.0 %, a forecast below reported production.
- 3,145 leases missed a target month and were not scored.
- Under 1 bbl/d the median error was 74.9 %. It had no gas and no offshore wells.
- It covers one half-year. The two-month delay is simulated.
- It had no history of fewer than 24 reported months, so shorter ones are untested. It did not
  separate wells with diluent or pumped heavy oil.
- The data and the runner are not public. The counts and medians come from the lab's
  records of the run, which are in a private repository.

The function gives no range of error. It does not say whether a well will keep producing or why
its rate changed.

### Synthetic cases

[Synthetic cases](cases/monthly-fallback-forecast.json) fix the expected
calendar, volumes, source and refusal codes. The fit case uses a relative
tolerance of 0.0002 across solver builds. The calendar and harmonic
fallback cases use a relative tolerance of 2e-12. Each forecast must also
equal the issuing method's forecast exactly.

The [starting-rate cases](cases/monthly-fallback-starting-rate.json)
compare both ranges with independently integrated exponential histories.
They also integrate a three-segment decline from 30000 bbl/d and from ten times
that rate. `auto` must forecast each month within 1 %, and the larger well
at ten times the smaller within 0.1 %. `average` is compared with the mean of
the integrated exponential and a harmonic decline in closed form.

The [acceptance cases](cases/monthly-fallback-promotion.json) run through the
[installed API](../evaluation/evaluate_monthly_fallback_promotion.py). They pair each code with a request
that differs in one input, recover a known three-segment decline within the tolerance of the
fit case, and load a result written by hand. The accuracy figures come from
[the sealed test of Wellkit Lab](https://github.com/teba-isea/wellkit-lab/blob/main/research/default-test-results.md),
in a private repository.

The [diagnostic cases](cases/monthly-fallback-diagnostics.json) give rates and
the codes worked by hand from the rules above. Each code has a case that raises
it and a nearby one that does not.
