"""Bounded Duong fits on measured monthly active rates."""

from dataclasses import asdict, dataclass, replace
from datetime import date
from math import fsum, hypot, isfinite, sqrt
from typing import Literal

from ..._errors import WellkitError
from ._least_squares import _run, dependencies
from .duong import Duong
from .historical_rate_window import (
    FitStart, HistoricalRateAttempt, HistoricalRateObservation, _TOL, _attempt,
    _effective_weights, _physical_cost, _select, _starts, _weighted_loss, _window_request,
)
from .rate_time_window import _bounds, _number


@dataclass(frozen=True, kw_only=True)
class DuongRateOptions:
    """Physical bounds and same-rate loss for a declared origin and anchor."""

    __stability__ = "experimental"
    __python_only__ = True

    origin: date
    anchor: date
    rate_bounds_bbl_day: tuple[float, float]
    a_bounds: tuple[float, float]
    m_bounds: tuple[float, float]
    method: Literal["ordinary", "soft_l1"]
    loss_scale_bbl_day: float | None = None
    max_nfev: int = 500


@dataclass(frozen=True)
class DuongRateFit:
    """Screened fit with its measured sample, start attempts and rate errors."""

    __stability__ = "experimental"
    __python_only__ = True

    model: Duong
    history_start: date
    cutoff: date
    window_start: date
    window_stop: date
    proposed_start: date | None
    exclusions: tuple[tuple[date, str], ...]
    observations: tuple[HistoricalRateObservation, ...]
    options: DuongRateOptions
    base_weight: str
    half_life_months: float | None
    attempts: tuple[HistoricalRateAttempt, ...]
    objective_bbl_day2: float
    weighted_rmse_bbl_day: float
    weighted_mean_error_bbl_day: float


def _options(options):
    code = "invalid_options"
    if (type(options) is not DuongRateOptions or type(options.origin) is not date
            or type(options.anchor) is not date or options.origin >= options.anchor):
        raise WellkitError("Duong options require an origin before the anchor", code=code)
    rate = _bounds(options.rate_bounds_bbl_day, "rate_bounds_bbl_day", code)
    a = _bounds(options.a_bounds, "a_bounds", code)
    m = _bounds(options.m_bounds, "m_bounds", code)
    if (rate[0] <= 0 or a[0] <= 0 or m[0] <= 1
            or type(options.max_nfev) is not int or options.max_nfev <= 0):
        raise WellkitError("Duong requires positive rate and a, m > 1, and a positive budget", code=code)
    if type(options.method) is not str or options.method not in ("ordinary", "soft_l1"):
        raise WellkitError("unknown Duong fit method", code=code)
    scale = options.loss_scale_bbl_day
    if (scale is not None) != (options.method == "soft_l1"):
        raise WellkitError("only soft_l1 requires a loss scale", code=code)
    if scale is not None:
        scale = _number(scale, "loss_scale_bbl_day", code)
        if scale <= 0:
            raise WellkitError("loss scale must be positive", code=code)
    return replace(options, rate_bounds_bbl_day=rate, a_bounds=a, m_bounds=m,
                   loss_scale_bbl_day=scale)


def _profile_grid(np, options, ages, observed, weights, lower, upper, loss, scale):
    a_values = np.exp(np.linspace(np.log(lower[1]), np.log(upper[1]), 17))
    m_values = 1 + np.exp(np.linspace(np.log(lower[2] - 1), np.log(upper[2] - 1), 9))
    a_values[0], a_values[-1] = lower[1], upper[1]
    m_values[0], m_values[-1] = lower[2], upper[2]
    pairs = [(float(a), float(m)) for a in a_values for m in m_values]

    # Normalize each shape at its largest training rate before profiling.
    # This keeps the ordinary denominator bounded even for steep curves.
    log_shapes = []
    for a, m in pairs:
        unit = Duong(options.origin, options.anchor, 1, a, m)
        log_shapes.append([unit._log_rate(age) for age in ages])
    logs = np.asarray(log_shapes)
    peak = np.max(logs, axis=1)
    shape = np.exp(logs - peak[:, None])
    weighted = shape * weights
    amplitude_lo = np.exp(np.log(lower[0]) + peak)
    amplitude_hi = np.exp(np.log(upper[0]) + peak)
    if options.method == "soft_l1":
        lo = amplitude_lo
        # An optimum cannot spend more on the peak alone than the feasible
        # lower-bound curve spends on the whole history.
        at_lower = np.exp(np.log(lower[0]) + logs) - observed
        lower_cost = np.sum(loss((at_lower / scale)**2)[0], axis=1)
        peak_weight = np.max(np.where(shape == 1, weights, 0), axis=1)
        z = lower_cost / peak_weight
        residual_bound = scale * np.sqrt(z * (1 + z / 4))
        hi = np.maximum(lo, np.minimum(amplitude_hi, max(observed) + residual_bound))
        for _ in range(48):
            midpoint = lo + (hi - lo) / 2
            residual = midpoint[:, None] * shape - observed
            positive = np.sum(weighted * (residual / np.hypot(scale, residual)), axis=1) > 0
            lo, hi = np.where(positive, lo, midpoint), np.where(positive, midpoint, hi)
        amplitude = lo + (hi - lo) / 2
    else:
        amplitude = np.clip((weighted @ observed) / np.sum(weighted * shape, axis=1),
                            amplitude_lo, amplitude_hi)
    log_rate = np.log(amplitude) - peak
    rates = np.clip(np.exp(log_rate), lower[0], upper[0])
    residual = np.exp(np.log(rates)[:, None] + logs) - observed
    costs = np.sum(loss((residual / scale)**2)[0], axis=1)
    return ((float(rate), *pair) for rate, pair, cost in zip(rates, pairs, costs, strict=True)
            if isfinite(cost))


