"""Producer-based capacitance-resistance model: fit and profile-likelihood limits.

For one producer with time constant tau the period-average rate is linear in its
connectivities and in its rate at the start of the history, so least squares at a fixed tau
is a bounded linear problem and only tau is searched.
"""
import numpy as np
from scipy.optimize import lsq_linear, minimize, minimize_scalar, nnls
from scipy.stats import f as f_distribution

from .._errors import WellkitError

LEVEL = 0.95
TAU_POINTS = 160
_NEAR_POINTS = 25


def responses(days, injection, taus):
    """Period-average responses [tau, period, injector + 1].

    Columns 0..I-1 are the injection rates passed through the first-order lag
    tau dq/dt + q = w, starting from 0; the last is the decay of a unit starting rate.
    """
    taus = np.asarray(taus, dtype=float)
    periods, injectors = injection.shape
    out = np.empty((len(taus), periods, injectors + 1))
    state = np.zeros((len(taus), injectors + 1))
    state[:, -1] = 1.0
    drive = np.column_stack([injection, np.zeros(periods)])
    for k in range(periods):
        ratio = days[k] / taus
        lost = -np.expm1(-ratio)                  # 1 - exp(-dt / tau)
        mean_weight = (lost / ratio)[:, None]     # average of the decay over the period
        out[:, k] = drive[k] + (state - drive[k]) * mean_weight
        state += (drive[k] - state) * lost[:, None]
    return out


def tau_grid(days):
    return np.geomspace(0.1 * days.min(), 5.0 * days.sum(), TAU_POINTS)


def _compress(design, rates):
    """(R, z) with |R theta - z|^2 equal to |design theta - rates|^2 for every theta."""
    r = np.linalg.qr(np.column_stack([design, rates]), mode="r")
    return r[:, :-1], r[:, -1]


def _bounded(design, rates):
    """Least squares with 0 <= f <= 1 and a starting rate >= 0."""
    r, z = _compress(design, rates)
    upper = np.full(design.shape[1], 1.0)
    upper[-1] = np.inf
    theta = lsq_linear(r, z, bounds=(0.0, upper), method="bvls").x
    return theta, float(np.sum((r @ theta - z) ** 2))


class Producer:
    """The observed months of one producer and its fit."""

    def __init__(self, days, injection, rates, grid, grid_responses):
        self.days, self.injection = days, injection
        self.seen = ~np.isnan(rates)
        self.rates = rates[self.seen]
        self.grid = grid
        designs = grid_responses[:, self.seen]
        objective = [_bounded(a, self.rates)[1] for a in designs]
        best = int(np.argmin(objective))
        found = minimize_scalar(
            lambda u: _bounded(self.design(np.exp(u)), self.rates)[1],
            bounds=(np.log(grid[max(best - 1, 0)]), np.log(grid[min(best + 1, len(grid) - 1)])),
            method="bounded", options={"xatol": 1e-7})
        self.tau = float(np.exp(found.x)) if found.fun < objective[best] else float(grid[best])
        self.theta, self.rss = _bounded(self.design(self.tau), self.rates)
        self.compressed = [_compress(a, self.rates) for a in designs]

    def design(self, tau):
        return responses(self.days, self.injection, [tau])[0][self.seen]

    def residuals(self):
        return self.rates - self.design(self.tau) @ self.theta


def joint_fit(producers):
    """Impose sum over producers of f_ij <= 1 when the separate fits break it."""
    injectors = producers[0].injection.shape[1]
    free = np.array([p.theta[:injectors] for p in producers])
    if (free.sum(axis=0) <= 1.0 + 1e-9).all():
        return
    scale = max(float(np.mean([np.mean(p.rates) for p in producers])), 1e-12)
    total = sum(len(p.rates) for p in producers)
    n = len(producers)

    def unpack(z):
        block = z[: n * (injectors + 1)].reshape(n, injectors + 1)
        return block * np.r_[np.ones(injectors), scale], np.exp(z[n * (injectors + 1):])

    def objective(z):
        thetas, taus = unpack(z)
        value, gradient, tau_gradient = 0.0, np.zeros((n, injectors + 1)), np.zeros(n)
        for j, p in enumerate(producers):
            design = p.design(taus[j])
            residual = (design @ thetas[j] - p.rates) / scale
            value += residual @ residual
            gradient[j] = 2 * (design.T @ residual) / scale
            moved = (p.design(taus[j] * np.exp(1e-6)) @ thetas[j] - p.rates) / scale
            tau_gradient[j] = (moved @ moved - residual @ residual) / 1e-6
        gradient[:, -1] *= scale
        return value / total, np.r_[gradient.ravel(), tau_gradient] / total

    sums = np.zeros((injectors, n * (injectors + 2)))
    for i in range(injectors):
        sums[i, i: n * (injectors + 1): injectors + 1] = 1.0
    start = []
    for j, p in enumerate(producers):
        shrink = np.maximum(free.sum(axis=0), 1.0)
        start.append(np.r_[p.theta[:injectors] / shrink, p.theta[-1] / scale])
    z0 = np.r_[np.concatenate(start), np.log([p.tau for p in producers])]
    low, high = np.log(producers[0].grid[0]), np.log(producers[0].grid[-1])
    bounds = ([(0.0, 1.0)] * injectors + [(0.0, None)]) * n + [(low, high)] * n
    solved = minimize(objective, z0, jac=True, bounds=bounds, method="SLSQP",
                      constraints={"type": "ineq", "fun": lambda z: 1.0 - sums @ z,
                                   "jac": lambda z: -sums},
                      options={"maxiter": 500, "ftol": 1e-14})
    # 8 is SLSQP stopping because no direction improves at this tolerance.
    if not solved.success and solved.status != 8:
        raise WellkitError(f"fit_failed: the constrained fit did not converge ({solved.message})",
                           code="fit_failed", field="producers")
    thetas, taus = unpack(solved.x)
    thetas[:, :injectors] = np.clip(thetas[:, :injectors], 0.0, 1.0)
    thetas[:, :injectors] /= np.maximum(thetas[:, :injectors].sum(axis=0), 1.0)
    for j, p in enumerate(producers):
        p.tau, p.theta = float(taus[j]), thetas[j]
        p.rss = float(np.sum(p.residuals() ** 2))


