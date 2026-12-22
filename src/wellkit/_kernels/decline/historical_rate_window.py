"""Measured, release-isolated monthly rates and bounded Arps fits."""

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import date
from math import exp, expm1, fsum, inf, isfinite, log, sqrt
from typing import Literal

from ..._errors import WellkitError
from ..._validation import _iterable
from ..series.calendar import Period
from ._least_squares import _finite_result, _run, dependencies
from .arps_general import Arps, _log_ratio, _rate_at_scaled_age
from .arps_monthly import _next
from .rate_time_window import RateTimeOptions, _bounds, _exponents, _number, _options


@dataclass(frozen=True, kw_only=True)
class FitStart:
    """One bounded solver, optional physical start, and evaluation budget."""

    __stability__ = "experimental"

    method: Literal["trf", "dogbox"] = "trf"
    initial: tuple[float, ...] | None = None
    max_nfev: int | None = None


@dataclass(frozen=True)
class HistoricalRateObservation:
    """Measured rate, predicted midpoint rate and effective objective weight."""

    __stability__ = "experimental"

    month: date
    available_on: date
    age_days: float
    observed_rate_bbl_day: float
    predicted_rate_bbl_day: float
    effective_weight: float


@dataclass(frozen=True)
class HistoricalRateAttempt:
    """One attempted start, including any finite result from a failed solver."""

    __stability__ = "experimental"

    method: str
    max_nfev: int
    initial: tuple[float, ...]
    initial_objective_bbl_day2: float | None
    objective_bbl_day2: float | None
    success: bool
    status: int | None
    message: str
    evaluations: int | None
    active_bounds: tuple[tuple[str, str], ...]
    reference_objectives_bbl_day2: tuple[tuple[str, float | None], ...] = ()
    improvement_tolerance_bbl_day2: float | None = None


@dataclass(frozen=True)
class HistoricalRateFit:
    """First converged fit with its applied window and full month audit."""

    __stability__ = "experimental"

    model: Arps
    history_start: date
    cutoff: date
    window_start: date
    window_stop: date
    proposed_start: date | None
    exclusions: tuple[tuple[date, str], ...]
    observations: tuple[HistoricalRateObservation, ...]
    options: RateTimeOptions
    b_bounds: tuple[float, float] | None
    base_weight: str
    half_life_months: float | None
    attempts: tuple[HistoricalRateAttempt, ...]
    objective_bbl_day2: float


@dataclass(frozen=True)
class IntervalRateObservation:
    """Measured and predicted midpoint rates for one retained period."""

    __stability__ = "experimental"
    __python_only__ = True

    period: Period
    available_on: date
    age_days: float
    observed_rate_bbl_day: float
    predicted_rate_bbl_day: float
    effective_weight: float


@dataclass(frozen=True)
class IntervalRateFit:
    """A fitted Arps curve with its declared period audit."""

    __stability__ = "experimental"
    __python_only__ = True

    model: Arps
    history_start: date
    cutoff: date
    exclusions: tuple[tuple[Period, str], ...]
    observations: tuple[IntervalRateObservation, ...]
    options: RateTimeOptions
    b_bounds: tuple[float, float] | None
    base_weight: Literal["uniform", "active_days"]
    attempts: tuple[HistoricalRateAttempt, ...]
    objective_bbl_day2: float


def _month_boundary(value):
    return type(value) is date and value.day == 1


def _window_request(history_start, cutoff, window_start, window_stop, age_window, last_n, rule):
    if not (_month_boundary(history_start) and _month_boundary(cutoff) and history_start < cutoff):
        raise WellkitError("history needs ordered month boundaries", code="invalid_window")
    if age_window is not None:
        age_window = _bounds(age_window, "age_window_days", "invalid_window")
        if (window_start is not None or window_stop is not None
                or age_window[1] > (cutoff - history_start).days):
            raise WellkitError("choose date bounds or an age interval inside the history",
                               code="invalid_window")
    left = history_start if window_start is None else window_start
    right = cutoff if window_stop is None else window_stop
    if not (_month_boundary(left) and _month_boundary(right) and history_start <= left < right <= cutoff):
        raise WellkitError("window needs ordered month boundaries within the history", code="invalid_window")
    if ((rule is not None and (type(rule) is not str or rule != "latest_peak"))
            or (last_n is not None and (type(last_n) is not int or last_n < 1 or rule is not None))):
        raise WellkitError("choose a positive last_n or the latest_peak rule", code="invalid_window")
    return left, right, age_window


