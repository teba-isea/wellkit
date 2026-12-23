"""Stable curve objective, and experimental one-well statistical Arps fitting and paths."""

from dataclasses import dataclass
from datetime import date
from math import exp, isfinite, log
from typing import Literal

from ._errors import WellkitError
from ._kernels.decline.arps_monthly import _next
from ._kernels.statistical_curve import Curve, number, vector
from ._kernels.statistical_loss import (
    Loss, Noise, Observation, PowerLoss, Prior, Weights, _Data, _validate_prior, objective,
)
from ._kernels.statistical_paths import (
    PathForecast, PathMonth, VolumeSummary, _deliveries, _simulate_paths,
)
from ._kernels.production_clock import MonthlyHistoryRow, prepare_monthly_history
from ._validation import _iterable
from ._warnings import _warn_on_experimental_exports

__stability__ = "experimental"

__all__ = [
    "Curve", "Fit", "FitOptions", "Loss", "Noise", "Observation", "Prior", "Weights",
    "PathForecast", "PathMonth", "PowerLoss", "VolumeSummary", "fit_monthly",
    "forecast_paths", "objective",
]

_DEFAULT_BOUNDS = ((-25., 25.),) * 3 + ((.001, 5.), (.000001, .99), (1.000001, 1.999999))
_PARAMETER_NAMES = ("theta[0]", "theta[1]", "theta[2]", "sigma", "phi", "p")
# The fit's own choice of weighting. Weights itself declares no default.
_DEFAULT_WEIGHTS = Weights(half_life=None, availability_power=2.)


@dataclass(frozen=True)
class FitOptions:
    """Loss inputs, residual gap behavior, and bounded solver controls."""

    weights: Weights = _DEFAULT_WEIGHTS
    prior: Prior | None = Prior()
    gap_policy: Literal["reset", "retained"] = "reset"
    bounds: tuple[tuple[float, float], ...] = _DEFAULT_BOUNDS
    initial: tuple[float, ...] | None = None
    max_iterations: int = 1000

    def __post_init__(self):
        _validate_prior(self.prior)
        if (not isinstance(self.weights, Weights) or self.gap_policy not in ("reset", "retained")
                or type(self.max_iterations) is not int or self.max_iterations < 1):
            raise WellkitError("invalid statistical fit options", code="invalid_statistical_input")
        bounds = tuple(vector(pair, 2, "bound")
                       for pair in _iterable(self.bounds, "bounds", code="invalid_statistical_input"))
        if len(bounds) != 6 or any(lo > hi for lo, hi in bounds):
            raise WellkitError("expected six ordered bounds", code="invalid_statistical_input")
        low, high = zip(*bounds, strict=True)
        for limit in (low, high):
            noise = Noise(*limit[3:])
            if self.prior is not None and (
                (self.prior.phi_beta is not None and noise.phi == 0)
                or (self.prior.p_beta is not None and noise.p == 2)
            ):
                raise WellkitError("noise bounds must be inside the selected beta prior's support",
                                   code="invalid_statistical_input")
        object.__setattr__(self, "bounds", bounds)
        if self.initial is not None:
            object.__setattr__(self, "initial", vector(self.initial, 6, "initial"))


@dataclass(frozen=True)
class Fit:
    """One candidate curve, its as-of input, and bounded optimizer diagnostics."""

    start: date
    cutoff: date
    clock: Literal["calendar", "productive"]
    time_unit: Literal["day", "month"]
    cutoff_age: float | None
    options: FitOptions
    history: tuple[MonthlyHistoryRow, ...]
    observations: tuple[Observation, ...]
    exclusions: tuple[tuple[date, str], ...]
    theta: tuple[float, float, float]
    curve: Curve
    noise: Noise
    objective: Loss
    initial: tuple[float, ...]
    bound_contacts: tuple[tuple[str, str], ...]
    success: bool
    status: int
    message: str
    iterations: int
    evaluations: int

    def median_rate(self, age):
        """Predict an unconditional plug-in median active rate at a forecast age."""
        if not self.success:
            raise WellkitError("statistical fit did not converge", code="fit_not_converged")
        if self.cutoff_age is None:
            raise WellkitError("productive age is unknown at cutoff", code="unknown_cutoff_age")
        return self.curve.rate(number(age, "age", low=self.cutoff_age))


