"""Midpoint monthly observations, bounded fit, and real calendar projection."""

from dataclasses import dataclass, field
from datetime import date
from math import expm1, log1p
from typing import Literal

from ..._errors import WellkitError
from .arps_monthly import (
    ForecastRow, MonthlyVolume, _finite_number, _first, _forecast_start, _next,
    forecast as _forecast, prepare as _prepare,
)
from .segmented_thm import SegmentedTHM, _Segment

_Bounds = tuple[float, float]
_BoundSide = Literal["lower", "upper"]


@dataclass(frozen=True, kw_only=True)
class MonthlyExponential:
    """Bounds for an exponential fit to monthly average rates."""

    __stability__ = "experimental"
    __python_only__ = True

    q0_bounds_bbl_day: _Bounds
    decline_bounds_per_day: _Bounds


@dataclass(frozen=True, kw_only=True)
class MonthlyTHM:
    """Bounds for a three-segment THM fit to monthly average rates."""

    __stability__ = "experimental"
    __python_only__ = True

    q0_bounds_bbl_day: _Bounds
    annual_secant_bounds: _Bounds
    final_b_bounds: _Bounds
    telf_bounds_days: _Bounds


@dataclass(frozen=True, kw_only=True)
class THMRecipeP:
    """Explicit first-peak, log soft L1 THM recipe with a local RNG."""

    __stability__ = "experimental"
    __python_only__ = True

    seed: int
    perturbation_stddev: float


@dataclass(frozen=True, kw_only=True)
class MonthlyObjective:
    """Choose the residual and loss independently of the decline curve."""

    __stability__ = "experimental"
    __python_only__ = True

    residual: Literal["linear", "log"] = "linear"
    loss: Literal["linear", "soft_l1"] = "linear"
    scale: float | None = None
    log_offset_bbl_day: float | None = None


@dataclass(frozen=True, kw_only=True)
class MonthlyWindow:
    """Available prefix, manual [start, stop), or suffix from the first peak."""

    __stability__ = "experimental"
    __python_only__ = True

    mode: Literal["full", "manual", "first_peak"] = "full"
    start: date | None = None
    stop: date | None = None


@dataclass(frozen=True)
class MonthlyFitDiagnostics:
    """Bounded solution and diagnostics in optimization parameter order."""

    __stability__ = "experimental"
    __python_only__ = True

    parameters: tuple[tuple[str, float], ...]
    active_bounds: tuple[tuple[str, _BoundSide], ...]
    cost: float
    residuals: tuple[float, ...]
    optimality: float
    status: int
    message: str
    nfev: int
    numpy_version: str
    scipy_version: str


@dataclass(frozen=True)
class ModularMonthlyForecast:
    """Fit or explicit persistence, with its calendar support and provenance."""

    __stability__ = "experimental"
    __python_only__ = True

    as_of: date
    model: MonthlyExponential | MonthlyTHM | THMRecipeP
    objective: MonthlyObjective
    window: MonthlyWindow
    zeros: Literal["retain", "reject"]
    used_months: tuple[date, ...]
    excluded_months: tuple[date, ...]
    zero_months: tuple[date, ...]
    midpoint_days: tuple[float, ...]
    origin_offset_days: float
    last_observed: MonthlyVolume
    forecast: tuple[ForecastRow, ...]
    fit: MonthlyFitDiagnostics | None
    status: Literal["fitted", "persistence"]
    failure_code: str | None
    failure_message: str | None
    volume_unit: str = field(default="bbl", init=False)
    rate_unit: str = field(default="bbl/d", init=False)
    volume_basis: str = field(default="surface", init=False)

    @property
    def origin_month(self) -> date:
        """Month start to which origin_offset_days is added."""
        return self.used_months[0]

    @property
    def months_since_last_observation(self) -> int:
        """Calendar distance from the last selected month to the cutoff."""
        month = self.last_observed.month
        return (self.as_of.year - month.year) * 12 + self.as_of.month - month.month


