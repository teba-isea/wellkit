# Range of a monthly forecast, and of the total of many wells

## Status and scope

Stable. `forecast_range.monthly_forecast_ranges` gives the 80 % range of the oil that each well will produce over the next H months, and of the total of those wells. It learns from past forecasts of the user's wells, which `production.back_forecast_activity` builds. The forecast that receives the range is `production.forecast_monthly_with_activity`. Surface oil in bbl.

The range does not change the forecast. It covers wells that produce in the month of `as_of`.

**A field-wide stop is not covered.** When many wells stop together (a power or export failure, a shutdown, a strike), the volumes can fall far below the lower limits.

## Inputs

- `past`: `production.PastActivityForecast` records of one horizon H, all of whose target months have ended by `as_of`. Take them from `back_forecast_activity` with `step_months=1`: with the default step of 3 the past forecasts are issued in one phase of the year only, the one that `as_of` sets. One record for each well and issue date. H sets the range: 6-month records give the range of the next 6 months.
- `forecasts`: a mapping from well name to the `ActivityForecast` of that well. All share `as_of` and `weight`, and each has at least H months. Its `forecast` and, when `last_rate_bbl_day` is given, its `activity_path` are the months after `as_of` in order with finite nonnegative volumes.
- `centre`: `from_past` (default), `activity_forecast` or `last_rate_mix`. See step 7.
- `leave_own_out`: with true, the limits of each well come from the records of the other wells.

`last_rate_mix` can take part only when every record holds `last_rate_bbl` and every forecast `last_rate_bbl_day`, as those of the library do, and every mix is positive.

Forecasts of one well issued in the same calendar quarter share most of their target months. They count once: `counted_cases` is the number of distinct wells and quarters. At least 30 counted cases of 10 wells are needed, and the issue dates must span two target windows that do not overlap.

## Equations

There are two candidate centres. `activity_forecast` is the forecast: for a record, `F = (1 − weight) curve_bbl + weight path_bbl`, with the weight of the forecasts; for a current well, `f` is the sum of the first H months of its forecast. `last_rate_mix` is the same mix with the last monthly rate in place of the decline curve: `F = (1 − weight) last_rate_bbl + weight path_bbl`, and `f = (1 − weight) last_rate_bbl_day × days + weight × path`, with the days and the activity path of the first H months. `V` is `observed_bbl`. Steps 1 to 6 use one centre, chosen in step 7.

1. Miss of a record: `e = (V − F) / F^0.65`. A large forecast misses by less, as a share, than a small one.
2. Sort the n misses, of which m are counted cases. `k = floor(floor((m + 1) / 10) × (n + 1) / (m + 1))`, the rank of the level that m cases allow; with one record for each well and quarter `m = n` and `k = floor((n + 1) / 10)`. `low = e_(k)`, `high = e_(n+1−k)`, and `med` is the median.
3. Range of a well: `[max(0, f + low f^0.65), max(0, f + high f^0.65)]`. When `m = n` this is `production.volume_prediction_interval` with `scale_bbl = f^0.65` at coverage 0.8. With `leave_own_out`, steps 2 and 3 use for each well only the records of the others (at least 30 counted cases of 10 wells); the choice of centre, the past coverage and the total use all records.
4. Centre of a well: `c = max(0, f + med f^0.65)`. Distances: `a = c − lower`, `b = upper − c`.
5. Dependence `ρ = max(0.25, η)`. Rank the misses (tied misses share the mean rank), subtract the mean rank, and let `η` be the between-issue-date sum of squares over the total sum of squares. `η = 1` when every miss is equal.
6. Total: `[max(0, Σc − sqrt((1 − ρ) Σa² + ρ (Σa)²)), Σc + sqrt((1 − ρ) Σb² + ρ (Σb)²)]`. With `ρ = 1` and no limit at zero the distances add, so wells that miss together have the sum of their limits. With `ρ = 0` they would add in squares, as independent errors do.
7. Centre. `centre = activity_forecast` or `last_rate_mix` uses that one; `last_rate_mix` is refused when it cannot take part. `centre = from_past` chooses, walking forward. For each issue date d of `past` whose earlier records (those whose last target month had ended by d) meet the minimum of the inputs, build with steps 1 to 3 the range of every record issued on d, for both centres, and add up the 80 % interval score `(upper − lower) + 10 (lower − V)+ + 10 (V − upper)+`. The centre with the lower sum over all such dates is used, `activity_forecast` on a tie. It is also used when fewer than 30 records were scored or `last_rate_mix` cannot take part.
8. Past coverage: for each of those dates d, take the requested centre, or with `from_past` choose it as in step 7 with only the dates whose targets had ended by d, and count the records issued on d whose miss lies in `[e_(k), e_(n+1−k)]` of that centre. `past_coverage` is the share over all those records, and `past_coverage_by_phase` the share by issue month: January, April, July and October; February and every third month after; March and every third month after.

