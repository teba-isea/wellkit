"""Integrate surface capacity and instantaneous phase ratios."""

from bisect import bisect_left, bisect_right
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from fractions import Fraction
from functools import partial
from itertools import groupby, pairwise
from math import exp, expm1, fsum, inf, isfinite, log, log1p, ulp

from .. import decline, multiphase as mp
from ..production import _availability_fraction
from .._errors import WellkitError, _ValueRejection
from .decline.arps_general import _log_ratio
from .decline.arps_monthly import _first
from .decline.arps_profiles import _ArpsBranch
from .production_clock import ForecastClock, _active_age, _availability_segments

_TIME_TOLERANCE = 1e-9


_RATIO_UNITS = {"GOR": "scf/STB", "WOR": "bbl/bbl", "CGR": "bbl/MMscf", "WGR": "bbl/MMscf"}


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
    name, unit = kind.lower(), _RATIO_UNITS[kind]
    if not isinstance(spec, (mp.ConstantRatio, mp.PowerRatio)):
        raise _ValueRejection("invalid_ratio", name, type(spec).__name__,
                              f"a ConstantRatio or PowerRatio in {unit}", unit="")
    if type(spec.kind) is not str or spec.kind != kind:
        raise _ValueRejection("incompatible_ratio", f"{name}.kind", mp._given(spec.kind), kind, unit="")
    power = isinstance(spec, mp.PowerRatio)
    value = mp._checked(spec.value, f"{name}.value", "invalid_ratio",
                        f"a finite ratio {'above 0' if power else 'of 0 or more'} in {unit}",
                        unit=unit, strict=power)
    if not power:
        if active_age is not None:
            raise _ValueRejection("invalid_clock_age", f"{name} active age", mp._given(active_age),
                                  "None, because a constant ratio has no age", unit="days")
        constant = log(value) if value else -inf
        return _Ratio(constant, lambda _: constant)

    if type(spec.origin) is not date:
        raise _ValueRejection("invalid_ratio", f"{name}.origin", mp._given(spec.origin),
                              "a datetime.date", unit="")
    age0 = (start - spec.origin).days
    if age0 <= 0:
        raise _ValueRejection("ratio_domain", f"{name}.origin", spec.origin,
                              f"a date before start {start}", unit="")
    if productive:
        age0 = _active_age(active_age, age0, f"{kind} active age")
        if age0 == 0:
            raise _ValueRejection("invalid_clock_age", f"{name} active age", 0,
                                      "more than 0 days", unit="days")
    anchor = mp._checked(spec.anchor_days, f"{name}.anchor_days", "invalid_ratio",
                         "a finite age above 0 days", unit="days", strict=True)
    early, late = (mp._checked(slope, f"{name}.{side}_slope", "invalid_ratio",
                               "a finite dimensionless slope", floor=-inf)
                   for side, slope in (("early", spec.early_slope), ("late", spec.late_slope)))
    bound = f"a finite ratio of 0 or more in {unit}"
    minimum = mp._checked(spec.minimum, f"{name}.minimum", "invalid_ratio", bound, unit=unit)
    maximum = (inf if spec.maximum is None else
               mp._checked(spec.maximum, f"{name}.maximum", "invalid_ratio", bound, unit=unit))
    if not minimum <= value <= maximum:
        raise _ValueRejection("invalid_ratio", f"{name}.value", value,
                              f"minimum {minimum} to maximum {maximum}", unit=unit)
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
        raise _ValueRejection("numeric_range", "rate integral", estimate,
                              "a value resolved above 0 in floating point", unit="")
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
            raise _ValueRejection("integration_limit", "rate integral", work,
                                  "convergence within depth 40 and 100000 subdivisions", unit="")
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
                raise _ValueRejection("numeric_range", "Duong exponent", change,
                                      "a finite floating-point value", unit="")
            return -curve.m * ratio + change

        return _RatePiece(left, right, curve.q_anchor_bbl_day, duong)

    if isinstance(curve, decline.Arps):
        b = curve.b

        def arps(t):
            dt = float(curve.decline_per_day) * (offset + t)
            if not isfinite(dt):
                raise _ValueRejection("numeric_range", "decline times age", dt,
                                  "a finite floating-point value", unit="")
            return -dt * _log_ratio(b * dt)

        log_change = arps
    else:
        exposure = curve._curve().exposure

        def log_change(t):
            return -exposure(offset + t)

    scale = float(curve.q0_bbl_day)
    if scale <= 0:
        raise _ValueRejection("numeric_range", "primary rate scale", scale,
                              "a rate above 0 in floating point", unit="")
    fractional_start = isinstance(curve, (decline.PLE, decline.SEPD)) and offset == 0 and curve.n < 1
    return _RatePiece(left, right, scale, log_change, fractional_start)