def _bounds(name: str, bounds: _Bounds, *, minimum: float = 0, maximum: float | None = None,
            open_minimum: bool = False, open_maximum: bool = False) -> _Bounds:
    if type(bounds) is not tuple or len(bounds) != 2 or not all(map(_finite_number, bounds)):
        raise WellkitError(f"{name} must be a tuple of two finite bounds",
                           code="invalid_bounds", field=name)
    low, high = map(float, bounds)
    if (low >= high or low < minimum or (open_minimum and low == minimum)
            or (maximum is not None and (high > maximum or (open_maximum and high == maximum)))):
        raise WellkitError(f"{name} bounds are unordered or outside the parameter domain",
                           code="invalid_bounds", field=name)
    return low, high


def _parameter_bounds(model):
    names = ("q0_bbl_day",)
    bounds = (_bounds("q0_bounds_bbl_day", model.q0_bounds_bbl_day, open_minimum=True),)
    if isinstance(model, MonthlyExponential):
        return (*names, "decline_per_day"), (
            *bounds, _bounds("decline_bounds_per_day", model.decline_bounds_per_day),
        )
    return (*names, "annual_secant", "final_b", "telf_days"), (
        *bounds,
        _bounds("annual_secant_bounds", model.annual_secant_bounds, open_minimum=True,
                maximum=1, open_maximum=True),
        _bounds("final_b_bounds", model.final_b_bounds, maximum=2),
        _bounds("telf_bounds_days", model.telf_bounds_days, open_minimum=True),
    )


def _objective(value: MonthlyObjective):
    if not isinstance(value, MonthlyObjective):
        raise WellkitError("objective must be MonthlyObjective", code="invalid_objective")
    if value.loss == "soft_l1":
        if not _finite_number(value.scale) or value.scale <= 0:
            raise WellkitError("soft_l1 requires a positive scale", code="invalid_objective")
    elif value.loss != "linear" or value.scale is not None:
        raise WellkitError("ordinary least squares uses loss='linear' without a scale",
                           code="invalid_objective")
    if value.residual == "log":
        offset = value.log_offset_bbl_day
        if not _finite_number(offset) or offset < 0:
            raise WellkitError("log residuals require a nonnegative log_offset_bbl_day",
                               code="invalid_objective")
    elif value.residual != "linear":
        raise WellkitError("residual must be 'linear' or 'log'", code="invalid_objective")
    elif value.log_offset_bbl_day is not None:
        raise WellkitError("residual='linear' requires log_offset_bbl_day=None",
                           code="invalid_objective")


def _window_bounds(window, cutoff):
    if not isinstance(window, MonthlyWindow):
        raise WellkitError("window must be MonthlyWindow", code="invalid_window")
    if window.mode == "manual":
        if window.start is None or window.stop is None:
            raise WellkitError("manual window requires start and stop", code="invalid_window")
        start, stop = _first(window.start), _first(window.stop)
        if not start < stop <= cutoff:
            raise WellkitError("manual window must be ordered and end by the cutoff",
                               code="invalid_window")
        return start, stop
    if window.mode not in ("full", "first_peak"):
        raise WellkitError("mode must be 'full', 'manual', or 'first_peak'", code="invalid_window")
    if window.start is not None or window.stop is not None:
        raise WellkitError("start and stop are only supported with mode='manual'", code="invalid_window")
    return None, cutoff


@dataclass(frozen=True)
class _CalendarCurve:
    origin: date
    offset_days: float
    curve: SegmentedTHM | _Segment
    q0_bbl_day: float

    def rate(self, at: date) -> float:
        days = (at - self.origin).days - self.offset_days
        if isinstance(self.curve, SegmentedTHM):
            return self.curve.rate(days)
        return self.curve.rate(self.q0_bbl_day, days)

    def volume(self, start: date, stop: date) -> float:
        days = (start - self.origin).days - self.offset_days
        width = (stop - start).days
        if isinstance(self.curve, SegmentedTHM):
            return self.curve.volume(days, days + width)
        return self.curve.volume(self.q0_bbl_day, days, width)


