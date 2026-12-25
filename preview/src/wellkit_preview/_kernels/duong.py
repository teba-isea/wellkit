"""Bounded Duong fits on measured monthly active rates, and what they share with Wellkit's fits."""

from collections.abc import Mapping
from dataclasses import asdict, dataclass, replace
from datetime import date
from math import exp, fsum, hypot, isfinite, log, sqrt
from numbers import Real
from typing import Literal

from wellkit import WellkitError
from wellkit.decline import Duong, HistoricalRateAttempt, HistoricalRateObservation
from wellkit.production_clock import prepare_monthly_history

from .._errors import _naming
from .._validation import _iterable, why_excluded


def dependencies(label):
    try:
        import numpy as np
        import scipy
        from scipy.optimize import least_squares
    except ImportError as exc:
        raise WellkitError(
            f"{label} requires NumPy and SciPy. Reinstall Wellkit with its dependencies.",
            code="missing_dependency",
        ) from exc
    return np, scipy, least_squares


def _run(np, least_squares, residuals, x0, bounds, *, label, loss, scale, max_nfev,
         tolerance, method="trf"):
    try:
        return least_squares(
            residuals, x0, bounds=bounds, method=method, jac="2-point", x_scale=None,
            ftol=tolerance, xtol=tolerance, gtol=tolerance, max_nfev=max_nfev,
            loss=loss, f_scale=scale,
        )
    except WellkitError:
        raise
    except (ValueError, ArithmeticError, np.linalg.LinAlgError) as exc:
        raise WellkitError(f"{label} failed: {exc}", code="fit_failed") from exc


def _finite_result(np, opt):
    return (np.all(np.isfinite(opt.x)) and np.all(np.isfinite(opt.fun))
            and np.isfinite(opt.cost) and np.isfinite(opt.optimality))


def solve(np, least_squares, residuals, x0, bounds, *, label, loss, scale, max_nfev,
          tolerance=1e-8):
    opt = _run(np, least_squares, residuals, x0, bounds, label=label, loss=loss, scale=scale,
               max_nfev=max_nfev, tolerance=tolerance)
    if not opt.success or not _finite_result(np, opt):
        raise WellkitError(f"{label} failed (status {opt.status}): {opt.message}", code="fit_failed")
    return opt


def _next(month: date) -> date:
    if month.year == date.max.year and month.month == 12:
        raise WellkitError("month has no representable exclusive end", code="calendar_domain")
    return date(month.year + (month.month == 12), month.month % 12 + 1, 1)


def _finite_number(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, Real):
        return False
    try:
        return isfinite(value)
    except OverflowError:
        return False


def _got(value):
    # repr() of a huge int raises; describe it by size instead.
    if type(value) is int and value.bit_length() > 128:
        return f"a {value.bit_length()}-bit integer"
    if type(value) is str:
        return repr(value) if len(value) <= 40 else f"{value[:40]!r}..."
    return repr(value) if type(value) in (int, float, type(None)) else type(value).__name__


def _number(value, name, code):
    if not _finite_number(value):
        raise WellkitError(f"{name} must be a finite real number, got {_got(value)}",
                           code=code, field=name)
    return float(value)


def _bounds(values, name, code):
    if not isinstance(values, (list, tuple)) or len(values) != 2:
        raise WellkitError(f"{name} must be a pair of bounds", code=code, field=name)
    lo, hi = (_number(value, name, code) for value in values)
    if not 0 <= lo < hi:
        raise WellkitError(f"{name} must have nonnegative increasing bounds, got ({lo!r}, {hi!r})",
                           code=code, field=name)
    return lo, hi


def _weights(weights, dates):
    """One weight per selected date, in date order. Nothing is filled in."""
    code = "invalid_weights"
    given = {}
    try:
        items = _iterable(weights, "weights", code=code)
    except WellkitError as error:
        error.field = "weights"
        raise
    for index, pair in enumerate(items):
        field = f"weights[{index}]"
        if type(pair) not in (tuple, list) or len(pair) != 2 or type(pair[0]) is not date:
            raise WellkitError(f"{field} must be a (datetime.date, weight) pair", code=code,
                               field=field)
        at, value = pair
        with _naming(at, "date"):
            weight = _number(value, field, code)
            if weight < 0:
                raise WellkitError(f"{field} must be 0 or more (dimensionless), got {weight!r}",
                                   code=code, field=field)
        if at in given:
            raise WellkitError(f"{field} repeats the date {at}", code=code, field=field)
        given[at] = weight
    missing = sorted(set(dates) - given.keys())
    unused = sorted(given.keys() - set(dates))
    if missing or unused:
        detail = (f"no weight for {missing[0]}" if missing
                  else f"{unused[0]} is not a selected observation date")
        raise WellkitError(f"weights need exactly one pair per selected observation: {detail}",
                           code=code, field="weights")
    return tuple(given[at] for at in dates)


