"""Bounded instantaneous Arps fitting and explicit economic-rate scenarios."""

from dataclasses import dataclass, replace
from datetime import date
from math import exp, expm1, isfinite, log, log1p, sqrt

from ..._errors import WellkitError, _naming
from ..._validation import _iterable
from ._identification import (LEVEL, LOSS_FLOOR, FreeBEvidence, b_identified, on_bound,
                              profile_interval)
from ._least_squares import dependencies, solve
from .arps_general import Arps, _rate_at_scaled_age
from .arps_monthly import _finite_number


SOFT_FREE_B_REPLACEMENT = "a declared b, or method='ordinary' with b_bounds"
RANSAC_REPLACEMENT = "method='soft_l1' with a declared b"


@dataclass(frozen=True, kw_only=True)
class RansacControls:
    seed: int
    threshold_bbl_day: float
    trials: int


@dataclass(frozen=True, kw_only=True)
class RateTimeOptions:
    """Bounds and estimator for least squares on rates.

    ``"ordinary"`` is stable, and so is ``"soft_l1"`` for a declared b. ``"ransac"`` and
    ``"soft_l1"`` with a free b are experimental and deprecated: the next minor release removes them.
    """

    rate_bounds_bbl_day: tuple[float, float]
    decline_bounds_per_day: tuple[float, float]
    method: str = "ordinary"
    loss_scale_bbl_day: float | None = None
    ransac: RansacControls | None = None
    max_nfev: int = 500


@dataclass(frozen=True)
class WindowedRateTimeFit:
    model: Arps
    stop: date
    b_bounds: tuple[float, float] | None
    options: RateTimeOptions
    selected_indices: tuple[int, ...]
    fit_indices: tuple[int, ...]
    consensus_indices: tuple[int, ...] | None
    predicted_rates_bbl_day: tuple[float, ...]
    residuals_bbl_day: tuple[float, ...]
    rmse_bbl_day: float
    r_squared: float
    solver_status: int
    nfev: int
    active_bounds: tuple[tuple[str, str], ...]
    trials_attempted: int
    hypotheses_solved: int


@dataclass(frozen=True)
class RateTimeResidualFit:
    """Result of ``fit_rate_time`` with RateTimeOptions.

    ``model`` is None unless ``status`` is ``"solved"`` (fixed b) or ``"converged"``
    (free b). ``selected_indices`` are positions in ``points`` inside the window;
    predictions, residuals and weights follow that order. With free b, ``free_b``
    holds the candidate parameters and the interval of b.
    """

    status: str
    model: Arps | None
    objective: str
    loss: float
    active_constraints: tuple[str, ...]
    diagnostics: tuple[str, ...]
    start: date | None
    stop: date | None
    b_bounds: tuple[float, float] | None
    options: RateTimeOptions
    weights: tuple[float, ...] | None
    selected_indices: tuple[int, ...]
    fit_indices: tuple[int, ...]
    consensus_indices: tuple[int, ...] | None
    predicted_rates_bbl_day: tuple[float, ...]
    residuals_bbl_day: tuple[float, ...]
    rmse_bbl_day: float
    r_squared: float
    solver_status: int
    nfev: int
    trials_attempted: int
    hypotheses_solved: int
    free_b: FreeBEvidence | None


@dataclass(frozen=True)
class EURScenario:
    b: float
    fit: WindowedRateTimeFit | None
    remaining_days: float | None
    remaining_bbl: float | None
    eur_bbl: float | None
    error_code: str | None
    error_message: str | None


@dataclass(frozen=True)
class EURSensitivity:
    as_of: date
    historical_bbl: float
    minimum_rate_bbl_day: float
    scenarios: tuple[EURScenario, ...]
    eur_min_bbl: float | None
    eur_max_bbl: float | None


def validate_window(start, stop):
    for name, value in (("start", start), ("stop", stop)):
        if type(value) is not date:
            raise WellkitError(f"{name} must be a datetime.date without time",
                               code="invalid_window", field=name)
    if start >= stop:
        raise WellkitError(f"start ({start}) must be before stop ({stop})",
                           code="invalid_window", field="stop")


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


