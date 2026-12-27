"""Bounded rate fitting for Duong, SEPD and PLE."""

from dataclasses import asdict, replace
from datetime import date
from itertools import product
from math import fsum, hypot, isfinite, sqrt

from ..._errors import WellkitError
from ._identification import on_bound
from ._least_squares import _finite_result, _run, dependencies
from .duong import Duong
from .historical_rate_window import HistoricalRateAttempt, _physical_cost, _weighted_loss
from .non_arps_options import OPTIONS, DuongFitOptions, PLEFitOptions, SEPDFitOptions
from .ple import PLE
from .rate_time_window import RateTimeResidualFit, _bounds, _number, _observations, _weights
from .sepd import SEPD


_FAMILY = dict(zip(OPTIONS, ("duong", "sepd", "ple"), strict=True))
_SHAPES = {
    DuongFitOptions: ("a_bounds", "m_bounds"),
    SEPDFitOptions: ("tau_bounds_days", "n_bounds"),
    PLEFitOptions: ("d_hat_bounds_per_day_n", "d_infinity_bounds_per_day", "n_bounds"),
}
_NAMES = {
    DuongFitOptions: ("q_anchor_bbl_day", "a", "m"),
    SEPDFitOptions: ("q0_bbl_day", "tau_days", "n"),
    PLEFitOptions: ("q0_bbl_day", "d_hat_per_day_n", "d_infinity_per_day", "n"),
}
_TOL = 1e-11


def family(options):
    return _FAMILY[type(options)]


def _options(options, origin, b, b_bounds):
    if b is not None or b_bounds is not None:
        raise WellkitError("b and b_bounds apply to Arps fits", code="invalid_b")
    code = "invalid_options"
    kind = type(options)
    fields = ("rate_bounds_bbl_day", *_SHAPES[kind])
    pairs = {name: _bounds(getattr(options, name), f"options.{name}", code) for name in fields}
    if pairs[fields[0]][0] <= 0:
        raise WellkitError("the lower rate bound must be positive", code=code,
                           field="options.rate_bounds_bbl_day")
    if kind is DuongFitOptions:
        if type(options.anchor) is not date or options.anchor <= origin:
            raise WellkitError("Duong needs an anchor strictly after origin", code=code,
                               field="options.anchor")
        if pairs["a_bounds"][0] <= 0 or pairs["m_bounds"][0] <= 1:
            raise WellkitError("Duong needs a > 0 and m > 1 throughout the bounds", code=code)
    else:
        lo, hi = pairs["n_bounds"]
        if lo <= 0 or hi > 1 or (kind is SEPDFitOptions and pairs["tau_bounds_days"][0] <= 0):
            raise WellkitError("SEPD and PLE need 0 < n <= 1 and SEPD needs tau_days > 0", code=code)
    if type(options.max_nfev) is not int or options.max_nfev < 1:
        raise WellkitError("max_nfev must be a positive integer", code=code, field="options.max_nfev")
    scale = options.loss_scale_bbl_day
    if (type(options.method) is not str or options.method not in ("ordinary", "soft_l1")
            or (scale is not None) != (options.method == "soft_l1")):
        raise WellkitError("use ordinary or soft_l1, with a loss scale only for soft_l1",
                           code=code, field="options.method")
    if scale is not None:
        scale = _number(scale, "options.loss_scale_bbl_day", code)
        if scale <= 0:
            raise WellkitError("loss scale must be positive", code=code, field="options.loss_scale_bbl_day")
    return replace(options, **pairs, loss_scale_bbl_day=scale), tuple(pairs.values())


def _curve(options, origin, point):
    kind = type(options)
    if kind is DuongFitOptions:
        return Duong(origin, options.anchor, *map(float, point))
    cls = SEPD if kind is SEPDFitOptions else PLE
    return cls(origin, *map(float, point))


def _transforms(np, options, span, lower):
    # Log coordinates span positive Duong a, m-1 and SEPD tau. For PLE decline
    # terms use log1p so zero remains an attainable bound.
    kind = type(options)
    if kind is DuongFitOptions:
        return (lambda x: np.log(x - (0, 1)), lambda x: np.exp(x) + (0, 1))
    if kind is SEPDFitOptions:
        return (lambda x: (np.log(x[0]), x[1]), lambda x: (np.exp(x[0]), x[1]))
    scales = np.asarray((sqrt(span), span))
    return (lambda x: (*np.log1p((x[:2] - lower[:2]) * scales), x[2]),
            lambda x: (*(np.expm1(x[:2]) / scales + lower[:2]), x[2]))


