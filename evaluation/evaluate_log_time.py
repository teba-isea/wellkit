"""Independent checks for 5Q. Run with python -I against an installed wheel."""

import argparse
from math import exp, isclose, log, nextafter

from wellkit import WellkitError, series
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
    checks = {"grid": check_grid, "bourdet": check_bourdet}
    parser.add_argument("--feature", choices=checks)
    args = parser.parse_args()
    for feature, check in checks.items():
        if args.feature is None or args.feature == feature:
            check()
            print(f"5Q {feature} expectations passed")