def _training_rows(history, clock, time_unit, gap_policy):
    age = 0.
    observations, exclusions = [], []
    gap = False
    for row in history:
        month_days = (_next(row.month) - row.month).days
        denominator = month_days if time_unit == "month" else 1
        if clock == "calendar":
            increment = row.calendar_days / denominator
        elif row.cumulative_active_days is None:
            increment = None
        else:
            increment = row.active_days / denominator

        if row.incomplete_coverage:
            reason = "incomplete_coverage"
        elif row.closed:
            reason = "closed"
        elif row.missing_volume:
            reason = "missing_volume"
        elif row.missing_exposure:
            reason = "missing_exposure"
        elif row.measured_zero:
            reason = "measured_zero"
        elif increment is None:
            reason = "unknown_productive_age"
        else:
            reason = None

        if reason is None:
            observations.append(Observation(age + increment / 2, row.active_rate, row.availability,
                                            gap and gap_policy == "reset" and bool(observations)))
            gap = False
        else:
            exclusions.append((row.month, reason))
            gap = True
        age = None if increment is None else age + increment

    return tuple(observations), tuple(exclusions), age


def _initial(data):
    import numpy as np

    centered = data.ages - data.ages.mean()
    slope = (centered @ (data.logs - data.logs.mean())) / (centered @ centered)
    rate_at_zero = data.logs.mean() - slope * data.ages.mean()
    duration = -log(max(-float(slope), 1e-6))
    residuals = data.logs - rate_at_zero - slope * data.ages
    sigma = max(.01, float(np.sqrt(np.mean(residuals**2) * (1 - .66**2))))
    return (float(rate_at_zero) + duration, duration, -2., sigma, .66, 1.5)


def _solve(data, options):
    import numpy as np
    from scipy.optimize import minimize

    initial = options.initial if options.initial is not None else _initial(data)
    initial = tuple(min(hi, max(lo, val)) for val, (lo, hi) in zip(initial, options.bounds, strict=True))
    bounds = list(options.bounds)
    bounds[3] = tuple(map(log, bounds[3]))
    start = list(initial)
    start[3] = log(start[3])

    def unpack(parameters):
        theta = tuple(float(v) for v in parameters[:3])
        # Recover exact physical bound values at a solver endpoint.
        lower, upper = bounds[3]
        log_sigma = parameters[3]
        if log_sigma == lower:
            sigma = options.bounds[3][0]
        elif log_sigma == upper:
            sigma = options.bounds[3][1]
        else:
            sigma = exp(log_sigma)
        return theta, Noise(sigma, float(parameters[4]), float(parameters[5]))

    def target(parameters):
        try:
            theta, noise = unpack(parameters)
            loss = data.ar1(theta, noise, options.prior, None)
            jac = np.array(loss.gradient)
            jac[3] *= noise.sigma
            if not isfinite(jac[3]):
                raise WellkitError("log-scale gradient outside floating-point range", code="numeric_range")
            return loss.total, jac
        except WellkitError as exc:
            if exc.code != "numeric_range":
                raise
            return float("inf"), np.zeros(6)

    if not isfinite(target(start)[0]):
        raise WellkitError("initial loss or gradient outside floating-point range", code="numeric_range")
    if all(lo == hi for lo, hi in bounds):
        return initial, unpack(start), True, 0, "all parameters fixed", 0, 1
    result = minimize(target, start, method="L-BFGS-B", jac=True, bounds=bounds,
                      options={"maxiter": options.max_iterations, "ftol": 1e-13, "gtol": 1e-7})
    return (initial, unpack(result.x), bool(result.success), int(result.status),
            str(result.message), int(result.nit), int(result.nfev))


def fit_monthly(reports, *, start, cutoff, clock, time_unit, options=FitOptions()):
    """Fit a single released monthly oil history on a declared 5U clock."""
    if (clock not in ("calendar", "productive") or time_unit not in ("day", "month")
            or not isinstance(options, FitOptions)):
        raise WellkitError("expected a declared clock, time unit and FitOptions",
                           code="invalid_statistical_input")
    history = prepare_monthly_history(reports, start=start, cutoff=cutoff)
    return _fit_history(history, start, cutoff, clock, time_unit, options)


