"""Public form of the monthly and interval rate fits: window, weights and free b.

The solvers live in historical_rate_window and transformed_rate, which the
reserved-month comparison also calls. This module takes half-open ``start`` and
``stop`` dates and (date, weight) pairs, and reports the loss with the weights as
given. A free b follows the rule of _identification.
"""

from dataclasses import dataclass, replace
from datetime import date
from math import fsum, hypot, sqrt

from ..._errors import WellkitError
from ..._renamed import _deprecated
from ..._validation import _iterable
from ..._warnings import _caller_level, _warn_experimental
from ..series.calendar import Period
from . import duong_rate_fit, historical_rate_window as history_fit, transformed_rate
from ._identification import (LEVEL, LOSS_FLOOR, FreeBEvidence, b_identified, on_bound,
                              profile_interval)
from ._least_squares import _run, dependencies
from .arps_general import Arps, _rate_at_scaled_age
from .duong_rate_fit import DuongRateOptions
from .historical_rate_window import HistoricalRateAttempt, HistoricalRateObservation
from .rate_time_window import SOFT_FREE_B_REPLACEMENT, RateTimeOptions, _got, _weights
from .transformed_rate import TransformedRateOptions, TransformedRateTrial


@dataclass(frozen=True)
class MonthlyRateFit:
    """Result of ``fit_monthly_rate_window``.

    ``model`` is None unless ``status`` is ``"solved"`` (declared b or b_grid) or
    ``"converged"`` (free b). ``loss`` is the weighted sum of the loss in the
    units named by ``objective``. ``observations`` are the fitted months in date
    order; ``effective_weight`` is the weight given, 1 without weights.
    """

    status: str
    model: Arps | None
    objective: str
    loss: float
    active_constraints: tuple[str, ...]
    diagnostics: tuple[str, ...]
    history_start: date
    cutoff: date
    start: date
    stop: date
    proposed_start: date | None
    b_bounds: tuple[float, float] | None
    options: RateTimeOptions | TransformedRateOptions
    exclusions: tuple[tuple[date, str], ...]
    observations: tuple[HistoricalRateObservation, ...]
    rmse_bbl_day: float
    attempts: tuple[HistoricalRateAttempt, ...]
    b_grid: tuple[float, ...] | None
    reference_rate_bbl_day: float | None
    trials: tuple[TransformedRateTrial, ...]
    free_b: FreeBEvidence | None


@dataclass(frozen=True)
class IntervalRateObservation:
    """Measured and predicted midpoint rates for one fitted period."""

    period: Period
    available_on: date
    age_days: float
    observed_rate_bbl_day: float
    predicted_rate_bbl_day: float
    effective_weight: float


@dataclass(frozen=True)
class IntervalRateFit:
    """Result of ``fit_interval_rate``; fields as in MonthlyRateFit, over periods."""

    status: str
    model: Arps | None
    objective: str
    loss: float
    active_constraints: tuple[str, ...]
    diagnostics: tuple[str, ...]
    history_start: date
    cutoff: date
    start: date
    stop: date
    b_bounds: tuple[float, float] | None
    options: RateTimeOptions
    exclusions: tuple[tuple[Period, str], ...]
    observations: tuple[IntervalRateObservation, ...]
    rmse_bbl_day: float
    attempts: tuple[HistoricalRateAttempt, ...]
    free_b: FreeBEvidence | None


_SHORT = {"q0_bbl_day": "rate", "decline_per_day": "decline", "b": "b"}


def _window(history_start, cutoff, start, stop, *, months):
    """Resolve [start, stop) inside [history_start, cutoff)."""
    def reject(field, message):
        raise WellkitError(f"{field} {message}", code="invalid_window", field=field)

    values = {"history_start": history_start, "cutoff": cutoff,
              "start": history_start if start is None else start,
              "stop": cutoff if stop is None else stop}
    for field, value in values.items():
        if type(value) is not date:
            reject(field, f"must be a datetime.date without time, got {type(value).__name__}")
        if months and value.day != 1:
            reject(field, f"must be the first day of a month, got {value}")
    left, right = values["start"], values["stop"]
    if history_start >= cutoff:
        reject("cutoff", f"({cutoff}) must be after history_start ({history_start})")
    if left < history_start:
        reject("start", f"({left}) is before history_start ({history_start})")
    if right > cutoff:
        reject("stop", f"({right}) is after cutoff ({cutoff})")
    if left >= right:
        reject("stop", f"({right}) must be after start ({left})")
    return left, right


def _paired(weights, dates):
    """Given weights in date order as a {date: weight} map, or None."""
    if weights is None:
        return None
    return dict(zip(dates, _weights(weights, dates), strict=True))


