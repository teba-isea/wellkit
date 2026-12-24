"""Evaluate a segmented THM curve with an exponential terminal from an annual secant decline."""

from wellkit import decline


def main():
    curve = decline.SegmentedTHM.from_annual_secant(
        q0_bbl_day=500, annual_secant=0.65, final_b=0.75, telf_days=25.125,
        terminal=decline.THMExponentialTerminal(annual_tangent=0.12),
    )
    print(f"Exponential segment starts at day {curve.knots_days[-1]:.2f}")
    print(f"Rate after one year {curve.rate(365):.2f} bbl/d")
    print(f"Volume of the first year {curve.volume(0, 365):.0f} bbl")


if __name__ == "__main__":
    main()