def _seeds(np, options, lower, upper, curve, ages, observed, weights, loss, scale):
    # As in the preview Duong fit, screen a bounded grid after projecting
    # out the rate amplitude. For soft-L1, bisect its monotone derivative.
    kind = type(options)
    count = (11, 9) if kind is DuongFitOptions else (9, 7) if kind is SEPDFitOptions else (7, 6, 7)
    grid = product(*(np.linspace(lo, hi, n) for lo, hi, n in zip(lower[1:], upper[1:], count)))
    points, log_shapes = [], []
    for shape in grid:
        model = curve((1.0, *shape))
        if kind is DuongFitOptions:
            logs = [model._log_rate(age) for age in ages]
        else:
            kernel = model._curve()
            logs = [-kernel.exposure(age) for age in ages]
        if isfinite(max(logs)):
            points.append(shape)
            log_shapes.append(logs)
    if not points:
        return ()
    logs = np.asarray(log_shapes)
    peak = np.max(logs, axis=1)
    shapes = np.exp(logs - peak[:, None])
    weighted = shapes * weights
    low, high = np.exp(np.log(lower[0]) + peak), np.exp(np.log(upper[0]) + peak)
    amp = np.clip((weighted @ observed) / np.sum(weighted * shapes, axis=1), low, high)
    if options.method == "soft_l1":
        # The ordinary seed's total robust cost bounds the robust residual
        # at the peak, where the normalized unit shape equals one.
        error = amp[:, None] * shapes - observed
        budget = np.sum(loss((error / scale)**2)[0], axis=1)
        peak_weight = np.max(np.where(shapes == 1, weights, 0), axis=1)
        z = budget / peak_weight
        high = np.maximum(low, np.minimum(high, max(observed) + scale * np.sqrt(z * (1 + z/4))))
        for _ in range(48):
            mid = low + (high - low) / 2
            error = mid[:, None] * shapes - observed
            positive = np.sum(weighted * (error / np.hypot(scale, error)), axis=1) > 0
            low, high = np.where(positive, low, mid), np.where(positive, mid, high)
        amp = low + (high - low) / 2
    rates = np.clip(np.exp(np.log(amp) - peak), lower[0], upper[0])
    error = np.exp(np.log(rates)[:, None] + logs) - observed
    costs = np.sum(loss((error / scale)**2)[0], axis=1)
    # Keep the best point in each band of the final shape coordinate, then
    # polish from the three best bands. This avoids three identical starts.
    bands = {}
    for rate, shape, cost in zip(rates, points, costs, strict=True):
        if isfinite(cost) and (shape[-1] not in bands or cost < bands[shape[-1]][0]):
            bands[shape[-1]] = (cost, np.asarray((rate, *shape)))
    return tuple(point for _, point in sorted(bands.values(), key=lambda row: row[0])[:3])


def _ple_start(np, scipy, ages, observed, weights, lo, hi, encode):
    # At fixed n, log(q) is linear in log(q0), d_hat and d_infinity.
    # Rate-weighted log residuals approximate ordinary rate residuals locally.
    positive = observed > 0
    if np.count_nonzero(positive) < 4:
        return None
    span = max(1.0, max(ages))
    time = np.asarray(ages)[positive] / span
    weight = np.sqrt(weights[positive]) * observed[positive]
    target = weight * np.log(observed[positive])
    fixed = np.column_stack((weight, -weight * time))

    def profile(n):
        power = span**n
        lower = (np.log(lo[0]), lo[1] * power, lo[2] * span)
        upper = (np.log(hi[0]), hi[1] * power, hi[2] * span)
        matrix = np.column_stack((fixed[:, 0], -weight * time**n, fixed[:, 1]))
        result = scipy.optimize.lsq_linear(matrix, target, bounds=(lower, upper), method="bvls")
        q, d_hat, terminal = result.x
        return result.cost, (np.exp(q), *encode(np.asarray((d_hat / power, terminal / span, n))))

    try:
        fit = scipy.optimize.minimize_scalar(
            lambda n: profile(n)[0], bounds=(lo[-1], hi[-1]), method="bounded",
            options={"xatol": 1e-9},
        )
        return np.asarray(min((profile(n) for n in (lo[-1], fit.x, hi[-1])),
                              key=lambda row: row[0])[1])
    except (ValueError, ArithmeticError, np.linalg.LinAlgError):
        return None