def _optimize(ages, rates, weights, options, bounds, starts):
    np, _, least_squares = dependencies("monthly Duong rate fitting")
    physical_lower, physical_upper = np.asarray(bounds).T
    rate_scale = min(max(rates), bounds[0][1])
    scaling = np.asarray([rate_scale, 1.0, 1.0])
    robust = options.method == "soft_l1"
    scale = options.loss_scale_bbl_day / rate_scale if robust else 1.0
    squared_scale = scale * scale
    with np.errstate(all="ignore"):
        lower, upper = physical_lower / scaling, physical_upper / scaling
        observed = np.asarray(rates) / rate_scale
    if (not np.all(np.isfinite(upper)) or lower[0] == 0 or np.any(lower >= upper)
            or not np.all(np.isfinite(observed)) or np.any(observed == 0)
            or not isfinite(squared_scale) or squared_scale == 0):
        raise WellkitError("scaled rates, bounds or loss exceed numerical range", code="numeric_range")

    loss = _weighted_loss(np, weights, robust)

    def residuals(point):
        model = Duong(options.origin, options.anchor, *map(float, point))
        return np.asarray([model._rate_at_age(age) for age in ages]) - observed

    def objective(residual):
        return float(np.sum(loss((residual / scale)**2)[0]) * squared_scale)

    def feasible_cost(point):
        try:
            value = objective(residuals(point))
        except WellkitError:
            return None
        return value if isfinite(value) else None

    with np.errstate(all="ignore"):
        profiles = _profile_grid(np, options, ages, observed, weights, lower, upper, loss, scale)
        # Rescore the profiles with the same evaluator used for solver residuals.
        feasible = [(point, cost) for point in profiles if (cost := feasible_cost(point)) is not None]
        if not feasible:
            raise WellkitError("Duong profile grid exceeds numerical range", code="numeric_range")
        grid, grid_cost = min(feasible, key=lambda profile: profile[1])
        grid = np.asarray(grid)
        zero_cost = objective(observed)
        raw_seed = tuple(map(float, np.clip(grid * scaling, physical_lower, physical_upper)))
    if not isfinite(zero_cost) or _physical_cost(10 * _TOL * zero_cost, rate_scale) is None:
        raise WellkitError("reference margin exceeds numerical range", code="numeric_range")

    def references(candidate):
        costs = {"grid": grid_cost}
        with np.errstate(all="ignore"):
            for label, point in (("candidate_trf", candidate), ("grid_trf", grid)):
                try:
                    check = _run(np, least_squares, residuals, point, (lower, upper),
                                 label="Duong reference", loss=loss, scale=scale,
                                 max_nfev=100, tolerance=_TOL)
                except WellkitError:
                    costs[label] = None
                else:
                    costs[label] = feasible_cost(np.clip(check.x, lower, upper))
        margin = sqrt(_TOL) * objective(residuals(candidate)) + 10 * _TOL * zero_cost
        return costs, margin

    attempts = []
    for start in starts:
        attempt, values = _attempt(
            np, least_squares, start, start.max_nfev or options.max_nfev, lower, upper,
            scaling, raw_seed, residuals, loss, scale, objective, references,
            ("q_anchor_bbl_day", "a", "m"),
        )
        if not attempt.success and attempt.reference_objectives_bbl_day2:
            attempt = replace(attempt, message="materially better feasible Duong reference found")
        attempts.append(attempt)
        if values is not None:
            solution = np.clip(values * scaling, physical_lower, physical_upper)
            return tuple(attempts), Duong(options.origin, options.anchor, *map(float, solution))
    return tuple(attempts), None