def _scale(factors, months):
    """Ratio of the given weights to the solver's weights, which have a mean of 1."""
    return 1.0 if factors is None else fsum(factors[m] for m in months) / len(months)


def _scaled_attempts(attempts, scale):
    def times(value):
        return None if value is None else value * scale

    return tuple(replace(
        a, initial_objective_bbl_day2=times(a.initial_objective_bbl_day2),
        objective_bbl_day2=times(a.objective_bbl_day2),
        reference_objectives_bbl_day2=tuple((k, times(v)) for k, v in a.reference_objectives_bbl_day2),
        improvement_tolerance_bbl_day2=times(a.improvement_tolerance_bbl_day2),
    ) for a in attempts)


def _weighted_loss_and_rmse(observations, options):
    residuals = [o.predicted_rate_bbl_day - o.observed_rate_bbl_day for o in observations]
    weights = [o.effective_weight for o in observations]
    if options.method == "soft_l1":
        s = options.loss_scale_bbl_day
        costs = [2 * s * s * (hypot(1.0, r / s) - 1) for r in residuals]
    else:
        costs = [r * r for r in residuals]
    total = fsum(weights)
    rmse = hypot(*(sqrt(w / total) * r for w, r in zip(weights, residuals)))
    return fsum(w * c for w, c in zip(weights, costs)), rmse


def _profile(observations, options, values, b_bounds):
    """Return (interval, degrees of freedom, problem) of b by refitting q0 and D."""
    np, _, least_squares = dependencies("monthly rate free-b profile")
    ages = [o.age_days for o in observations]
    observed = np.asarray([o.observed_rate_bbl_day for o in observations])
    weights = np.asarray([o.effective_weight for o in observations])
    weights = weights / weights.max()
    q0, decline, best = values
    rate_scale, span = float(observed.max()), ages[-1]
    observed = observed / rate_scale
    lower = np.asarray([options.rate_bounds_bbl_day[0] / rate_scale,
                        options.decline_bounds_per_day[0] * span])
    upper = np.asarray([options.rate_bounds_bbl_day[1] / rate_scale,
                        options.decline_bounds_per_day[1] * span])
    root = np.sqrt(weights)

    def residuals(point, b):
        q, d = map(float, point)
        rates = [_rate_at_scaled_age(q, b, d * (t / span)) for t in ages]
        return root * (np.asarray(rates) - observed)

    start = np.clip([q0 / rate_scale, decline * span], lower, upper)
    warm = [start]

    def held(b):
        costs = []
        for point in (warm[0], start):
            try:
                opt = _run(np, least_squares, lambda v: residuals(v, b), point, (lower, upper),
                           label="monthly rate profile", loss="linear", scale=1.0,
                           max_nfev=options.max_nfev, tolerance=1e-11)
            except WellkitError:
                continue
            if opt.success:
                costs.append((2 * float(opt.cost), tuple(opt.x)))
                break
        if not costs:
            return None
        warm[0] = np.asarray(costs[0][1])
        return costs[0][0]

    loss = float(np.sum(residuals(start, best)**2))
    floor = LOSS_FLOOR * float(np.sum(weights * observed**2))
    return profile_interval(held, best, b_bounds, loss, len(ages), 3, floor)


def _judge(model, attempts, observations, options, b_bounds):
    """Return status, accepted model, active constraints, diagnostics and b evidence."""
    contacts = [f"{_SHORT[name]}_{side}" for name, side in attempts[-1].active_bounds]
    if b_bounds is None:
        return "solved", model, tuple(contacts), (), None
    bounds = {"rate": options.rate_bounds_bbl_day, "decline": options.decline_bounds_per_day,
              "b": b_bounds}
    values = {"rate": model.q0_bbl_day, "decline": model.decline_per_day, "b": model.b}
    found = [on_bound(name, values[name], *bounds[name]) for name in bounds]
    active = tuple(dict.fromkeys([*(name for name in found if name), *contacts]))
    evidence, identified, problem = None, True, None
    if options.method == "ordinary":
        interval, degrees, problem = _profile(
            observations, options, (model.q0_bbl_day, model.decline_per_day, model.b), b_bounds)
        identified = b_identified(interval, b_bounds)
        evidence = FreeBEvidence(model.q0_bbl_day, model.decline_per_day, model.b, interval,
                                 None if interval is None else LEVEL, degrees, problem)
    status, diagnostics = "converged", ()
    if active:
        status, diagnostics = "bound_limited", ("fit_rests_on_a_bound",)
    elif not identified:
        status, diagnostics = "b_unidentified", ("b_not_identified",)
    if problem:
        diagnostics = (*diagnostics, problem)
    if options.method == "soft_l1":
        diagnostics = (*diagnostics, "b_identification_not_assessed")
    return status, model if status == "converged" else None, active, diagnostics, evidence


