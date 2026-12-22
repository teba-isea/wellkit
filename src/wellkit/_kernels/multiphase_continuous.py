"""Integrate surface capacity and instantaneous phase ratios."""

from bisect import bisect_left, bisect_right
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from fractions import Fraction
from itertools import groupby, pairwise
from math import exp, expm1, fsum, inf, isfinite, log, log1p, ulp

from .. import decline, multiphase as mp
from ..production import _availability_fraction
from .._errors import WellkitError
from .decline.arps_general import _log_ratio
from .decline.arps_monthly import Model, _first
from .production_clock import ForecastClock, _active_age, _availability_segments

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


def _ratio(spec, kind, start, end, *, productive=False, active_age=None):
    if not isinstance(spec, (mp.InstantaneousConstant, mp.PowerRatio)):
        raise WellkitError(f"{kind} requires an instantaneous ratio", code="invalid_ratio")
    if spec.kind != kind:
        raise WellkitError(f"expected {kind}", code="incompatible_ratio")
    value = mp._number(spec.value, kind, "invalid_ratio", strict=isinstance(spec, mp.PowerRatio))
    if isinstance(spec, mp.InstantaneousConstant):
        if active_age is not None:
            raise WellkitError("constant ratio has no active age", code="invalid_clock_age")
        constant = log(value) if value else -inf
        return _Ratio(constant, lambda _: constant)

    if type(spec.origin) is not date:
        raise WellkitError("ratio origin must be a date", code="invalid_ratio")
    age0 = (start - spec.origin).days
    if age0 <= 0:
        raise WellkitError("forecast must start at positive ratio age", code="ratio_domain")
    if productive:
        age0 = _active_age(active_age, age0, f"{kind} active age")
        if age0 == 0:
            raise WellkitError("productive ratio age must be positive", code="invalid_clock_age")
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


def _integrate(function, left, right):
    """Adaptive Simpson, explicit work/depth limits; positive scaled integrand."""
    if left == right:
        return 0.0
    mid = (left+right)/2
    fl, fm, fr = function(left), function(mid), function(right)
    estimate = (right-left)*(fl+4*fm+fr)/6
    tolerance = 1e-12*estimate
    if estimate <= 0 or tolerance == 0:
        raise WellkitError("numeric_range: SEPD integral is not resolved", code="numeric_range")
    stack = [(left, right, fl, fm, fr, estimate, tolerance, 0)]
    accepted = []
    work = 0
    while stack:
        a, b, fa, fc, fb, old, tol, depth = stack.pop()
        c = (a+b)/2
        fd, fe = function((a+c)/2), function((c+b)/2)
        first = (c-a)*(fa+4*fd+fc)/6
        second = (b-c)*(fc+4*fe+fb)/6
        total = first+second
        work += 1
        if abs(total-old) <= 15*tol:
            accepted.append(total+(total-old)/15)
        elif depth >= 40 or work >= 100000:
            raise WellkitError("integration_limit: SEPD quadrature did not converge", code="integration_limit")
        else:
            stack.append((c, b, fc, fe, fb, second, tol/2, depth+1))
            stack.append((a, c, fa, fd, fc, first, tol/2, depth+1))
    return fsum(accepted)

def _rate_piece(curve, offset, left, right):
    if isinstance(curve, decline.Duong):
        anchor_age = (curve.anchor - curve.origin).days

        def duong(t):
            ratio = log1p((offset + t) / anchor_age)
            shift = (1 - curve.m) * ratio
            shape = expm1(shift) / shift if shift else 1.0
            change = curve.a * anchor_age**(1 - curve.m) * ratio * shape
            if not isfinite(change):
                raise WellkitError("numeric_range: Duong exponent not representable",
                                   code="numeric_range")
            return -curve.m * ratio + change

        return _RatePiece(left, right, curve.q_anchor_bbl_day, duong)

    if isinstance(curve, (decline.Arps, Model)):
        b = curve.b if isinstance(curve, decline.Arps) else 0

        def arps(t):
            dt = float(curve.decline_per_day) * (offset + t)
            if not isfinite(dt):
                raise WellkitError("decline times age exceeds floating-point range", code="numeric_range")
            return -dt * _log_ratio(b * dt)

        log_change = arps
    else:
        exposure = curve._curve().exposure

        def log_change(t):
            return -exposure(offset + t)

    scale = float(curve.q0_bbl_day)
    if scale <= 0:
        raise WellkitError("primary rate scale is below floating-point range", code="numeric_range")
    fractional_start = isinstance(curve, (decline.PLE, decline.SEPD)) and offset == 0 and curve.n < 1
    return _RatePiece(left, right, scale, log_change, fractional_start)