def _why_too_few(exclusions, reports, limit):
    """How many observations a fit left out, why, and which of them a later ``as_of`` would bring back.

    ``exclusions`` are (month or period, reason) pairs, and ``reports`` a sequence.
    """
    absent = {getattr(row, "start", row) for row, reason in exclusions if reason == "missing_report"}
    late = {getattr(report, "month", None) or report.start for report in reports if report.available_on > limit}
    text = why_excluded(exclusions)
    if found := len(absent & late):
        text += f". {found} of them {'has a report' if found == 1 else 'have reports'} released after {limit}: " \
                "as_of sets the last release date to use"
    return text


def _log_rate(curve, age):
    """ln of the Duong rate at an age. A copy of the private method of ``wellkit.decline.Duong``."""
    ratio, change = curve._change(age)
    return log(curve.q_anchor_bbl_day) - curve.m * ratio + change


@dataclass(frozen=True, kw_only=True)
class FitStart:
    """One bounded solver, optional physical start, and evaluation budget."""

    __stability__ = "experimental"

    method: Literal["trf", "dogbox"] = "trf"
    initial: tuple[float, ...] | None = None
    max_nfev: int | None = None


def _month_boundary(value):
    return type(value) is date and value.day == 1


def _window_request(history_start, cutoff, window_start, window_stop, age_window, last_n):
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
    if last_n is not None and (type(last_n) is not int or last_n < 1):
        raise WellkitError("last_n must be a positive integer", code="invalid_window")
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
        with _naming(month):
            factor = _number(value, "weight", "invalid_weights")
            if value < 0:
                raise WellkitError("weights must be nonnegative", code="invalid_weights")
            if factor == 0 and value != 0:
                raise WellkitError("positive explicit weight is below floating-point range", code="numeric_range")
        factors[month] = factor
    if factors.keys() != eligible:
        detail = (f"no weight for {min(missing)}" if (missing := eligible - factors.keys())
                  else f"{min(factors.keys() - eligible)} is not eligible")
        raise WellkitError(f"weights must match eligible months in the date or age interval: {detail}",
                           code="invalid_weights")
    return factors


def _select(history, *, left, right, age_window, cutoff, weights, last_n):
    exclusions = {}
    interval, eligible = [], []
    for row in history:
        month = row.month
        if not left <= month < right or (age_window is not None and
                not age_window[0] <= row.calendar_age_days < age_window[1]):
            exclusions[month] = "outside_window"
            continue
        interval.append(month)
        if row.exclusion is None:
            eligible.append(row)
        else:
            exclusions[month] = row.exclusion
    factors = _explicit_weights(weights, {row.month for row in eligible}, cutoff)
    selected = []
    for row in eligible:
        if factors[row.month] > 0:
            selected.append(row)
        else:
            exclusions[row.month] = "zero_weight"
    start = interval[0] if interval else None
    stop = _next(interval[-1]) if interval else None
    if last_n is not None and len(selected) >= last_n:
        exclusions.update((row.month, "before_last_n") for row in selected[:-last_n])
        selected = selected[-last_n:]
        start = selected[0].month
    return selected, factors, start, stop, tuple(sorted(exclusions.items()))


def _effective_weights(rows, factors, base_weight, half_life):
    last = rows[-1].month
    logs = []
    for row in rows:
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


_TOL = 1e-11


def _contacts(names, values, lower, upper):
    for name, x, lo, hi in zip(names, values, lower, upper, strict=True):
        bound, side = (lo, "lower") if x - lo <= hi - x else (hi, "upper")
        if abs(x - bound) <= min(32 * _TOL * max(1, abs(bound)), .01 * (hi - lo)):
            yield name, side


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


