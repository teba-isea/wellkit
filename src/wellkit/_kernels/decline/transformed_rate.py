"""Bounded convex fits in transformed monthly rates."""

from dataclasses import dataclass, replace
from datetime import date
from math import exp, expm1, fsum, hypot, isfinite, log, log1p, sqrt, ulp
from statistics import median
from typing import Literal

from ..._errors import WellkitError
from ._least_squares import dependencies
from .arps_general import Arps, _rate_at_scaled_age
from .historical_rate_window import (
    _TOL, _contacts, _effective_weights, _physical_cost, _select, _weighted_loss,
    _window_request,
)
from .rate_time_window import _bounds, _number


@dataclass(frozen=True, kw_only=True)
class TransformedRateOptions:
    __stability__ = "experimental"
    __python_only__ = True

    rate_bounds_bbl_day: tuple[float, float]
    decline_bounds_per_day: tuple[float, float]
    method: Literal["ordinary", "soft_l1"]
    transform_scale: float | None = None
    loss_scale_bbl_day: float | None = None


@dataclass(frozen=True)
class TransformedRateObservation:
    __stability__ = "experimental"
    __python_only__ = True

    month: date
    available_on: date
    age_days: float
    observed_rate_bbl_day: float
    predicted_rate_bbl_day: float
    effective_weight: float
    transformed_residual: float


@dataclass(frozen=True)
class TransformedRateTrial:
    __stability__ = "experimental"
    __python_only__ = True

    b: float
    model: Arps
    transformed_objective: float
    objective_bbl_day2: float
    weighted_rmse_bbl_day: float
    weighted_mean_error_bbl_day: float
    optimality_gap: float
    gap_tolerance: float
    unconstrained_alpha: float
    unconstrained_beta_per_day: float
    active_bounds: tuple[tuple[str, str], ...]
    diagnostics: tuple[str, ...]
    tied: bool


@dataclass(frozen=True)
class TransformedRateFit:
    __stability__ = "experimental"
    __python_only__ = True

    model: Arps
    history_start: date
    cutoff: date
    window_start: date
    window_stop: date
    proposed_start: date | None
    exclusions: tuple[tuple[date, str], ...]
    observations: tuple[TransformedRateObservation, ...]
    options: TransformedRateOptions
    b_grid: tuple[float, ...] | None
    base_weight: str
    half_life_months: float | None
    reference_rate_bbl_day: float
    trials: tuple[TransformedRateTrial, ...]
    b_identified: bool | None
    b_on_grid_edge: bool | None
    transformed_objective: float
    objective_bbl_day2: float
    weighted_rmse_bbl_day: float
    weighted_mean_error_bbl_day: float


def _options(options):
    code = "invalid_options"
    if (type(options) is not TransformedRateOptions or type(options.method) is not str
            or options.method not in ("ordinary", "soft_l1")):
        raise WellkitError("expected transformed rate options with ordinary or soft_l1", code=code)
    rates = _bounds(options.rate_bounds_bbl_day, "rate_bounds_bbl_day", code)
    declines = _bounds(options.decline_bounds_per_day, "decline_bounds_per_day", code)
    if rates[0] == 0:
        raise WellkitError("lower rate bound must be positive", code=code)
    scales = {}
    for field in ("transform_scale", "loss_scale_bbl_day"):
        value = getattr(options, field)
        if (value is not None) != (options.method == "soft_l1"):
            raise WellkitError("both loss scales are required for soft_l1 only", code=code)
        if value is not None:
            value = _number(value, field, code)
            if value <= 0:
                raise WellkitError(f"{field} must be positive", code=code)
        scales[field] = value
    return replace(options, rate_bounds_bbl_day=rates, decline_bounds_per_day=declines, **scales)


def _exponents(b, grid):
    if (b is None) == (grid is None):
        raise WellkitError("supply exactly one of b or b_grid", code="invalid_b")
    if grid is not None and (not isinstance(grid, (tuple, list)) or not 2 <= len(grid) <= 101):
        raise WellkitError("b_grid must contain 2 to 101 ordered values", code="invalid_b")
    values = tuple(_number(value, "b", "invalid_b") for value in ((b,) if grid is None else grid))
    if (any(value != 0 and not 1e-6 <= value <= 1 for value in values)
            or any(x >= y for x, y in zip(values, values[1:]))):
        raise WellkitError("use strictly increasing b values of 0 or in [1e-6, 1]", code="invalid_b")
    return values