def _curve(params: tuple[float, ...]) -> SegmentedTHM | _Segment:
    if len(params) == 2:
        return _Segment(0, params[1], 0)
    q0, annual, b, telf = params
    decline = expm1(-2 * log1p(-annual)) / (2 * 365.25)
    if decline == 0:
        raise WellkitError("annual secant decline rounds to zero per day", code="numeric_range")
    return SegmentedTHM(q0_bbl_day=q0, decline_per_day=decline, final_b=b, telf_days=telf)


def _solve(ages, rates, names, bounds, objective, recipe, max_nfev):
    if len(rates) < len(bounds) or max(rates) <= 0:
        raise WellkitError("fit requires at least as many months as parameters and a positive rate",
                           code="insufficient_data")
    try:
        import numpy as np
        import scipy
        from scipy.optimize import least_squares
    except ImportError as exc:
        raise WellkitError("modular monthly fitting requires NumPy and SciPy. Reinstall Wellkit with its dependencies.",
                           code="missing_dependency") from exc

    observed = np.asarray(rates, dtype=np.float64)
    lower, upper = np.asarray(bounds, dtype=np.float64).T
    # Averaging two positive finite near-maximum bounds can overflow.
    midpoint = lower + (upper - lower) / 2
    if recipe is not None:
        # Keep P's float64 initialization and random stream explicit.
        midpoint = np.mean((lower, upper), axis=0)
    log_offset = objective.log_offset_bbl_day

    def transformed(values):
        return np.log(values + log_offset) if log_offset is not None else values

    def residuals(params):
        q0 = float(params[0])
        curve = _curve(tuple(map(float, params)))
        if isinstance(curve, SegmentedTHM):
            predicted = np.asarray([curve.rate(age) for age in ages])
        else:
            predicted = np.asarray([curve.rate(q0, age) for age in ages])
        return target - transformed(predicted)

    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            if recipe is not None and recipe.perturbation_stddev:
                rng = np.random.Generator(np.random.PCG64(recipe.seed))
                factors = rng.normal(1, recipe.perturbation_stddev, len(observed))
                if np.any(factors <= 0):
                    raise WellkitError("recipe perturbation produced a nonpositive factor", code="fit_failed")
                observed = observed * factors
            target = transformed(observed)
            opt = least_squares(
                residuals, midpoint, bounds=(lower, upper), method="trf", jac="2-point",
                x_scale=None, ftol=1e-8, xtol=1e-8, gtol=1e-8, max_nfev=max_nfev,
                loss=objective.loss, f_scale=objective.scale if objective.scale is not None else 1.0,
            )
    except WellkitError:
        raise
    except (ValueError, ArithmeticError, np.linalg.LinAlgError) as exc:
        raise WellkitError(f"monthly fit failed: {exc}", code="fit_failed") from exc
    if (not opt.success or not np.all(np.isfinite(opt.x)) or not np.all(np.isfinite(opt.fun))
            or not np.isfinite(opt.cost) or not np.isfinite(opt.optimality)):
        raise WellkitError(f"monthly fit failed (status {opt.status}): {opt.message}", code="fit_failed")

    values = tuple(map(float, opt.x))
    diagnostics = MonthlyFitDiagnostics(
        parameters=tuple(zip(names, values, strict=True)),
        active_bounds=tuple(
            (name, "lower" if flag < 0 else "upper")
            for name, flag in zip(names, opt.active_mask, strict=True) if flag
        ),
        cost=float(opt.cost), residuals=tuple(map(float, opt.fun)), optimality=float(opt.optimality),
        status=int(opt.status), message=str(opt.message), nfev=int(opt.nfev),
        numpy_version=np.__version__, scipy_version=scipy.__version__,
    )
    return _curve(values), diagnostics