def _explicit_weights(weights, eligible, cutoff):
    if weights is None:
        return {month: 1.0 for month in eligible}
    if not isinstance(weights, Mapping):
        raise WellkitError("weights must map observation months to values", code="invalid_weights")
    factors = {}
    for month, value in weights.items():
        if not _month_boundary(month):
            raise WellkitError("weight keys must be month boundaries", code="invalid_weights")
        if month >= cutoff:
            continue
        factor = _number(value, "weight", "invalid_weights")
        if value < 0:
            raise WellkitError("weights must be nonnegative", code="invalid_weights")
        if factor == 0 and value != 0:
            raise WellkitError("positive explicit weight is below floating-point range", code="numeric_range")
        factors[month] = factor
    if factors.keys() != eligible:
        raise WellkitError("weights must match eligible months in the date or age interval",
                           code="invalid_weights")
    return factors


def _select(history, *, left, right, age_window, cutoff, weights, last_n, rule):
    exclusions = {}
    interval, eligible = [], []
    for row in history:
        month = row.observed.month
        if not left <= month < right or (age_window is not None and
                not age_window[0] <= row.calendar_age_days < age_window[1]):
            exclusions[month] = "outside_window"
            continue
        interval.append(month)
        if row.exclusion is None:
            eligible.append(row)
        else:
            exclusions[month] = row.exclusion
    factors = _explicit_weights(weights, {row.observed.month for row in eligible}, cutoff)
    selected = []
    for row in eligible:
        if factors[row.observed.month] > 0:
            selected.append(row)
        else:
            exclusions[row.observed.month] = "zero_weight"
    proposed = None
    start = interval[0] if interval else None
    stop = _next(interval[-1]) if interval else None
    if rule == "latest_peak" and selected:
        peak = max(selected, key=lambda row: (row.observed.active_rate, row.observed.month))
        proposed = start = peak.observed.month
        split = selected.index(peak)
        exclusions.update((row.observed.month, "before_proposed_start") for row in selected[:split])
        selected = selected[split:]
    elif last_n is not None and len(selected) >= last_n:
        exclusions.update((row.observed.month, "before_last_n") for row in selected[:-last_n])
        selected = selected[-last_n:]
        start = selected[0].observed.month
    return selected, factors, start, stop, proposed, tuple(sorted(exclusions.items()))


def _effective_weights(rows, factors, base_weight, half_life):
    last = rows[-1].observed.month
    logs = []
    for item in rows:
        row = item.observed
        base = 1.0
        if base_weight == "exposure":
            base = row.availability
        elif base_weight == "volume":
            base = row.volume
        months_back = 12 * (last.year - row.month.year) + last.month - row.month.month
        decay = 0 if half_life is None else log(2) * months_back / half_life
        logs.append(log(base) + log(factors[row.month]) - decay)
    return _normalize_log_weights(logs)


def _normalize_log_weights(logs):
    offset = max(logs)
    relative = [exp(value - offset) for value in logs]
    norm = len(logs) / fsum(relative)
    effective = [value * norm for value in relative]
    if min(effective) == 0:
        raise WellkitError("positive effective weight is below floating-point range", code="numeric_range")
    return effective