def _log_relative(q, reference):
    difference = q - reference
    if abs(difference) <= 0.5 * reference:
        return log1p(difference / reference)
    return log(q) - log(reference)


def _transform(log_relative, b):
    return -expm1(-b * log_relative) / b if b else log_relative


def _inverse_offset(q, reciprocal, offset, b):
    # The offset is measured from a physical vertex, whose reciprocal is
    # available without subtracting nearly equal numbers.
    increment = -log1p(-b * offset / reciprocal) / b if b else offset
    return q * exp(increment) if abs(increment) < 700 else exp(log(q) + increment)


def _root(brentq, derivative, lo, hi):
    if lo == hi or derivative(lo) >= 0:
        return lo
    if derivative(hi) <= 0:
        return hi
    return brentq(derivative, lo, hi, xtol=ulp(0.0), rtol=4 * ulp(1.0), maxiter=200)


def _stationary(x, z, weights, scale, brentq):
    """Fit intercept and positive-sign slope in centered age coordinates."""
    if scale is None:
        total = fsum(weights)
        center = fsum(w * t for w, t in zip(weights, x)) / total
        level = fsum(w * y for w, y in zip(weights, z)) / total
        variance = fsum(w * (t - center)**2 for w, t in zip(weights, x))
        slope = fsum(w * (t - center) * (y - level) for w, t, y in zip(weights, x, z)) / variance
        return level - slope * center, slope

    # Profile the intercept first. Beyond the largest absolute pairwise
    # secant (bounded by this ratio), every adjusted target is monotone.
    width = (max(z) - min(z)) / min(t - s for s, t in zip(x, x[1:]) if t > s)

    def profile(slope):
        targets = tuple(y - slope * t for t, y in zip(x, z))

        def scores(level):
            errors = (level - y for y in targets)
            return tuple(w * (e / hypot(scale, e)) for w, e in zip(weights, errors))

        level = _root(brentq, lambda level: fsum(scores(level)), min(targets), max(targets))
        return level, fsum(t * g for t, g in zip(x, scores(level)))

    slope = _root(brentq, lambda slope: profile(slope)[1], -width, width)
    return profile(slope)[0], slope