def _branch_piece(branch, scale, offset, left, right):
    """One Arps branch beginning at elapsed day branch.start, on the window axis."""
    age = offset - branch.start

    def log_change(t):
        return -branch.state(age + t)[0]

    return _RatePiece(left, right, scale, log_change)


def _zero_piece(left, right):
    return _RatePiece(left, right, 0.0, lambda _: 0.0)


def _elapsed_pieces(sections, offset, end):
    """Clip (first_day, next_day, make) sections of an elapsed-day curve to the window."""
    pieces = []
    for first, following, make in sections:
        left, right = first - offset, following - offset
        if right > 0 and left <= end and following > first:
            pieces.append(make(max(0, left), min(end, right)))
    return pieces


def _profile_sections(curve, offset):
    branches = curve._branches
    for branch, following in zip(branches, (*[b.start for b in branches[1:]], inf), strict=True):
        if branch.rate:
            make = partial(_branch_piece, branch, branch.rate, offset)
        else:
            make = _zero_piece
        yield branch.start, following, make


def _production_sections(curve, offset):
    peak = curve.q0_bbl_day
    ramp_end, decline_start = curve._ramp_end, curve.decline_start_days
    terminal = curve.terminal_start_days

    def ramp(left, right):
        initial = curve.ramp.initial_rate_bbl_day / peak

        def log_change(t):
            fraction = initial + (1 - initial) * ((offset + t) / ramp_end)
            return log(fraction) if fraction > 0 else -inf

        return _RatePiece(left, right, peak, log_change)

    def plateau(left, right):
        return _RatePiece(left, right, peak, lambda _: 0.0)

    yield 0.0, ramp_end, ramp
    yield ramp_end, decline_start, plateau
    fall = _ArpsBranch(decline_start, peak, curve.decline_per_day, curve.b)
    yield decline_start, inf if terminal is None else terminal, partial(_branch_piece, fall, peak, offset)
    if terminal is not None:
        tail = _ArpsBranch(terminal, curve._terminal_rate, curve.terminal_decline_per_day, 0)
        yield terminal, inf, partial(_branch_piece, tail, curve._terminal_rate, offset)


def _thm_sections(curve, offset):
    q0 = curve.q0_bbl_day
    if isinstance(curve, decline.SegmentedTHM):
        segments = curve._segments
        for segment, following in zip(segments, (*curve.knots_days[1:], inf), strict=True):
            def make(left, right, segment=segment):
                return _RatePiece(left, right, q0,
                                  lambda t: -segment.state(offset + t - segment.start)[0])

            yield segment.start, following, make
        return

    def smooth(left, right):
        # The loss to the start of the piece is integrated once; each call adds the rest.
        opening = curve._decay(0, offset + left)

        def log_change(t):
            return -(opening + (curve._decay(offset + left, offset + t) if t > left else 0.0))

        return _RatePiece(left, right, q0, log_change)

    terminal = curve.terminal_start_days
    yield 0.0, inf if terminal is None else terminal, smooth
    if terminal is not None:
        yield terminal, inf, smooth


def _pieces(curve, start, end, *, productive=False, active_age=None, anchor=None):
    if isinstance(curve, (decline.ArpsProfile, decline.ProductionCurve, decline.SegmentedTHM)):
        first_day = anchor if isinstance(curve, decline.SegmentedTHM) else curve.anchor
        offset = (start - first_day).days
        if offset < 0:
            raise _ValueRejection("before_anchor", "start", start,
                                  f"the curve anchor {first_day} or later", unit="")
        if productive:
            offset = _active_age(active_age, offset, "primary_active_days")
        limit = getattr(curve, "end_days", None)
        if limit is not None and end > limit - offset:
            raise _ValueRejection("outside_profile", "horizon", offset + end,
                                  f"at most end_days {limit!r} of the curve", unit="days")
        sections = (_profile_sections if isinstance(curve, decline.ArpsProfile)
                    else _production_sections if isinstance(curve, decline.ProductionCurve)
                    else _thm_sections)
        return _elapsed_pieces(sections(curve, offset), offset, end)

    if isinstance(curve, decline.Schedule):
        offset = (start - curve.start).days
        if offset < 0:
            raise _ValueRejection("outside_schedule", "start", start,
                                  f"the schedule start {curve.start} or later", unit="")
        if productive:
            offset = _active_age(active_age, offset, "primary_active_days")
        if end > (curve.stop - curve.start).days - offset:
            raise _ValueRejection("outside_schedule", "horizon", end,
                                  f"an end by the schedule stop {curve.stop}", unit="days from start")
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
    offset = (start - curve.anchor).days
    if offset < 0:
        raise _ValueRejection("before_anchor", "start", start,
                              f"the curve anchor {curve.anchor} or later", unit="")
    if productive:
        offset = _active_age(active_age, offset, "primary_active_days")
        if late_bdf is not None and offset < (late_bdf.bdf_since - late_bdf.origin).days:
            raise _ValueRejection("outside_declared_bdf", "primary_active_days", offset,
                                  f"at least {(late_bdf.bdf_since - late_bdf.origin).days} days, "
                                  "the declared BDF age", unit="days")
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
        if piece.scale:
            reference = _log_quotient(piece.scale, threshold)
            before, after = piece.log_change(left), piece.log_change(right)
        else:  # A shut-in is at or below every positive limit.
            reference, before, after = -inf, 0.0, 0.0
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
        raise _ValueRejection("numeric_range", "rate times ratio", peak_rate + peak_ratio,
                              "a finite logarithm", unit="")
    try:
        integrand = stretched if piece.fractional_start and left == 0 else normalized
        area = _integrate(integrand, 0, 1)
    except WellkitError as exc:
        raise _ValueRejection(exc.code, "phase integral", getattr(exc, "value", None),
                              "a resolved integral of rate times ratio", unit="") from exc
    return log(piece.scale) + peak_rate + peak_ratio + log(width) + log(area)


