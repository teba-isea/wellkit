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
    comparison = production.compare_monthly(
        history, decline.Exponential(), start=date(2023, 12, 1), as_of=cutoff, months=2
    )
    result = comparison.fitted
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
        fit.identification if isinstance(fit, decline.MonthlyFit) else fit.free_b.b_interval
    )
    print("Fit diagnostic", diagnostic)
    print("Volume basis", result.volume_basis)
    print("Last observed minus fitted", f"{comparison.last_residual_bbl:+.2f} bbl")
    print("Scale factor", f"{comparison.scale_factor:.2f}")
    for row in result.forecast[1:]:
        print(
            row.month_end,
            f"{row.volume_bbl:.2f} {result.volume_unit},",
            f"{row.cumulative_bbl:.2f} {result.volume_unit} cumulative,",
            f"{row.rate_bbl_day:.2f} {result.rate_unit} at close",
        )
    # Here all three agree because the observed rate is exactly 10 bbl/d.
    april = comparison.rows[0]
    print(
        "April fitted, rescaled, persistence (bbl)",
        f"{april.fitted_bbl:.2f} {april.rescaled_bbl:.2f} {april.persistence_bbl:.2f}",
    )
    error = april.fitted_bbl - held_out.volume_bbl
    print(f"April forecast minus observed: {error:+.2f} {result.volume_unit}")

    with_zero = [decline.MonthlyVolume(date(2023, 12, 1), 0), *history]
    outcome = production.compare_monthly_or_persistence(
        with_zero, decline.Exponential(), as_of=cutoff, months=2
    )
    if isinstance(outcome, production.PersistenceOnly):
        print("Review required", outcome.review_required, outcome.fit_error_code)
        print("Last observation", outcome.last_observed.month)
        print("Months since last observation", outcome.months_since_last_observation)
        for reference in outcome.rows:
            print(reference.month_end, f"Reference {reference.persistence_bbl:.2f} bbl")


if __name__ == "__main__":
    main()