def _bounded_line(ages, rates, weights, *, b, reference, rate_bounds, decline_bounds, scale):
    from scipy.optimize import brentq

    center = (ages[0] + ages[-1]) / 2
    span = ages[-1] - ages[0]
    x = tuple((t - center) / span for t in ages)
    z = tuple(_transform(_log_relative(q, reference), b) for q in rates)
    qlo, qhi = rate_bounds
    dlo, dhi = decline_bounds

    def coefficients(q, decline):
        relative = _log_relative(q, reference)
        alpha = _transform(relative, b)
        reciprocal = exp(-b * relative)
        if reciprocal == 0 or not isfinite(alpha):
            raise OverflowError("transformed rate bound outside range")
        return alpha, decline * reciprocal, reciprocal

    def residuals(alpha, beta):
        return tuple(fsum((alpha, -beta * t, -y)) for t, y in zip(ages, z))

    vertices = tuple(coefficients(q, d)[:2] for q in rate_bounds for d in decline_bounds)
    roundoff = 64 * ulp(1.0) * len(z) * max(1.0, max(map(abs, z)))

    def score(q, decline):
        alpha, beta, _ = coefficients(q, decline)
        errors = residuals(alpha, beta)
        if scale is None:
            gradient = tuple(2 * (w * e) for w, e in zip(weights, errors))
            value = fsum((w * e) * e for w, e in zip(weights, errors))
        else:
            roots = tuple(hypot(scale, e) for e in errors)
            gradient = tuple(2 * ((w * scale) * (e / h))
                             for w, e, h in zip(weights, errors, roots))
            value = fsum(g * (e / (1 + scale / h)) for g, e, h in zip(gradient, errors, roots))
        differences = tuple(tuple((alpha - a) - (beta - s) * t for t in ages) for a, s in vertices)
        gap = max(0.0, max(fsum(g * delta for g, delta in zip(gradient, row)) for row in differences))
        tolerance = 1e-8 * value + roundoff * max(1.0, max(abs(d) for row in differences for d in row))
        if not all(map(isfinite, (value, gap, tolerance))):
            raise OverflowError("transformed certificate outside range")
        return (q, decline), value, gap, tolerance, errors

    def edge(first, last, *, rate_edge):
        a, s, reciprocal = coefficients(*first)
        a_end, s_end, _ = coefficients(*last)
        change = a_end - a if rate_edge else s_end - s
        direction = (tuple(1 + b * first[1] * t for t in ages) if rate_edge
                     else tuple(-t for t in ages))
        norm = max(map(abs, direction))
        unit = tuple(d / norm for d in direction)
        size = change * norm
        if not isfinite(size) or size == 0:
            raise OverflowError("transformed polygon edge outside range")
        errors = residuals(a, s)

        def derivative(step):
            current = (e + step * d for e, d in zip(errors, unit))
            return fsum(w * d * (e if scale is None else e / hypot(scale, e))
                        for w, d, e in zip(weights, unit, current))

        # The derivative at the middle identifies the nearer endpoint.
        # Rebase the residual there to avoid subtracting a full edge length
        # from a nearly equal displacement on very wide polygons.
        if derivative(size / 2) < 0:
            first, last = last, first
            a, s, reciprocal = coefficients(*first)
            errors = residuals(a, s)
            unit = tuple(-d for d in unit)
            sign = -1
        else:
            sign = 1
        if scale is None:
            curvature = fsum(w * d * d for w, d in zip(weights, unit))
            step = min(size, max(0.0, -derivative(0.0) / curvature))
        else:
            step = _root(brentq, derivative, 0.0, size)
        if step == 0 or step == size:
            return score(*(first if step == 0 else last))
        q, decline = first
        if rate_edge:
            fitted = _inverse_offset(q, reciprocal, sign * step / norm, b)
            return score(min(qhi, max(qlo, fitted)), decline)
        fitted = decline + sign * step / norm / reciprocal
        return score(q, min(dhi, max(dlo, fitted)))

    level, slope = _stationary(x, z, weights, scale, brentq)
    beta = -slope / span
    alpha = level + beta * center
    lower_alpha, upper_alpha = coefficients(qlo, 0)[0], coefficients(qhi, 0)[0]
    interior = None
    if lower_alpha < alpha < upper_alpha:
        q = _inverse_offset(reference, 1.0, alpha, b)
        decline = beta / exp(-b * _log_relative(q, reference))
        if qlo < q < qhi and dlo < decline < dhi:
            interior = score(q, decline)
    edges = [edge((qlo, d), (qhi, d), rate_edge=True) for d in decline_bounds]
    edges += [edge((q, dlo), (q, dhi), rate_edge=False) for q in rate_bounds]
    boundary = min(edges, key=lambda record: record[1:3])
    if interior is None or (boundary[1] <= interior[1] + boundary[3] and boundary[2] <= boundary[3]):
        return boundary, alpha, beta
    return interior, alpha, beta


def _smoothed_training(ages, rates, weights):
    logs = list(map(log, rates))
    smooth = logs.copy()
    for i in range(1, len(logs) - 1):
        half_width = min(2, i, len(logs) - 1 - i)
        smooth[i] = median(logs[i - half_width:i + half_width + 1])
    smooth[0] = median((logs[0], smooth[1], smooth[1] + 2 * (smooth[1] - smooth[2])
                        * (ages[1] - ages[0]) / (ages[2] - ages[1])))
    smooth[-1] = median((logs[-1], smooth[-2], smooth[-2] + 2 * (smooth[-2] - smooth[-3])
                         * (ages[-1] - ages[-2]) / (ages[-2] - ages[-3])))
    smoothed = tuple(map(exp, smooth))
    normalizer = max(smoothed)
    volume = tuple(w * (s / normalizer) for w, s in zip(weights, smoothed))
    return smoothed, volume


def _far_from_training_rates(smoothed, volume, predicted):
    outside = fsum(v for v, s, p in zip(volume, smoothed, predicted)
                   if not (0.5 - 0.5e-12) <= p / s <= (2 + 2e-12))
    return outside > fsum(volume) / 2


def _vanishes(ages, smoothed, volume, predicted, b, options):
    half = fsum(volume) / 2
    if fsum(v for v, p, s in zip(volume, predicted, smoothed) if p < s / 15) <= half:
        return False

    qlo, qhi = options.rate_bounds_bbl_day
    dlo, dhi = options.decline_bounds_per_day
    grid_start = max(dlo, 1e-6 * dhi, ulp(0.0))
    log_start = log(grid_start)
    log_stop = log(dhi)
    grid = (dlo, grid_start, *(min(dhi, max(grid_start, exp(log_start + i * (log_stop - log_start) / 59)))
                              for i in range(1, 59)), dhi)
    for decline in grid:
        factors = tuple(_rate_at_scaled_age(1, b, decline * t) for t in ages)
        candidates = (min(qhi, max(qlo, (s / 2) / factor)) if factor else qhi
                      for s, factor in zip(smoothed, factors))
        for rate in (qlo, *candidates):
            if fsum(v for v, s, factor in zip(volume, smoothed, factors)
                    if (0.5 - 0.5e-12) <= (rate * factor) / s <= (2 + 2e-12)) > half:
                return True
    return False


