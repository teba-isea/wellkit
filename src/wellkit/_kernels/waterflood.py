"""Buckley-Leverett displacement on a table of relative permeability, solved in closed form.

Rows are ``(water_saturation, water_mobility, oil_mobility)``, with both mobilities on one scale.
Mobilities are linear between rows, so the fractional flow of each interval is a ratio of two
linear functions, and its tangents come from quadratics. The interval where water starts to move
is not interpolated: a straight line from zero there would invent a front.
"""
from math import sqrt
from typing import NamedTuple

Row = tuple[float, float, float]


class Outlet(NamedTuple):
    """The state at the outlet end; ``oil`` is the oil recovered in pore volumes."""

    oil: float
    saturation: float
    water_cut: float


class Front(NamedTuple):
    pore_volumes: float
    saturation: float
    water_cut: float
    total_mobility: float


def _at(low: Row, high: Row, t: float) -> tuple[float, float, float]:
    """Saturation, water cut and total mobility at the fraction ``t`` of an interval."""
    water = low[1] + t * (high[1] - low[1])
    total = water + low[2] + t * (high[2] - low[2])
    return low[0] + t * (high[0] - low[0]), water / total, total


def _intervals(rows: tuple[Row, ...]):
    return ((low, high) for low, high in zip(rows, rows[1:]) if low[1] > 0)


def _mobile(rows: tuple[Row, ...]):
    return (_at(row, row, 0.0) for row in rows if row[1] > 0)


def front(rows: tuple[Row, ...], initial: float) -> Front:
    """The tangent to the fractional flow curve from ``(initial, 0)``: the steepest chord."""
    candidates = list(_mobile(rows))
    for low, high in _intervals(rows):
        span = high[0] - low[0]
        water, water_step = low[1], high[1] - low[1]
        total, total_step = low[1] + low[2], high[1] + high[2] - low[1] - low[2]
        rise = water_step * total - water * total_step
        # rise * (offset + t) = (total + total_step t)(water + water_step t)
        a = total_step * water_step
        b = total * water_step + water * total_step - rise
        c = total * water - rise * (low[0] - initial) / span
        if a:
            inside = b * b - 4 * a * c
            if inside < 0:
                continue
            root = -0.5 * (b + (sqrt(inside) if b >= 0 else -sqrt(inside)))
            solutions = [root / a] + ([c / root] if root else [])
        else:
            solutions = [-c / b] if b else []
        candidates += [_at(low, high, t) for t in solutions if 0 < t < 1]
    saturation, cut, total = max(candidates, key=lambda point: point[1] / (point[0] - initial))
    return Front((saturation - initial) / cut, saturation, cut, total)


def outlet(rows: tuple[Row, ...], initial: float, injected: float) -> Outlet:
    """Welge's average saturation after ``injected`` pore volumes, past breakthrough.

    The tangent of slope ``1 / injected`` gives the least ``S - initial + injected (1 - fw)``.
    """
    candidates = list(_mobile(rows))
    for low, high in _intervals(rows):
        total, total_step = low[1] + low[2], high[1] + high[2] - low[1] - low[2]
        rise = (high[1] - low[1]) * total - low[1] * total_step
        if total_step and rise > 0:
            t = (sqrt(injected * rise / (high[0] - low[0])) - total) / total_step
            if 0 < t < 1:
                candidates.append(_at(low, high, t))
    return min(Outlet(saturation - initial + injected * (1 - cut), saturation, cut)
               for saturation, cut, _ in candidates)


def later_fronts(rows: tuple[Row, ...], front_saturation: float,
                 depth: float) -> tuple[tuple[float, float], ...]:
    """Jumps behind the first front: where rows lie more than ``depth`` below their envelope."""
    points = [(saturation, cut) for saturation, cut, _ in _mobile(rows)
              if saturation >= front_saturation]
    hull: list[tuple[float, float]] = []
    for saturation, cut in points:
        while len(hull) > 1 and (
                (hull[-1][1] - hull[-2][1]) * (saturation - hull[-2][0])
                <= (cut - hull[-2][1]) * (hull[-1][0] - hull[-2][0])):
            hull.pop()
        hull.append((saturation, cut))
    jumps = []
    for (low, low_cut), (high, high_cut) in zip(hull, hull[1:]):
        slope = (high_cut - low_cut) / (high - low)
        if any(low_cut + slope * (saturation - low) - cut > depth
               for saturation, cut in points if low < saturation < high):
            jumps.append((low, high))
    return tuple(jumps)