def _crossing(profile, cut, inside, grid, step):
    """The tau beyond ``inside``, in one direction of the grid, where the profile passes cut."""
    beyond = grid[grid > inside] if step > 0 else grid[grid < inside][::-1]
    for tau in beyond:
        if profile(tau) > cut:
            outside = float(tau)
            for _ in range(30):
                middle = float(np.sqrt(inside * outside))
                if profile(middle) <= cut:
                    inside = middle
                else:
                    outside = middle
            return inside
        inside = float(tau)
    return inside


def _fixed(r, z, column, value):
    """Smallest objective with f[column] = value and the rest non-negative."""
    others = np.delete(r, column, axis=1)
    return nnls(others, z - value * r[:, column], maxiter=50 * r.shape[1])[1] ** 2


def limits(producer):
    """Profile-likelihood limits of each f and of tau for one producer.

    A value belongs to the interval when some tau (on the grid or near the fit) and some non-negative other parameters
    reach an objective within F(LEVEL; 1, dof) residual variances of the best one. The
    variance is inflated by (1 + r) / (1 - r) for a positive lag-one residual correlation r.
    Ignoring the other producers can only widen the interval.

    Returns (f_lower, f_upper, tau_lower, tau_upper).
    """
    injectors = producer.injection.shape[1]
    dof = len(producer.rates) - (injectors + 2)
    if dof < 1:
        return (np.zeros(injectors), np.ones(injectors),
                float(producer.grid[0]), float(producer.grid[-1]))
    residual = producer.residuals()
    r1 = float(residual[1:] @ residual[:-1] / max(residual @ residual, 1e-300))
    r1 = min(max(r1, 0.0), 0.9)
    # Rounding floor: exact data would otherwise leave an interval narrower than the solver.
    best = max(producer.rss, 1e-16 * float(producer.rates @ producer.rates))
    cut = best * (1 + f_distribution.ppf(LEVEL, 1, dof) * (1 + r1) / (1 - r1) / dof)

    def profile(tau):
        r, z = _compress(producer.design(tau), producer.rates)
        return nnls(r, z, maxiter=50 * r.shape[1])[1] ** 2

    # The grid finds separate regions; the dense points resolve the one around the fit,
    # which can be narrower than a grid step.
    ends = [_crossing(profile, cut, producer.tau, producer.grid, step) for step in (-1, 1)]
    near = np.r_[producer.tau, np.geomspace(ends[0], ends[1], _NEAR_POINTS)]
    near_compressed = [_compress(a[producer.seen], producer.rates)
                       for a in responses(producer.days, producer.injection, near)]
    candidates = []
    for tau, (r, z) in zip(np.r_[near, producer.grid], [*near_compressed, *producer.compressed]):
        theta, norm = nnls(r, z, maxiter=50 * r.shape[1])
        if norm ** 2 <= cut:
            candidates.append((float(tau), r, z, theta))

    lower = producer.theta[:injectors].copy()
    upper = lower.copy()
    for i in range(injectors):
        for edge, found in ((1.0, upper), (0.0, lower)):
            outward = max if edge else min
            for _, r, z, theta in candidates:
                if found[i] == edge:
                    break
                inside = min(outward(float(theta[i]), float(found[i])), 1.0)
                if _fixed(r, z, i, inside) > cut:
                    continue
                if _fixed(r, z, i, edge) <= cut:
                    found[i] = edge
                    continue
                outside = edge
                for _ in range(20):
                    middle = 0.5 * (inside + outside)
                    if _fixed(r, z, i, middle) <= cut:
                        inside = middle
                    else:
                        outside = middle
                found[i] = outward(float(found[i]), inside)
    taus = [c[0] for c in candidates] + [producer.tau]
    return lower, upper, min(taus), max(taus)