def _sample(reports, history_start, cutoff, left, right, age_window, weights, last_n, rule, required):
    from ..monthly_history import prepare_monthly_windows

    context = {
        "history_start": history_start.isoformat(), "cutoff": cutoff.isoformat(),
        "window_start": None, "window_stop": None, "proposed_start": None,
        "requested_window_start": left.isoformat(), "requested_window_stop": right.isoformat(),
        "age_window_days": list(age_window) if age_window is not None else None,
        "exclusions": [], "required": required, "retained": 0, "trials": [],
    }
    try:
        history = prepare_monthly_windows(reports, start=history_start, cutoff=cutoff).training
        rows, factors, start, stop, proposed, exclusions = _select(
            history.rows, left=left, right=right, age_window=age_window, cutoff=cutoff,
            weights=weights, last_n=last_n, rule=rule)
    except WellkitError as error:
        if error.code == "numeric_range":
            raise WellkitError(str(error), code="numeric_range", context=context) from error
        raise
    context.update(window_start=start.isoformat() if start else None,
                   window_stop=stop.isoformat() if stop else None,
                   proposed_start=proposed.isoformat() if proposed else None,
                   exclusions=[[month.isoformat(), why] for month, why in exclusions],
                   retained=len(rows))
    if len(rows) < required:
        raise WellkitError(f"fit needs {required} eligible observations, got {len(rows)}",
                           code="insufficient_data", context=context)
    return rows, factors, start, stop, proposed, exclusions, context


