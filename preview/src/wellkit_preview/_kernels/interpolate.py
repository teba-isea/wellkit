"""A straight line between table nodes, copied from Wellkit."""

from bisect import bisect_left


def interpolate(x: float, xs: tuple[float, ...], ys: tuple[float, ...]) -> float:
    """Straight line between the neighbours of ``x``; ``xs`` rises and contains ``x``."""
    i = bisect_left(xs, x)
    if xs[i] == x:
        return ys[i]
    share = (x - xs[i - 1]) / (xs[i] - xs[i - 1])
    return ys[i - 1] + share * (ys[i] - ys[i - 1])
