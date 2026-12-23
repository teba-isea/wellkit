"""Bounded multistart refinement of the explicit normalized-rate grid objective."""
from ..._errors import WellkitError
from dataclasses import dataclass
from fractions import Fraction
from itertools import product
from math import exp, expm1, isfinite, log1p, sqrt

from ._identification import (LEVEL, LOSS_FLOOR, FreeBEvidence, b_identified, on_bound,
                              profile_interval)
from .classic_rate_time_free_b import (
    FreeBFit, ProfilePoint, _bounds, _grid, _number, _shape, fit_rate_time_free_b,
)

__all__ = ["RateTimeSolution", "RefinementRun", "RefinementResult", "refine_rate_time"]


@dataclass(frozen=True)
class RateTimeSolution:
    anchor: Fraction
    reference_rate: Fraction
    initial_rate: Fraction
    decline: Fraction
    b: Fraction
    loss: Fraction
    active_constraints: tuple[str, ...]

    def rates(self, times):
        values = []
        for time in times:
            elapsed = _number(time)-self.anchor
            if elapsed < 0:
                raise WellkitError("time_before_anchor", code="time_before_anchor")
            exact = self.initial_rate*_shape(self.decline, self.b, elapsed)
            value = float(exact)
            if not isfinite(value) or (exact > 0 and value == 0):
                raise WellkitError("prediction_out_of_range", code="prediction_out_of_range")
            values.append(value)
        return tuple(values)


@dataclass(frozen=True)
class RefinementRun:
    region: str
    status: str
    iterations: int
    final_step: Fraction
    candidate: ProfilePoint | None


@dataclass(frozen=True)
class RefinementResult:
    status: str
    solution: RateTimeSolution | None
    grid: FreeBFit
    runs: tuple[RefinementRun, ...]
    refinement_evaluations: int
    diagnostics: tuple[str, ...]

    @property
    def converged(self):
        return self.solution is not None


class _Budget(Exception):
    pass


def _float_residuals(rows, decline, b, amplitude_bounds):
    """Float residuals of the normalized rate, with q0 projected into its bounds."""
    shapes = []
    for t, _ in rows:
        dt = decline*t
        product = b*dt
        shapes.append(exp(-dt*(log1p(product)/product if product else 1.0)))
    norm = sum(g*g for g in shapes)
    low, high = amplitude_bounds
    amplitude = sum(y*g for (_, y), g in zip(rows, shapes))/norm if norm else low
    amplitude = max(low, min(high, amplitude))
    return [y-amplitude*g for (_, y), g in zip(rows, shapes)]


def _polish(residuals, start):
    """Levenberg-Marquardt on the unit square.

    The pattern poll stalls in the narrow D/b valley; this finishes the descent.
    """
    point = list(start)
    current = residuals(point)
    loss = sum(r*r for r in current)
    damping = 1e-3
    for _ in range(200):
        columns = []
        for axis in range(2):
            step = 1e-7*max(point[axis], 1e-3)
            low, high = max(0.0, point[axis]-step), min(1.0, point[axis]+step)
            ends = []
            for value in (low, high):
                moved = list(point)
                moved[axis] = value
                ends.append(residuals(moved))
            columns.append([(right-left)/(high-low) for left, right in zip(*ends)])
        a, c = (sum(v*v for v in column) for column in columns)
        cross = sum(u*v for u, v in zip(*columns))
        g, h = (sum(v*r for v, r in zip(column, current)) for column in columns)
        while damping < 1e12:
            aa, cc = a*(1+damping), c*(1+damping)
            determinant = aa*cc-cross*cross
            if determinant > 0:
                move = (-(cc*g-cross*h)/determinant, -(aa*h-cross*g)/determinant)
            else:
                move = (-g/aa if aa else 0.0, -h/cc if cc else 0.0)
            trial = [max(0.0, min(1.0, x+d)) for x, d in zip(point, move)]
            candidate = residuals(trial)
            value = sum(r*r for r in candidate)
            if value < loss:
                break
            damping *= 10
        else:
            break
        size = max(abs(x-y) for x, y in zip(trial, point))
        point, current, loss = trial, candidate, value
        damping = max(damping/10, 1e-9)
        if size < 1e-13:
            break
    return tuple(point)