def fit(reports, *, history_start, cutoff, options, b=None, b_grid=None, window_start=None,
        window_stop=None, age_window_days=None, last_n=None, start_rule=None, weights=None,
        half_life_months=None, base_weight="uniform") -> TransformedRateFit:
    """Fit bounded transformed Arps lines to release-isolated monthly history."""
    left, right, age_window = _window_request(
        history_start, cutoff, window_start, window_stop, age_window_days, last_n, start_rule)
    options = _options(options)
    exponents = _exponents(b, b_grid)
    if type(base_weight) is not str or base_weight not in ("uniform", "volume", "exposure"):
        raise WellkitError("unknown base weight", code="invalid_weights")
    if half_life_months is not None:
        half_life_months = _number(half_life_months, "half_life_months", "invalid_weights")
        if half_life_months <= 0:
            raise WellkitError("half_life_months must be positive", code="invalid_weights")
    required = max(3 if b_grid is None else 4, last_n or 0)
    rows, factors, start, stop, proposed, exclusions, context = _sample(
        reports, history_start, cutoff, left, right, age_window, weights, last_n, start_rule, required)
    rates = tuple(row.observed.active_rate for row in rows)
    ages = tuple(row.calendar_age_days for row in rows)
    if any(q <= 0 for q in rates):
        raise WellkitError("transforms require positive rates", code="nonpositive_rate")
    ordered = sorted(rates)
    middle = len(ordered) // 2
    reference = ordered[middle]
    if len(ordered) % 2 == 0:
        reference = ordered[middle - 1] + (reference - ordered[middle - 1]) / 2
    np, _, _ = dependencies("transformed monthly rate fitting")
    robust = options.method == "soft_l1"
    rate_scale = min(max(rates), options.rate_bounds_bbl_day[1])
    scale = options.loss_scale_bbl_day / rate_scale if robust else 1.0
    try:
        effective = _effective_weights(rows, factors, base_weight, half_life_months)
        loss = _weighted_loss(np, effective, robust)

        def physical_loss(residuals):
            with np.errstate(all="ignore"):
                value = float(np.sum(loss((np.asarray(residuals) / rate_scale / scale)**2)[0])
                              * (scale * scale))
            return _physical_cost(value, rate_scale)

        zero_loss = physical_loss(rates)
        if (not all(map(isfinite, (*rates, reference, scale * scale, *effective)))
                or scale * scale == 0 or (b_grid is not None and zero_loss is None)):
            raise ArithmeticError
    except (ArithmeticError, WellkitError) as error:
        raise WellkitError("common transformed fit data outside numerical range",
                           code="numeric_range", context=context) from error

    smoothed, volume = _smoothed_training(ages, rates, effective)
    trials, predictions = [], {}
    total_weight = fsum(effective)
    for exponent in exponents:
        info = dict(b=exponent, status="numeric_range", q0_bbl_day=None, decline_per_day=None,
                    transformed_objective=None, objective_bbl_day2=None, optimality_gap=None,
                    gap_tolerance=None)
        context["trials"].append(info)
        try:
            point, alpha, beta = _bounded_line(
                ages, rates, effective, b=exponent, reference=reference,
                rate_bounds=options.rate_bounds_bbl_day, decline_bounds=options.decline_bounds_per_day,
                scale=options.transform_scale)
            (q0, decline), value, gap, tolerance, residuals = point
            info.update(q0_bbl_day=q0, decline_per_day=decline, transformed_objective=value,
                        optimality_gap=gap, gap_tolerance=tolerance)
            if gap > tolerance:
                info["status"] = "certificate_failed"
                continue
            predicted = tuple(_rate_at_scaled_age(q0, exponent, decline * t) for t in ages)
            errors = tuple(p - q for p, q in zip(predicted, rates))
            objective = physical_loss(errors)
            rmse = hypot(*(sqrt(w) / sqrt(total_weight) * d for w, d in zip(effective, errors)))
            mean = fsum((w / total_weight) * d for w, d in zip(effective, errors))
            if objective is None or not all(map(isfinite, (*predicted, rmse, mean, alpha, beta))):
                continue
            info["objective_bbl_day2"] = objective
            diagnostics = []
            if beta <= 0:
                diagnostics.append("nonpositive_unconstrained_decline")
            if 1 - exponent * alpha <= 0:
                diagnostics.append("nonpositive_unconstrained_intercept")
            vanishing = _vanishes(ages, smoothed, volume, predicted, exponent, options)
            info["status"] = "vanishing_curve" if vanishing else "ok"
            if vanishing:
                diagnostics.append("vanishing_curve")
            if _far_from_training_rates(smoothed, volume, predicted):
                diagnostics.append("far_from_training_rates")
            qlo, qhi = options.rate_bounds_bbl_day
            dlo, dhi = options.decline_bounds_per_day
            contacts = tuple(_contacts(
                ("q0_bbl_day", "decline_per_day"), (q0 / rate_scale, decline * ages[-1]),
                (qlo / rate_scale, dlo * ages[-1]), (qhi / rate_scale, dhi * ages[-1])))
            trial = TransformedRateTrial(exponent, Arps(history_start, q0, decline, exponent),
                                         value, objective, rmse, mean, gap, tolerance, alpha, beta,
                                         contacts, tuple(diagnostics), False)
            trials.append(trial)
            predictions[exponent] = predicted, residuals
        except (ArithmeticError, ValueError):
            continue
        except RuntimeError:
            # A bracketed solve exceeded its iteration limit.
            info["status"] = "certificate_failed"

    if b_grid is None and context["trials"][0]["status"] == "numeric_range":
        raise WellkitError("transformed fit outside numerical range", code="numeric_range", context=context)
    selectable = [trial for trial in trials if "vanishing_curve" not in trial.diagnostics]
    if len(trials) != len(exponents) or not selectable:
        raise WellkitError("no complete certified and selectable transformed fit",
                           code="fit_failed", context=context)
    identified = edge = None
    selected = selectable[0]
    if b_grid is not None:
        minimum = min(trial.objective_bbl_day2 for trial in selectable)
        margin = sqrt(_TOL) * minimum + 10 * _TOL * zero_loss
        tied = {trial.b for trial in selectable if trial.objective_bbl_day2 - minimum <= margin}
        trials = [replace(trial, tied=trial.b in tied) for trial in trials]
        selected = next(trial for trial in trials if trial.tied)
        identified = len(tied) == 1
        edge = selected.b in (exponents[0], exponents[-1])

    predicted, residuals = predictions[selected.b]
    observations = tuple(
        TransformedRateObservation(row.observed.month, row.observed.available_on, t, q, p, w, e)
        for row, t, q, p, w, e in zip(rows, ages, rates, predicted, effective, residuals, strict=True))
    return TransformedRateFit(
        selected.model, history_start, cutoff, start, stop, proposed, exclusions, observations,
        options, exponents if b_grid is not None else None, base_weight, half_life_months,
        reference, tuple(trials), identified, edge, selected.transformed_objective,
        selected.objective_bbl_day2, selected.weighted_rmse_bbl_day, selected.weighted_mean_error_bbl_day)