def _eligible_months(reports, history_start, cutoff, start, stop):
    from ..production_clock import prepare_monthly_history

    return [row.month for row in prepare_monthly_history(reports, start=history_start, cutoff=cutoff)
            if start <= row.month < stop and row.exclusion is None]


def _warn_caller(subject, once):
    _warn_experimental(f"{subject} is experimental and may change in any minor release.",
                       once=once, stacklevel=_caller_level())


def _warn(option, replacement, told):
    if option in told:
        return
    told.add(option)
    _warn_caller(f"decline.fit_monthly_rate_window with {option}",
                 f"decline.fit_monthly_rate_window {option}")
    _deprecated(option, replacement, _caller_level())


def fit_monthly(reports, *, history_start, cutoff, options, b, b_bounds, b_grid, start, stop,
                weights, start_rule, told=None):
    """``told`` holds the options already announced, for a caller that fits several candidates."""
    told = set() if told is None else told
    if type(options) not in (RateTimeOptions, TransformedRateOptions):
        raise WellkitError("options must be RateTimeOptions or TransformedRateOptions, got "
                           f"{_got(options)}", code="invalid_options", field="options")
    transformed = type(options) is TransformedRateOptions
    for field, value, taken_by in (("b_bounds", b_bounds, not transformed),
                                   ("b_grid", b_grid, transformed)):
        if value is not None and not taken_by:
            other = "RateTimeOptions" if transformed else "TransformedRateOptions"
            raise WellkitError(f"{field} is not accepted with {type(options).__name__}; it goes "
                               f"with {other}", code="invalid_b", field=field)
    left, right = _window(history_start, cutoff, start, stop, months=True)
    if start_rule is not None:
        _warn("start_rule", "start, the first month to fit", told)
    if b_grid is not None:
        _warn("b_grid", "b_bounds with RateTimeOptions(method='ordinary')", told)
    if options.method == "soft_l1" and b_bounds is not None:
        _warn("method='soft_l1' and free b", SOFT_FREE_B_REPLACEMENT, told)
    reports = tuple(_iterable(reports, "reports", code="invalid_iterable"))
    factors = None
    if weights is not None:
        factors = _paired(weights, _eligible_months(reports, history_start, cutoff, left, right))
    common = dict(history_start=history_start, cutoff=cutoff, options=options,
                  window_start=left, window_stop=right, age_window_days=None, last_n=None,
                  start_rule=start_rule, weights=factors, half_life_months=None,
                  base_weight="uniform")
    if transformed:
        fitted = transformed_rate.fit(reports, b=b, b_grid=b_grid, screen=b_grid is not None,
                                      **common)
    else:
        fitted = history_fit.fit(reports, b=b, b_bounds=b_bounds,
                                 primary=history_fit.FitStart(), alternatives=(), **common)
    months = [o.month for o in fitted.observations]
    scale = _scale(factors, months)
    observations = tuple(HistoricalRateObservation(
        o.month, o.available_on, o.age_days, o.observed_rate_bbl_day, o.predicted_rate_bbl_day,
        1.0 if factors is None else factors[o.month]) for o in fitted.observations)
    loss, rmse = _weighted_loss_and_rmse(observations, fitted.options)
    attempts, trials, reference, grid = (), (), None, None
    if transformed:
        loss = fitted.transformed_objective * scale
        chosen = next(t for t in fitted.trials if t.b == fitted.model.b)
        trials = tuple(replace(
            t, transformed_objective=t.transformed_objective * scale,
            objective_bbl_day2=t.objective_bbl_day2 * scale, optimality_gap=t.optimality_gap * scale,
            gap_tolerance=t.gap_tolerance * scale) for t in fitted.trials)
        grid, reference = fitted.b_grid, fitted.reference_rate_bbl_day
        status, model, evidence, bounds = "solved", fitted.model, None, None
        active = tuple(f"{_SHORT[name]}_{side}" for name, side in chosen.active_bounds)
        diagnostics = chosen.diagnostics
        if fitted.b_identified is False:
            diagnostics = (*diagnostics, "b_not_identified")
        if fitted.b_on_grid_edge:
            diagnostics = (*diagnostics, "b_on_grid_edge")
        name = "transformed_residual_" + ("soft_l1" if options.method == "soft_l1" else "sse")
    else:
        attempts = _scaled_attempts(fitted.attempts, scale)
        bounds = fitted.b_bounds
        status, model, active, diagnostics, evidence = _judge(
            fitted.model, fitted.attempts, observations, fitted.options, bounds)
        name = "rate_residual_" + ("soft_l1" if options.method == "soft_l1" else "sse")
    return MonthlyRateFit(status, model, name, loss, active, diagnostics, history_start, cutoff,
                          left, right, fitted.proposed_start, bounds, fitted.options,
                          fitted.exclusions, observations, rmse, attempts, grid, reference,
                          trials, evidence)


