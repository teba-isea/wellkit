"""Independent checks of wellkit.well_allocation. Run with python -I against an installed wheel.

The volumes are compared with a day by day sum, and the sharing with the Lagrange
solution of weighted least squares. All inputs are synthetic.
"""

import math
import random
from datetime import date, timedelta

from wellkit import well_allocation as wa


def day_sum(tests, month, days, linear):
    every, day = [], month
    while day.month == month.month:
        before = max((d for d in tests if d <= day))
        after = min((d for d in tests if d > day), default=None)
        rate = tests[before]
        if linear and after is not None:
            rate += (tests[after] - rate) * (day - before).days / (after - before).days
        every.append(rate)
        day += timedelta(days=1)
    return days * sum(every) / len(every)


def check_volumes(rng):
    for _ in range(300):
        tests = {date(2023, 12, 20): rng.uniform(1, 500)}
        for _ in range(rng.randint(0, 5)):
            tests[date(2024, 1, 1) + timedelta(rng.randrange(90))] = rng.uniform(1, 500)
        month, days = date(2024, rng.randint(1, 3), 1), rng.uniform(0, 29)
        for between in ("previous", "linear"):
            (row,) = wa.theoretical_volumes(
                [wa.TestRate("a", d, q, None) for d, q in tests.items()], [wa.ProducingTime("a", month, days)],
                between_tests=between, maximum_test_age_days=200)
            assert math.isclose(row.volume_stb, day_sum(tests, month, days, between == "linear"), rel_tol=1e-9)


def check_sharing(rng):
    for _ in range(300):
        booked = [rng.uniform(100, 900) for _ in range(rng.randint(2, 8))]
        error = [rng.uniform(1, 40) for _ in booked]
        total = sum(booked) * rng.uniform(0.97, 1.03)
        # Q = B + multiplier * U**2, the multiplier set by the constraint.
        multiplier = (total - sum(booked)) / sum(u * u for u in error)
        result = wa.allocate_total(
            [wa.TheoreticalVolume(f"w{i}", date(2024, 1, 1), 31, b, u, 1, 0)
             for i, (b, u) in enumerate(zip(booked, error))], total_stb=total, method="by_uncertainty")
        for share, b, u in zip(result.shares, booked, error):
            assert math.isclose(share.allocated_stb, b + multiplier * u * u, rel_tol=1e-9)


def main():
    rng = random.Random(20261226)
    check_volumes(rng)
    check_sharing(rng)
    print("volumes and sharing agree with the independent sums")


if __name__ == "__main__":
    main()
