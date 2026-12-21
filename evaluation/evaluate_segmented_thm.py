"""Independent installed-API checks for segmented THM and modular fitting.

Run with python -I after installing the wheel. --curve-only needs no extra.
"""
import argparse
from calendar import monthrange
from datetime import date
from math import e, exp, isclose, nextafter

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
        result = production.forecast_monthly_modular(
            history, production.THMRecipeP(seed=20261220, perturbation_stddev=1e-6),
            as_of=date(2024, 12, 31), months=3,
        )
        assert result.used_months == tuple(row.month for row in history[1:])
        assert result.midpoint_days == (0, 30, 60.5, 91, 121.5, 152, 183, 213.5, 244, 274.5, 305)
        assert result.zero_months == ((date(2024, 7, 1),) if july == 0 else ())
        assert result.fit.active_bounds == active
        for (_, actual), target in zip(result.fit.parameters, params, strict=True):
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
        close(result.forecast[-1].cumulative_bbl, sum(expected), rel=2e-4)


def check_exponential():
    # Calendar averages equal this midpoint exponential exactly by construction.
    d0, q0 = .003, 120.0
    origin = date(2024, 1, 1)
    history = []
    for month in range(1, 7):
        day = date(2024, month, 1)
        duration = monthrange(2024, month)[1]
        age = (day - origin).days + duration / 2 - 15.5
        history.append(decline.MonthlyVolume(day, duration * q0 * exp(-d0 * age)))
    exponential = production.MonthlyExponential(q0_bounds_bbl_day=(20, 200),
                                                 decline_bounds_per_day=(0, .01))
    for loss, scale in (("linear", None), ("soft_l1", .25)):
        for residual, offset in (("linear", None), ("log", 0.0)):
            result = production.forecast_monthly_modular(
                history, exponential, as_of=date(2024, 6, 30), months=1,
                objective=production.MonthlyObjective(loss=loss, residual=residual,
                                                       scale=scale, log_offset_bbl_day=offset),
            )
            start = (date(2024, 7, 1) - origin).days - 15.5
            expected = q0 / d0 * (exp(-d0 * start) - exp(-d0 * (start + 31)))
            close(result.forecast[0].volume_bbl, expected, rel=1e-8)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--curve-only", action="store_true")
    options = parser.parse_args()
    check_curve()
    if not options.curve_only:
        check_recipe()
        check_exponential()
    print("Segmented THM numerical expectations passed")