def _starts(primary, alternatives, bounds):
    ordered = (primary, *_iterable(alternatives, "alternatives", code="invalid_options"))
    validated = []
    for start in ordered:
        if (type(start) is not FitStart or type(start.method) is not str
                or start.method not in ("trf", "dogbox")
                or (start.max_nfev is not None and
                    (type(start.max_nfev) is not int or start.max_nfev < 1))):
            raise WellkitError("expected FitStart with a bounded method and positive budget",
                               code="invalid_options")
        if start.initial is not None:
            initial = tuple(_number(value, "initial parameter", "invalid_options") for value in
                            _iterable(start.initial, "initial", code="invalid_options"))
            if len(initial) != len(bounds) or any(
                    not lo <= value <= hi for value, (lo, hi) in zip(initial, bounds, strict=True)):
                raise WellkitError("initial parameters must be in physical order and within bounds",
                                   code="invalid_options")
            start = FitStart(method=start.method, initial=initial, max_nfev=start.max_nfev)
        validated.append(start)
    return validated


def _weighted_loss(np, weights, robust):
    weights = np.asarray(weights)

    def rho(z):
        if robust:
            root = np.sqrt(1 + z)
            inverse = 1 / root
            return np.array([weights * (z / (0.5 * (root + 1))),
                             weights * inverse, -0.5 * weights * inverse**3])
        return np.array([weights * z, np.broadcast_to(weights, z.shape), np.zeros_like(z)])

    return rho


def _physical_cost(cost, rate_scale):
    norm = sqrt(float(cost)) * rate_scale
    result = norm * norm
    return result if isfinite(result) else None


def _decline_for_drop(log_drop, elapsed, b):
    """Nominal decline that gives this log-rate drop over elapsed time."""
    x = b * log_drop
    try:
        factor = expm1(x) / x if x else 1.0
        return (log_drop / elapsed) * factor
    except OverflowError:
        return inf


def _window_seed(times, observed, lower, upper, b, b_bounds):
    if b_bounds is not None:
        b = sum(b_bounds) / 2
    first_age, last_age = float(times[0]), float(times[-1])
    log_rate_limit = log(float(upper[0]))
    log_window_rate = min(log_rate_limit, log(float(max(observed))))
    log_drop = max(0.0, log(float(observed[0])) - log(float(observed[-1])))
    local_decline = _decline_for_drop(log_drop, last_age - first_age, b)
    # Invert the local Arps decline to keep the public history origin.
    denominator = 1 - b * local_decline * first_age if b else 1.0
    decline = local_decline / denominator if denominator > 0 else float(upper[1])
    rate_limited_decline = _decline_for_drop(log_rate_limit - log_window_rate, first_age, b)
    decline = max(float(lower[1]), min(float(upper[1]), decline, rate_limited_decline))
    dt = decline * first_age
    log_q0 = log_window_rate + dt * _log_ratio(b * dt)
    q0 = float(upper[0]) if log_q0 >= log_rate_limit else exp(log_q0)
    return (q0, decline, b) if b_bounds is not None else (q0, decline)


_TOL = 1e-11


def _contacts(names, values, lower, upper):
    for name, x, lo, hi in zip(names, values, lower, upper, strict=True):
        bound, side = (lo, "lower") if x - lo <= hi - x else (hi, "upper")
        if abs(x - bound) <= min(32 * _TOL * max(1, abs(bound)), .01 * (hi - lo)):
            yield name, side


