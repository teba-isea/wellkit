"""Evaluate a transient decline and diagnose its log-rate slope at synthetic ages."""

from math import log

from wellkit import decline, series


def main():
    curve = decline.SegmentedTHM(
        q0_bbl_day=500, decline_per_day=0.013, final_b=0.75, telf_days=25.125,
    )
    days = series.log_time_grid(5, 500, count=9)
    rates = tuple(map(curve.rate, days))
    # With log(rate) as the observation, the exact derivative is -beta.
    slopes = series.bourdet_derivative(days, map(log, rates), smoothing_decades=0)
    print("Day      bbl/d   Nominal D (/d)        b     Beta   Bourdet beta")
    for age, rate, slope in zip(days, rates, slopes):
        print(f"{age:6.1f} {rate:8.2f} {curve.D(age):15.5f} {curve.b(age):8.3f} "
              f"{curve.beta(age):8.3f} {-slope:14.3f}")
    print(f"Volume from day 30 to 60: {curve.volume(30, 60):.2f} bbl")

    with_tail = decline.SegmentedTHM.from_annual_secant(
        q0_bbl_day=500, annual_secant=.65, initial_b=1.8, final_b=.75, telf_days=25.125,
        terminal=decline.THMHyperbolicTerminal(at_days=180.5, b=.2),
    )
    print(f"Terminal age {with_tail.knots_days[-1]:g} days, "
          f"volume across the switch {with_tail.volume(150, 210):.2f} bbl")


if __name__ == "__main__":
    main()