def _pieces(curve, start, end, *, productive=False, active_age=None):
    if isinstance(curve, decline.Schedule):
        offset = (start - curve.start).days
        if offset < 0:
            raise WellkitError("window outside schedule coverage", code="outside_schedule")
        if productive:
            offset = _active_age(active_age, offset, "primary_active_days")
        if end > (curve.stop - curve.start).days - offset:
            raise WellkitError("window outside schedule coverage", code="outside_schedule")
        pieces = []
        for seg, model in zip(curve.segments, curve._models, strict=True):
            left = (seg.start - curve.start).days - offset
            right = (seg.stop - curve.start).days - offset
            if right > 0 and left <= end:
                pieces.append(_rate_piece(model, -left, max(0, left), min(end, right)))
        if not pieces:  # Entirely inactive at the schedule's terminal age.
            model = curve._models[-1]
            pieces.append(_rate_piece(model, (curve.stop - model.anchor).days, 0, 0))
        return pieces

    late_bdf = curve if isinstance(curve, decline.LateBDF) else None
    if late_bdf is not None:
        late_bdf._check(start)
        curve = late_bdf._arps()
    if not isinstance(curve, (decline.Arps, Model, decline.Duong, decline.PLE, decline.SEPD)):
        raise WellkitError("primary requires an existing decline curve", code="invalid_primary")
    offset = (start - curve.anchor).days
    if offset < 0:
        raise WellkitError("window starts before primary anchor", code="before_anchor")
    if productive:
        offset = _active_age(active_age, offset, "primary_active_days")
        if late_bdf is not None and offset < (late_bdf.bdf_since - late_bdf.origin).days:
            raise WellkitError("active age precedes declared BDF age", code="outside_declared_bdf")
    if isinstance(curve, decline.Duong):
        age0 = (curve.anchor - curve.origin).days + offset
        peak_log_age = _log_quotient(curve.a, curve.m) / (curve.m - 1)
        if log(age0) < peak_log_age < log(age0 + end):
            peak = exp(peak_log_age) - age0
            return [_rate_piece(curve, offset, 0, peak), _rate_piece(curve, offset, peak, end)]
    return [_rate_piece(curve, offset, 0, end)]


def _rate_sections(pieces, knots):
    for piece in pieces:
        first = bisect_right(knots, piece.left)
        last = bisect_left(knots, piece.right)
        yield from ((piece, left, right)
                    for left, right in pairwise((piece.left, *knots[first:last], piece.right)))


def _stop(pieces, end, threshold, *, calendar_start=None, knots=()):
    if not threshold:
        return end, ("horizon",)
    for piece, left, right in _rate_sections(pieces, knots):
        reference = _log_quotient(piece.scale, threshold)
        before, after = piece.log_change(left), piece.log_change(right)
        residual = after + reference
        if before + reference <= 0:
            hit = left
        elif after < before and (
            0 < residual <= 2 * ulp(reference)
            or (calendar_start is None and abs(after) < 700 and piece.scale * exp(after) == threshold)
        ):
            # A rounded capacity at the knot can equal the supplied rate even
            # when the difference of logarithms has a small nonzero residual.
            hit = right
        elif residual > 0:
            continue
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
            hit = hi
        if calendar_start is None:
            return hit, ("rate",)
        if hit - left <= _TIME_TOLERANCE:
            hit = left
        if end - hit <= _TIME_TOLERANCE:
            return end, ("rate", "horizon")
        day = round(hit)
        if abs(hit - day) <= _TIME_TOLERANCE and (calendar_start + timedelta(days=day)).day == 1:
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


@dataclass(frozen=True)
class _ClockSpan:
    month: date
    start: int
    stop: int
    fraction: float
    left: float
    right: float


