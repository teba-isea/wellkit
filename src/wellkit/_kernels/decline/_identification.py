"""The interval of a free b and when a free-b fit is an ordinary answer.

The interval holds b, refits the other parameters and keeps the b whose sum of
squares stays within loss * (1 + F(level; 1, n - p) / (n - p)): the F test for one
parameter, A. Ruckstuhl, Introduction to Nonlinear Regression (ZHAW, 2010), 4.d.
"""

from dataclasses import dataclass

from ..._errors import WellkitError

LEVEL = 0.95
B_BOUND_TOLERANCE = 1e-6      # fraction of the b range
OTHER_BOUND_TOLERANCE = 1e-8  # fraction of the rate or decline range
LOSS_FLOOR = 1e-12            # of the energy of the data: a rise below this is rounding
LOWER_OBJECTIVE_TOLERANCE = 1e-6  # of the objective: a profile this far below it refutes it
_NODES = 32


@dataclass(frozen=True)
class FreeBEvidence:
    """What a free-b fit found, whether or not it is an ordinary answer.

    These are candidate values: only ``model`` of the result, when not None, is an
    accepted curve. Rate and decline are those at the ``origin`` of the fit.
    ``b_interval`` is None when it was not or could not be computed; ``interval_problem``
    then says why it could not: "no_degrees_of_freedom", "profile_not_evaluated" or
    "profile_found_lower_objective" (the candidate is not the least-squares minimum).
    """

    candidate_q0_bbl_day: float
    candidate_decline_per_day: float
    candidate_b: float
    b_interval: tuple[float, float] | None
    level: float | None
    degrees_of_freedom: int
    interval_problem: str | None = None


def on_bound(name, value, lower, upper):
    """Name the bound that value rests on, or None."""
    margin = (B_BOUND_TOLERANCE if name == "b" else OTHER_BOUND_TOLERANCE) * (upper - lower)
    if value - lower <= margin:
        return f"{name}_lower"
    if upper - value <= margin:
        return f"{name}_upper"
    return None


class _NotEvaluated(Exception):
    pass


def profile_interval(profile, b, b_bounds, loss, observations, parameters, floor):
    """Return (interval or None, degrees of freedom, diagnostic or None).

    ``profile(b)`` is the smallest sum of squares with b held, or None if that refit
    failed. The interval spans the outermost accepted b, even across a rejected gap;
    an end equal to a bound means the bound itself is accepted.
    """
    degrees = observations - parameters
    if degrees < 1:
        return None, degrees, "no_degrees_of_freedom"
    try:
        from scipy.stats import f
    except ImportError as exc:
        raise WellkitError("the free-b interval requires SciPy. Reinstall Wellkit with its "
                           "dependencies.", code="missing_dependency") from exc
    rise = max(floor, loss * float(f.ppf(LEVEL, 1, degrees)) / degrees)
    target = loss + rise
    lower, upper = b_bounds

    def held(at):
        value = loss if at == b else profile(at)
        if value is None:
            raise _NotEvaluated
        return value

    nodes = sorted({lower, upper, b, *(lower + (upper - lower) * i / _NODES
                                       for i in range(1, _NODES))})

    def crossing(outside, inside):
        for _ in range(30):
            middle = (outside + inside) / 2
            if held(middle) <= target:
                inside = middle
            else:
                outside = middle
        return inside

    try:
        values = [held(at) for at in nodes]
        if min(values) < loss - max(floor, LOWER_OBJECTIVE_TOLERANCE * loss):
            return None, degrees, "profile_found_lower_objective"
        accepted = [i for i, value in enumerate(values) if value <= target]
        first, last = accepted[0], accepted[-1]
        low = nodes[first] if first == 0 else crossing(nodes[first - 1], nodes[first])
        high = nodes[last] if last == len(nodes) - 1 else crossing(nodes[last + 1], nodes[last])
    except _NotEvaluated:
        return None, degrees, "profile_not_evaluated"
    return (low, high), degrees, None


def b_identified(interval, b_bounds):
    """Whether the interval reaches neither bound of b."""
    return interval is not None and b_bounds[0] < interval[0] and interval[1] < b_bounds[1]
