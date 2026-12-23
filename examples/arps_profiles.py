"""Forecast a synthetic well through growth and two decline regimes."""

from datetime import date

from wellkit.decline import (
    ArpsProfile, ArpsSegment, ArpsTransition, GeneralArpsProfile, convert_decline, forecast,
)


def main():
    annual_secant_percent = 55
    daily_decline = convert_decline(
        annual_secant_percent,
        from_period_days=365.25,
        to_period_days=1,
        from_convention="secant",
        to_convention="nominal",
        from_unit="percent",
        to_unit="fraction",
        b=2,
    )

    model = ArpsProfile(
        date(2024, 2, 1), 65, -0.045, -0.7,
        transitions=(
            ArpsTransition(14.5, 2, decline_per_day=daily_decline),
            ArpsTransition(100, 0.65),
        ),
        terminal_decline_per_day=0.002,
    )
    print(f"Daily nominal decline at the peak: {daily_decline:.7f}")
    for knot in model.knots_days:
        state = model.diagnostics_at_days(knot)
        print(f"Day {knot:8.3f}: {model.rate_at_days(knot):7.2f} bbl/day, "
              f"D={state.decline_per_day:+.6f}/day, b={state.b:g}")

    for row in forecast(model, as_of=date(2024, 1, 31), months=3):
        print(f"{row.month_end}: {row.volume_bbl:,.2f} bbl, "
              f"{row.rate_bbl_day:,.2f} bbl/day at close")

    general = GeneralArpsProfile(
        date(2024, 1, 1), 90, .012, .7,
        segments=(ArpsSegment(15.5, q0_bbl_day=0),
                  ArpsSegment(45.25, q0_bbl_day=150, decline_per_day=.02, b=.6)),
    )
    age = general.time_at_rate(120)
    print(f"Post-restart 120 bbl/day at elapsed day {age:.2f}")


if __name__ == "__main__":
    main()