def _volume(terms, factor_log):
    if not terms:
        return 0.0
    peak = max(terms)
    if not isfinite(peak):
        raise _ValueRejection("numeric_range", "interval volume", peak,
                              "a finite logarithm", unit="")
    area = fsum(exp(term - peak) for term in terms)
    try:
        value = exp(peak + factor_log + log(area))
    except OverflowError as exc:
        raise _ValueRejection("numeric_range", "interval volume", peak + factor_log + log(area),
                              "a natural logarithm within floating-point range", unit="") from exc
    if value == 0:
        raise _ValueRejection("numeric_range", "interval volume", value,
                              "a volume above 0 in floating point", unit="")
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
                raise _ValueRejection("numeric_range", "availability", fraction,
                                      "active days resolved in floating point", unit="")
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
            if not piece.scale:
                continue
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
    for name, month in (("start", start), ("horizon", horizon)):
        try:
            _first(month)
        except WellkitError as exc:
            raise _ValueRejection(exc.code, name, mp._given(month),
                                  "a first-of-month datetime.date", unit="") from exc
    if horizon <= start:
        raise _ValueRejection("invalid_interval", "horizon", horizon,
                              f"a month after start {start}", unit="")
    if not isinstance(primary, mp.PrimaryCurve):
        raise _ValueRejection("invalid_primary", "primary", type(primary).__name__,
                              "a PrimaryCurve with its rate unit", unit="")
    expected = "scf/day" if is_gas else "STB/day"
    if primary.rate_unit != expected:
        raise _ValueRejection("invalid_rate_unit", "primary.rate_unit", primary.rate_unit,
                              f"{expected!r}", unit="")
    basis = mp._gas_standard(gas_basis)
    try:
        availability = _availability_fraction(availability)
    except WellkitError as exc:
        raise _ValueRejection(exc.code, "availability", mp._given(availability),
                              "a fraction from 0 to 1", unit="") from exc
    if threshold is not None:
        limit_name = "minimum_rate_scf_day" if is_gas else "minimum_rate_bbl_day"
        rate = "scf/day" if is_gas else "STB/day"
        threshold = mp._checked(threshold, limit_name, "invalid_rate_limit",
                                f"a finite rate of 0 or more in {rate}", unit=rate)
    if clock is None:
        clock = ForecastClock("calendar")
    if (not isinstance(clock, ForecastClock) or type(clock.mode) is not str
            or clock.mode not in ("calendar", "productive")):
        raise _ValueRejection("invalid_clock", "clock", mp._given(clock),
                              "a ForecastClock with mode 'calendar' or 'productive'", unit="")
    productive = clock.mode == "productive"
    ages = (clock.primary_active_days, clock.hydrocarbon_active_days, clock.water_active_days)
    if not productive and any(age is not None for age in ages):
        raise _ValueRejection("invalid_clock_age", "clock", ages,
                              "no prior active days unless the mode is 'productive'", unit="")

    spans = tuple(_clock_spans(clock, start, horizon, availability, productive))
    end = spans[-1].right
    hydro_kind, water_kind = ("CGR", "WGR") if is_gas else ("GOR", "WOR")
    ratios = tuple(_ratio(spec, kind, start, end, productive=productive, active_age=age)
                   for spec, kind, age in zip((hydrocarbon, water), (hydro_kind, water_kind),
                                              ages[1:], strict=True))
    pieces = _pieces(primary.curve, start, end, productive=productive, active_age=ages[0],
                     anchor=primary.anchor)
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
