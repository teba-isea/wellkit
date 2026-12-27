"""Least-squares minimum of one parameter between two limits.

The one search behind the bounded fits: a caller hands over an objective and the nodes to
sample, and keeps its own scaling and its own rule for accepting or refusing the answer.
"""
from math import exp, log as ln, sqrt
from typing import NamedTuple

_RATIO = (sqrt(5)-1)/2
_STEPS = 100
_SAME_NODE = 1e-12  # relative distance below which two nodes are one
_BESIDE = 1e-8      # an answer this fraction of the range from a limit is beside it
ROUNDING = 4e-15    # error of a residual, as a fraction of its datum: a few operations of one ulp


class Minimum(NamedTuple):
    at: float
    solved: tuple               # what the objective returned there: the cost and its companions
    sampled: tuple[float, ...]  # cost at the nodes, ascending: the ends are the limits


def bounded_minimum(objective, grid, *, log=False, rounding=None) -> Minimum:
    """Return the least cost of ``objective(x)`` between the lowest and highest node of ``grid``.

    ``objective`` returns a tuple: the cost, then the values solved with it at x. Equal costs
    go to the lower tuple, then to the lower x.

    ``rounding(x)`` is the error that the cost at the limit x may carry. Without it the cost
    is a sum of squared residuals f of data of order one, whose error is near ulp*sqrt(f).

    Every sampled local minimum is refined between its neighbors by golden section, a limit
    between itself and its only neighbor, so a minimum may lie anywhere in the range.
    ``log=True`` divides the intervals in log(x) and needs positive nodes.

    An answer beside a limit, up to the next node, is that limit exactly unless its cost is
    lower by more than rounding, so the caller can tell an answer at a limit from one inside.
    The grid is finite: a minimum narrower than its spacing can be missed.
    """
    nodes = _distinct(sorted(grid))
    found = [(objective(x), x) for x in nodes]
    costs = tuple(solved[0] for solved, _ in found)
    lower, upper = nodes[0], nodes[-1]
    into, back = (ln, lambda x: min(upper, max(lower, exp(x)))) if log else (float, float)
    for left, right in _brackets(costs):
        at = back(_golden(lambda x: objective(back(x))[0], into(nodes[left]), into(nodes[right])))
        found.append((objective(at), at))
    solved, at = min(found)
    if lower < at < upper:
        near = _BESIDE*(into(upper)-into(lower))
        for end, inner in ((0, 1), (len(nodes)-1, len(nodes)-2)):
            held, limit = found[end]
            beside = abs(into(at)-into(limit)) <= max(near, abs(into(nodes[inner])-into(limit)))
            error = rounding(limit) if rounding else ROUNDING*sqrt(held[0])
            if beside and solved[0] >= held[0]-error:
                return Minimum(limit, held, costs)
    return Minimum(at, solved, costs)


def _distinct(nodes):
    """Merge nodes that differ by rounding: two of them would bracket nothing."""
    kept = [nodes[0]]
    for x in nodes[1:]:
        if x-kept[-1] > _SAME_NODE*abs(x):
            kept.append(x)
    if kept[-1] != nodes[-1]:
        # Both limits stay as given: the upper one replaces the inner node it merged with.
        kept[max(1, len(kept)-1):] = [nodes[-1]]
    return kept


def _brackets(costs):
    """Yield the neighbors of every sampled minimum; inside a plateau there is none."""
    last = len(costs)-1
    for i, cost in enumerate(costs):
        left, right = max(0, i-1), min(last, i+1)
        if cost <= min(costs[left], costs[right]) and cost < max(costs[left], costs[right]):
            yield left, right


def _golden(objective, low, high):
    x, z = high-_RATIO*(high-low), low+_RATIO*(high-low)
    fx, fz = objective(x), objective(z)
    for _ in range(_STEPS):
        if fx < fz:
            high, z, fz = z, x, fx
            x = high-_RATIO*(high-low)
            fx = objective(x)
        else:
            low, x, fx = x, z, fz
            z = low+_RATIO*(high-low)
            fz = objective(z)
    return (low+high)/2
