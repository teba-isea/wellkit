"""Compare explicit P recipe forecasts on two synthetic monthly oil histories.

`forecast_monthly_modular` is deprecated. The next minor release removes it.
"""

from calendar import monthrange
from datetime import date

from wellkit import decline, production


def main():
    recipe = production.THMRecipeP(seed=20261220, perturbation_stddev=1e-6)
    for july_rate in (81, 0):
        rates_bbl_day = (75, 105, 105, 89, 86, 78, july_rate, 73, 68, 63, 65, 59)
        history = [
            decline.MonthlyVolume(date(2024, month, 1), rate * monthrange(2024, month)[1])
            for month, rate in enumerate(rates_bbl_day, 1)
        ]
        result = production.forecast_monthly_modular(
            history, recipe, as_of=date(2024, 12, 31), months=3,
        )
        print(f"July rate {july_rate} bbl/d, model anchored at {result.origin_month} + "
              f"{result.origin_offset_days:g} days")
        print("Active bounds", result.fit.active_bounds)
        for row in result.forecast:
            print(f"{row.month_end} {row.volume_bbl:.2f} bbl")
        print(f"Quarter total {result.forecast[-1].cumulative_bbl:.2f} bbl")


    # Retain the calendar spacing when one complete measurement is unavailable.
    model = production.MonthlyTHM(
        q0_bounds_bbl_day=(10, 10000), annual_secant_bounds=(1e-6, .8),
        final_b_bounds=(.5, 1.5), telf_bounds_days=(5, 50), gaps="skip",
    )
    sparse = [row for row in history if row.month.month != 6]
    result = production.forecast_monthly_modular(
        sparse, model, as_of=date(2024, 12, 31), months=1,
    )
    print(f"Fit {len(result.used_months)} monthly rates through day {result.midpoint_days[-1]:g}")

    with_tail = decline.SegmentedTHM.from_annual_secant(
        q0_bbl_day=500, annual_secant=.65, final_b=.75, telf_days=25.125,
        terminal=decline.THMExponentialTerminal(annual_tangent=.12),
    )
    print(f"Exponential segment starts at day {with_tail.knots_days[-1]:.2f}")


if __name__ == "__main__":
    main()