def _profile_grid(np, times, observed, weights, lower, upper, b, robust, scale, loss):
    """Profile the rate on a fixed grid of dimensionless declines and exponents."""
    declines = np.expm1(np.linspace(np.log1p(lower[1]), np.log1p(upper[1]), 17))
    declines[0], declines[-1] = lower[1], upper[1]
    exponents = [b] if b is not None else np.linspace(lower[2], upper[2], 3)
    d, power = np.meshgrid(declines, exponents)
    d, power = d.ravel(), power.ravel()
    age = d[:, None] * times
    drop = np.divide(np.log1p(power[:, None] * age), power[:, None],
                     out=age.copy(), where=power[:, None] != 0)
    shape = np.exp(-drop)
    weighted = shape * weights
    if robust:
        # The soft-L1 derivative in q0 is monotone. Bisect all rows together.
        lo = np.full(len(d), lower[0])
        hi = np.full(len(d), upper[0])
        for _ in range(48):
            q = lo + (hi - lo) / 2
            r = q[:, None] * shape - observed
            increasing = np.sum(weighted * (r / np.hypot(scale, r)), axis=1) > 0
            lo, hi = np.where(increasing, lo, q), np.where(increasing, q, hi)
    else:
        den = np.sum(weighted * shape, axis=1)
        q = np.divide(weighted @ observed, den, out=np.full_like(den, upper[0]), where=den > 0)
    q = np.clip(q, lower[0], upper[0])
    residual = q[:, None] * shape - observed
    costs = np.sum(loss((residual / scale)**2)[0], axis=1)
    i = int(np.argmin(np.where(np.isfinite(costs), costs, np.inf)))
    return np.clip([q[i], d[i]] if b is not None else [q[i], d[i], power[i]], lower, upper)


def _attempt(np, least_squares, start, budget, lower, upper, scaling, seed,
             residuals, loss, loss_scale, objective, references, names):
    initial = seed if start.initial is None else start.initial
    start_values = np.clip(np.asarray(initial) / scaling, lower, upper)
    rate_scale = float(scaling[0])
    initial_cost = None
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            initial_cost = _physical_cost(objective(residuals(start_values)), rate_scale)
            opt = _run(np, least_squares, residuals, start_values, (lower, upper),
                       label="historical monthly rate fit", loss=loss, scale=loss_scale,
                       method=start.method, max_nfev=budget, tolerance=_TOL)
            final_cost = _physical_cost(2.0 * float(opt.cost), rate_scale)
    except (ArithmeticError, WellkitError) as exc:
        return HistoricalRateAttempt(start.method, budget, initial, initial_cost, None, False,
                                     None, str(exc), None, ()), None
    finite = _finite_result(np, opt) and final_cost is not None and initial_cost is not None
    success = bool(opt.success and finite)
    message = str(opt.message) if finite else "initial or final objective or solver result is nonfinite"
    checks, threshold = (), None
    if success:
        costs, margin = references(opt.x)
        threshold = _physical_cost(margin, rate_scale)
        checks = tuple((label, _physical_cost(cost, rate_scale) if cost is not None else None)
                       for label, cost in costs.items())
        if any(cost is not None and 2 * opt.cost - cost > margin for cost in costs.values()):
            success = False
            message = "materially better feasible reference found in checks including the lower-decline bound"
    active = tuple(_contacts(names, opt.x, lower, upper))
    attempt = HistoricalRateAttempt(start.method, budget, initial, initial_cost, final_cost,
                                    success, int(opt.status), message, int(opt.nfev), active, checks, threshold)
    return attempt, opt.x if success else None