def _rate_errors(residuals, weights):
    total = fsum(weights)
    rms = hypot(*(sqrt(weight / total) * d for d, weight in zip(residuals, weights, strict=True)))
    bias = fsum(weight / total * d for d, weight in zip(residuals, weights, strict=True))
    return rms, bias


def fit(reports, *, history_start, cutoff, options, window_start=None, window_stop=None,
        age_window_days=None, last_n=None, start_rule=None, weights=None, half_life_months=None,
        base_weight="uniform", primary=FitStart(), alternatives=()) -> DuongRateFit:
    """Fit anchored Duong rates to a release-isolated monthly window."""
    from ..monthly_history import prepare_monthly_windows

    left, right, age_window = _window_request(
        history_start, cutoff, window_start, window_stop, age_window_days, last_n, start_rule)
    options = _options(options)
    bounds = (options.rate_bounds_bbl_day, options.a_bounds, options.m_bounds)
    starts = _starts(primary, alternatives, bounds)
    if type(base_weight) is not str or base_weight not in ("uniform", "volume", "exposure"):
        raise WellkitError("unknown base weight", code="invalid_weights")
    if half_life_months is not None:
        half_life_months = _number(half_life_months, "half_life_months", "invalid_weights")
        if half_life_months <= 0:
            raise WellkitError("half_life_months must be positive", code="invalid_weights")
    history = prepare_monthly_windows(reports, start=history_start, cutoff=cutoff).training
    rows, factors, start, stop, proposed, exclusions = _select(
        history.rows, left=left, right=right, age_window=age_window, cutoff=cutoff,
        weights=weights, last_n=last_n, rule=start_rule)
    required = max(4, last_n or 0)
    context = {
        "history_start": history_start.isoformat(), "cutoff": cutoff.isoformat(),
        "window_start": start.isoformat() if start else None,
        "window_stop": stop.isoformat() if stop else None,
        "requested_window_start": left.isoformat(), "requested_window_stop": right.isoformat(),
        "age_window_days": list(age_window) if age_window is not None else None,
        "proposed_start": proposed.isoformat() if proposed else None,
        "exclusions": [[month.isoformat(), reason] for month, reason in exclusions],
        "required": required, "retained": len(rows),
    }
    ages = tuple(row.calendar_age_days + (history_start - options.origin).days for row in rows)
    if any(age <= 0 for age in ages):
        raise WellkitError("retained midpoints must follow the Duong origin", code="invalid_origin",
                           context={**context, "origin": options.origin.isoformat()})
    if len(rows) < required:
        raise WellkitError(f"fit needs {required} eligible observations, got {len(rows)}",
                           code="insufficient_data", context=context)
    rates = tuple(row.observed.active_rate for row in rows)
    if not all(map(isfinite, rates)):
        raise WellkitError("retained rate exceeds numerical range", code="numeric_range")
    if min(rates) <= 0:
        raise WellkitError("retained rates must be positive", code="nonpositive_rate")
    effective = _effective_weights(rows, factors, base_weight, half_life_months)
    attempts, model = _optimize(ages, rates, effective, options, bounds, starts)
    if model is None:
        context["attempts"] = [asdict(attempt) for attempt in attempts]
        context["effective_weights"] = [[row.observed.month.isoformat(), weight]
                                        for row, weight in zip(rows, effective, strict=True)]
        raise WellkitError("no Duong rate attempt passed convergence and feasible reference checks",
                           code="fit_failed", context=context)
    observations = tuple(
        HistoricalRateObservation(row.observed.month, row.observed.available_on, row.calendar_age_days,
                                  rate, model._rate_at_age(age), weight)
        for row, age, rate, weight in zip(rows, ages, rates, effective, strict=True)
    )
    residuals = tuple(o.predicted_rate_bbl_day - o.observed_rate_bbl_day for o in observations)
    return DuongRateFit(model, history_start, cutoff, start, stop, proposed, exclusions, observations,
                        options, base_weight, half_life_months, attempts,
                        attempts[-1].objective_bbl_day2, *_rate_errors(residuals, effective))