def _workflow(history, model, *, as_of, months, objective, window, zeros, fallback, max_nfev):
    cutoff = _forecast_start(as_of, months)
    if fallback not in ("raise", "persistence"):
        raise WellkitError("fallback must be 'raise' or 'persistence'", code="invalid_fallback")
    if max_nfev is not None and (type(max_nfev) is not int or max_nfev < 1):
        raise WellkitError("max_nfev must be a positive integer", code="invalid_fit_limit")

    recipe = model if isinstance(model, THMRecipeP) else None
    if recipe is not None:
        if any(value is not None for value in (objective, window, zeros)):
            raise WellkitError("THMRecipeP fixes objective, window and zero handling", code="invalid_recipe")
        if (type(recipe.seed) is not int or recipe.seed < 0
                or not _finite_number(recipe.perturbation_stddev) or recipe.perturbation_stddev < 0):
            raise WellkitError("recipe requires a nonnegative integer seed and nonnegative perturbation",
                               code="invalid_recipe")
        model = MonthlyTHM(q0_bounds_bbl_day=(10, 10000), annual_secant_bounds=(1e-6, .8),
                           final_b_bounds=(.5, 1.5), telf_bounds_days=(5, 50))
        objective = MonthlyObjective(residual="log", loss="soft_l1", scale=.35, log_offset_bbl_day=1e-6)
        window = MonthlyWindow(mode="first_peak")
    if not isinstance(model, (MonthlyExponential, MonthlyTHM)):
        raise WellkitError("model must be MonthlyExponential, MonthlyTHM or THMRecipeP", code="invalid_model")
    if objective is None:
        objective = MonthlyObjective()
    if window is None:
        window = MonthlyWindow()
    if zeros is None:
        zeros = "retain"
    if zeros not in ("retain", "reject"):
        raise WellkitError("zeros must be 'retain' or 'reject'", code="invalid_zero_policy")
    _objective(objective)
    names, bounds = _parameter_bounds(model)
    start, stop = _window_bounds(window, cutoff)
    rows = _prepare(history, start=start, stop=stop).observations
    lengths = tuple((_next(row.month) - row.month).days for row in rows)
    rates = tuple(float(row.volume_bbl) / length for row, length in zip(rows, lengths, strict=True))

    first = max(range(len(rates)), key=rates.__getitem__) if window.mode == "first_peak" else 0
    selected = rows[first:]
    rates = rates[first:]
    origin = selected[0].month
    offset = lengths[first] / 2
    if window.mode == "manual" and (origin != start or _next(selected[-1].month) != stop):
        raise WellkitError("manual window has a missing endpoint month", code="missing_month")
    for left, right in zip(selected, selected[1:]):
        if _next(left.month) != right.month:
            raise WellkitError(f"missing month after {left.month.isoformat()}", code="missing_month")

    zero_months = tuple(row.month for row in selected if row.volume_bbl == 0)
    if any(rate == 0 and row.volume_bbl > 0 for row, rate in zip(selected, rates, strict=True)):
        raise WellkitError("monthly average rate rounds to zero", code="numeric_range")
    if zero_months and (zeros == "reject" or objective.log_offset_bbl_day == 0):
        raise WellkitError("selected measured zero conflicts with the zero policy or log residual",
                           code="measured_zero")
    ages = tuple(
        (row.month - origin).days + length / 2 - offset
        for row, length in zip(selected, lengths[first:], strict=True)
    )

    diagnostic = None
    failure_code = failure_message = None
    status = "fitted"
    try:
        curve, diagnostic = _solve(ages, rates, names, bounds, objective, recipe, max_nfev)
        fitted = _CalendarCurve(origin, offset, curve, diagnostic.parameters[0][1])
        forecast = _forecast(fitted, as_of=as_of, months=months)[1:]
    except WellkitError as exc:
        if fallback != "persistence" or exc.code not in ("insufficient_data", "fit_failed", "numeric_range"):
            raise
        status = "persistence"
        failure_code, failure_message = exc.code, str(exc)
        reference = _CalendarCurve(cutoff, 0, _Segment(0, 0, 0), rates[-1])
        # A zero rate is a valid reported reference, including during a shut-in.
        forecast = _forecast(reference, as_of=as_of, months=months)[1:]

    return ModularMonthlyForecast(
        as_of=as_of, model=recipe if recipe is not None else model, objective=objective,
        window=window, zeros=zeros, used_months=tuple(row.month for row in selected),
        excluded_months=tuple(row.month for row in rows[:first]), zero_months=zero_months,
        midpoint_days=ages, origin_offset_days=offset, last_observed=selected[-1],
        forecast=forecast, fit=diagnostic, status=status, failure_code=failure_code,
        failure_message=failure_message,
    )