def _held_b_loss(rows, b, decline_bounds, amplitude_bounds):
    """Smallest float loss over D with b held: a log-spaced scan, then golden section."""
    low, high = decline_bounds
    span = max(t for t, _ in rows) or 1.0

    def loss(decline):
        return sum(r*r for r in _float_residuals(rows, decline, b, amplitude_bounds))

    first, last = log1p(low*span), log1p(high*span)
    grid = sorted({low, high, *(expm1(first+(last-first)*i/64)/span for i in range(1, 64)),
                   *(low+(high-low)*2.0**-i for i in range(1, 41))})
    values = [loss(d) for d in grid]
    at = min(range(len(grid)), key=values.__getitem__)
    left, right = grid[max(at-1, 0)], grid[min(at+1, len(grid)-1)]
    ratio = (sqrt(5)-1)/2
    for _ in range(60):
        x, z = right-ratio*(right-left), left+ratio*(right-left)
        if loss(x) < loss(z):
            right = z
        else:
            left = x
    return min(values[at], loss((left+right)/2))


def judge(refined, pairs, rate_bounds, decline_bounds, b_bounds):
    """Return (status, active bounds, diagnostics, evidence) of a converged refinement.

    Only "converged" is an ordinary answer: nothing rests on a bound and the interval
    of b reaches neither b bound. The other diagnostics of the refinement decide nothing.
    """
    solution = refined.solution
    reference = float(solution.reference_rate)
    bounds = [(float(lo), float(hi)) for lo, hi in (rate_bounds, decline_bounds, b_bounds)]
    values = (float(solution.initial_rate), float(solution.decline), float(solution.b))
    # A rate or decline fixed by equal bounds is a declaration, not a limit reached.
    active = tuple(found for name, value, (lo, hi) in zip(("rate", "decline", "b"), values, bounds)
                   if hi > lo and (found := on_bound(name, value, lo, hi)))
    rows = sorted((float(_number(t)-solution.anchor), float(q)/reference)
                  for t, q in pairs if t is not None and q is not None)
    amplitudes = tuple(value/reference for value in bounds[0])
    parameters = 1 + sum(hi > lo for lo, hi in bounds[:2])
    interval, degrees, problem = profile_interval(
        lambda b: _held_b_loss(rows, b, bounds[1], amplitudes), values[2], bounds[2],
        float(solution.loss), len(rows), parameters, LOSS_FLOOR*sum(y*y for _, y in rows))
    evidence = FreeBEvidence(*values, interval, None if interval is None else LEVEL,
                             degrees, problem)
    diagnostics = refined.diagnostics if problem is None else (*refined.diagnostics, problem)
    if active:
        return "bound_limited", active, diagnostics, evidence
    if not b_identified(interval, bounds[2]):
        return "b_unidentified", active, (*diagnostics, "b_not_identified"), evidence
    return "converged", active, diagnostics, evidence


