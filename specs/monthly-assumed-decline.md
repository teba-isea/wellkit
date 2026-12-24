# Assumed decline after a recent jump

## Status and scope

`production.forecast_monthly_assumed_decline(history, *, as_of, months,
first_year_loss=0.65, b=1.0, base_months=12)` is an experimental Python
fallback for a well or lease whose rate jumped recently and left too few
months to fit a curve. It assumes a decline and estimates no parameter from
the history. [The monthly forecast with fallback](#monthly-forecast-with-fallback)
can select this method. `wellkit.call` does not expose it.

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

`production.forecast_monthly_with_fallback(history, *, as_of, months, starting_rate_range="lease_scaled")` is an
experimental Python API. It joins three existing methods under the policy that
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

With `starting_rate_range="average"`:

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
The sealed test covers six, and `notice` says so on an average of more than 12. The other choices issue the curve alone.

### Starting-rate range

`starting_rate_range` is `lease_scaled` by default. The choices of a curve use one
of the two ranges below.

| Choice | Range of the starting rate |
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

`starting_rate_range="fixed"` uses the original policy. With
`starting_rate_range="lease_scaled"`, first require a successful fixed fit.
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
An unknown choice raises `invalid_starting_rate_range`.

The lease-scaled range follows a six-month experiment on Texas oil leases. It does not
provide an uncertainty interval or project changes in the lease's well count.

### Output

`MonthlyFallbackForecast` is a frozen record. `forecast` contains a
`ScenarioVolume` per requested month with its month end and surface bbl.
`source` is `average`, `fit`, `assumed_decline` or `last_rate`. `fitted` is true
only for `fit`. For an average, `detail` is an `AverageParts` record. Its `fit`
and `fallback` are complete `MonthlyFallbackForecast` records. The first equals
the result of `lease_scaled`. The second has no refusal code, because no fit was
refused. If the assumed-decline function repeats the last rate,
`source` is `last_rate` and `detail` retains the
`AssumedDeclineForecast`. Without an average, `detail` is the original result
of the method that supplied the volumes. `fit_failure_code` and
`fit_failure_message` preserve the fit refusal, including how many months are
missing after a `missing_month` refusal, and are `None` after
a successful fit. `notice` states the scope, identifies a fallback
as a forecast without a fitted curve, and says that an average has no parameters
or ultimate recovery.

[Synthetic cases](cases/monthly-fallback-forecast.json) fix the expected
calendar, volumes, source and refusal codes. The fit case uses a relative
tolerance of 0.0002 across solver builds. The calendar and harmonic
fallback cases use a relative tolerance of 2e-12. Each forecast must also
equal the issuing method's forecast exactly.

`starting_rate_range` names the range used by the fit that supplied the
volumes, `fixed` or `lease_scaled`, or is `None` for a fallback or an average. It is never
`auto`. An average also leaves `kept_fixed_fit_reason` as `None`, and its `fit`
part has both. If the lease-scaled fit was attempted, by request or by `auto`,
and the fixed fit was kept, `kept_fixed_fit_reason` records the refusal code,
`wellkit_error` for a refusal without a code, `crash_<type>` for an unexpected
exception, or `invalid_forecast` for invalid volumes. Otherwise the reason
is `None`. The [starting-rate cases](cases/monthly-fallback-starting-rate.json)
compare both ranges with independently integrated exponential histories.
They also integrate a three-segment decline from 30000 bbl/d and from ten times
that rate. `auto` must forecast each month within 1 %, and the larger well
at ten times the smaller within 0.1 %. `average` is compared with the mean of
the integrated exponential and a harmonic decline in closed form.