def _identified(np, opt, weights, q_scale, options, physical):
    # A local precision screen in the solver coordinates. Rate is scaled by
    # its fitted value; the other coordinates are log or dimensionless.
    if isinstance(options, PLEFitOptions) and (physical[1] == 0 or physical[-1] >= 1 - 1e-7):
        return False
    jac = opt.jac.copy()
    jac[:, 0] *= opt.x[0]
    try:
        singular = np.linalg.svd(jac, compute_uv=False)
    except np.linalg.LinAlgError:
        return False
    dof = len(weights) - len(opt.x)
    noise = sqrt(2 * float(opt.cost) / dof)
    return bool(singular[-1] > max(1e-6 * singular[0], 4 * noise,
                                   1e-8 * q_scale))


def optimize(origin, ages, rates, weights, options, b=None, b_bounds=None):
    options, bounds = _options(options, origin, b, b_bounds)
    size = len(bounds)
    if len(rates) <= size:
        raise WellkitError(f"fit needs more than {size} positive-weight observations",
                           code="insufficient_data")
    if isinstance(options, DuongFitOptions) and min(ages) <= 0:
        raise WellkitError("Duong fit ages must be positive days after origin", code="invalid_origin")
    np, scipy, least_squares = dependencies(f"{family(options)} rate fitting")
    lo, hi = np.asarray(bounds).T
    rate_scale = min(max(rates) or lo[0], hi[0])
    observed = np.asarray(rates) / rate_scale
    relative = np.asarray(weights) / max(weights)
    scale = options.loss_scale_bbl_day / rate_scale if options.method == "soft_l1" else 1.0
    rho = _weighted_loss(np, relative, options.method == "soft_l1")
    encode, decode = _transforms(np, options, max(1.0, max(ages)), lo[1:])
    with np.errstate(all="ignore"):
        lower = np.asarray((lo[0] / rate_scale, *encode(lo[1:])))
        upper = np.asarray((hi[0] / rate_scale, *encode(hi[1:])))
    if (not np.all(np.isfinite((lower, upper))) or np.any(lower >= upper) or lower[0] <= 0
            or not np.all(np.isfinite(observed)) or np.any(relative <= 0)
            or not isfinite(scale * scale) or scale * scale == 0):
        raise WellkitError("scaled fit inputs exceed the numerical range", code="numeric_range")

    def physical(point):
        return np.clip((point[0] * rate_scale, *decode(point[1:])), lo, hi)

    def curve(point):
        return _curve(options, origin, (point[0], *np.clip(decode(point[1:]), lo[1:], hi[1:])))

    def residuals(point):
        model = curve(point)
        if isinstance(model, Duong):
            return np.exp([model._log_rate(age) for age in ages]) - observed
        kernel = model._curve()
        return point[0] * np.exp([-kernel.exposure(age) for age in ages]) - observed

    def cost(error):
        return _physical_cost(float(np.sum(rho((error / scale)**2)[0])) * scale**2,
                              rate_scale * sqrt(max(weights)))

    attempts, solutions, exhausted = [], [], []
    with np.errstate(all="ignore"):
        seeds = _seeds(np, options, lower, upper, curve, ages, observed, relative, rho, scale)
        if isinstance(options, PLEFitOptions):
            log_lo = np.asarray((lower[0], *lo[1:]))
            log_hi = np.asarray((upper[0], *hi[1:]))
            seed = _ple_start(np, scipy, ages, observed, relative, log_lo, log_hi, encode)
            if seed is not None and np.all(np.isfinite(seed)):
                seeds = (np.clip(seed, lower, upper), *seeds[:2])
        for seed in seeds:
            initial = tuple(map(float, physical(seed)))
            initial_loss = cost(residuals(seed))
            try:
                opt = _run(np, least_squares, residuals, seed, (lower, upper),
                           label=family(options), loss=rho, scale=scale,
                           max_nfev=options.max_nfev, tolerance=_TOL)
            except WellkitError as error:
                attempts.append(HistoricalRateAttempt("trf", options.max_nfev, initial, initial_loss,
                                                       None, False, None, str(error), None, ()))
                continue
            final_loss = cost(opt.fun) if _finite_result(np, opt) else None
            contacts = []
            for name, value, low, high, flag in zip(
                    _NAMES[type(options)], opt.x, lower, upper, opt.active_mask, strict=True):
                if flag:
                    contacts.append((name, "lower" if flag < 0 else "upper"))
                elif contact := on_bound(name, value, low, high):
                    contacts.append((name, contact.rsplit("_", 1)[-1]))
            success = opt.success and final_loss is not None
            attempts.append(HistoricalRateAttempt(
                "trf", options.max_nfev, initial, initial_loss, final_loss, success, int(opt.status),
                str(opt.message), int(opt.nfev), tuple(contacts)))
            if success:
                solutions.append((len(attempts) - 1, opt))
            elif opt.status == 0 and final_loss is not None:
                exhausted.append((len(attempts) - 1, opt))
    zero_cost = cost(observed)
    if zero_cost is None:
        raise WellkitError("fit objective exceeds the numerical range", code="numeric_range")
    # An exhausted near-exact fit can still provide a useful curve. Keep its
    # solver flag and report the budget limit instead of certifying convergence.
    usable = [row for row in exhausted if attempts[row[0]].objective_bbl_day2 <= 10 * _TOL * zero_cost]
    if not (solutions or usable):
        detail = " within options.max_nfev" if any(a.status == 0 for a in attempts) else ""
        raise WellkitError(f"{family(options)} rate fit did not converge from its bounded starts{detail}",
                           code="fit_failed", context={"attempts": [asdict(a) for a in attempts]})
    index, best = min((*solutions, *usable), key=lambda row: row[1].cost)
    reference = min(v for a in attempts
                    for v in (a.initial_objective_bbl_day2, a.objective_bbl_day2) if v is not None)
    loss = attempts[index].objective_bbl_day2
    margin = sqrt(_TOL) * loss + 10 * _TOL * zero_cost
    if loss - reference > margin:
        detail = " before options.max_nfev was exhausted" if exhausted else ""
        raise WellkitError(f"a feasible reference improved on the converged rate fit{detail}", code="fit_failed",
                           context={"objective_bbl_day2": loss, "reference_bbl_day2": reference,
                                    "improvement_tolerance_bbl_day2": margin})
    attempts[index] = replace(attempts[index], reference_objectives_bbl_day2=(("bounded_starts", reference),),
                              improvement_tolerance_bbl_day2=margin)
    values = physical(best.x)
    active = tuple(f"{name}_{side}" for name, side in attempts[index].active_bounds)
    status, diagnostics = "converged", ()
    if not _identified(np, best, weights, sqrt(float(observed @ observed)), options, values):
        status, diagnostics = "parameters_unidentified", ("weak_local_parameter_information",)
    if active:
        diagnostics += ("fit_rests_on_a_bound",)
        if status == "converged":
            status = "bound_limited"
    if best.status == 0:
        status, diagnostics = "evaluation_limit", (*diagnostics, "max_nfev_exhausted")
    return _curve(options, origin, values), status, diagnostics, active, options, loss, tuple(attempts), best


