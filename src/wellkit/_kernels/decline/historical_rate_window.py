"""Measured, release-isolated monthly rates and bounded Arps fits."""

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import date
from math import exp, expm1, fsum, inf, isfinite, log, sqrt
from sys import float_info
from typing import Literal

from ..._errors import WellkitError
from ..._validation import _iterable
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
    offset = max(logs)
    relative = [exp(value - offset) for value in logs]
    norm = len(rows) / fsum(relative)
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
        return np.array([weights * z, weights, np.zeros_like(z)])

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


def _attempt(np, least_squares, start, budget, lower, upper, scaling, seed,
             residuals, loss, loss_scale, objective, improved_by_lower_decline, names):
    initial = seed if start.initial is None else start.initial
    start_values = np.clip(np.asarray(initial) / scaling, lower, upper)
    rate_scale = float(scaling[0])
    initial_cost = None
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            initial_cost = _physical_cost(objective(residuals(start_values)), rate_scale)
            opt = _run(np, least_squares, residuals, start_values, (lower, upper),
                       label="historical monthly rate fit", loss=loss, scale=loss_scale,
                       method=start.method, max_nfev=budget, tolerance=1e-11)
            final_cost = _physical_cost(2.0 * float(opt.cost), rate_scale)
    except (ArithmeticError, WellkitError) as exc:
        return HistoricalRateAttempt(start.method, budget, initial, initial_cost, None, False,
                                     None, str(exc), None, ()), None
    finite = _finite_result(np, opt) and final_cost is not None and initial_cost is not None
    success = bool(opt.success and finite)
    message = str(opt.message) if finite else "initial or final objective or solver result is nonfinite"
    if success and improved_by_lower_decline(opt):
        success = False
        message = "non-stationary all-underprediction stop: feasible lower-decline point improves objective"
    active = tuple((name, "lower" if flag < 0 else "upper")
                   for name, flag in zip(names, opt.active_mask, strict=True) if flag)
    attempt = HistoricalRateAttempt(start.method, budget, initial, initial_cost, final_cost,
                                    success, int(opt.status), message, int(opt.nfev), active)
    return attempt, opt.x if success else None


def _optimize(rows, weights, *, bounds, starts, options, b, b_bounds):
    np, _, least_squares = dependencies("historical monthly rate fitting")
    ages_days = np.asarray([row.calendar_age_days for row in rows])
    rates = np.asarray([row.observed.active_rate for row in rows])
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

    rounding = 64 * float_info.epsilon

    def residual_roundoff(residual, decline, exponent):
        # The largest scaled time is one. Roundoff in the attenuation
        # exponent propagates proportionally to the predicted rate.
        log_drop = decline * _log_ratio(exponent * decline)
        return rounding * observed + (rounding + rounding * log_drop) * np.abs(observed + residual)

    def improved_by_lower_decline(opt):
        if opt.x[1] <= lower[1] or not np.all(opt.fun < 0):
            return False
        log_q0 = log(float(opt.x[0]))
        exponent = b if b_bounds is None else float(opt.x[2])
        # Decrease D only up to the first observation contact or the bound.
        first_contact = max(_decline_for_drop(max(0.0, log_q0 - log(float(rate))),
                                              float(age), exponent)
                            for age, rate in zip(times, observed, strict=True))
        decline = max(float(lower[1]), first_contact)
        if decline >= opt.x[1]:
            return False
        witness = opt.x.copy()
        witness[1] = decline
        trial = residuals(witness)
        with np.errstate(over="ignore", invalid="ignore"):
            candidate_min = np.maximum(-opt.fun - residual_roundoff(opt.fun, float(opt.x[1]), exponent), 0)
            trial_max = np.abs(trial) + residual_roundoff(trial, decline, exponent)
            candidate_cost = objective(candidate_min)
            return candidate_cost - objective(trial_max) > rounding * candidate_cost

    attempts = []
    for start in starts:
        attempt, values = _attempt(np, least_squares, start, start.max_nfev or options.max_nfev,
                                   lower, upper, scaling, seed, residuals, loss, loss_scale,
                                   objective, improved_by_lower_decline, names)
        attempts.append(attempt)
        if values is not None:
            model_values = np.clip(values * scaling, physical_lower, physical_upper)
            return tuple(attempts), tuple(map(float, model_values))
    return tuple(attempts), None


def fit(reports, *, history_start, cutoff, options, b, b_bounds, window_start, window_stop,
        age_window_days, last_n, start_rule, weights, half_life_months, base_weight, primary, alternatives):
    # History preparation depends on production, which imports the public decline module.
    from ..monthly_history import prepare_monthly_windows

    left, right, age_window = _window_request(
        history_start, cutoff, window_start, window_stop, age_window_days, last_n, start_rule)
    options = _options(options)
    if options.ransac is not None:
        raise WellkitError("historical monthly rates support ordinary and soft_l1", code="invalid_options")
    b, b_bounds = _exponents(b, b_bounds)
    bounds = [options.rate_bounds_bbl_day, options.decline_bounds_per_day]
    if b_bounds is not None:
        bounds.append(b_bounds)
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
    attempts, values = _optimize(rows, effective, bounds=bounds, starts=starts,
                                 options=options, b=b, b_bounds=b_bounds)
    if values is None:
        context["attempts"] = [asdict(attempt) for attempt in attempts]
        context["effective_weights"] = [[row.observed.month.isoformat(), weight]
                                        for row, weight in zip(rows, effective, strict=True)]
        raise WellkitError("no requested historical rate fit converged", code="fit_failed", context=context)
    exponent = b if b_bounds is None else values[2]
    model = Arps(history_start, *values[:2], exponent)
    observations = tuple(HistoricalRateObservation(
        row.observed.month, row.observed.available_on, row.calendar_age_days, row.observed.active_rate,
        _rate_at_scaled_age(model.q0_bbl_day, model.b, model.decline_per_day * row.calendar_age_days),
        weight,
    ) for row, weight in zip(rows, effective, strict=True))
    return HistoricalRateFit(model, history_start, cutoff, start, stop, proposed, exclusions,
                             observations, options, b_bounds, base_weight, half_life_months,
                             attempts, attempts[-1].objective_bbl_day2)
