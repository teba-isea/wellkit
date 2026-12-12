"""Check the observation window before comparing a forecast with held-out oil."""

from datetime import date

from wellkit import decline, production


def months_between(first: date, last: date) -> int:
    return 12 * (last.year - first.year) + last.month - first.month


def main():
    held_out = decline.MonthlyVolume(date(2024, 4, 1), 275)
    history = [
        decline.MonthlyVolume(date(2024, 1, 1), 310),
        decline.MonthlyVolume(date(2024, 2, 1), 290),
        decline.MonthlyVolume(date(2024, 3, 1), 310),
        held_out,
    ]
    cutoff = date(2024, 3, 31)
    result = production.forecast_monthly(
        history, decline.Exponential(), start=date(2023, 12, 1), as_of=cutoff, months=2
    )
    first, last = result.used_months[0], result.used_months[-1]
    fit = result.fit
    print("Fit months", *result.used_months)
    print("Excluded months", *result.excluded_months)
    print(
        "Missing months before first observation",
        months_between(fit.model.anchor, first),
    )
    print("Internal gaps", months_between(first, last) + 1 - len(result.used_months))
    print("Months since last observation", months_between(last, cutoff))
    diagnostic = (
        fit.identification if isinstance(fit, decline.MonthlyFit) else fit.quality
    )
    print("Fit diagnostic", diagnostic)
    print("Volume basis", result.volume_basis)
    for row in result.forecast[1:]:
        print(
            row.month_end,
            f"{row.volume_bbl:.2f} {result.volume_unit},",
            f"{row.cumulative_bbl:.2f} {result.volume_unit} cumulative,",
            f"{row.rate_bbl_day:.2f} {result.rate_unit} at close",
        )
    april = result.forecast[1]
    error = april.volume_bbl - held_out.volume_bbl
    print(f"April forecast minus observed: {error:+.2f} {result.volume_unit}")


if __name__ == "__main__":
    main()
