"""Evaluate synthetic declared decline curves over a fractional-day interval."""

from datetime import date

from wellkit import decline


def main():
    origin = date(2024, 2, 1)
    curves = (
        decline.PLE.from_loss_ratio(anchor=origin, q0_bbl_day=80, d1_per_day_n=.072,
                                    d_infinity_per_day=.012, n=.4),
        decline.SEPD.from_power_coefficient(anchor=origin, q0_bbl_day=80,
                                            coefficient_per_day_n=.25, n=.5),
        decline.Duong.from_day_one(origin=origin, q1_bbl_day=80, a=1.5, m=1.25),
    )
    for curve in curves:
        start, stop = 29.25, 29.75
        volume = curve.volume_between_ages(start, stop)
        rate = curve.rate_at_age(stop)
        cumulative = curve.cumulative_at_age(stop)
        print(f"{type(curve).__name__}  {volume:.3f} bbl over [{start}, {stop}) days")
        print(f"  At age {stop} days  {rate:.3f} bbl/day  {cumulative:.3f} bbl cumulative")


if __name__ == "__main__":
    main()
