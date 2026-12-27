"""Forecast synthetic wells that stop, then tune the activity weight on their own past forecasts."""

from calendar import monthrange
from datetime import date

from wellkit import decline, production


def history(rate, stopped):
    rows = []
    for index in range(48):
        month = date(2021 + index // 12, index % 12 + 1, 1)
        volume = 0.0 if index in stopped else rate * 0.98**index * monthrange(month.year, month.month)[1]
        rows.append(decline.MonthlyVolume(month, volume))
    return rows


def main():
    wells = {"A": history(400, {14, 15, 30}), "B": history(250, {22, 23, 24}),
             "C": history(600, {9, 36, 37}), "D": history(150, {18, 40})}
    as_of = date(2024, 12, 31)

    past = production.back_forecast_activity(wells, as_of=as_of, months=6)
    print(f"{len(past.records)} past forecasts, {past.dropped} cutoffs dropped")
    tuned = production.tune_activity_weight([r for r in past.records if r.well != "A"], as_of=as_of)
    print(f"6-month weight {tuned.weight:.3f} from {tuned.cases} forecasts of {tuned.wells} other wells")

    for label, weight in (("curve", 0), ("default", 0.25), ("tuned", tuned.weight)):
        result = production.forecast_monthly_with_activity(wells["A"], as_of=as_of, months=6, weight=weight)
        print(f"{label}: {sum(row.volume_bbl for row in result.forecast):,.0f} bbl in 6 months")
    print(f"share of month 6 expected to produce {result.producing_share[-1]:.3f}")


if __name__ == "__main__":
    main()
