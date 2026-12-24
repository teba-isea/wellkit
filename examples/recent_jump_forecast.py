"""Use a fitted curve when there is one, and the experimental assumed decline after a recent jump.

The second fit skips missing months. Exploratory evidence, on data already seen: it gave more wells a
curve, but the error did not reliably fall. Volumes alone cannot tell a shut-in from an unreported
month, so use it only when you know that the missing months were produced.

`forecast_monthly_modular` and `forecast_monthly_assumed_decline` are deprecated. The next minor release
removes them.
"""

from calendar import monthrange
from datetime import date

from wellkit import WellkitError, decline, production

REFUSED = {"insufficient_data", "fit_failed", "numeric_range", "missing_month"}
RECIPE = {"model": production.THMRecipeP(seed=20261220, perturbation_stddev=1e-6)}
# The recipe's bounds, objective and window, with missing months skipped.
SKIP_GAPS = {
    "model": production.MonthlyTHM(
        q0_bounds_bbl_day=(10, 10000), annual_secant_bounds=(1e-6, 0.8),
        final_b_bounds=(0.5, 1.5), telf_bounds_days=(5, 50), gaps="skip",
    ),
    "objective": production.MonthlyObjective(
        residual="log", loss="soft_l1", scale=0.35, log_offset_bbl_day=1e-6,
    ),
    "window": production.MonthlyWindow(mode="first_peak"),
}


def forecast(history, *, as_of, months):
    history = tuple(history)
    for fit in (RECIPE, SKIP_GAPS):
        try:
            return production.forecast_monthly_modular(history, **fit, as_of=as_of, months=months)
        except WellkitError as error:
            if error.code not in REFUSED:
                raise
    positive = sum(row.volume_bbl > 0 for row in history if row.month <= as_of)
    if positive < 3:
        return production.persist_monthly(history, as_of=as_of, months=months)
    return production.forecast_monthly_assumed_decline(history, as_of=as_of, months=months)


def lease(rates_bbl_day):
    """Complete synthetic months from January 2023."""
    months = [date(2023 + index // 12, index % 12 + 1, 1) for index in range(len(rates_bbl_day))]
    return [
        decline.MonthlyVolume(month, rate * monthrange(month.year, month.month)[1])
        for month, rate in zip(months, rates_bbl_day, strict=True)
    ]


def main():
    as_of = date(2024, 3, 31)
    base = (22, 21, 21, 20, 20, 20, 19, 19, 20, 18, 19, 18)

    jumped = lease((*base, 100, 85, 76))
    result = forecast(jumped, as_of=as_of, months=12)
    print(result.notice)
    print(f"Peak {result.peak_month}, base {result.base_rate_bbl_day:g} bbl/d, "
          f"excess {result.excess_rate_bbl_day:g} bbl/d, first-year loss {result.first_year_loss:.0%}")
    for row in result.forecast[:3]:
        print(f"{row.month_end} {row.volume_bbl:.0f} bbl")
    repeated = production.persist_monthly(jumped, as_of=as_of, months=12)
    print(f"12 months: {sum(row.volume_bbl for row in result.forecast):.0f} bbl assumed decline, "
          f"{sum(row.persistence_bbl for row in repeated.rows):.0f} bbl at the last rate")

    declining = lease((100, 93, 87, 82, 77, 73, 69, 66, 63, 60, 58, 56, 54, 52, 50))
    result = forecast(declining, as_of=as_of, months=12)
    print(f"Without a jump: {result.status} from {result.origin_month}, "
          f"{result.forecast[-1].cumulative_bbl:.0f} bbl in 12 months")


if __name__ == "__main__":
    main()
