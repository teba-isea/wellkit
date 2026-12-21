"""Integrate calendar-time surface capacity and instantaneous phase ratios."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from fractions import Fraction
from itertools import pairwise
from math import exp, fsum, inf, isfinite, log, log1p, ulp

from .. import decline, multiphase as mp
from ..production import _availability_fraction
from .._errors import WellkitError
from .decline.arps_general import _log_ratio
from .decline.arps_monthly import Model, _first, _next
from .decline.sepd import _integrate

_TIME_TOLERANCE = 1e-9


@dataclass(frozen=True)
class _RatePiece:
    left: float
    right: float
    scale: float
    log_change: Callable[[float], float]
    fractional_start: bool = False


@dataclass(frozen=True)
class _Ratio:
    constant_log: float | None
    log_at: Callable[[float], float]
    boundaries: tuple[float, ...] = ()


def _log_quotient(value, reference):
    quotient = value / reference
    if 0.5 <= quotient <= 2:
        return log1p((value - reference) / reference)
    if 1e-300 <= quotient < inf:
        return log(quotient)
    return log(value) - log(reference)


def _ratio(spec, kind, start, end):
    if not isinstance(spec, (mp.InstantaneousConstant, mp.PowerRatio)):
        raise WellkitError(f"{kind} requires an instantaneous ratio", code="invalid_ratio")
    if spec.kind != kind:
        raise WellkitError(f"expected {kind}", code="incompatible_ratio")
    value = mp._number(spec.value, kind, "invalid_ratio", strict=isinstance(spec, mp.PowerRatio))
    if isinstance(spec, mp.InstantaneousConstant):
        constant = log(value) if value else -inf
        return _Ratio(constant, lambda _: constant)

    if type(spec.origin) is not date:
        raise WellkitError("ratio origin must be a date", code="invalid_ratio")
    age0 = (start - spec.origin).days
    if age0 <= 0:
        raise WellkitError("forecast must start at positive ratio age", code="ratio_domain")
    anchor = mp._number(spec.anchor_days, "anchor days", "invalid_ratio", strict=True)
    early = mp._number(spec.early_slope, "early slope", "invalid_ratio", floor=-inf)
    late = mp._number(spec.late_slope, "late slope", "invalid_ratio", floor=-inf)
    minimum = mp._number(spec.minimum, "minimum ratio", "invalid_ratio")
    maximum = inf if spec.maximum is None else mp._number(spec.maximum, "maximum ratio", "invalid_ratio")
    if not minimum <= value <= maximum:
        raise WellkitError("anchor ratio must lie within its bounds", code="invalid_ratio")
    value_log = log(value)
    low = log(minimum) if minimum else -inf
    high = log(maximum)
    if minimum == maximum or early == late == 0:
        return _Ratio(value_log, lambda _: value_log)

    anchor_offset = anchor - age0
    log_age0, log_age_end = log(age0), log(age0 + end)
    points = [anchor_offset]
    for slope, side in ((early, -1), (late, 1)):
        if slope == 0:
            continue
        for bound in (minimum, maximum):
            if bound == 0 or bound == inf:
                continue
            delta = _log_quotient(bound, value) / slope
            root_log_age = log(anchor) + delta
            if side * delta > 0 and log_age0 < root_log_age < log_age_end:
                points.append(exp(root_log_age) - age0)

    def log_at(t):
        slope = early if t < anchor_offset else late
        raw = value_log + slope * _log_quotient(age0 + t, anchor)
        return min(high, max(low, raw))

    return _Ratio(None, log_at, tuple(sorted({t for t in points if 0 < t < end})))


def _rate_piece(curve, start, left, right):
    if isinstance(curve, decline.Duong):
        anchor_age = (curve.anchor - curve.origin).days
        age0 = (start - curve.origin).days

        def duong(t):
            ratio, _, change = curve._change(anchor_age, age0 - anchor_age + t)
            return -curve.m * ratio + change

        return _RatePiece(left, right, curve.q_anchor_bbl_day, duong)

    offset = (start - curve.anchor).days
    if isinstance(curve, (decline.Arps, Model)):
        b = curve.b if isinstance(curve, decline.Arps) else 0

        def arps(t):
            dt = float(curve.decline_per_day) * (offset + t)
            if not isfinite(dt):
                raise WellkitError("decline times age exceeds floating-point range", code="numeric_range")
            return -dt * _log_ratio(b * dt)

        log_change = arps
    else:
        def log_change(t):
            return -curve._exposure(offset + t)

    scale = float(curve.q0_bbl_day)
    if scale <= 0:
        raise WellkitError("primary rate scale is below floating-point range", code="numeric_range")
    fractional_start = isinstance(curve, (decline.PLE, decline.SEPD)) and offset == 0 and curve.n < 1
    return _RatePiece(left, right, scale, log_change, fractional_start)


def _pieces(curve, start, horizon, end):
    if isinstance(curve, decline.Schedule):
        if start < curve.start or horizon > curve.stop:
            raise WellkitError("window outside schedule coverage", code="outside_schedule")
        return [_rate_piece(model, start, (max(start, seg.start) - start).days,
                            (min(horizon, seg.stop) - start).days)
                for seg, model in zip(curve.segments, curve._models, strict=True)
                if seg.stop > start and seg.start <= horizon]
    if isinstance(curve, decline.LateBDF):
        curve._check(start)
        curve = curve._arps()
    if not isinstance(curve, (decline.Arps, Model, decline.Duong, decline.PLE, decline.SEPD)):
        raise WellkitError("primary requires an existing decline curve", code="invalid_primary")
    if start < curve.anchor:
        raise WellkitError("window starts before primary anchor", code="before_anchor")
    if isinstance(curve, decline.Duong):
        age0 = (start - curve.origin).days
        peak_log_age = _log_quotient(curve.a, curve.m) / (curve.m - 1)
        if log(age0) < peak_log_age < log(age0 + end):
            peak = exp(peak_log_age) - age0
            return [_rate_piece(curve, start, 0, peak), _rate_piece(curve, start, peak, end)]
    return [_rate_piece(curve, start, 0, end)]


def _stop(pieces, start, end, threshold):
    if not threshold:
        return end, ("horizon",)
    for piece in pieces:
        left, right = piece.left, piece.right
        reference = _log_quotient(piece.scale, threshold)
        before, after = piece.log_change(left), piece.log_change(right)
        if before + reference <= 0:
            hit = left
        elif after + reference > 0:
            if not (after < before and after + reference <= 2 * ulp(reference)):
                continue
            hit = right
        else:
            lo, hi = left, right
            while True:
                mid = (lo + hi) / 2
                if mid == lo or mid == hi:
                    break
                if piece.log_change(mid) + reference <= 0:
                    hi = mid
                else:
                    lo = mid
            hit = hi if hi - left > _TIME_TOLERANCE else left
        if end - hit <= _TIME_TOLERANCE:
            return end, ("rate", "horizon")
        day = round(hit)
        if abs(hit - day) <= _TIME_TOLERANCE and (start + timedelta(days=day)).day == 1:
            hit = day
        return hit, ("rate",)
    return end, ("horizon",)


def _log_integral(piece, left, right, ratio=None):
    """Scale each function by a bound on this monotone piece."""
    change, width = piece.log_change, right - left
    peak_rate = max(change(left), change(right))
    peak_ratio = max(ratio(left), ratio(right)) if ratio else 0

    def normalized(x):
        t = left + width * x
        exponent = change(t) - peak_rate
        if ratio:
            exponent += ratio(t) - peak_ratio
        return exp(exponent)

    def stretched(x):
        return 2 * x * normalized(x * x)

    if not isfinite(peak_rate) or not isfinite(peak_ratio):
        raise WellkitError("rate product outside integration range", code="numeric_range")
    try:
        integrand = stretched if piece.fractional_start and left == 0 else normalized
        area = _integrate(integrand, 0, 1)
    except WellkitError as exc:
        raise WellkitError("continuous phase integral did not resolve", code=exc.code) from exc
    return log(piece.scale) + peak_rate + peak_ratio + log(width) + log(area)


def _volume(terms, factor_log):
    if not terms:
        return 0.0
    peak = max(terms)
    if not isfinite(peak):
        raise WellkitError("interval volume outside floating-point range", code="numeric_range")
    area = fsum(exp(term - peak) for term in terms)
    try:
        value = exp(peak + factor_log + log(area))
    except OverflowError as exc:
        raise WellkitError("interval volume exceeds floating-point range", code="numeric_range") from exc
    if value == 0:
        raise WellkitError("interval volume is below floating-point range", code="numeric_range")
    return value


def _interval(pieces, left, right, ratios, availability, divisor):
    if availability == 0:
        return (0.0, 0.0, 0.0)
    terms = ([], [], [])
    for piece in pieces:
        a, b = max(left, piece.left), min(right, piece.right)
        if a >= b:
            continue
        cuts = sorted({a, b, *(t for ratio in ratios for t in ratio.boundaries if a < t < b)})
        for lo, hi in pairwise(cuts):
            primary = _log_integral(piece, lo, hi)
            terms[0].append(primary)
            for target, ratio in zip(terms[1:], ratios, strict=True):
                if ratio.constant_log is None:
                    target.append(_log_integral(piece, lo, hi, ratio.log_at))
                elif ratio.constant_log != -inf:
                    target.append(primary + ratio.constant_log)
    weight = log(availability)
    return (
        _volume(terms[0], weight),
        _volume(terms[1], weight - log(divisor)),
        _volume(terms[2], weight - log(divisor)),
    )


def forecast(primary, start, horizon, hydrocarbon, water, gas_basis, availability, threshold, *, is_gas):
    _first(start)
    _first(horizon)
    if horizon <= start:
        raise WellkitError("horizon must follow start", code="invalid_interval")
    if not isinstance(primary, mp.PrimaryCurve):
        raise WellkitError("declare a PrimaryCurve with its rate unit", code="invalid_primary")
    expected = "scf/day" if is_gas else "STB/day"
    if primary.rate_unit != expected:
        raise WellkitError(f"expected primary rate in {expected}", code="invalid_rate_unit")
    basis = mp._gas_standard(gas_basis)
    availability = _availability_fraction(availability)
    if threshold is not None:
        threshold = mp._number(threshold, "minimum primary rate", "invalid_rate_limit")
    end = (horizon - start).days
    hydro_kind, water_kind = ("CGR", "WGR") if is_gas else ("GOR", "WOR")
    ratios = (_ratio(hydrocarbon, hydro_kind, start, end), _ratio(water, water_kind, start, end))
    pieces = _pieces(primary.curve, start, horizon, end)
    stop, causes = _stop(pieces, start, end, threshold)
    divisor = mp._SCF_PER_MMSCF if is_gas else 1
    rows = []
    cumulative = [Fraction(0)] * 3
    month = start
    left = 0
    active = 0
    while left < stop:
        following = _next(month)
        right = min(stop, (following - start).days)
        while pieces[active].right <= left:
            active += 1
        last = active
        while pieces[last].right < right:
            last += 1
        volumes = _interval(pieces[active:last + 1], left, right, ratios, availability, divisor)
        rows.append(mp._monthly_row(month, volumes, cumulative, is_gas=is_gas))
        month, left, active = following, right, last
    return mp.ContinuousForecast(basis, tuple(rows), float(stop), causes)
