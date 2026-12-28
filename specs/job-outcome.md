# job-outcome

## Status and scope

**Experimental** (see [API stability](../docs/stability.md#experimental)): not validated against measurements.

`wellkit.outcome.job_outcome` and `monthly_rate`, in Python and `wellkit.call`; `wellkit.field.job_outcomes` runs them for many wells. It measures what was made after a job: the baseline rate fixed before it, the real one, the gain, downtime, the oil of the measured days of a review window and the other known changes. **It gives no verdict**: no range of the gain and no "yes" or "no", because none passed its test on public data (see Evidence), and it says nothing about the cause. The engineer who signed the job concludes.

## Inputs

| Input | Meaning |
| --- | --- |
| `rates` | `JobRate` records of one well, all days (or tests) or all months: `date`, `oil_rate_stb_day` (STB/d), `liquid_rate_stb_day` (without diluent, STB/d), `uptime_fraction` (0 to 1), `period` |
| `job_date`, `job_end_date` | first and last day of the job |
| `as_of` | the date of the answer; records and events after it are dropped before any check between records |
| `review_days` | length of the review window, from the day after the job ends |
| `rate_basis` | `producing_day` (default): rates while producing, downtime separate. `calendar_day`: rates over calendar time, downtime inside them |
| `events` | `JobEvent(date, kind, end_date)` of other changes; `()` says there were none, None that it is not known |
| `cohort` | records, in the same `period`, of other wells with no job in those dates, by well name |

`monthly_rate(month, oil_stb=, water_stb=, producing_days=, rate_basis=)` turns a month of volumes into a record. A blank is never zero; oil above 0 with 0 producing days leaves the time on unknown.

## Rules

**Baseline**, fixed at the job date; nothing later of this well enters it. Records of the 365 days before the job must show a producing well.

- Months (`baseline_method` `forecast`): `production.forecast_monthly_with_fallback` on the volumes (rate times days of the month) of the months before the month of the job, made at the end of the month before it. See [fallback](monthly-assumed-decline.md).
- Days and tests (`level`): the median rate `q_m` of the records above 0 of the 182 days before the job (the last 3 when there are none), placed at the median of their days `t_m` and declining as established leases do:

```text
baseline(t) = q_m * exp(a * (t - t_m) / 365.25),  a = -0.08935584246798628 per year
```

**Field movement.** With `cohort`, each other well gets its own baseline for the same dates and the ratio of its real mean rate to it. With 5 or more wells that can be answered, the baseline is multiplied by the median ratio (`field_ratio`, `field_wells`). Otherwise, or when that median is 0, there is no correction and `too_few_field_wells` says so.

**Gain.** Rates are compared over the records wholly inside the window that hold a rate, weighted by producing time `d u` (days times uptime; days when uptime is blank or on the calendar basis):

```text
gain rate = mean(real) - mean(baseline)
```

**Volume, of the measured days only.** A record is measured when it holds an oil rate and, on the producing-day basis, its time on, or is fully down and reports no oil. `measured_days` is the days of the measured records and `unmeasured_days` is `review_days` less that: days without a record, with blank oil or time on, or outside a whole month. Nothing is assumed of them, neither production nor zero, and a spot test stands for its own day only, so **the volume is not the total gain of the window**. It is computed record by record, with `L` the days of the record, `q` its rate, `u` its time on and `b` its own baseline rate (times the field ratio), and then summed:

```text
on the producing-day basis:
  real     = q * u * L
  baseline = b * u_before * L
  rate part   = (q - b) * u * L
  uptime part = b * (u - u_before) * L
  measured_gain_oil_bbl = sum(real - baseline) = sum(rate part) + sum(uptime part)
on the calendar-day basis: measured_gain_oil_bbl = sum((q - b) * L)
```

`u_before` and `uptime_after` are the share of time on over the records, of the 365 days before the job and of the window, that state it; None when none does. The records that do not are counted in `records_without_hours_before` and `records_without_hours_after`, and on the producing-day basis any of them puts `hours_on_before_job` or `hours_on_after_job` in `missing`, with the count in `reason`. A blank or unusable record changes only the counts of days, never the sum. The liquid gain is the mean real liquid rate less the median of the recent one.

**Not known yet.** `status` is `not_known_yet` and no gain is given when any of these is in `missing`: `review_window_end` (`as_of` before the end of the window), `production_before_job` (the latest record with a rate or hours, in the 62 days before the job, is absent or shows no production: the well was stopped), `oil_rates_before_job` (fewer than 6), `longer_baseline` (they span under 30 days), `oil_rates_after_job` (fewer than 2 days or tests, or no full month), `days_after_job` (the last is less than 7 days after the job), `forecastable_history` (months only: the forecast does not accept the history). The counts are conventions of Wellkit. `hours_on_before_job`, `hours_on_after_job` and `event_list` in `missing` do not stop the gain.

**No verdict.** Every result holds the diagnostic `no_verdict_no_range_passed_its_test`, and no field answers whether the expected gain was reached.

**Other changes.** Events known on `as_of` that overlap the period from 30 days before the job to the end of the window are named in `other_events`; an empty list given means none listed. Without a list `other_events` is None, `event_list` is in `missing` and other changes are not known. The 30 days are a convention of Wellkit.

## Table form

`field.job_outcomes(jobs, *, as_of, review_days, tests=None, monthly=None, events=None, rate_basis=..., compute_missing_rates=False)`: exactly one of `tests` and `monthly`. The liquid and oil rates of `tests` are the reported ones; blank ones are computed ([pumped test](pumped-test.md), rule 2) only with `compute_missing_rates`. Without it a gain that lacks oil rates which could be computed has the status `rate_computable_not_reported`. The records of one date are read together, each rate and the uptime from those that state it. Two that state a different oil rate, liquid rate or uptime refuse the job with `conflicting_tests` (`conflicting_records` for two rows of one month), but only on a date the calculation reads: those of the history before the job and of the review window. A test whose water and diluent are more than its liquid gives oil below zero, a contradiction: it is left out, and the row names it with the note `oil_below_zero_left_out`. Doubtful tests among those read ([quality](quality.md#verdict-on-one-test)) are used and named in `notes` and `reason`. `jobs` has `well`, `job_date` and optionally `job_end_date`. `events` has `well`, `date`, `kind` and optionally `end_date`. Other rows of `jobs` of the same well count as other changes. The column `other_events` holds their names or `none listed`; without `events` it ends with `other changes not known`. Rows of any table after `as_of` are not read. The cohort of a job is the wells of the rates table with no row in `jobs` and no event from 30 days before that job on. See [field](field.md).

## Method and why it is what it is

An interrupted time series with a baseline from pre-job data only, which is how a stimulation or workover is usually evaluated (extrapolate before the job, count the oil above it: Ruz Rojas, Amaya and Mendoza, 2006, [doi](https://doi.org/10.29047/01225383.494); text extracts read). Interrupted time series needs points before and after a known date and warns of co-interventions (Bernal, Cummins and Gasparrini, Int J Epidemiol 46, 2017, [PMC5407170](https://pmc.ncbi.nlm.nih.gov/articles/PMC5407170/)), hence the event rule. Untreated series that move with the treated one carry much of the strength of causal estimates (Brodersen et al., Ann Appl Stat 9, 2015, [arXiv](https://arxiv.org/abs/1506.00356)); here they enter only as the median field ratio. The check is a placebo in time (Abadie, J Econ Lit 59, 2021). The Petroleum Resources Management System (2018, section 2.3) defines incremental volumes of future projects, not an after-job test; a gain over a short window can be acceleration and not added recovery.

## Evidence

Placebo: a job date drawn where no job happened, so the true gain is 0.

**The verdict that did not pass.** Candidate: the baseline above with the field ratio, and a range of the gain from past placebo misses of the well and its neighbours (finite-sample ranks as in [forecast range](forecast-range.md)); "yes" needs the low end above 0. Protocol fixed before running: Brazil onshore monthly oil (ANP), calendar basis, wells split in three by a hash of their name, 700 wells a group; the last group was run once. Required: the range holds 0 gain in at least 78 % of cases; a false "yes" (expected gain of 10 % of the baseline) in at most 10 %; and an added gain equal to the recent rate of the well detected in at least 50 % of wells of low and of medium variability, review of 6 months. Variability is the median month-on-month change of the logarithm of the rate over 12 months, in thirds.

| Final group | 3 months | 6 months | 12 months |
| --- | --- | --- | --- |
| Range holds 0 gain, cases with a range | 84 % | 85 % | 86 % |
| Range holds 0 gain, all 700 (no range counted as a miss) | 81 % | 80 % | **76 %** |
| False "yes" | 7 % | 7 % | 7 % |
| Added gain equal to recent rate detected | 48 % | 44 % | 36 % |
| Added gain of 50 % detected | 28 % | 25 % | 20 % |
| Added gain of 30 % detected | 19 % | 19 % | 12 % |
| Width of the range, times the baseline | 2.1 | 2.3 | 2.6 |

| 6 months, by variability | low | medium | high |
| --- | --- | --- | --- |
| Range holds 0 gain | 70 % | 88 % | 95 % |
| False "yes" | 12 % | 6 % | 4 % |
| Added gain equal to recent rate detected | 73 % | **42 %** | 18 % |

The third requirement failed (42 % in medium variability wells), so there is no "yes", no "no" and no range. An independent check added that over all 700 wells, counting a withheld range as a miss, 12 months also fails the first (76 %). The overall coverage also hides that the calm wells are under-covered.

**Error of the gain that is returned**, median absolute, share of the baseline rate: monthly, final group, 3, 6 and 12 months: 35 %, 37 % and 38 %. On the choosing group it was 33 %, 32 % and 34 %, against 40 %, 43 % and 49 % for a straight line fitted to the logarithm of the rates of the 365 days before the job. On daily data of 6 public wells (Volve), with rates per producing day, the `level` baseline misses by 13 % at 14 days (546 cases) and 14 % at 30 days (253), and **the straight line was closer there: 8 % and 9 %**. Six wells of one field do not settle which is better for days and tests.

## Outputs

`JobOutcome`: see [the reference](../docs/python-api/outcome.md). `diagnostics`: `no_verdict_no_range_passed_its_test`, `window_has_unmeasured_days`, `too_few_field_wells`, `liquid_gain_not_known`, `downtime_not_separated`.

## Rejections

`invalid_rates`, `invalid_rate`, `invalid_volume`, `invalid_fraction`, `invalid_producing_days`, `invalid_option`, `invalid_date`, `invalid_window`, `invalid_events`, `conflicting_records`, `numeric_range`.

## Cases and acceptance

[Tests](../tests/test_job_outcome.py) compute expectations from exact histories and the volume identities. [The evaluation](../evaluation/evaluate_job_outcome.py) checks a grid of them through the installed package. The public data runs are not part of the repository.

## Sources and decisions

Decisions of Wellkit: the two baselines, the 182 days, the field ratio and its 5 wells, the minimum counts, the 62 and 30 day windows, no range and no verdict, volumes of measured days only.