A limit is a centre plus a past miss. **A centre can lie outside its own limits**: if more than nine in ten past forecasts fell short of what was observed, or long, both limits are on one side of `centre_bbl`. That says the centre is biased, and the range, not the centre, is what the past supports. `total_centre_bbl` is the sum of the centres used and need not lie inside the total range either, which also carries the median of the past misses. `leave_own_out` changes the limits of the wells and not the total.

## Assumptions and limits

- The next misses are like the past ones. Nothing guarantees 80 %. The order-statistic rule guarantees it for one new error that is exchangeable with the past errors, and forecast errors of wells and months are not exchangeable.
- **A field-wide stop is not covered**, planned or not. A field that stops or restarts many wells together gets ranges that are too narrow. `past_coverage` shows it only after such events are in `past`; it cannot warn of the first one.
- **Compare the `past_coverage` of the two centres** by calling with each. Picking the better one after looking is optimistic: its `past_coverage` overstates how it will do, the more so with few dates. `from_past` chooses by score, not by coverage, so the other centre can cover more.
- With `from_past` the centre is chosen from the same past that teaches the range. With few dates the choice can change from one `as_of` to the next.
- The past windows overlap and the wells of one date share what happened then. Neither `cases` nor `counted_cases` is a number of independent cases; `periods` counts the windows that do not overlap.
- The coverage of one phase rests on a third of the dates. A difference of several points between phases is expected from that alone. With fewer than four, the diagnostic `fewer_than_four_periods` says so.
- Volumes per well that are shared out from a group total make wells miss together. `ρ` rises with it as far as the issue dates show it. Several groups that miss apart from each other are not separated.
- `ρ` measures what wells of one date have in common. It is not a model of the correlation between particular wells.
- `past_coverage` counts single wells. No check of the total is made, because the past holds only one total per issue date.
- Volumes revised or allocated after a cutoff were not known at that cutoff, and the function cannot see it.
- A limit is the limit of an H-month total. It cannot be split into months, and the limits of wells are not added to give the total.

## Evidence

Public data only: Texas leases of operators with five leases or more (at most 60 leases of each, 2,400 in all), and a sample of 2,400 Brazilian wells grouped by company. Each operator or company plays one user: its ranges are learned from its own past forecasts. Forecasts were issued at quarter ends of 2021 to 2024, each year scored by its cutoffs. Both sets had been used by earlier studies, so this is development evidence.

The exponent 0.65 was chosen on half A of the users. The floor 0.25 of the dependence was chosen after seeing both halves. The choice of centre was added later and has no constant of its own: it kept `activity_forecast` for all but 0 to 4 % of the cases of half B, and its score was 1.00 to 1.03 times that of the activity forecast alone, with every 95 % interval including 1. Learning only from the misses of the last 12 or 24 months helped in some groups and hurt in others, and is not done. The score is the 80 % interval score, `(upper − lower) + 10 (lower − V)+ + 10 (V − upper)+`, summed and divided by the sum of the volumes that the last monthly rate would have given. Width is the same sum of `upper − lower`. Lower is better for both.

One well, half B, all years:

| Data, horizon | Coverage | Width | Score | Same rule around the plain last rate: coverage, score | Forecast ± 30 %: coverage, score |
| --- | ---: | ---: | ---: | ---: | ---: |
| Texas, 6 months | 80.0 % | 0.33 | 1.16 | 80.3 %, 1.64 | 73.1 %, 1.12 |
| Texas, 12 months | 78.4 % | 0.34 | 1.29 | 78.8 %, 1.90 | 70.3 %, 1.18 |
| Brazil, 6 months | 79.0 % | 0.23 | 0.71 | 78.4 %, 0.85 | 52.8 %, 0.75 |
| Brazil, 12 months | 78.7 % | 0.31 | 0.60 | 80.2 %, 0.73 | 46.6 %, 0.75 |

By calendar year, coverage was 78.2 to 82.6 % in Texas (both halves) and 73.9 to 83.7 % in Brazil half B. Brazil half A has two companies and 98 cases at 6 months, and covered 67.3 %. A fixed ± 30 % has a slightly lower score than the range in Texas, with coverage below what 80 % asks, and covers about half in Brazil.

Total of five wells or more of one user, all years:

| Data, horizon | Totals scored, half A / half B | Coverage, half A / half B |
| --- | ---: | ---: |
| Texas, 6 months | 276 / 276 | 87.7 / 80.1 % |
| Texas, 12 months | 110 / 112 | 87.3 / 79.5 % |
| Brazil, 6 months | 7 / 45 | 42.9 / 75.6 % |
| Brazil, 12 months | 0 / 15 | — / 86.7 % |