def _options(options):
    code = "invalid_options"
    if type(options) is not RateTimeOptions:
        raise WellkitError("options must be RateTimeOptions", code=code, field="options")
    rates = _bounds(options.rate_bounds_bbl_day, "options.rate_bounds_bbl_day", code)
    declines = _bounds(options.decline_bounds_per_day, "options.decline_bounds_per_day", code)
    if rates[0] == 0:
        raise WellkitError("the lower rate_bounds_bbl_day must be above 0 bbl/day, got 0",
                           code=code, field="options.rate_bounds_bbl_day")
    if type(options.max_nfev) is not int or options.max_nfev <= 0:
        raise WellkitError(f"max_nfev must be a positive integer, got {_got(options.max_nfev)}",
                           code=code, field="options.max_nfev")
    if type(options.method) is not str or options.method not in ("ordinary", "soft_l1", "ransac"):
        raise WellkitError("method must be 'ordinary', 'soft_l1' or 'ransac', got "
                           f"{_got(options.method)}", code=code, field="options.method")
    scale, ransac = options.loss_scale_bbl_day, options.ransac
    if (scale is not None) != (options.method == "soft_l1"):
        raise WellkitError("only soft_l1 takes a loss scale, and requires one: got method "
                           f"{options.method!r} with loss_scale_bbl_day {_got(scale)}",
                           code=code, field="options.loss_scale_bbl_day")
    if (ransac is not None) != (options.method == "ransac"):
        raise WellkitError("only ransac takes RansacControls, and requires them: got method "
                           f"{options.method!r} with ransac {type(ransac).__name__}",
                           code=code, field="options.ransac")
    if scale is not None:
        scale = _number(scale, "options.loss_scale_bbl_day", code)
        if scale <= 0:
            raise WellkitError(f"loss_scale_bbl_day must be above 0 bbl/day, got {scale!r}",
                                code=code, field="options.loss_scale_bbl_day")
    if ransac is not None:
        if type(ransac) is not RansacControls:
            raise WellkitError(f"ransac must be RansacControls, got {type(ransac).__name__}",
                               code=code, field="options.ransac")
        for name, value, floor in (("seed", ransac.seed, 0), ("trials", ransac.trials, 1)):
            if type(value) is not int or value < floor:
                raise WellkitError(f"RANSAC {name} must be an integer of at least {floor}, "
                                   f"got {_got(value)}", code=code, field=f"options.ransac.{name}")
        threshold = _number(ransac.threshold_bbl_day, "options.ransac.threshold_bbl_day", code)
        if threshold <= 0:
            raise WellkitError(f"RANSAC threshold_bbl_day must be above 0 bbl/day, got {threshold!r}",
                               code=code, field="options.ransac.threshold_bbl_day")
        ransac = replace(ransac, threshold_bbl_day=threshold)
    return replace(options, rate_bounds_bbl_day=rates, decline_bounds_per_day=declines,
                   loss_scale_bbl_day=scale, ransac=ransac)


def _exponents(b, b_bounds):
    if (b is None) == (b_bounds is None):
        bounds = (f"({', '.join(map(_got, b_bounds))})" if type(b_bounds) in (tuple, list)
                  else _got(b_bounds))
        raise WellkitError(f"supply exactly one of b or b_bounds, got b={_got(b)} and "
                           f"b_bounds={bounds}", code="invalid_b", field="b")
    if b_bounds is not None:
        b_bounds = _bounds(b_bounds, "b_bounds", "invalid_b")
    else:
        b = _number(b, "b", "invalid_b")
    if (b_bounds[1] > 1 if b_bounds is not None else not 0 <= b <= 1):
        raise WellkitError(f"Arps b must be in [0, 1], got {b if b_bounds is None else b_bounds!r}",
                           code="invalid_b", field="b" if b_bounds is None else "b_bounds")
    return b, b_bounds


def _observations(rows):
    indices, dates, rates = [], [], []
    for index, at, value in rows:
        rate = _number(value, f"points[{index}].rate_bbl_day", "invalid_observation")
        if rate < 0 or (dates and at <= dates[-1]):
            raise WellkitError("selected rates must be 0 bbl/day or more with strictly increasing "
                               f"dates, got {rate!r} bbl/day on {at} at points[{index}]",
                               code="invalid_observation", field=f"points[{index}]")
        indices.append(index)
        dates.append(at)
        rates.append(rate)
    return tuple(indices), dates, rates


