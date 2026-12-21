"""Independent checks for 5Q. Run with python -I against an installed wheel."""

import argparse
from math import exp, isclose, log, nextafter

from wellkit import WellkitError, decline, series
from wellkit.serialize import dumps, loads


def close(actual, expected, *, rel=2e-9, abs_tol=0.0):
    if not isclose(actual, expected, rel_tol=rel, abs_tol=abs_tol):
        raise AssertionError(f"{actual!r} != {expected!r} (rtol={rel}, atol={abs_tol})")


def rejects(code, fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except WellkitError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(f"expected {code}")


def exponent(t, final_b, transition):
    # SPE-167242 Eq. 5 in its decreasing-Gompertz form.
    e_gamma = 1.781072417990198
    return 2 - (2 - final_b) * exp(-exp(e_gamma * (2.5 - t / transition) / 1.5))


def rk4(start, stop, initial, final_b, transition, steps):
    def derivative(t, state):
        reciprocal, log_rate, _ = state
        return exponent(t, final_b, transition), -1 / reciprocal, exp(log_rate)

    def shift(state, slope, dt):
        return tuple(value + rate * dt for value, rate in zip(state, slope))

    width = (stop - start) / steps
    state = initial
    for index in range(steps):
        t = start + index * width
        k1 = derivative(t, state)
        k2 = derivative(t + width / 2, shift(state, k1, width / 2))
        k3 = derivative(t + width / 2, shift(state, k2, width / 2))
        k4 = derivative(t + width, shift(state, k3, width))
        state = tuple(value + width / 6 * (a + 2 * b + 2 * c + d)
                      for value, a, b, c, d in zip(state, k1, k2, k3, k4))
    return state


def check_thm():
    curve_type = decline.SmoothTHM
    q0, d0, final_b, transition = 700.0, 0.017, 0.43, 17.25
    curve = curve_type(q0_bbl_day=q0, decline_per_day=d0,
                       final_b=final_b, telf_days=transition)
    assert (curve.rate(0), curve.cumulative(0), curve.D(0), curve.beta(0)) == (q0, 0, d0, 0)
    initial = (1 / d0, log(q0), 0.0)
    left = 0
    for t in (0.25, transition, 2.5 * transition, 70.125, 600):
        coarse = rk4(left, t, initial, final_b, transition, 2048)
        fine = rk4(left, t, initial, final_b, transition, 4096)
        for a, b in zip(coarse, fine):
            close(a, b, rel=2e-10)
        reciprocal, log_rate, area = fine
        close(curve.rate(t), exp(log_rate))
        close(curve.D(t), 1 / reciprocal)
        close(curve.beta(t), t / reciprocal)
        close(curve.b(t), exponent(t, final_b, transition))
        close(curve.cumulative(t), area)
        close(curve.volume(left, t), area - initial[2])
        close(curve.volume(t, nextafter(t, float("inf"))),
              exp(log_rate) * (nextafter(t, float("inf")) - t))
        left, initial = t, fine

    a, b, c = 8.125, 2.5 * transition, 300.75
    close(curve.volume(a, c), curve.volume(a, b) + curve.volume(b, c))
    for center in (transition, b):
        h = 1e-3
        close((log(curve.rate(center - h)) - log(curve.rate(center + h))) / (2 * h),
              curve.D(center), rel=2e-8)
        close((1 / curve.D(center + h) - 1 / curve.D(center - h)) / (2 * h),
              curve.b(center), rel=2e-8)
        close((curve.cumulative(center + h) - curve.cumulative(center - h)) / (2 * h),
              curve.rate(center), rel=2e-8)

    constant = curve_type(q0_bbl_day=q0, decline_per_day=d0, final_b=2, telf_days=transition)
    for t in (1e-6, transition, 1e6):
        root = (1 + 2 * d0 * t) ** 0.5
        close(constant.rate(t), q0 / root)
        close(constant.cumulative(t), 2 * q0 * t / (root + 1))

    instant = curve_type(q0_bbl_day=q0, decline_per_day=d0, final_b=1, telf_days=1e-12)
    close(instant.rate(100), q0 / (1 + d0 * 100))
    close(instant.cumulative(100), q0 / d0 * log(1 + d0 * 100))
    close(curve.beta(1e10), 1 / final_b, rel=1e-7)
    tail = curve_type(q0_bbl_day=q0, decline_per_day=d0, final_b=0, telf_days=transition)
    reference = rk4(0, 100 * transition, (1 / d0, log(q0), 0), 0, transition, 16384)
    close(tail.D(1e12), 1 / reference[0])
    # Beyond 100 T the Gompertz correction is negligible in float64.
    close(tail.cumulative(1e6), reference[2] + exp(reference[1]) * reference[0])
    close(tail.rate(10_005) / tail.rate(10_000), exp(-5 * tail.D(10_000)))
    assert tail.rate(1e6) == 0

    for name, value, code in (("q0_bbl_day", -1, "invalid_model"),
                              ("decline_per_day", float("nan"), "invalid_model"),
                              ("telf_days", 0, "invalid_model"),
                              ("final_b", 2.1, "invalid_b")):
        parameters = dict(q0_bbl_day=q0, decline_per_day=d0, final_b=final_b, telf_days=transition)
        rejects(code, curve_type, **(parameters | {name: value}))
    for method in (curve.rate, curve.cumulative, curve.D, curve.beta, curve.b):
        for invalid in (-1, float("inf"), float("nan"), True):
            rejects("invalid_time", method, invalid)
    rejects("invalid_interval", curve.volume, 3, 3)
    rejects("invalid_time", curve.volume, 3, float("nan"))


def check_grid():
    grid = series.log_time_grid
    result = grid(0.25, 16.0, count=7)
    assert result[0] == 0.25 and result[-1] == 16.0
    for actual, expected in zip(result, (0.25, 0.5, 1, 2, 4, 8, 16), strict=True):
        close(actual, expected, rel=2e-14)
    assert grid(1, 2, count=2) == (1.0, 2.0)
    result = grid(1e-250, 1e250, count=5)
    close(result[2], 1, rel=2e-13)
    assert loads(dumps(result)) == result
    for start, stop in ((0, 1), (2, 1), (1, 1), (1, float("inf")), (float("nan"), 1)):
        rejects("invalid_time", grid, start, stop, count=3)
    for count in (1, True, 3.0):
        rejects("invalid_count", grid, 1, 10, count=count)
    rejects("numeric_range", grid, 1, nextafter(1, 2), count=3)


def check_bourdet():
    derivative = series.bourdet_derivative
    x = (0, 0.125, 0.75, 1.8, 2.2, 4)
    times = tuple(exp(v) for v in x)
    linear = tuple(-2.5 * v + 1 for v in x)
    for window in (0, 0.18, 100):
        for actual in derivative(iter(times), iter(linear), smoothing_decades=window):
            close(actual, -2.5, rel=2e-14)
    quadratic = tuple(v * v for v in x)
    result = derivative(times, quadratic, smoothing_decades=0)
    for actual, expected in zip(result, (x[1], *(2 * v for v in x[1:-1]), x[-2] + x[-1])):
        close(actual, expected, rel=2e-14)

    # Cubic interpolation error is hL*hR; unlike a quadratic it exposes the stencil.
    cubic = tuple(v**3 for v in x)
    result = derivative(times, cubic, smoothing_decades=0.18)
    neighbors = ((0, 2), (0, 2), (1, 3), (2, 5), (2, 5), (4, 5))
    for i, (left, right) in enumerate(neighbors):
        if left == i or right == i:
            expected = (cubic[right] - cubic[left]) / (x[right] - x[left])
        else:
            expected = 3 * x[i] ** 2 + (x[i] - x[left]) * (x[right] - x[i])
        close(result[i], expected, rel=2e-14)
    assert loads(dumps(result)) == result
    ties = derivative((1, 10, 100, 1000), (0, 1, 4, 9), smoothing_decades=1)
    for actual, expected in zip(ties, (1, 2, 4, 5)):
        close(actual, expected / log(10), rel=2e-14)
    for t, y, code in (((0, 1), (2, 3), "invalid_time"),
                       ((1, 1), (2, 3), "invalid_time"),
                       ((2, 1), (2, 3), "invalid_time"),
                       ((1, float("nan")), (2, 3), "invalid_time"),
                       ((1, 2), (2, float("inf")), "invalid_samples"),
                       ((1, 2), (2,), "invalid_samples"),
                       ((1,), (2,), "invalid_samples")):
        rejects(code, derivative, t, y, smoothing_decades=0)
    for window in (-1, float("inf"), float("nan"), True):
        rejects("invalid_smoothing", derivative, (1, 2), (2, 3), smoothing_decades=window)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    checks = {"thm": check_thm, "grid": check_grid, "bourdet": check_bourdet}
    parser.add_argument("--feature", choices=checks)
    args = parser.parse_args()
    for feature, check in checks.items():
        if args.feature is None or args.feature == feature:
            check()
            print(f"5Q {feature} expectations passed")
