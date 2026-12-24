"""Forecast synthetic months with a fitted curve, and with the fallback when the fit is refused."""

from calendar import monthrange
from datetime import date

from wellkit import decline, production


def lease(rates_bbl_day):
    """Complete months from January 2023."""
    months = [date(2023 + index // 12, index % 12 + 1, 1) for index in range(len(rates_bbl_day))]
    return [
        decline.MonthlyVolume(month, rate * monthrange(month.year, month.month)[1])
        for month, rate in zip(months, rates_bbl_day, strict=True)
    ]


def main():
    declining = (100, 93, 87, 82, 77, 73, 69, 66, 63, 60, 58, 56, 54, 52, 50)
    jumped = (22, 21, 21, 20, 20, 20, 19, 19, 20, 18, 19, 18, 100, 85, 76)
    for name, rates in (("Steady decline", declining), ("Recent jump", jumped)):
        result = production.forecast_monthly_with_fallback(lease(rates), as_of=date(2024, 3, 31), months=6)
        print(f"{name}: source {result.source}, fit refusal {result.fit_failure_code}")
        for row in result.forecast:
            print(f"  {row.month_end} {row.volume_bbl:.0f} bbl")


if __name__ == "__main__":
    main()