def _optimize(ages_days, rates, weights, *, bounds, starts, options, b, b_bounds, feature):
    np, _, least_squares = dependencies(feature)
    ages_days = np.asarray(ages_days)
    rates = np.asarray(rates)
    span = float(ages_days[-1])
    rate_scale = min(float(max(rates)), bounds[0][1])
    scaling = np.asarray([rate_scale, 1 / span] + ([1.0] if b_bounds is not None else []))
    physical_lower, physical_upper = np.asarray(bounds).T
    robust = options.method == "soft_l1"
    loss_scale = options.loss_scale_bbl_day / rate_scale if robust else 1.0
    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        lower = physical_lower / scaling
        upper = physical_upper / scaling
        observed = rates / rate_scale
    squared_scale = loss_scale * loss_scale
    if (not np.all(np.isfinite(upper)) or lower[0] == 0 or np.any(lower >= upper)
            or not np.all(np.isfinite(observed)) or np.any(observed == 0)
            or not isfinite(squared_scale) or squared_scale == 0):
        raise WellkitError("scaled rates, bounds or loss exceed the numerical range", code="numeric_range")
    times = ages_days / span
    names = ("q0_bbl_day", "decline_per_day") + (("b",) if b_bounds is not None else ())
    scaled_seed = np.clip(_window_seed(times, observed, lower, upper, b, b_bounds), lower, upper)
    seed = tuple(map(float, np.clip(scaled_seed * scaling, physical_lower, physical_upper)))
    loss = _weighted_loss(np, weights, robust)

    def residuals(parameters):
        q0, decline = map(float, parameters[:2])
        exponent = b if b_bounds is None else float(parameters[2])
        return np.asarray([_rate_at_scaled_age(q0, exponent, decline * float(t)) for t in times]) - observed

    def objective(residual):
        return float(np.sum(loss((residual / loss_scale)**2)[0]) * squared_scale)

    def references(candidate):
        # Every witness is rescored with the same scalar Arps kernel. Even
        # an unfinished check can supply a feasible point, never a fit.
        with np.errstate(all="ignore"):
            grid = _profile_grid(np, times, observed, weights, lower, upper, b,
                                 robust, loss_scale, loss)
            costs = {}
            for label, point in (("grid", grid), ("candidate_trf", candidate),
                                 ("seed_trf", scaled_seed), ("grid_trf", grid)):
                if label != "grid":
                    try:
                        check = _run(np, least_squares, residuals, point, (lower, upper),
                                     label="reference", loss=loss, scale=loss_scale,
                                     max_nfev=100, tolerance=_TOL)
                    except WellkitError:
                        costs[label] = None
                        continue
                    point = np.clip(check.x, lower, upper)
                value = objective(residuals(point))
                costs[label] = value if isfinite(value) else None
            margin = sqrt(_TOL) * objective(residuals(candidate)) + 10 * _TOL * objective(observed)
            return costs, margin

    attempts = []
    for start in starts:
        attempt, values = _attempt(np, least_squares, start, start.max_nfev or options.max_nfev,
                                   lower, upper, scaling, seed, residuals, loss, loss_scale,
                                   objective, references, names)
        attempts.append(attempt)
        if values is not None:
            model_values = np.clip(values * scaling, physical_lower, physical_upper)
            return tuple(attempts), tuple(map(float, model_values))
    return tuple(attempts), None


def _fit_controls(options, b, b_bounds, primary, alternatives, label):
    options = _options(options)
    if options.ransac is not None:
        raise WellkitError(f"{label} support ordinary and soft_l1", code="invalid_options")
    b, b_bounds = _exponents(b, b_bounds)
    bounds = [options.rate_bounds_bbl_day, options.decline_bounds_per_day]
    if b_bounds is not None:
        bounds.append(b_bounds)
    starts = _starts(primary, alternatives, bounds)
    return options, b, b_bounds, bounds, starts


def _midpoint_rate(model, age):
    return _rate_at_scaled_age(model.q0_bbl_day, model.b, model.decline_per_day * age)


