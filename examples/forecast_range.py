"""Ranges of a six-month forecast of synthetic wells that stop, and of their total."""

from calendar import monthrange
from datetime import date
from random import Random

from wellkit import decline, forecast_range, production


def history(random):
    rate, stopped, rows = random.uniform(100, 600), False, []
    for index in range(60):
        month = date(2020 + index // 12, index % 12 + 1, 1)
        stopped = random.random() < (0.4 if stopped and index < 59 else 0.04)
        volume = 0.0 if stopped else rate * 0.985**index * random.lognormvariate(0, 0.15)
        rows.append(decline.MonthlyVolume(month, volume * monthrange(month.year, month.month)[1]))
    return rows


def main():
    random = Random(1)
    wells = {f"W{number:02d}": history(random) for number in range(12)}
    as_of = date(2024, 12, 31)

    past = production.back_forecast_activity(wells, as_of=as_of, months=6, step_months=1)
    now = {name: production.forecast_monthly_with_activity(rows, as_of=as_of, months=6)
           for name, rows in wells.items() if rows[-1].volume_bbl > 0}
    result = forecast_range.monthly_forecast_ranges(past.records, now)

    for well in result.wells[:3]:
        print(f"{well.well}: {well.forecast_bbl:,.0f} bbl, 80 % range {well.lower_bbl:,.0f} to {well.upper_bbl:,.0f}")
    print(f"total of {len(result.wells)} wells: {result.total_centre_bbl:,.0f} bbl, "
          f"range {result.total_lower_bbl:,.0f} to {result.total_upper_bbl:,.0f} (dependence {result.dependence:.2f})")
    print(f"sum of the well limits, which is not the range of the total: "
          f"{sum(w.lower_bbl for w in result.wells):,.0f} to {sum(w.upper_bbl for w in result.wells):,.0f}")
    print(f"past coverage {result.past_coverage:.0%} of {result.past_coverage_cases} past forecasts")


if __name__ == "__main__":
    main()
