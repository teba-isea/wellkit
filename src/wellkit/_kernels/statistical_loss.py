"""Weighted log-rate densities and separable prior penalties."""

from dataclasses import dataclass
from math import fsum, lgamma, log, log1p, pi

from .._errors import WellkitError
from .._validation import _iterable
from .statistical_curve import finite, number, theta_curve, vector


def _positive(value, name, *, high=None):
    value = number(value, name, low=0, high=high)
    if value == 0:
        raise WellkitError(f"{name} must be positive", code="invalid_statistical_input")
    return value


@dataclass(frozen=True)
class Noise:
    """Generalized-normal innovation scale, row lag, and shape."""

    sigma: float
    phi: float
    p: float

    def __post_init__(self):
        object.__setattr__(self, "sigma", _positive(self.sigma, "sigma"))
        object.__setattr__(self, "phi", number(self.phi, "phi", low=0, high=1))
        object.__setattr__(self, "p", number(self.p, "p", low=1, high=2))
        if self.phi == 1 or self.p == 1:
            raise WellkitError("noise requires phi < 1 and p > 1", code="invalid_statistical_input")

    def _log_boundary_sd(self):
        p, phi = self.p, self.phi
        return log(self.sigma) + (lgamma(3 / p) - lgamma(1 / p) - log1p(-phi*phi)) / 2


@dataclass(frozen=True)
class Observation:
    """A positive active rate with its age, exposure fraction and lag reset."""

    age: float
    rate: float
    availability: float
    restart: bool = False

    def __post_init__(self):
        object.__setattr__(self, "age", number(self.age, "age", low=0))
        object.__setattr__(self, "rate", _positive(self.rate, "rate"))
        object.__setattr__(self, "availability", _positive(self.availability, "availability", high=1))
        if type(self.restart) is not bool:
            raise WellkitError("restart must be a boolean", code="invalid_statistical_input")


@dataclass(frozen=True)
class Weights:
    """Relative recency and exposure weighting of observations."""

    half_life: float | None = None
    availability_power: float = 2.

    def __post_init__(self):
        if self.half_life is not None:
            object.__setattr__(self, "half_life", _positive(self.half_life, "half_life"))
        object.__setattr__(self, "availability_power",
                           number(self.availability_power, "availability_power", low=0))


@dataclass(frozen=True)
class Prior:
    """Independent normal, gamma and beta penalties on model parameters."""

    theta_mean: tuple[float, float, float] = (0., 0., 0.)
    theta_sd: tuple[float, float, float] = (1., 1., 1.)
    theta_strength: float = 1e-4
    sigma_gamma: tuple[float, float] | None = (1.5, 1.)
    phi_beta: tuple[float, float] | None = (2., 100.)
    p_beta: tuple[float, float] | None = (10., 10.)

    def __post_init__(self):
        object.__setattr__(self, "theta_mean", vector(self.theta_mean, 3, "theta_mean"))
        object.__setattr__(self, "theta_sd", tuple(_positive(v, "theta_sd")
                                                  for v in vector(self.theta_sd, 3, "theta_sd")))
        object.__setattr__(self, "theta_strength", number(self.theta_strength, "theta_strength", low=0))
        for name in ("sigma_gamma", "phi_beta", "p_beta"):
            pair = getattr(self, name)
            if pair is not None:
                object.__setattr__(self, name, tuple(_positive(v, name) for v in vector(pair, 2, name)))


@dataclass(frozen=True)
class Loss:
    """Loss components, effective observation weights and analytic gradient."""

    total: float
    data: float
    penalty: float
    weights: tuple[float, ...]
    gradient: tuple[float, ...]


def _loss(data, penalty, weights, gradient):
    return Loss(finite(data + penalty), finite(data), finite(penalty), tuple(map(float, weights)),
                tuple(finite(float(value)) for value in gradient))


def _theta_prior(theta, prior):
    if prior is None or prior.theta_strength == 0:
        return 0., (0., 0., 0.)
    strength = prior.theta_strength
    cost, gradient = [], []
    for value, mean, sd in zip(theta, prior.theta_mean, prior.theta_sd, strict=True):
        z = (value - mean) / sd
        cost.append(strength * (z*z / 2 + log(sd) + log(2*pi) / 2))
        gradient.append(strength * z / sd)
    return sum(cost), tuple(gradient)


def _noise_prior(noise, prior):
    cost = 0.
    gradient = [0., 0., 0.]
    if prior is None:
        return cost, gradient
    sigma = noise.sigma
    if prior.sigma_gamma is not None:
        shape, scale = prior.sigma_gamma
        cost += sigma / scale - (shape - 1) * log(sigma) + lgamma(shape) + shape * log(scale)
        gradient[0] = 1 / scale - (shape - 1) / sigma
    for i, (value, pair) in enumerate(((noise.phi, prior.phi_beta), (noise.p - 1, prior.p_beta)), 1):
        if pair is not None:
            if not 0 < value < 1:
                raise WellkitError("noise is outside the selected beta prior's support",
                                   code="invalid_statistical_input")
            a, b = pair
            cost += lgamma(a) + lgamma(b) - lgamma(a + b) - (a - 1)*log(value) - (b - 1)*log1p(-value)
            gradient[i] = (b - 1) / (1 - value) - (a - 1) / value
    return cost, gradient


def _validate_prior(prior):
    if prior is not None and not isinstance(prior, Prior):
        raise WellkitError("expected Prior or None", code="invalid_statistical_input")