With the forecast as the centre, the sum of the well limits covered 93 to 95 % of the totals of half B.

Totals are less certain than single wells: there are few of them, and by calendar year the coverage in Texas went from 67.9 to 91.3 %. The Brazilian totals are too few to judge.

**Issue months.** The tables above issue forecasts at quarter ends. A second public run issued them in every month, ranged each well from the past of the other wells of its user, and compared learning from past forecasts of every month with learning from those of the same month of the quarter only, which is what a third of the dates gives.

Over all cases of all users, coverage was the same for both: 79.0 to 80.3 % in Texas and 78.4 to 80.1 % in Brazil, for `from_past` and `last_rate_mix` at 6 and 12 months. No month of the quarter differed from another by more than 2 points.

A single user has far fewer wells, so both were also run on draws of 40 wells of one user (111 to 200 draws in each of the four cells). Learning from every month:

| Data, horizon | Median gap between the best and worst month of the quarter, `from_past`: same month only / every month | 5 to 95 % of draws cover, every month |
| --- | ---: | ---: |
| Texas, 6 months | 2.8 / 2.2 points | 67 to 88 % |
| Texas, 12 months | 3.6 / 3.4 points | 61 to 92 % |
| Brazil, 6 months | 4.0 / 3.6 points | 63 to 89 % |
| Brazil, 12 months | 5.2 / 4.1 points | 69 to 94 % |

The gap was also smaller with `last_rate_mix`. Mean coverage did not change, and the score changed by less than 1 %. So `step_months=1` is recommended because the result depends less on the month in which the data end, not because it covers more. It does not narrow the spread from one group of wells to another: **a group of 40 wells can sit far from 80 %**, more so at 12 months.

## Outputs

`ForecastRanges` holds `as_of`, `months` (H), `wells` (`WellRange(well, forecast_bbl, lower_bbl, upper_bbl, centre_bbl)` in name order), `total_centre_bbl`, `total_lower_bbl`, `total_upper_bbl`, `dependence`, `cases`, `counted_cases`, `past_wells`, `cutoffs`, `periods`, `past_coverage`, `past_coverage_cases`, `past_coverage_by_phase`, `centre` (`activity_forecast` or `last_rate_mix`, the one used), `requested_centre`, `diagnostics`, `nominal_coverage` (0.8), `volume_unit` and `volume_basis`.

`diagnostics`: `fewer_than_four_periods`, `wells_without_past`, `centre_by_default`, `past_coverage_outside_70_90` (the average or any phase) and `past_coverage_one_phase`.

## Rejections

| Code | Condition |
| --- | --- |
| `insufficient_data` | fewer than 30 counted cases or 10 wells, for all wells or, with `leave_own_out`, without one of them, issue dates that do not span two target windows, or `centre = last_rate_mix` without a positive mix everywhere |
| `invalid_observation` | a record or forecast has another type, `forecasts` is empty or not a mapping, two records share well and issue date, or a well did not produce in the month of `as_of` |
| `invalid_well` | a well name is not a non-empty string |
| `invalid_date` | forecasts differ in `as_of`, or a target month of a record had not ended at `as_of` |
| `invalid_weight` | forecasts differ in `weight` |
| `invalid_horizon` | records differ in horizon, or a forecast or its activity path is shorter than it |
| `invalid_volume` | a volume or `last_rate_bbl_day` is negative or not finite, or a forecast total is zero |
| `invalid_model` | `centre` is not one of the three values |
| `invalid_month` | `issued` is not a month end, `last_target_month` is not a first day, or a forecast month is not the next after `as_of` |
| `date_required` | a date is not a `datetime.date` |
| `numeric_range` | the forecast of a record is zero, or a result leaves floating-point range |

## Cases and acceptance

[The case](cases/forecast-range.json) has forecasts of 2^20 bbl, so that `F^0.65 = 2^13` and every miss is an integer; its limits and dependence are exact. [The independent check](../evaluation/evaluate_forecast_range.py) runs synthetic wells through the installed public API, repeats the rule, with the centre that the result names, in its own code and measures coverage. With 20 wells that stop independently, one well was inside 89 % of the time and the total every time in 15 calls: the floor of `ρ` makes the total too wide when wells really miss apart. With one six-month shutdown of all wells, not seen before, no well was inside for that window, and `past_coverage` did not flag the calls made before it.

## Sources and decisions

The two order statistics of the misses follow split conformal prediction: J. Lei, M. G'Sell, A. Rinaldo, R. J. Tibshirani and L. Wasserman, *Distribution-free predictive inference for regression*, Journal of the American Statistical Association 113, 1094 (2018). The original was not opened for this contract. The two-sided form, the exponent, the choice of centre, the dependence, the total and the past coverage are Wellkit's own and no source states them.
