# Assumed decline and monthly forecast with fallback

## Status and scope

The assumed decline is a rule for a well or lease whose rate jumped recently and
left too few months to fit a curve. It assumes a decline and estimates no
parameter from the history. It is not a public function. [The monthly forecast
with fallback](#monthly-forecast-with-fallback) uses it when the fit is refused,
and then `source` is `assumed_decline`.

The rule does not test whether a jump exists or why it happened.

## Inputs

`history` contains complete `decline.MonthlyVolume` records in surface bbl,
labeled by month start. `as_of` is a month end and selects production months.
Records for later months are ignored. The function does not know when a volume
was published or revised. For a historical forecast, the caller must supply only
the volumes and revisions available at that cutoff.
`months` is the number of calendar months to forecast after `as_of`.
At least three months up to `as_of` need a positive volume.

| Constant | Value | Origin |
| --- | --- | --- |
| First-year loss of the excess | 0.65 | Middle of the 60 to 70 % first-year decline that EIA reported for Eagle Ford wells |
| Exponent b | 1 | Harmonic decline |
| Reported months in the base | 12 | One year of reports |

None of the three was tuned, and no other value was tested. The caller cannot change them.

## Rules

Divide each volume by the calendar days of its month to get a daily rate.

1. The peak is the highest daily rate. The latest month wins a tie.
2. The base is the median daily rate of the last 12 reported months
   before the peak. Reported zeros count. With fewer months, use those there
   are. With none, the base is zero.
3. A missing month is never read as zero. It adds no rate to the base, and the
   base reaches further back to find its months.
4. Let q be the last reported daily rate. If q is at or below the base, repeat q.
5. Otherwise the base stays flat and the excess of q over the base declines.

```text
rate(t) = base + (q - base) * (1 + D*tL) / (1 + D*t)
D = 1/(1 - 0.65) - 1 = 0.65/0.35 per year
volume = rate(t) * days in the month
```

Here t is the time in years of 365.25 days from the middle of the peak month to
the middle of the forecast month, and tL is the same for the last reported
month. D is the nominal decline per year at the peak. The excess loses 65 % in one
year from the peak.

The curve passes through the last reported rate, not through the peak rate. Months
between the last report and `as_of` count as elapsed time. The volume uses the
rate at the middle of the month. It is not an integral of the curve.

## Outputs

The rule gives one surface volume in bbl per month. In
[the result](#output) `source` is `assumed_decline`, or `last_rate` when rule 4
repeats the last rate. The peak, the base and the excess are not reported.
There is no uncertainty band.

## Rejections

With fewer than three positive months up to `as_of`, or when a rate, a volume or an
intermediate value leaves the floating-point range, the forecast repeats the last
rate instead. A forecast that is itself representable can leave that range at
extreme volumes and horizons.

Calendar, volume, duplicate and partial-month rejections are those of the
[monthly preparation](arps-monthly.md).

## Synthetic cases and acceptance

[Synthetic cases](cases/monthly-assumed-decline.json) evaluate the rule with
exact fractions on calendar midpoints, outside the library, and run through the
forecast with fallback. The relative tolerance is 1e-12. The cases cover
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
Recipe P.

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
stable in Python and `wellkit.call`. `method` is `"recommended"` or `"lease_scaled"`. It joins three methods under the policy that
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

### Method and second fit

`method="recommended"` is the default and means `lease_scaled` today. A later release
may give it another method, with a changelog entry and a higher contract number. A named method keeps its
calculation. For `lease_scaled` that covers Recipe P as the first fit, the second fit, the order of the
fallback and its three constants. A call or a file that names one of the
former methods or `starting_rate_range` is refused with `removed_api`.

`lease_scaled` first requires Recipe P to succeed. Its starting rate lies between 10
and 10000 bbl/d, so on a well that reported more, that curve alone can be far too low or too high.
For each reported month through the cutoff, divide its surface oil volume in
bbl by its calendar days. Let q_peak be the largest resulting rate in bbl/d.
The second fit bounds its starting rate to `[0.01 * q_peak, 10 * q_peak]`.
It uses the first-peak window, retains reported zeros, and uses the same
non-rate bounds and log soft L1 objective as Recipe P. It starts at the
midpoint of each bound and omits Recipe P's random perturbation.

Each solve can use up to 400 evaluations. Matching starting-rate bounds
alone cannot remove the second solve because the perturbation also differs.
A refusal of Recipe P follows steps 2 and 3. A refused or crashed
second fit, or one returning a negative or nonfinite volume, keeps Recipe P's
curve. An unexpected second-fit calendar raises `invalid_forecast_calendar`.
An unknown method raises `invalid_method`.

The lease-scaled range follows a six-month experiment on Texas oil leases. It does not
provide an uncertainty interval or project changes in the lease's well count.

### Output

`MonthlyFallbackForecast` is a frozen record with these fields.

| Field | Meaning |
| --- | --- |
| `as_of` | Month end given by the caller |
| `method` | The method used, `lease_scaled`. `recommended` never appears, because the record names what it chose |
| `source` | What issued the volumes: `fit`, `assumed_decline` or `last_rate` |
| `last_observed` | The last reported month through `as_of`, with its volume |
| `months_since_last_observation` | Calendar months from that month to `as_of` |
| `forecast` | One `ScenarioVolume` per month, with its month end and surface bbl |
| `fit_failure_code`, `fit_failure_message` | Refusal of the first fit, or `None`. The wording may change |
| `diagnostics` | [Codes](#diagnostics) in the order of their table |
| `curve_parameters` | Name and value of each parameter of the fitted curve, with units in the names. `annual_secant` sets only the [initial decline](monthly-segmented-thm.md). It is the fraction that the curve would lose in 365.25 days if its first exponent, b = 2, lasted all that time. The fitted curve leaves b = 2 earlier and can lose more |
| `parameters_at_bound` | Name of each of those parameters that rests on a limit of its range, with `lower` or `upper` |

`source` describes the volumes. `curve_parameters` and `parameters_at_bound` describe only the
fitted curve and are empty without one. The record does not hold the
date of age zero, the middle of the peak month. A new method, source or code needs no new field,
so programs must handle a value that they do not know.

If the assumed decline repeats the last rate, `source` is `last_rate`.

`kept_fixed_fit_reason` is an experimental Python member outside the fields. It gives the refusal code of the lease-scaled
fit, `wellkit_error` for a refusal without a code, `crash_<type>` for an unexpected
exception, or `invalid_forecast` for invalid volumes. It takes no part in equality.

The JSON functions store and load the fields. The code `kept_fixed_fit` survives
and its reason does not.
A result pickled by Wellkit 0.7.0 raises `unsupported_serialization`. It lacks the rates that
`last_month_low` needs, so it cannot be converted.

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
| `kept_fixed_fit` | The lease-scaled fit was attempted and was refused, crashed or gave an invalid volume. The curve is Recipe P's |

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
fallback cases use a relative tolerance of 2e-12.

The [starting-rate cases](cases/monthly-fallback-starting-rate.json)
compare the forecast with independently integrated exponential histories.
They also integrate a three-segment decline from 30000 bbl/d and from ten times
that rate. Each month must be within 1 %, and the larger well at ten times the
smaller within 0.1 %.

The [acceptance cases](cases/monthly-fallback-promotion.json) run through the
[installed API](../evaluation/evaluate_monthly_fallback_promotion.py). They pair each code with a request
that differs in one input, recover a known three-segment decline within the tolerance of the
fit case, and load a result written by hand. The accuracy figures come from
[the sealed test of Wellkit Lab](https://github.com/teba-isea/wellkit-lab/blob/main/research/default-test-results.md),
in a private repository.

The [diagnostic cases](cases/monthly-fallback-diagnostics.json) give rates and
the codes worked by hand from the rules above. Each code has a case that raises
it and a nearby one that does not.