class _Data:
    """One validated series and its parameter-independent numerical arrays."""

    def __init__(self, observations, weights):
        import numpy as np

        rows = tuple(_iterable(observations, "observations", code="invalid_statistical_input"))
        if (not rows or not all(isinstance(row, Observation) for row in rows)
                or not isinstance(weights, Weights)):
            raise WellkitError("expected observations and Weights", code="invalid_statistical_input")
        if any(right.age <= left.age for left, right in zip(rows, rows[1:])):
            raise WellkitError("observation ages must be strictly increasing", code="invalid_statistical_input")

        self.ages = np.array([row.age for row in rows])
        self.rates = np.array([row.rate for row in rows])
        self.logs = np.log(self.rates)
        tau = np.array([row.availability for row in rows])
        self.log_sqrt_tau = np.log(tau) / 2
        self.restarts = np.array([row.restart for row in rows])
        with np.errstate(over="ignore", invalid="ignore"):
            log_weights = weights.availability_power * np.log(tau)
            if weights.half_life is not None:
                log_weights += log(2) * ((self.ages - self.ages[-1]) / weights.half_life)
        # Degenerate floating-point weights cannot establish a relative scale.
        largest = finite(float(log_weights.max()))
        raw = np.exp(log_weights - largest)
        self.weights = raw * (fsum(tau) / raw.sum())

    def ar1(self, theta, noise, prior, previous):
        import numpy as np
        from scipy.special import digamma

        curve = np.array(theta_curve(theta, self.ages))
        residual = self.logs - curve[:, 0]
        residual_grad = -curve[:, 1:]
        sigma, phi, p = noise.sigma, noise.phi, noise.p
        stationary = self.restarts.copy()
        stationary[0] = previous is None

        lag = np.concatenate(([0. if previous is None else previous], residual[:-1]))
        lag_grad = np.vstack((np.zeros(3), residual_grad[:-1]))
        log_scale = log(sigma) + self.log_sqrt_tau
        with np.errstate(over="ignore", invalid="ignore"):
            innovation = (residual - phi * lag) * np.exp(-log_scale)
            magnitude = np.abs(innovation)
            powered = magnitude**p
            log_magnitude = np.log(magnitude, where=magnitude > 0, out=np.zeros_like(magnitude))
            score = p * np.sign(innovation) * magnitude**(p - 1) * np.exp(-log_scale)
            terms = log(2 / p) + lgamma(1 / p) + log_scale + powered
            g_theta = score[:, None] * (residual_grad - phi * lag_grad)
            g_sigma = (1 - p * powered) / sigma
            g_phi = -lag * score
            g_p = -1 / p - digamma(1 / p) / (p*p) + powered * log_magnitude

            if stationary.any():
                log_s = noise._log_boundary_sd()
                standardized = residual[stationary] * np.exp(-log_s)
                squared = standardized**2
                terms[stationary] = log_s + (log(2*pi) + squared) / 2
                g_theta[stationary] = (standardized * np.exp(-log_s))[:, None] * residual_grad[stationary]
                g_sigma[stationary] = (1 - squared) / sigma
                g_phi[stationary] = (1 - squared) * phi / (1 - phi*phi)
                dlog_s = (digamma(1 / p) - 3 * digamma(3 / p)) / (2*p*p)
                g_p[stationary] = (1 - squared) * dlog_s

            cost, g_curve_prior = _theta_prior(theta, prior)
            noise_cost, g_noise_prior = _noise_prior(noise, prior)
            grad = self.weights @ np.column_stack((g_theta, g_sigma, g_phi, g_p))
            return _loss(float(self.weights @ terms), cost + noise_cost, self.weights,
                         grad + np.array(g_curve_prior + tuple(g_noise_prior)))


def objective(theta, noise, observations, *, weights=Weights(), prior=None, previous_residual=None):
    """Evaluate the weighted AR(1) log-rate objective in physical noise coordinates."""
    _validate_prior(prior)
    if not isinstance(noise, Noise):
        raise WellkitError("expected Noise", code="invalid_statistical_input")
    if previous_residual is not None:
        previous_residual = number(previous_residual, "previous_residual")
    return _Data(observations, weights).ar1(vector(theta, 3, "theta"), noise, prior, previous_residual)


def curve_loss(theta, observations, *, power=2, scale="log", weights=Weights(), prior=None):
    """Evaluate weighted absolute-power residuals with an optional theta penalty."""
    import numpy as np

    _validate_prior(prior)
    power = number(power, "power", low=1, high=2)
    theta = vector(theta, 3, "theta")
    if scale not in ("log", "rate"):
        raise WellkitError("scale must be log or rate", code="invalid_statistical_input")
    data = _Data(observations, weights)
    curve = np.array(theta_curve(theta, data.ages))
    predicted, jac = curve[:, 0], curve[:, 1:]
    with np.errstate(over="ignore", invalid="ignore"):
        if scale == "rate":
            predicted = np.exp(predicted)
            jac = predicted[:, None] * jac
        residual = predicted - (data.logs if scale == "log" else data.rates)
        score = power * np.sign(residual) * np.abs(residual)**(power - 1)
        penalty, g_prior = _theta_prior(theta, prior)
        return _loss(float(data.weights @ np.abs(residual)**power), penalty, data.weights,
                     (data.weights * score) @ jac + g_prior)