@dataclass(frozen=True, kw_only=True)
class DuongRateOptions:
    """Physical bounds and same-rate loss for a declared origin and anchor."""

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

    model: Duong
    history_start: date
    cutoff: date
    window_start: date
    window_stop: date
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
        log_shapes.append([_log_rate(unit, age) for age in ages])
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
        return np.asarray([model.rate_at_age(age) for age in ages]) - observed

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
        age_window_days=None, last_n=None, weights=None, half_life_months=None,
        base_weight="uniform", primary=FitStart(), alternatives=(), as_of=None) -> DuongRateFit:
    """Fit anchored Duong rates to a release-isolated monthly window."""
    left, right, age_window = _window_request(
        history_start, cutoff, window_start, window_stop, age_window_days, last_n)
    options = _options(options)
    bounds = (options.rate_bounds_bbl_day, options.a_bounds, options.m_bounds)
    starts = _starts(primary, alternatives, bounds)
    if type(base_weight) is not str or base_weight not in ("uniform", "volume", "exposure"):
        raise WellkitError("unknown base weight", code="invalid_weights")
    if half_life_months is not None:
        half_life_months = _number(half_life_months, "half_life_months", "invalid_weights")
        if half_life_months <= 0:
            raise WellkitError("half_life_months must be positive", code="invalid_weights")
    reports = tuple(_iterable(reports, "reports", code="invalid_history"))
    history = prepare_monthly_history(reports, start=history_start, cutoff=cutoff, as_of=as_of)
    rows, factors, start, stop, exclusions = _select(
        history, left=left, right=right, age_window=age_window, cutoff=cutoff,
        weights=weights, last_n=last_n)
    required = max(4, last_n or 0)
    context = {
        "history_start": history_start.isoformat(), "cutoff": cutoff.isoformat(),
        "window_start": start.isoformat() if start else None,
        "window_stop": stop.isoformat() if stop else None,
        "requested_window_start": left.isoformat(), "requested_window_stop": right.isoformat(),
        "age_window_days": list(age_window) if age_window is not None else None,
        "exclusions": [[month.isoformat(), reason] for month, reason in exclusions],
        "required": required, "retained": len(rows),
    }
    ages = tuple(row.calendar_age_days + (history_start - options.origin).days for row in rows)
    if any(age <= 0 for age in ages):
        raise WellkitError("retained midpoints must follow the Duong origin", code="invalid_origin",
                           context={**context, "origin": options.origin.isoformat()})
    if len(rows) < required:
        raise WellkitError(f"fit needs {required} eligible observations, got {len(rows)}"
                           + _why_too_few(exclusions, reports, as_of or cutoff),
                           code="insufficient_data", context=context)
    rates = tuple(row.active_rate for row in rows)
    if not all(map(isfinite, rates)):
        raise WellkitError("retained rate exceeds numerical range", code="numeric_range")
    if min(rates) <= 0:
        raise WellkitError("retained rates must be positive", code="nonpositive_rate")
    effective = _effective_weights(rows, factors, base_weight, half_life_months)
    attempts, model = _optimize(ages, rates, effective, options, bounds, starts)
    if model is None:
        context["attempts"] = [asdict(attempt) for attempt in attempts]
        context["effective_weights"] = [[row.month.isoformat(), weight]
                                        for row, weight in zip(rows, effective, strict=True)]
        raise WellkitError("no Duong rate attempt passed convergence and feasible reference checks",
                           code="fit_failed", context=context)
    observations = tuple(
        HistoricalRateObservation(row.month, row.available_on, row.calendar_age_days,
                                  rate, model.rate_at_age(age), weight)
        for row, age, rate, weight in zip(rows, ages, rates, effective, strict=True)
    )
    residuals = tuple(o.predicted_rate_bbl_day - o.observed_rate_bbl_day for o in observations)
    return DuongRateFit(model, history_start, cutoff, start, stop, exclusions, observations,
                        options, base_weight, half_life_months, attempts,
                        attempts[-1].objective_bbl_day2, *_rate_errors(residuals, effective))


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


def _eligible_months(reports, history_start, cutoff, start, stop, as_of):
    return [row.month for row in prepare_monthly_history(
                reports, start=history_start, cutoff=cutoff, as_of=as_of)
            if start <= row.month < stop and row.exclusion is None]


def fit_duong(reports, *, history_start, cutoff, options, start, stop, weights, as_of=None):
    left, right = _window(history_start, cutoff, start, stop, months=True)
    reports = tuple(_iterable(reports, "reports", code="invalid_iterable"))
    factors = None
    if weights is not None:
        factors = _paired(weights, _eligible_months(reports, history_start, cutoff, left, right, as_of))
    fitted = fit(
        reports, history_start=history_start, cutoff=cutoff, options=options, window_start=left,
        window_stop=right, weights=factors, as_of=as_of)
    if factors is None:
        return fitted
    scale = _scale(factors, [o.month for o in fitted.observations])
    return replace(
        fitted,
        observations=tuple(replace(o, effective_weight=factors[o.month]) for o in fitted.observations),
        attempts=_scaled_attempts(fitted.attempts, scale),
        objective_bbl_day2=fitted.objective_bbl_day2 * scale)
