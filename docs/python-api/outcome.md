# wellkit.outcome

**Experimental:** not validated against measurements. Names, rules and defaults may change in any release. See [API stability](../stability.md#experimental).

What was measured after a job on a well? Field units, oil and liquid in STB/d, liquid without diluent. Contract: [job outcome](../../specs/job-outcome.md). Example: [examples/job_outcome.py](../../examples/job_outcome.py).

```python
from wellkit import outcome

result = outcome.job_outcome(rates, job_date=job, as_of=today, review_days=14,
                             events=[], cohort=neighbours)
```

- `job_outcome(rates, *, job_date, as_of, review_days, job_end_date=None, rate_basis="producing_day", events=None, cohort=None)` returns `JobOutcome`.
- `monthly_rate(month, *, oil_stb, water_stb=None, producing_days=None, rate_basis="producing_day")` returns the `JobRate` of a month.
- Records: `JobRate(date, oil_rate_stb_day, liquid_rate_stb_day=None, uptime_fraction=None, period="day")` and `JobEvent(date, kind, end_date=None)`.

`JobOutcome`: `status` (`known` or `not_known_yet`), `missing`, `reason`, `rate_basis`, `window_start`, `window_end`, `records_before`, `records_after`, `baseline_method` (`forecast` for months, `level` for days and tests), `field_ratio`, `field_wells`, `baseline_oil_rate_stb_day`, `actual_oil_rate_stb_day`, `gain_oil_rate_stb_day`, `gain_liquid_rate_stb_day`, `uptime_before`, `uptime_after` (means over the records that state the time on), `records_without_hours_before`, `records_without_hours_after`, `measured_days`, `unmeasured_days`, `measured_gain_oil_bbl`, `measured_gain_from_rate_bbl`, `measured_gain_from_uptime_bbl`, `other_events` (None: other changes are not known), `diagnostics`.

The volumes are of the measured days only, computed record by record: days without a measured oil rate and time on count neither as production nor as zero, and `unmeasured_days` says how many there are. A spot test stands for its own day, so the volume is not the total gain of the window. Records and events after `as_of` are not read.

## What you must supply

- At least 6 oil rates before the job over 30 days or more, the latest within 62 days of it, and at least 2 days or tests (or one full month) after it.
- Hours on (`uptime_fraction`), for volumes and downtime: a record without it is not counted in the volume, and `missing` names the side and `reason` how many lack it.
- Every other change you know of, or `events=()` to say there was none.
- Optionally, 5 or more other wells with no job in those dates (`cohort`), to remove what the whole field did.

## What it does not tell you

The total gain of the window: the volume covers only the measured days, and a spot test stands for its own day. Whether the job worked, or that it caused the gain: the engineer who signed concludes. There is no range for the gain and no "yes" or "no": on public monthly data a range wide enough to be honest detected a gain equal to the recent rate in only 42 % of wells of medium variability (50 % was required). Wells with no job at all differ from their baseline by about a third of it (median). Whether the well will keep it, or whether it is added recovery and not acceleration.