def fit_interval(reports, *, periods, history_start, cutoff, options, b, b_bounds, start, stop,
                 weights):
    from ..production_clock import prepare_interval_history

    left, right = _window(history_start, cutoff, start, stop, months=False)
    options, b, b_bounds, bounds, starts = history_fit._fit_controls(
        options, b, b_bounds, history_fit.FitStart(), (), "interval rates")
    if options.method == "soft_l1" and b_bounds is not None:
        _warn_caller("decline.fit_interval_rate with method='soft_l1' and free b",
                     "decline.fit_interval_rate soft_l1 free b")
        _deprecated("method='soft_l1' and free b", SOFT_FREE_B_REPLACEMENT, _caller_level())
    history = prepare_interval_history(reports, periods=periods, start=history_start, cutoff=cutoff)
    for row in history:
        for field, edge in (("start", left), ("stop", right)):
            if row.period.start < edge < row.period.stop:
                raise WellkitError(f"{field} ({edge}) cuts the declared period from "
                                   f"{row.period.start} to {row.period.stop}",
                                   code="invalid_window", field=field)
    inside = [row for row in history if left <= row.period.start < right]
    eligible = [row for row in inside if row.exclusion is None]
    factors = _paired(weights, [row.period.start for row in eligible])
    rows = [row for row in eligible if factors is None or factors[row.period.start] > 0]
    reasons = {row.period: "outside_window" for row in history}
    reasons.update((row.period, row.exclusion) for row in inside)
    reasons.update((row.period, "zero_weight") for row in eligible if row not in rows)
    exclusions = tuple((row.period, reasons[row.period]) for row in history
                       if row not in rows)
    required = len(bounds) + 1
    context = {
        "history_start": history_start.isoformat(), "cutoff": cutoff.isoformat(),
        "exclusions": [[p.start.isoformat(), p.stop.isoformat(), why] for p, why in exclusions],
        "required": required, "retained": len(rows),
    }
    if len(rows) < required:
        raise WellkitError(f"fit needs {required} eligible observations, got {len(rows)}",
                           code="insufficient_data", context=context)
    given = [1.0 if factors is None else factors[row.period.start] for row in rows]
    solver = history_fit._normalize_log_weights([history_fit.log(w) for w in given])
    attempts, values = history_fit._optimize(
        [row.calendar_age_days for row in rows], [row.active_rate for row in rows], solver,
        bounds=bounds, starts=starts, options=options, b=b, b_bounds=b_bounds,
        feature="historical interval rate fitting")
    if values is None:
        context["attempts"] = [history_fit.asdict(attempt) for attempt in attempts]
        raise WellkitError("no interval rate attempt passed convergence and feasible reference checks",
                           code="fit_failed", context=context)
    model = Arps(history_start, values[0], values[1], b if b_bounds is None else values[2])
    observations = tuple(IntervalRateObservation(
        row.period, row.available_on, row.calendar_age_days, row.active_rate,
        history_fit._midpoint_rate(model, row.calendar_age_days), weight,
    ) for row, weight in zip(rows, given, strict=True))
    loss, rmse = _weighted_loss_and_rmse(observations, options)
    status, accepted, active, diagnostics, evidence = _judge(
        model, attempts, observations, options, b_bounds)
    return IntervalRateFit(
        status, accepted, "rate_residual_" + ("soft_l1" if options.method == "soft_l1" else "sse"),
        loss, active, diagnostics, history_start, cutoff, left, right, b_bounds, options,
        exclusions, observations, rmse, _scaled_attempts(attempts, fsum(given) / len(given)),
        evidence)


def fit_duong(reports, *, history_start, cutoff, options, start, stop, weights, start_rule):
    left, right = _window(history_start, cutoff, start, stop, months=True)
    reports = tuple(_iterable(reports, "reports", code="invalid_iterable"))
    factors = None
    if weights is not None:
        factors = _paired(weights, _eligible_months(reports, history_start, cutoff, left, right))
    fitted = duong_rate_fit.fit(
        reports, history_start=history_start, cutoff=cutoff, options=options, window_start=left,
        window_stop=right, start_rule=start_rule, weights=factors)
    if factors is None:
        return fitted
    scale = _scale(factors, [o.month for o in fitted.observations])
    return replace(
        fitted,
        observations=tuple(replace(o, effective_weight=factors[o.month]) for o in fitted.observations),
        attempts=_scaled_attempts(fitted.attempts, scale),
        objective_bbl_day2=fitted.objective_bbl_day2 * scale)
