# wellkit.forecast_range

The 80 % range of what each well will produce in the next months, and of the total of the wells,
learned from how past forecasts of those wells missed. **For a table of monthly volumes, use
[`field.forecast`](field.md) instead.** In the next release: [how to install it](../status.md).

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

## Read the result

- **Do not add the limits of wells.** `total_lower_bbl` and `total_upper_bbl` are the range of the total. `dependence` says how much the wells miss together.
- **Read `past_coverage`**: the share of past cases that the same rule would have held. `past_coverage_by_phase` is the same by issue month. It cannot warn of a kind of event that the past does not hold.
- **A field-wide stop is not covered.** When many wells stop together, the volumes can fall far below the range.
- **`centre_bbl` can lie outside the limits of its well.** The limits come from how past forecasts missed. When they mostly came out high, the whole range sits below the centre.
- On public data the range covered about 80 % on the whole. It is not a guarantee for your wells.

`diagnostics` of the result:

| Code | Meaning |
| --- | --- |
| `fewer_than_four_periods` | Fewer than four past windows that do not overlap |
| `wells_without_past` | A well takes the misses of the others |
| `centre_by_default` | The past could not choose a centre |
| `past_coverage_outside_70_90` | The 80 % range did not hold on your past |
| `past_coverage_one_phase` | The past forecasts were all issued in one phase of the quarter |

## Give it the right inputs

- Make the past forecasts with `production.back_forecast_activity` and `step_months=1`, so that every calendar month is learned from and checked. Give today's `forecast_monthly_with_activity` of each well. The `months` of the past forecasts set the range.
- Leave out wells that did not produce in the month of `as_of`: they are refused.
- `leave_own_out=True` gives each well the misses of the others only.

## Choose the centre

The range is built around one of two centres. `centre` of the result says which was used, `centre_bbl` of each well gives its value and `total_centre_bbl` their total.

| `centre=` | The range is built around |
| --- | --- |
| `"from_past"` (default) | Whichever of the two scored better on your past |
| `"activity_forecast"` | Your forecast |
| `"last_rate_mix"` | The same mix with the last monthly rate in place of the decline curve. With the default weight, three quarters last rate and one quarter activity path |

Compare `past_coverage` of the two before you rely on either:

```python
for centre in ("activity_forecast", "last_rate_mix"):
    other = forecast_range.monthly_forecast_ranges(past.records, now, centre=centre)
    print(centre, other.past_coverage, other.past_coverage_cases)
```

Picking the better one after looking is optimistic: it will likely do worse than its `past_coverage` says.

[Runnable synthetic example](../../examples/forecast_range.py) ·
[Contract, assumptions and evidence](../../specs/forecast-range.md)

## Other records

Results and parts of results that the text above does not name.

| Record | What it holds | Fields |
| --- | --- | --- |
| `ForecastRanges` | Ranges of several wells and of their total over the `months` after `as_of`. | `as_of`, `months`, `wells`, `total_centre_bbl`, `total_lower_bbl`, `total_upper_bbl`, `dependence`, `cases`, `counted_cases`, `past_wells`, `cutoffs`, `periods`, `past_coverage`, `past_coverage_cases`, `past_coverage_by_phase`, `centre`, `requested_centre`, `diagnostics`, `nominal_coverage`, `volume_unit`, `volume_basis` |
| `WellRange` | The forecast volume of one well over the horizon and its 80 % range, in surface bbl. | `well`, `forecast_bbl`, `lower_bbl`, `upper_bbl`, `centre_bbl` |