def objective(options):
    return "rate_residual_soft_l1" if options.method == "soft_l1" else "rate_residual_sse"


def fit_dated(rows, *, origin, options, start, stop, weights, b, b_bounds):
    indices, dates, rates = _observations(rows)
    given = None if weights is None else _weights(weights, dates)
    factors = (1.0,) * len(dates) if given is None else given
    ages = [(at - origin).days for at in dates]
    if isinstance(options, DuongFitOptions) and ages and min(ages) <= 0:
        raise WellkitError("Duong fit ages must be positive days after origin", code="invalid_origin")
    kept = [i for i, w in enumerate(factors) if w > 0]
    model, status, notes, active, options, loss, _, best = optimize(
        origin, [ages[i] for i in kept], [rates[i] for i in kept], [factors[i] for i in kept],
        options, b, b_bounds)
    predicted = tuple(model.rate_at_age(age) for age in ages)
    errors = tuple(p - y for p, y in zip(predicted, rates, strict=True))
    largest = max(factors)
    relative = [factors[i] / largest for i in kept]
    total = fsum(relative)
    root_weight = [sqrt(w / total) for w in relative]
    rmse = hypot(*(w * errors[i] for i, w in zip(kept, root_weight, strict=True)))
    offsets = [rates[i] - rates[kept[0]] for i in kept]
    mean_offset = fsum((w / total) * value for w, value in zip(relative, offsets, strict=True))
    stddev = hypot(*(w * (value - mean_offset) for w, value in zip(root_weight, offsets, strict=True)))
    ratio = rmse / stddev if stddev > 0 else None
    r_squared = None if ratio is None else 1 - ratio * ratio
    if not isfinite(rmse) or (r_squared is not None and not isfinite(r_squared)):
        raise WellkitError("fit metrics exceed the numerical range", code="numeric_range")
    return RateTimeResidualFit(
        status, model, objective(options), loss, active, notes, start, stop, None, options, given,
        indices, tuple(indices[i] for i in kept), predicted, errors, rmse, r_squared,
        int(best.status), int(best.nfev), None)