def fit(reports, *, history_start, cutoff, options, b, b_bounds, window_start, window_stop,
        age_window_days, last_n, start_rule, weights, half_life_months, base_weight, primary, alternatives):
    # History preparation depends on production, which imports the public decline module.
    from ..monthly_history import prepare_monthly_windows

    left, right, age_window = _window_request(
        history_start, cutoff, window_start, window_stop, age_window_days, last_n, start_rule)
    options, b, b_bounds, bounds, starts = _fit_controls(
        options, b, b_bounds, primary, alternatives, "historical monthly rates")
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
    required = max(len(bounds) + 1, last_n or 0)
    context = {
        "history_start": history_start.isoformat(), "cutoff": cutoff.isoformat(),
        "window_start": start.isoformat() if start else None,
        "window_stop": stop.isoformat() if stop else None,
        "requested_window_start": left.isoformat(), "requested_window_stop": right.isoformat(),
        "age_window_days": list(age_window) if age_window is not None else None,
        "proposed_start": proposed.isoformat() if proposed else None,
        "exclusions": [[month.isoformat(), why] for month, why in exclusions],
        "required": required, "retained": len(rows),
    }
    if len(rows) < required:
        raise WellkitError(f"fit needs {required} eligible observations, got {len(rows)}",
                           code="insufficient_data", context=context)
    effective = _effective_weights(rows, factors, base_weight, half_life_months)
    attempts, values = _optimize(
        [row.calendar_age_days for row in rows], [row.observed.active_rate for row in rows], effective,
        bounds=bounds, starts=starts, options=options, b=b, b_bounds=b_bounds,
        feature="historical monthly rate fitting",
    )
    if values is None:
        context["attempts"] = [asdict(attempt) for attempt in attempts]
        context["effective_weights"] = [[row.observed.month.isoformat(), weight]
                                        for row, weight in zip(rows, effective, strict=True)]
        raise WellkitError("no historical rate attempt passed convergence and feasible reference checks",
                           code="fit_failed", context=context)
    exponent = b if b_bounds is None else values[2]
    model = Arps(history_start, *values[:2], exponent)
    observations = tuple(HistoricalRateObservation(
        row.observed.month, row.observed.available_on, row.calendar_age_days, row.observed.active_rate,
        _midpoint_rate(model, row.calendar_age_days),
        weight,
    ) for row, weight in zip(rows, effective, strict=True))
    return HistoricalRateFit(model, history_start, cutoff, start, stop, proposed, exclusions,
                             observations, options, b_bounds, base_weight, half_life_months,
                             attempts, attempts[-1].objective_bbl_day2)


def _fit_intervals(reports, *, periods, history_start, cutoff, options, base_weight, b, b_bounds,
                   primary, alternatives):
    from ..production_clock import prepare_interval_history

    options, b, b_bounds, bounds, starts = _fit_controls(
        options, b, b_bounds, primary, alternatives, "historical interval rates")
    if type(base_weight) is not str or base_weight not in ("uniform", "active_days"):
        raise WellkitError("base weight must be uniform or active_days", code="invalid_weights")
    history = prepare_interval_history(reports, periods=periods, start=history_start, cutoff=cutoff)
    rows, exclusions = [], []
    for row in history:
        reason = row.exclusion
        if reason is None:
            rows.append(row)
        else:
            exclusions.append((row.period, reason))
    required = len(bounds) + 1
    context = {
        "history_start": history_start.isoformat(), "cutoff": cutoff.isoformat(),
        "exclusions": [[p.start.isoformat(), p.stop.isoformat(), reason] for p, reason in exclusions],
        "required": required, "retained": len(rows),
    }
    if len(rows) < required:
        raise WellkitError(f"fit needs {required} eligible observations, got {len(rows)}",
                           code="insufficient_data", context=context)
    effective = (_normalize_log_weights([log(row.active_days) for row in rows])
                 if base_weight == "active_days" else [1.0] * len(rows))
    attempts, values = _optimize(
        [row.calendar_age_days for row in rows], [row.active_rate for row in rows], effective,
        bounds=bounds, starts=starts, options=options, b=b, b_bounds=b_bounds,
        feature="historical interval rate fitting",
    )
    if values is None:
        context["attempts"] = [asdict(attempt) for attempt in attempts]
        context["effective_weights"] = [
            [row.period.start.isoformat(), row.period.stop.isoformat(), weight]
            for row, weight in zip(rows, effective, strict=True)
        ]
        raise WellkitError("no historical rate attempt passed convergence and feasible reference checks",
                           code="fit_failed", context=context)
    exponent = b if b_bounds is None else values[2]
    model = Arps(history_start, values[0], values[1], exponent)
    observations = tuple(IntervalRateObservation(
        row.period, row.available_on, row.calendar_age_days, row.active_rate,
        _midpoint_rate(model, row.calendar_age_days), weight,
    ) for row, weight in zip(rows, effective, strict=True))
    return IntervalRateFit(model, history_start, cutoff, tuple(exclusions), observations, options,
                           b_bounds, base_weight, attempts, attempts[-1].objective_bbl_day2)
