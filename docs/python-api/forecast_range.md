# wellkit.forecast_range

The 80 % range of what each well will produce in the next months, and of the total of the wells,
learned from how past forecasts of those wells missed.

```python
from calendar import monthrange
from datetime import date

from wellkit import decline, forecast_range, production


def history(k):
    rows = []
    for i in range(48):
        year, month = 2021 + i // 12, i % 12 + 1
        rate = (100 + 20 * k) * 0.98**i * (1 + ((7 * i + 3 * k) % 9 - 4) / 40)
        rows.append(decline.MonthlyVolume(date(year, month, 1), rate * monthrange(year, month)[1]))
    return rows


wells = {f"w{k}": history(k) for k in range(10)}
as_of = date(2024, 12, 31)
past = production.back_forecast_activity(wells, as_of=as_of, months=6, step_months=1)
now = {name: production.forecast_monthly_with_activity(rows, as_of=as_of, months=6)
       for name, rows in wells.items()}
result = forecast_range.monthly_forecast_ranges(past.records, now)
assert result.total_lower_bbl < result.total_upper_bbl
```

- Make the past forecasts with `production.back_forecast_activity` and `step_months=1`, so every
  calendar month is learned from and checked, and give today's
  `forecast_monthly_with_activity` of each well. The `months` of the past forecasts set the range.
- **Do not add the limits of wells.** `total_lower_bbl` and `total_upper_bbl` are the range of the
  total. `dependence` says how much the wells miss together.
- **A field-wide stop is not covered.** When many wells stop together, the volumes can fall far below
  the range.
- **Read `past_coverage`**, the share of past cases that the same rule would have held, and
  `past_coverage_by_phase`, the same by issue month. It cannot warn
  of a kind of event that the past does not hold.
- The range is built around one of two centres: your forecast, or the last rate mix, which is the
  same mix with the last monthly rate in place of the decline curve (with the default weight, three
  quarters last rate and one quarter activity path). `centre=` takes `"from_past"` (default: whichever
  scored better on your past), `"activity_forecast"` or `"last_rate_mix"`. `centre` of the result says
  which was used and `centre_bbl` of each well gives the value.
- **`centre_bbl` can lie outside the limits of its well**, also below `lower_bbl`. The limits come from
  how past forecasts missed; when they mostly came out high, the whole range sits below the centre.
- `diagnostics` of the result: `fewer_than_four_periods` (fewer than four past windows that do not
  overlap), `wells_without_past` (a well takes the misses of the others), `centre_by_default` (the past
  could not choose a centre) and `past_coverage_outside_70_90` (the 80 % range did not hold on your past).
- **Compare `past_coverage` of the two** before you rely on either:

```python
for centre in ("activity_forecast", "last_rate_mix"):
    other = forecast_range.monthly_forecast_ranges(past.records, now, centre=centre)
    print(centre, other.past_coverage, other.past_coverage_cases)
```

  Picking the better one after looking is optimistic: it will likely do worse than its
  `past_coverage` says.
- `leave_own_out=True` gives each well the misses of the others only. `total_centre_bbl` is the
  total of the centres used. A centre can lie outside its own limits when past forecasts mostly
  fell short or long.
- Leave out wells that did not produce in the month of `as_of`: they are refused.
- On public data the range covered about 80 % on the whole. It is not a guarantee for your wells.

[Runnable synthetic example](../../examples/forecast_range.py) ·
[Contract, assumptions and evidence](../../specs/forecast-range.md)