def _clock_spans(clock, start, horizon, availability, productive):
    elapsed = Fraction(0)
    for month, left, right, fraction in _availability_segments(clock, start, horizon, availability):
        if productive:
            beginning = float(elapsed)
            elapsed += (right - left) * Fraction(fraction)
            end = float(elapsed)
            if fraction and beginning == end:
                raise WellkitError("availability interval lost in active clock precision",
                                   code="numeric_range")
        else:
            beginning, end = left, right
        yield _ClockSpan(month, left, right, fraction, beginning, end)


def _calendar_stop(spans, hit):
    if hit == 0:
        return 0, 0
    for span in spans:
        if span.right == span.left:
            continue
        if abs(hit - span.right) <= 2 * ulp(span.right):
            return span.stop, span.right
        if hit < span.right:
            fraction = (hit - span.left) / (span.right - span.left)
            return span.start + fraction * (span.stop - span.start), hit
    raise AssertionError("capacity stop outside exposure")


def _interval(pieces, ends, spans, stop, ratios, divisor, productive):
    terms = ([], [], [])
    for span in spans:
        right = min(stop, span.right)
        if not span.fraction or right <= span.left:
            continue
        weight = 0 if productive else log(span.fraction)
        index = bisect_right(ends, span.left)
        while index < len(pieces) and pieces[index].left < right:
            piece = pieces[index]
            index += 1
            a, b = max(span.left, piece.left), min(right, piece.right)
            cuts = sorted({a, b, *(t for ratio in ratios for t in ratio.boundaries if a < t < b)})
            for lo, hi in pairwise(cuts):
                primary = _log_integral(piece, lo, hi) + weight
                terms[0].append(primary)
                for target, ratio in zip(terms[1:], ratios, strict=True):
                    if ratio.constant_log is None:
                        target.append(_log_integral(piece, lo, hi, ratio.log_at) + weight)
                    elif ratio.constant_log != -inf:
                        target.append(primary + ratio.constant_log)
    return _volume(terms[0], 0), _volume(terms[1], -log(divisor)), _volume(terms[2], -log(divisor))


def forecast(primary, start, horizon, hydrocarbon, water, gas_basis, availability, threshold,
             *, clock, is_gas):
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
    if clock is None:
        clock = ForecastClock("calendar")
    if (not isinstance(clock, ForecastClock) or type(clock.mode) is not str
            or clock.mode not in ("calendar", "productive")):
        raise WellkitError("select a calendar or productive ForecastClock", code="invalid_clock")
    productive = clock.mode == "productive"
    ages = (clock.primary_active_days, clock.hydrocarbon_active_days, clock.water_active_days)
    if not productive and any(age is not None for age in ages):
        raise WellkitError("prior active ages require the productive clock", code="invalid_clock_age")

    spans = tuple(_clock_spans(clock, start, horizon, availability, productive))
    end = spans[-1].right
    hydro_kind, water_kind = ("CGR", "WGR") if is_gas else ("GOR", "WOR")
    ratios = tuple(_ratio(spec, kind, start, end, productive=productive, active_age=age)
                   for spec, kind, age in zip((hydrocarbon, water), (hydro_kind, water_kind),
                                              ages[1:], strict=True))
    pieces = _pieces(primary.curve, start, end, productive=productive, active_age=ages[0])
    ends = tuple(piece.right for piece in pieces)
    knots = tuple(dict.fromkeys(span.right for span in spans)) if productive and threshold else ()
    axis_stop, causes = _stop(pieces, end, threshold, calendar_start=None if productive else start,
                              knots=knots)
    calendar_end = (horizon - start).days
    stop = axis_stop
    if productive:
        stop = calendar_end
        if "rate" in causes:
            stop, axis_stop = _calendar_stop(spans, axis_stop)
            if stop == calendar_end:
                causes = ("rate", "horizon")

    divisor = mp._SCF_PER_MMSCF if is_gas else 1
    rows = []
    cumulative = [Fraction(0)] * 3
    for month, group in groupby(spans, key=lambda span: span.month):
        if (month - start).days >= stop:
            break
        volumes = _interval(pieces, ends, group, axis_stop, ratios, divisor, productive)
        rows.append(mp._monthly_row(month, volumes, cumulative, is_gas=is_gas))
    return mp.ContinuousForecast(basis, tuple(rows), float(stop), causes)
