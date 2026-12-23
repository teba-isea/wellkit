"""Weighted log-rate densities, power losses and separable prior penalties."""

from collections.abc import Iterable
from dataclasses import dataclass
from math import fsum, lgamma, log, log1p, pi
from typing import Literal

from .._errors import WellkitError
from .._validation import _iterable, shown
from .._warnings import _warn_experimental
from .statistical_curve import finite, number, theta_curve, vector


def _positive(value, name, *, high=None):
    value = number(value, name, low=0, high=high)
    if value == 0:
        raise WellkitError(f"{name} must be > 0, got 0", code="invalid_statistical_input", field=name)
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
        if self.phi == 1:
            raise WellkitError("phi must be < 1, got 1", code="invalid_statistical_input", field="phi")
        if self.p == 1:
            raise WellkitError("p must be > 1, got 1", code="invalid_statistical_input", field="p")

    def _log_boundary_sd(self):
        p, phi = self.p, self.phi
        return log(self.sigma) + (lgamma(3 / p) - lgamma(1 / p) - log1p(-phi*phi)) / 2


@dataclass(frozen=True)
class Observation:
    """A positive rate in volume per active day, its age, exposure fraction and lag reset."""

    age: float
    rate: float
    availability: float
    restart: bool = False

    def __post_init__(self):
        object.__setattr__(self, "age", number(self.age, "age", low=0))
        object.__setattr__(self, "rate", _positive(self.rate, "rate"))
        object.__setattr__(self, "availability", _positive(self.availability, "availability", high=1))
        if type(self.restart) is not bool:
            raise WellkitError(f"restart must be a boolean, got {shown(self.restart)}",
                               code="invalid_statistical_input", field="restart")


@dataclass(frozen=True)
class Weights:
    """Relative recency and exposure weighting. half_life is in the unit of age, or None."""

    half_life: float | None
    availability_power: float

    def __post_init__(self):
        if self.half_life is not None:
            object.__setattr__(self, "half_life", _positive(self.half_life, "half_life"))
        object.__setattr__(self, "availability_power",
                           number(self.availability_power, "availability_power", low=0))


@dataclass(frozen=True)
class PowerLoss:
    """Sum of weighted absolute residuals to a power from 1 to 2, on rate or log rate."""

    power: float
    scale: Literal["log", "rate"]

    def __post_init__(self):
        object.__setattr__(self, "power", number(self.power, "power", low=1, high=2))
        if type(self.scale) is not str or self.scale not in ("log", "rate"):
            raise WellkitError(f"scale must be 'log' or 'rate', got {shown(self.scale)}",
                               code="invalid_statistical_input", field="scale")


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
                raise WellkitError(f"{('phi', 'p - 1')[i - 1]} must be between 0 and 1 (exclusive) "
                                   f"under the selected beta prior, got {value}",
                                   code="invalid_statistical_input")
            a, b = pair
            cost += lgamma(a) + lgamma(b) - lgamma(a + b) - (a - 1)*log(value) - (b - 1)*log1p(-value)
            gradient[i] = (b - 1) / (1 - value) - (a - 1) / value
    return cost, gradient


def _validate_prior(prior):
    if prior is not None and not isinstance(prior, Prior):
        raise WellkitError("expected Prior or None", code="invalid_statistical_input", field="prior")


class _Data:
    """One validated series and its parameter-independent numerical arrays."""

    def __init__(self, observations, weights):
        import numpy as np

        rows = tuple(_iterable(observations, "observations", code="invalid_statistical_input"))
        if not rows or not all(isinstance(row, Observation) for row in rows):
            raise WellkitError("observations needs at least one Observation and nothing else",
                               code="invalid_statistical_input", field="observations")
        if not isinstance(weights, Weights):
            raise WellkitError("expected Weights", code="invalid_statistical_input", field="weights")
        for left, right in zip(rows, rows[1:]):
            if right.age <= left.age:
                raise WellkitError(f"observation ages must be strictly increasing, got {right.age} "
                                   f"after {left.age}",
                                   code="invalid_statistical_input", field="observations")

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

    def power(self, theta, loss, prior):
        import numpy as np

        power, scale = loss.power, loss.scale
        curve = np.array(theta_curve(theta, self.ages))
        predicted, jac = curve[:, 0], curve[:, 1:]
        with np.errstate(over="ignore", invalid="ignore"):
            if scale == "rate":
                predicted = np.exp(predicted)
                jac = predicted[:, None] * jac
            residual = predicted - (self.logs if scale == "log" else self.rates)
            score = power * np.sign(residual) * np.abs(residual)**(power - 1)
            penalty, g_prior = _theta_prior(theta, prior)
            return _loss(float(self.weights @ np.abs(residual)**power), penalty, self.weights,
                         (self.weights * score) @ jac + g_prior)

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


def objective(
    theta: Iterable[float], observations: Iterable[Observation], *, loss: Noise | PowerLoss,
    weights: Weights, prior: Prior | None = None, previous_residual: float | None = None,
) -> Loss:
    """Compare the curve of theta with observations under one declared loss and weighting.

    Noise gives the AR(1) log-rate negative log likelihood, with a gradient in
    (*theta, sigma, phi, p) order. PowerLoss gives the weighted sum of absolute
    residuals to its power, with a gradient in theta order.
    """
    _validate_prior(prior)
    if not isinstance(loss, (Noise, PowerLoss)):
        raise WellkitError(f"loss must be Noise or PowerLoss, got {shown(loss)}",
                           code="invalid_statistical_input", field="loss")
    if previous_residual is not None:
        if isinstance(loss, PowerLoss):
            raise WellkitError("previous_residual applies to Noise only, got one with PowerLoss",
                               code="invalid_statistical_input", field="previous_residual")
        previous_residual = number(previous_residual, "previous_residual")
    theta = vector(theta, 3, "theta")
    data = _Data(observations, weights)
    if prior is not None:
        scope = "wellkit.statistical_decline.objective with Prior"
        _warn_experimental(f"{scope} is experimental and may change in any minor release.", once=scope)
    try:
        if isinstance(loss, Noise):
            return data.ar1(theta, loss, prior, previous_residual)
        return data.power(theta, loss, prior)
    except OverflowError as exc:
        raise WellkitError("statistical calculation outside floating-point range",
                           code="numeric_range") from exc
