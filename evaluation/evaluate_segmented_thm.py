"""Independent installed-API checks for segmented THM and the first fit of the fallback forecast.

Run with python -I after installing the wheel. --curve-only needs no extra.
"""
import argparse
from calendar import monthrange
from datetime import date
from math import e, exp, isclose, nextafter
from unittest.mock import patch

from wellkit import decline, production


def close(value, expected, *, rel=2e-12, abs_tol=1e-12):
    if not isclose(value, expected, rel_tol=rel, abs_tol=abs_tol):
        raise AssertionError(f"{value!r} versus {expected!r} (relative tolerance {rel})")


def reference_rate(t, q0, d0, bf, telf):
    # Integrate the loss ratio 1/D in each constant-b regime. Use
    # powers for rate and accumulate from the original conditions.
    inverse_decline = 1 / d0
    rate = q0
    for left, right, b in (
        (0, (e - 1) * telf, 2),
        ((e - 1) * telf, (e + 1) * telf, bf / e + 2 * (1 - 1 / e)),
        ((e + 1) * telf, float("inf"), bf),
    ):
        if t <= left:
            break
        width = min(t, right) - left
        if b:
            next_inverse_decline = inverse_decline + b * width
            rate *= (inverse_decline / next_inverse_decline) ** (1 / b)
            inverse_decline = next_inverse_decline
        else:
            rate *= exp(-width / inverse_decline)
    return rate


def quadrature(fn, start, stop, knots):
    def simpson(left, right, panels):
        step = (right - left) / panels
        # Work in relative panel coordinates, including very short late intervals.
        return step / 3 * (
            fn(left) + fn(right)
            + sum((4 if index % 2 else 2) * fn(left + step * index)
                  for index in range(1, panels))
        )

    edges = (start, *(knot for knot in knots if start < knot < stop), stop)
    total = 0.0
    for left, right in zip(edges, edges[1:]):
        panels = 8
        previous = simpson(left, right, panels)
        while panels < 65536:
            panels *= 2
            area = simpson(left, right, panels)
            if isclose(area, previous, rel_tol=1e-12, abs_tol=1e-13):
                total += area
                break
            previous = area
        else:
            raise AssertionError("Reference quadrature did not converge")
    return total


def check_curve():
    q0, d0, telf = 500.0, .013, 25.125
    knots = ((e - 1) * telf, (e + 1) * telf)
    for bf in (0, .5, 1, 1.5, 2):
        curve = decline.SegmentedTHM(q0_bbl_day=q0, decline_per_day=d0,
                                     final_b=bf, telf_days=telf)

        def rate(t):
            return reference_rate(t, q0, d0, bf, telf)

        for value, expected in zip(curve.knots_days, (0, *knots), strict=True):
            close(value, expected)
        assert curve.cumulative(0) == 0
        for time in (0, 25, *knots, 61, 180):
            close(curve.rate(time), rate(time))
        for knot in knots:
            close(curve.rate(nextafter(knot, 0)), curve.rate(nextafter(knot, float("inf"))))
            close(curve.cumulative(nextafter(knot, 0)), curve.cumulative(knot))
        for start, stop in ((0, 180), (25, 180), (49.5, 105.5), (190.125, 190.1250001)):
            close(curve.volume(start, stop), quadrature(rate, start, stop, knots))
        close(curve.cumulative(180), quadrature(rate, 0, 180, knots))


def refused_second_solve():
    """Refuse the lease-scaled fit, so that the result shows the first one, Recipe P."""
    import scipy.optimize

    solve, calls = scipy.optimize.least_squares, []

    def least_squares(*args, **options):
        calls.append(None)
        if len(calls) == 2:
            raise ValueError("synthetic solver refusal")
        return solve(*args, **options)

    return patch("scipy.optimize.least_squares", least_squares)


def check_recipe():
    for july, expected, params, active in (
        (81, (1773.415158, 1539.847433, 1641.567266),
         (107.077325989, .423014045721, 1.055267927, 5), (("telf_days", "lower"),)),
        (0, (1713.534351, 1495.104082, 1601.836545),
         (107.443390225, .492396441646, 1.5, 50), (("final_b", "upper"), ("telf_days", "upper"))),
    ):
        history = [
            decline.MonthlyVolume(date(2024, month, 1), rate * monthrange(2024, month)[1])
            for month, rate in enumerate((75, 105, 105, 89, 86, 78, july, 73, 68, 63, 65, 59), 1)
        ]
        with refused_second_solve():
            result = production.forecast_monthly_with_fallback(history, as_of=date(2024, 12, 31), months=3,
                                                                method="lease_scaled")
        assert result.diagnostics == ("kept_fixed_fit",)
        assert result.parameters_at_bound == active
        for (_, actual), target in zip(result.curve_parameters, params, strict=True):
            close(actual, target, rel=2e-4)
        for row, target in zip(result.forecast, expected, strict=True):
            close(row.volume_bbl, target, rel=2e-4)
        q0, fraction, bf, telf = params
        d0 = ((1 - fraction) ** -2 - 1) / (2 * 365.25)
        days = (320.5, 351.5, 379.5, 410.5)
        knots = ((e - 1) * telf, (e + 1) * telf)
        for start, stop, row, target in zip(days[:-1], days[1:], result.forecast, expected, strict=True):
            area = quadrature(lambda t: reference_rate(t, q0, d0, bf, telf), start, stop, knots)
            close(area, target, rel=2e-8)
            close(row.volume_bbl, area, rel=2e-4)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--curve-only", action="store_true")
    options = parser.parse_args()
    check_curve()
    if not options.curve_only:
        check_recipe()
    print("Segmented THM numerical expectations passed")