def refine_rate_time(pairs, *, anchor, reference_rate, rate_bounds, decline_bounds,
                     b_bounds, decline_steps, b_steps, profile_atol, profile_rtol,
                     missing, starts, parameter_atol, loss_atol, loss_rtol,
                     ambiguity_distance, max_iter, max_evaluations):
    """Refine best profile seeds and all four edges with bounded pattern polls.

    Parameter tolerance is in normalized box coordinates. A completed poll with
    no improvement beyond loss_atol+loss_rtol*abs(loss), at step<=parameter_atol,
    is the stopping criterion. All requested runs must converge to expose a
    solution. This is numerical local convergence, not global/statistical proof.
    """
    if type(starts) is not int or not 1 <= starts <= 20:
        raise WellkitError("invalid_starts", code="invalid_starts")
    for budget in (max_iter, max_evaluations):
        if type(budget) is not int or budget < 1:
            raise WellkitError("invalid_budget", code="invalid_budget")
    xtol, fatol, frtol, separation = map(_number,
        (parameter_atol, loss_atol, loss_rtol, ambiguity_distance))
    if not 0 < xtol <= Fraction(1, 4) or min(fatol, frtol) < 0 or not 0 < separation <= 1:
        raise WellkitError("invalid_refinement_tolerance", code="invalid_refinement_tolerance")
    rate_bounds, decline_bounds, b_bounds = tuple(rate_bounds), tuple(decline_bounds), tuple(b_bounds)
    pairs = tuple(tuple(row) for row in pairs)
    grid = fit_rate_time_free_b(pairs, anchor=anchor, reference_rate=reference_rate,
        rate_bounds=rate_bounds, decline_bounds=decline_bounds, b_bounds=b_bounds,
        decline_steps=decline_steps, b_steps=b_steps, profile_atol=profile_atol,
        profile_rtol=profile_rtol, missing=missing)
    qlo, qhi = _bounds(rate_bounds)
    dlo, dhi = _bounds(decline_bounds)
    blo, bhi = _bounds(b_bounds)
    rows = [(_number(t)-grid.anchor, _number(q)/grid.reference_rate)
            for t, q in pairs if t is not None and q is not None]
    spans = (dhi-dlo, bhi-blo)
    lows = (dlo, blo)
    cache = {}
    evaluations = 0

    def score(coordinates):
        nonlocal evaluations
        coordinates = tuple(coordinates)
        if coordinates in cache:
            return cache[coordinates]
        if evaluations >= max_evaluations:
            raise _Budget
        evaluations += 1
        cache[coordinates] = exact(coordinates)
        return cache[coordinates]

    def exact(coordinates):
        decline, b = (low+span*x for low, span, x in zip(lows, spans, coordinates))
        gs = [_shape(decline, b, t) for t, _ in rows]
        amplitude = sum(y*g for (_, y), g in zip(rows, gs))/sum(g*g for g in gs)
        amplitude = max(qlo/grid.reference_rate, min(qhi/grid.reference_rate, amplitude))
        loss = sum((y-amplitude*g)**2 for (_, y), g in zip(rows, gs))
        return ProfilePoint(b, decline, amplitude*grid.reference_rate, loss)

    # Float sums round differently in another order (plain sum() before Python 3.12).
    float_rows = sorted((float(t), float(y)) for t, y in rows)
    amplitude_bounds = (float(qlo/grid.reference_rate), float(qhi/grid.reference_rate))

    def float_residuals(unit):
        decline, b = (float(low)+float(span)*x for low, span, x in zip(lows, spans, unit))
        return _float_residuals(float_rows, decline, b, amplitude_bounds)

    def polished(point):
        unit = _polish(float_residuals, tuple(map(float, coordinates(point))))
        unit = (0.0 if x < 1e-9 else 1.0 if x > 1-1e-9 else x for x in unit)
        other = exact(tuple(Fraction(x) if span else Fraction(0) for x, span in zip(unit, spans)))
        # The poll's own threshold: rounding noise must not move a point off a bound.
        return other if point.loss-other.loss > fatol+frtol*abs(point.loss) else point

    def coordinates(point):
        return tuple((value-low)/span if span else Fraction(0)
                     for value, low, span in zip((point.decline, point.b), lows, spans))

    def order(point):
        return point.loss, point.b, point.decline, point.initial_rate

    def search(seed, region, fixed=None):
        current = tuple(seed)
        step = Fraction(1, 4)
        for iteration in range(1, max_iter+1):
            point = score(current)
            directions = [(-1, 0, 1) if spans[i] and i != fixed else (0,) for i in range(2)]
            polls = {tuple(max(Fraction(0), min(Fraction(1), x+step*v))
                           for x, v in zip(current, direction)) for direction in product(*directions)}
            ordered = sorted(polls)
            candidate_coords = min(ordered, key=lambda x: (order(score(x)), x))
            candidate = score(candidate_coords)
            threshold = fatol+frtol*abs(point.loss)
            if point.loss-candidate.loss > threshold:
                direction = tuple(a-b for a, b in zip(candidate_coords, current))
                current = candidate_coords
                # Bounded pattern extrapolation accelerates correlated D/b valleys.
                for _ in range(8):
                    trial = tuple(max(Fraction(0), min(Fraction(1), x+2*v))
                                  for x, v in zip(current, direction))
                    trial_point = score(trial)
                    if score(current).loss-trial_point.loss <= threshold:
                        break
                    direction = tuple(a-b for a, b in zip(trial, current))
                    current = trial
            elif step <= xtol:
                return RefinementRun(region, "converged", iteration, step, point)
            else:
                step /= 2
        return RefinementRun(region, "iteration_limit", max_iter, step, None)

    runs = []
    try:
        seeds = sorted(grid.profile, key=order)[:starts]
        for seed in seeds:
            runs.append(search(coordinates(seed), "box"))
        # Independently refine the best grid seed of every box edge, including corners.
        ds, bs = _grid(dlo, dhi, decline_steps), _grid(blo, bhi, b_steps)
        for axis, name, values in ((0, "decline", ds), (1, "b", bs)):
            for side in (0, 1):
                if axis == 0:
                    points = [(Fraction(side) if spans[0] else Fraction(0), (v-blo)/spans[1]) for v in bs]
                else:
                    points = [((v-dlo)/spans[0] if spans[0] else Fraction(0), Fraction(side)) for v in ds]
                seed = min(points, key=lambda x: (order(score(x)), x))
                runs.append(search(seed, name+("_lower" if side == 0 else "_upper"), fixed=axis))
    except _Budget:
        return RefinementResult("evaluation_limit", None, grid, tuple(runs), evaluations,
                                ("no_converged_solution",))
    if any(run.status != "converged" for run in runs):
        return RefinementResult("iteration_limit", None, grid, tuple(runs), evaluations,
                                ("no_converged_solution",))
    points = [polished(run.candidate) for run in runs]
    best = min(points, key=order)
    active = []
    for name, value, low, high in (("rate", best.initial_rate, qlo, qhi),
        ("decline", best.decline, dlo, dhi), ("b", best.b, blo, bhi)):
        if value == low:
            active.append(name+"_lower")
        if value == high:
            active.append(name+"_upper")
    diagnostics = ["local_poll_convergence"]
    if active:
        diagnostics.append("constraint_limited")
    if best.initial_rate == 0:
        diagnostics.append("zero_rate_unidentified")
    if best.decline == 0:
        diagnostics.append("zero_decline_b_unidentified")
    tolerance = _number(profile_atol)+_number(profile_rtol)*abs(best.loss)
    near = [point for point in points if point.loss <= best.loss+tolerance]
    if any(max(abs(a-b) for a, b in zip(coordinates(p), coordinates(q))) > separation
           for p in near for q in near):
        diagnostics.append("ambiguous_refined_solutions")
    if "flat_b_profile" in grid.diagnostics:
        diagnostics.append("grid_flat_b_profile")
    if "separated_b_alternatives" in grid.diagnostics:
        diagnostics.append("grid_separated_b_alternatives")
    solution = RateTimeSolution(grid.anchor, grid.reference_rate, best.initial_rate,
                               best.decline, best.b, best.loss, tuple(active))
    return RefinementResult("converged", solution, grid, tuple(runs), evaluations, tuple(diagnostics))
