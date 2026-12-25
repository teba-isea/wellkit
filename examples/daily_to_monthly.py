"""Sum synthetic daily oil volumes by month and forecast from the complete months."""

from datetime import date, timedelta

from wellkit import production


def main():
    # 2024 at a rate that falls each month, one closed day with no row in June, ten days of 2025.
    first = date(2024, 1, 1)
    days = []
    for offset in range((date(2025, 1, 10) - first).days + 1):
        day = first + timedelta(days=offset)
        if day != date(2024, 6, 15):
            days.append((day, 1000 * 0.95 ** (12 * (day.year - 2024) + day.month - 1)))

    for absent_day in ("unknown", "closed"):
        totals = production.monthly_volumes_from_daily(
            days, through=date(2025, 1, 10), absent_day=absent_day)
        excluded = ", ".join(f"{row.month:%Y-%m} {row.exclusion}" for row in totals.months if row.exclusion)
        forecast = production.forecast_monthly_with_fallback(
            totals.history, as_of=totals.as_of, months=12)
        volume = sum(row.volume_bbl for row in forecast.forecast)
        print(f"absent_day={absent_day}: excluded {excluded}; "
              f"fit failure {forecast.fit_failure_code}; 12 months {volume:,.0f} bbl")


if __name__ == "__main__":
    main()