def _consensus(np, n, parameters, solve_subset, residuals, controls, rate_scale):
    rng = np.random.Generator(np.random.PCG64(controls.seed))
    minimum = max(n // 2 + 1, parameters + 1)
    threshold = controls.threshold_bbl_day / rate_scale
    best_indices, best_rank, solved = None, None, 0
    for _ in range(controls.trials):
        sample = np.sort(rng.choice(n, parameters, replace=False))
        try:
            trial = solve_subset(sample)
        except WellkitError as error:
            if error.code not in ("fit_failed", "non_declining_fit"):
                raise
            continue
        solved += 1
        errors = residuals(trial.x)
        agreement = np.flatnonzero(np.abs(errors) <= threshold)
        if len(agreement) >= minimum:
            rank = (-len(agreement), float(np.linalg.norm(errors[agreement])))
            if best_rank is None or rank < best_rank:
                best_rank, best_indices = rank, agreement
    if solved == 0:
        raise WellkitError("no RANSAC hypothesis converged to a positive decline", code="fit_failed")
    if best_indices is None:
        raise WellkitError("RANSAC found no adequate consensus", code="no_consensus")
    opt = solve_subset(best_indices)
    return opt, best_indices, solved, threshold, minimum


def _initial_rate_time(times, rates, b_bounds):
    initial = [float(max(rates)), 1.0]
    if rates[0] > rates[-1] > 0:
        initial[1] = (log(rates[0]) - log(rates[-1])) / (times[-1] - times[0])
    if b_bounds is not None:
        initial.append(sum(b_bounds) / 2)
    return initial


def _weighted_soft_l1(np, weights):
    """SciPy rho for sum(w * soft_l1); scaling the residual instead would move the loss scale."""
    def rho(z):
        root = np.sqrt(1 + z)
        return np.array([weights * (2 * z / (root + 1)), weights / root, -0.5 * weights / root**3])
    return rho


def _fit(data, *, start, stop, b, b_bounds, options, weights=None, extra=None):
    indices, dates, rates = data
    if weights is not None:
        # A zero weight removes the observation from the fit; it is still predicted.
        kept = [i for i, weight in enumerate(weights) if weight > 0]
        every = indices, dates, rates
        indices, dates, rates = ([column[i] for i in kept] for column in every)
        indices = tuple(indices)
    parameters = 2 if b_bounds is None else 3
    if len(rates) <= parameters:
        raise WellkitError(f"fit needs more than {parameters} observations in [start, stop), "
                           f"got {len(rates)}", code="insufficient_data", field="points")
    if all(left <= right for left, right in zip(rates, rates[1:])):
        raise WellkitError("the rates in [start, stop) are flat or nondecreasing",
                           code="non_declining_fit", field="points")
    np, _, least_squares = dependencies("windowed rate-time fitting")
    span = (dates[-1] - start).days
    rate_scale = min(max(rates), options.rate_bounds_bbl_day[1])
    ages = np.asarray([(at - start).days / span for at in dates])
    observed = np.asarray(rates)
    bounds = [tuple(rate / rate_scale for rate in options.rate_bounds_bbl_day),
              tuple(decline * span for decline in options.decline_bounds_per_day)]
    names = ["q0_bbl_day", "decline_per_day"]
    if b_bounds is not None:
        bounds.append(b_bounds)
        names.append("b")
    lower, upper = np.asarray(bounds).T
    if not np.all(np.isfinite(upper)) or lower[0] == 0 or np.any(lower >= upper):
        raise WellkitError("scaled bounds are outside the numerical range", code="numeric_range")

    def predict(values, times):
        q0, decline = map(float, values[:2])
        exponent = b if b_bounds is None else float(values[2])
        return np.asarray([_rate_at_scaled_age(q0, exponent, decline * float(t))
                           for t in times])

    relative, weighting = None, None
    if weights is not None:
        relative = np.asarray([weights[i] for i in kept], dtype=float)
        relative = relative / relative.max()
        if np.any(relative == 0):
            raise WellkitError("weights differ by more than the numerical range allows",
                               code="numeric_range", field="weights")
        weighting = np.sqrt(relative)

    loss = "soft_l1" if options.method == "soft_l1" else "linear"
    scale = options.loss_scale_bbl_day / rate_scale if loss == "soft_l1" else 1.0
    if scale <= 0 or not isfinite(scale):
        raise WellkitError("scaled loss scale is outside the numerical range", code="numeric_range")

    def run(subset, initial, box):
        times, selected = ages[subset], y[subset]
        rho, factor = loss, 1.0
        if weighting is not None:
            if loss == "soft_l1":
                rho = _weighted_soft_l1(np, relative[subset])
            else:
                factor = weighting[subset]
        return solve(np, least_squares, lambda values: factor * (predict(values, times) - selected),
                     np.clip(initial, *box), box, label="rate-time fit",
                     loss=rho, scale=scale, max_nfev=options.max_nfev, tolerance=1e-11)

    def solve_subset(subset):
        # The seed uses the selected rates only, including for each RANSAC hypothesis.
        initial = _initial_rate_time(ages[subset], y[subset], b_bounds)
        opt = run(subset, initial, (lower, upper))
        # A free-b fit reported as a RateTimeResidualFit also searches from both ends of b.
        if extra is not None and b_bounds is not None and options.ransac is None:
            for share in (0.1, 0.9):
                initial[2] = b_bounds[0] + share * (b_bounds[1] - b_bounds[0])
                try:
                    other = run(subset, initial, (lower, upper))
                except WellkitError as error:
                    if error.code != "fit_failed":
                        raise
                    continue
                if other.cost < opt.cost - max(1e-9 * opt.cost, 1e-20):
                    opt = other
        if lower[1] == 0 and (opt.active_mask[1] < 0 or opt.x[1] == 0):
            raise WellkitError("fit reached the zero-decline boundary", code="non_declining_fit")
        return opt

    attempted, solved, consensus = 0, 0, None
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            y = observed / rate_scale
            if options.ransac is None:
                support = np.arange(len(rates))
                opt = solve_subset(support)
            else:
                attempted = options.ransac.trials
                opt, support, solved, threshold, minimum = _consensus(
                    np, len(rates), parameters, solve_subset,
                    lambda values: predict(values, ages) - y, options.ransac, rate_scale,
                )
            q0 = float(opt.x[0]) * rate_scale
            decline = float(opt.x[1]) / span
            if not isfinite(q0) or q0 == 0 or decline == 0:
                raise WellkitError("fit parameters are outside the numerical range", code="numeric_range")
            model = Arps(start, q0, decline, b if b_bounds is None else float(opt.x[2]))
            predicted = tuple(model.rate(at) for at in dates)
            errors = np.asarray(predicted) - observed
            normalized = errors / rate_scale
            if options.ransac is not None:
                consensus = tuple(indices[i] for i in np.flatnonzero(np.abs(normalized) <= threshold))
                if len(consensus) < minimum:
                    raise WellkitError("RANSAC refit lost consensus", code="no_consensus")
            if relative is None:
                mse = float(np.mean(normalized**2))
                variance = float(np.var(y))
            else:
                mse = float(np.average(normalized**2, weights=relative))
                mean = np.average(y, weights=relative)
                variance = float(np.average((y - mean)**2, weights=relative))
            r_squared = 1 - mse / variance
            rmse = sqrt(mse) * rate_scale
            if not isfinite(r_squared) or not isfinite(rmse):
                raise WellkitError("fit metrics are outside the numerical range", code="numeric_range")
    except ArithmeticError as exc:
        raise WellkitError("fit exceeded the numerical range", code="numeric_range") from exc

    if extra is not None:
        columns = every if weights is not None else (indices, dates, rates)
        all_predicted = tuple(model.rate(at) for at in columns[1])
        extra.update(
            selected_indices=columns[0], predicted=all_predicted,
            residuals=tuple(p - q for p, q in zip(all_predicted, columns[2])),
        )
        size = np.abs(errors[support]) if options.ransac is not None else np.abs(errors)
        given = np.ones(len(rates)) if weights is None else np.asarray([weights[i] for i in kept])
        given = given[support]
        if loss == "soft_l1":
            c = options.loss_scale_bbl_day
            cost = 2 * c * c * (np.hypot(1.0, size / c) - 1)
        else:
            cost = size**2
        extra["loss"] = float(np.sum(given * cost))
        if not isfinite(extra["loss"]):
            raise WellkitError("fit objective is outside the numerical range", code="numeric_range")
        names_short = ("rate", "decline", "b")
        found = [on_bound(names_short[i], float(opt.x[i]), float(lower[i]), float(upper[i]))
                 or (f"{names_short[i]}_{'lower' if opt.active_mask[i] < 0 else 'upper'}"
                     if opt.active_mask[i] else None) for i in range(parameters)]
        extra["active"] = tuple(name for name in found if name)
        extra["free_b"], extra["identified"], extra["problem"] = None, True, None
        if b_bounds is not None:
            warm = [opt.x[:2]]

            def held(value):
                def shape(values):
                    return predict((values[0], values[1], value), ages[support])
                chosen = y[support]
                rho, factor = loss, 1.0
                if weighting is not None:
                    if loss == "soft_l1":
                        rho = _weighted_soft_l1(np, relative[support])
                    else:
                        factor = weighting[support]
                try:
                    other = solve(np, least_squares, lambda v: factor * (shape(v) - chosen),
                                  warm[0], (lower[:2], upper[:2]), label="rate-time profile",
                                  loss=rho, scale=scale, max_nfev=options.max_nfev,
                                  tolerance=1e-11)
                except WellkitError as error:
                    if error.code != "fit_failed":
                        raise
                    return None
                warm[0] = other.x
                return 2 * float(other.cost)  # least_squares reports half the sum

            count = len(support)
            best = float(opt.x[2])
            energy = y[support]**2 * (1.0 if relative is None else relative[support])
            floor = LOSS_FLOOR * float(np.sum(energy))
            interval, level, degrees = None, None, count - parameters
            if loss == "soft_l1":
                # Experimental: an unpublished median-based scatter, so no interval is claimed.
                sigma = 1.4826 * float(np.median(np.abs(errors[support]))) / rate_scale
                share = 1.0 if relative is None else float(np.mean(relative[support]))
                identified = degrees > 0
                if identified:
                    rise = 4 * share * sigma**2 / sqrt(1 + (sigma / scale)**2) * count / degrees
                    target = 2 * float(opt.cost) + max(floor, rise)
                    ends = [held(value) for value in b_bounds]
                    identified = all(end is not None and end > target for end in ends)
            else:
                interval, degrees, extra["problem"] = profile_interval(
                    held, best, b_bounds, 2 * float(opt.cost), count, parameters, floor)
                identified = b_identified(interval, b_bounds)
                if options.method == "ransac":
                    interval = None  # The consensus set was chosen by the data.
                elif interval is not None:
                    level = LEVEL
            extra["identified"] = identified
            extra["free_b"] = FreeBEvidence(q0, decline, best, interval, level, degrees,
                                            extra["problem"])

    active = tuple((name, "lower" if flag < 0 else "upper")
                   for name, flag in zip(names, opt.active_mask, strict=True) if flag)
    return WindowedRateTimeFit(
        model, stop, b_bounds, options, indices, tuple(indices[i] for i in support), consensus,
        predicted, tuple(map(float, errors)), rmse, r_squared, int(opt.status), int(opt.nfev),
        active, attempted, solved,
    )


def validate_optional_window(start, stop):
    for name, value in (("start", start), ("stop", stop)):
        if value is not None and type(value) is not date:
            raise WellkitError(f"{name} must be a datetime.date without time or None, got "
                               f"{type(value).__name__}", code="invalid_window", field=name)
    if start is not None and stop is not None and start >= stop:
        raise WellkitError(f"start ({start}) must be before stop ({stop})",
                           code="invalid_window", field="stop")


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


def fit_record(rows, *, anchor, start, stop, b, b_bounds, options, weights):
    """Run the windowed fit anchored at anchor and report it as a RateTimeResidualFit."""
    b, b_bounds = _exponents(b, b_bounds)
    data = _observations(rows)
    options = _options(options)
    if weights is not None:
        if options.method == "ransac":
            raise WellkitError("ransac takes no weights", code="invalid_weights", field="weights")
        weights = _weights(weights, data[1])
    extra = {}
    core = _fit(data, start=anchor, stop=stop, b=b, b_bounds=b_bounds, options=options,
                weights=weights, extra=extra)
    status, diagnostics = "solved", ()
    if b_bounds is not None:
        status = "converged"
        if extra["active"]:
            status, diagnostics = "bound_limited", ("fit_rests_on_a_bound",)
        elif not extra["identified"]:
            status, diagnostics = "b_unidentified", ("b_not_identified",)
        if extra["problem"]:
            diagnostics = (*diagnostics, extra["problem"])
    return RateTimeResidualFit(
        status, core.model if status in ("solved", "converged") else None,
        "rate_residual_soft_l1" if options.method == "soft_l1" else "rate_residual_sse",
        extra["loss"], extra["active"], diagnostics, start, stop, b_bounds, options, weights,
        extra["selected_indices"], core.fit_indices, core.consensus_indices, extra["predicted"],
        extra["residuals"], core.rmse_bbl_day, core.r_squared, core.solver_status, core.nfev,
        core.trials_attempted, core.hypotheses_solved, extra["free_b"])


def _remaining(model, as_of, limit):
    q = model.rate(as_of)
    if q <= limit:
        return 0.0, 0.0
    local_decline = model._local_decline((as_of - model.anchor).days)
    log_ratio = log1p((q - limit) / limit) if limit >= q / 2 else log(q) - log(limit)
    time_exponent = model.b * log_ratio
    volume_exponent = (1 - model.b) * log_ratio
    try:
        # The log form for large exponents avoids overflow before division by decline.
        if time_exponent > 700:
            duration = exp(time_exponent - log(model.b) - log(local_decline))
        else:
            time_ratio = expm1(time_exponent) / time_exponent if time_exponent else 1
            duration = (log_ratio * time_ratio) / local_decline
        volume_ratio = -expm1(-volume_exponent) / volume_exponent if volume_exponent else 1
        area = log_ratio * volume_ratio
        volume = q * (area / local_decline)
        if not isfinite(volume) or volume == 0:
            volume = exp(log(q) + log(area) - log(local_decline))
    except (ArithmeticError, ValueError) as exc:
        raise WellkitError("EUR tail exceeds the numerical range", code="numeric_range") from exc
    if not isfinite(duration) or not isfinite(volume):
        raise WellkitError("EUR tail exceeds the numerical range", code="numeric_range")
    return duration, volume


def sensitivity(rows, *, start, stop, b_scenarios, as_of, historical_bbl, minimum_rate_bbl_day,
                options):
    if type(as_of) is not date or as_of < stop:
        raise WellkitError(f"as_of must be a datetime.date on or after stop ({stop})",
                           code="invalid_eur", field="as_of")
    historical_bbl = _number(historical_bbl, "historical_bbl", "invalid_eur")
    limit = _number(minimum_rate_bbl_day, "minimum_rate_bbl_day", "invalid_eur")
    if historical_bbl < 0 or limit <= 0:
        name, value, unit, limit_text = (
            ("historical_bbl", historical_bbl, "bbl", "0 or more") if historical_bbl < 0
            else ("minimum_rate_bbl_day", limit, "bbl/day", "above 0"))
        raise WellkitError(f"{name} must be {limit_text} {unit}, got {value!r}",
                           code="invalid_eur", field=name)
    try:
        scenario_values = _iterable(b_scenarios, "b_scenarios", code="invalid_scenarios")
    except WellkitError as error:
        error.field = "b_scenarios"
        raise
    exponents = tuple(_number(b, f"b_scenarios[{index}]", "invalid_scenarios")
                      for index, b in enumerate(scenario_values))
    if not exponents or len(set(exponents)) != len(exponents):
        raise WellkitError("b_scenarios must hold at least one exponent and no repeats, got "
                           f"{exponents!r}", code="invalid_scenarios", field="b_scenarios")
    options = _options(options)
    data = _observations(rows)
    scenarios, totals = [], []
    for b in exponents:
        fitted = None
        try:
            _exponents(b, None)
            fitted = _fit(data, start=start, stop=stop, b=b, b_bounds=None, options=options)
            days, volume = _remaining(fitted.model, as_of, limit)
            total = historical_bbl + volume
            if not isfinite(total):
                raise WellkitError("EUR exceeds the numerical range", code="numeric_range")
        except WellkitError as error:
            if error.code == "missing_dependency":
                raise
            scenarios.append(EURScenario(b, fitted, None, None, None, error.code, str(error)))
        else:
            scenarios.append(EURScenario(b, fitted, days, volume, total, None, None))
            totals.append(total)
    return EURSensitivity(as_of, historical_bbl, limit, tuple(scenarios),
                          min(totals, default=None), max(totals, default=None))
