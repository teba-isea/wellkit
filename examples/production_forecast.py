"""Run with python -I production_forecast.py against an installed Wellkit."""

from datetime import date

from wellkit import decline, production


def main():
    history = [
        decline.MonthlyVolume(date(2024, 1, 1), 310),
        decline.MonthlyVolume(date(2024, 2, 1), 290),
        decline.MonthlyVolume(date(2024, 3, 1), 310),
        decline.MonthlyVolume(date(2024, 4, 1), 275),
    ]
    result = production.forecast_monthly(
        history, decline.Exponential(), as_of=date(2024, 3, 31), months=2
    )
    print("Fit months", *result.used_months)
    print("Excluded months", *result.excluded_months)
    print("Fit diagnostic", result.fit.identification)
    print("Volume basis", result.volume_basis)
    for row in result.forecast[1:]:
        print(
            row.month_end,
            f"{row.volume_bbl:.2f} {result.volume_unit},",
            f"{row.cumulative_bbl:.2f} {result.volume_unit} cumulative,",
            f"{row.rate_bbl_day:.2f} {result.rate_unit} at close",
        )


if __name__ == "__main__":
    main()