def _fit_history(history, start, cutoff, clock, time_unit, options):
    observations, exclusions, cutoff_age = _training_rows(history, clock, time_unit, options.gap_policy)
    free = sum(lo < hi for lo, hi in options.bounds)
    if len(observations) < max(2, free + 1):
        raise WellkitError("fit needs at least two positive rows and more rows than free parameters",
                           code="insufficient_history")
    data = _Data(observations, options.weights)
    initial, (theta, noise), success, status, message, iterations, evaluations = _solve(data, options)
    fitted = (*theta, noise.sigma, noise.phi, noise.p)
    contacts = []
    for key, value, (lo, hi) in zip(_PARAMETER_NAMES, fitted, options.bounds, strict=True):
        if lo == hi:
            contacts.append((key, "fixed"))
        elif value == lo or value == hi:
            contacts.append((key, "lower" if value == lo else "upper"))
    return Fit(start, cutoff, clock, time_unit, cutoff_age, options, history, observations, exclusions,
               theta, Curve.from_theta(theta), noise, data.ar1(theta, noise, options.prior, None),
               initial, tuple(contacts), success, status, message, iterations, evaluations)


def _validate_path_request(cutoff, horizon, seed, simulations):
    if type(horizon) is not date or horizon <= cutoff:
        raise WellkitError("horizon must be a date after cutoff", code="invalid_paths", field="horizon")
    if type(seed) is not int or not 0 <= seed < 2**64:
        raise WellkitError("seed must be a nonnegative 64-bit integer", code="invalid_paths", field="seed")
    if type(simulations) is not int or simulations < 1:
        raise WellkitError("simulations must be a positive integer", code="invalid_paths", field="simulations")
    first_month = cutoff.replace(day=1)
    last_day = date.fromordinal(horizon.toordinal() - 1)
    months = (last_day.year - first_month.year) * 12 + last_day.month - first_month.month + 1
    if simulations > 100_000 or simulations * months > 2_000_000:
        raise WellkitError("requested paths exceed the simulation or path-month limit", code="path_limit")
    return first_month, last_day


def forecast_paths(fit: Fit, *, horizon: date, seed: int, simulations: int = 1000,
                   availability: float = 1., monthly=None, interruptions=None,
                   previous_residual: float | None = None, restart_months=()) -> PathForecast:
    """Simulate one fit's monthly and forecast-only cumulative surface-oil volumes."""
    if not isinstance(fit, Fit):
        raise WellkitError("expected a statistical decline Fit", code="invalid_paths")
    if not fit.success:
        raise WellkitError("statistical fit did not converge", code="fit_not_converged")
    if fit.cutoff_age is None:
        raise WellkitError("productive age is unknown at cutoff", code="unknown_cutoff_age")
    first_month, last_day = _validate_path_request(fit.cutoff, horizon, seed, simulations)
    if previous_residual is not None:
        previous_residual = number(previous_residual, "previous_residual", code="invalid_paths")
    restarts = set()
    for month in _iterable(restart_months, "restart_months", code="invalid_paths"):
        if (type(month) is not date or month.day != 1 or not first_month <= month <= last_day
                or month in restarts):
            raise WellkitError("restart months must be distinct forecast months", code="invalid_paths",
                               field="restart_months")
        restarts.add(month)
    deliveries = tuple(_deliveries(fit, horizon, availability, monthly, interruptions))
    return _simulate_paths(fit, horizon, seed, simulations, deliveries, previous_residual, restarts)


for _record in (Observation, Noise, PowerLoss, Weights, Loss):
    _record.__module__ = __name__
    _record.__stability__ = "stable"
objective.__stability__ = "stable"
Prior.__module__ = __name__
Prior.__stability__ = "experimental"

# Internal imports bypass the warning at the public boundary.
_Fit = Fit
_FitOptions = FitOptions
_Prior = Prior
_VolumeSummary = VolumeSummary
_forecast_paths = forecast_paths

_warn_on_experimental_exports(__name__)
