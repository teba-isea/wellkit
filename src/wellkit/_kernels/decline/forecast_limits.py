"""First definitive continuous-time cutoff of Arps curves or finite schedules."""
from ..._errors import WellkitError
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from math import exp, expm1, floor, fsum, isfinite, log, log1p

from .anchoring import reanchor
from .arps_general import Arps as GeneralModel
from .arps_monthly import Model as ExponentialModel
from .arps_schedule import Schedule

__all__ = ["LimitedRow", "LimitedForecast", "forecast_to_limits"]
_TIE_DAYS = 1e-9


def _number(value, *, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise WellkitError("expected explicit finite number, not missing/bool/text", code="invalid_number")
    try:
        value = float(value)
    except OverflowError:
        raise WellkitError("number exceeds finite range", code="invalid_number") from None
    if not isfinite(value) or (value <= 0 if positive else value < 0):
        raise WellkitError("invalid numeric parameter", code="invalid_number")
    return value


def _date(value):
    if type(value) is not date:
        raise WellkitError("expected datetime.date without time", code="invalid_date")
    return value


def _exprel(x):
    return 1.0 if x == 0 else expm1(x)/x


def _fraction(model, t):
    """Public reanchor at the preceding date, then a fractional-day extension."""
    whole = floor(t)
    local = reanchor(model, at=model.anchor+timedelta(days=whole))
    fraction = t-whole
    d, b, q = local.decline_per_day, getattr(local, "b", 0.0), local.q0_bbl_day
    if fraction:
        dt = d*fraction
        x = b*dt
        ratio = 1.0 if x == 0 else log1p(x)/x
        q *= exp(-dt*ratio)
        d /= 1+x
    if not isfinite(q) or q <= 0 or not isfinite(d):
        raise WellkitError("numeric_range: fractional rate/decline not representable", code="numeric_range")
    return q, d, b


def _partial(model, a, h):
    q, d, b = _fraction(model, a)
    if b == 0:
        x = d*h
        unit = h if x == 0 else (h*(-expm1(-x)/x) if isfinite(x) else 1/d)
    else:
        dh = d*h
        if not isfinite(dh):
            raise WellkitError("numeric_range: fractional integral exposure overflows", code="numeric_range")
        x = b*dh
        ratio = 1.0 if x == 0 else log1p(x)/x
        unit = h*ratio*_exprel(-(1-b)*dh*ratio)
    return q*unit


def _volume(model, a, z):
    if z <= a:
        return 0.0
    first, last = floor(a), floor(z)
    parts = []
    if first == last:
        parts.append(_partial(model, a, z-a))
    else:
        core_start = first if a == first else first+1
        if a != first:
            parts.append(_partial(model, a, core_start-a))
        if core_start < last:
            parts.append(model.volume(model.anchor+timedelta(days=core_start),
                                      model.anchor+timedelta(days=last)))
        if z != last:
            parts.append(_partial(model, last, z-last))
    value = fsum(parts)
    if not isfinite(value) or value <= 0:
        raise WellkitError("numeric_range: positive integral not representable", code="numeric_range")
    return value


@dataclass(frozen=True)
class LimitedRow:
    start: datetime
    stop: datetime
    duration_days: float
    volume_bbl: float
    cumulative_bbl: float
    rate_bbl_day: float  # left limit of the producing window, never a later reset
    partial_month: bool


@dataclass(frozen=True)
class LimitedForecast:
    start: date
    horizon: date
    stop: datetime
    elapsed_days: float
    causes: tuple[str, ...]
    not_reached: tuple[str, ...]
    volume_bbl: float
    rate_before_bbl_day: float | None
    rate_after_bbl_day: float
    historical_bbl: float | None
    total_bbl: float | None
    rows: tuple[LimitedRow, ...]


def forecast_to_limits(model, *, start: date, horizon: date,
             minimum_rate_bbl_day: float | None = None,
             time_limit: date | None = None,
             cumulative_limit_bbl: float | None = None,
             cumulative_basis: str | None = None,
             historical_bbl: float | None = None) -> LimitedForecast:
    """First inclusive q<=minimum, time>=limit or cumulative>=target; no restart.

    Rates are tested on individual curves, not monthly forecast rows. Both sides
    of schedule boundaries are inspected. Integration includes fractional days.
    """
    _date(start)
    _date(horizon)
    if horizon <= start:
        raise WellkitError("require start < horizon", code="invalid_window")
    if type(model) not in (ExponentialModel, GeneralModel, Schedule):
        raise WellkitError("only the two Arps Model types and Schedule are supported", code="invalid_model")
    if type(model) is Schedule:
        if start < model.start or horizon > model.stop:
            raise WellkitError("window outside schedule coverage", code="outside_schedule")
        pieces = []
        for segment in model.segments:
            a, z = max(start, segment.start), min(horizon, segment.stop)
            if a < z:
                curve = GeneralModel(segment.start, model.rate(segment.start),
                                     segment.decline_per_day, segment.b)
                pieces.append(((a-start).days, (z-start).days, reanchor(curve, at=a)))
    else:
        pieces = [(0, (horizon-start).days, reanchor(model, at=start))]
    duration = float((horizon-start).days)
    threshold = None if minimum_rate_bbl_day is None else _number(minimum_rate_bbl_day)
    time_days = None if time_limit is None else float(max(0, (_date(time_limit)-start).days))
    history, target = None, None
    if cumulative_limit_bbl is None:
        if cumulative_basis is not None or historical_bbl is not None:
            raise WellkitError("basis/history require an explicit cumulative limit", code="invalid_limits")
    else:
        target = _number(cumulative_limit_bbl)
        if cumulative_basis == "total":
            history = _number(historical_bbl)
            target = max(0.0, target-history)
        elif cumulative_basis != "incremental" or historical_bbl is not None:
            raise WellkitError("use incremental without history, or total with declared history", code="invalid_limits")
    configured = tuple(key for key, value in (("rate", threshold), ("time", time_days),
                                             ("cumulative", target)) if value is not None)
    accrued = []
    end, causes = duration, ()
    for begin, finish, curve in pieces:
        h = float(finish-begin)
        q, d, b = _fraction(curve, 0)
        candidates = {}
        if threshold is not None:
            if threshold >= q:
                crossing = 0.0
            elif threshold == 0 or d == 0:
                crossing = float('inf')
            else:
                relative = (q-threshold)/threshold
                loss = log1p(relative) if isfinite(relative) else log(q)-log(threshold)
                try:
                    crossing = loss*_exprel(b*loss)/d
                except OverflowError:
                    crossing = float('inf')
            candidates['rate'] = crossing
        if time_days is not None:
            candidates['time'] = max(0.0, time_days-begin)
        if target is not None:
            remaining = target-fsum(accrued)
            if remaining <= 0:
                crossing = 0.0
            else:
                ratio = remaining/q
                if ratio == 0:
                    raise WellkitError("numeric_range: cumulative root below float resolution", code="numeric_range")
                upper = min((h, *candidates.values()))
                if not isfinite(ratio) or upper == 0:
                    crossing = float('inf')
                elif d == 0:
                    crossing = ratio
                else:
                    unit = (GeneralModel(curve.anchor, 1.0, d, b) if b else
                            ExponentialModel(curve.anchor, 1.0, d))
                    full = _volume(unit, 0, upper)
                    if ratio > full:
                        crossing = upper if ratio-full <= 1e-12*ratio else float('inf')
                    else:
                        lo, hi = 0.0, upper
                        for _ in range(80):
                            mid = (lo+hi)/2
                            if _volume(unit, 0, mid) < ratio:
                                lo = mid
                            else:
                                hi = mid
                        crossing = (lo+hi)/2
                        actual = _volume(unit, 0, crossing)
                        if abs(actual-ratio) > 1e-10*ratio:
                            raise WellkitError("numeric_range: cumulative root not resolved to relative volume tolerance", code="numeric_range")
            candidates['cumulative'] = crossing
        candidates = {key: h if abs(value-h) <= _TIE_DAYS else value
                      for key, value in candidates.items()}
        earliest = min((h, *candidates.values()))
        hits = [key for key in configured if key in candidates
                and abs(candidates[key]-earliest) <= _TIE_DAYS]
        if hits:
            end = min(float(finish), begin+earliest)
            causes = tuple(key for key in configured if key in hits)
            break
        accrued.append(_volume(curve, 0, h))
    if threshold is not None and end == floor(end):
        right_rate = model.rate(start+timedelta(days=int(end)))
        if right_rate <= threshold and 'rate' not in causes:
            causes = tuple(key for key in configured if key == 'rate' or key in causes)
    if abs(end-duration) <= _TIE_DAYS:
        causes += ('horizon',)
    if not causes:
        causes = ('horizon',)
    origin = datetime.combine(start, time())
    stop = origin+timedelta(days=end)
    if end > 0 and stop == origin:
        raise WellkitError("numeric_range: cutoff is below datetime microsecond resolution", code="numeric_range")

    def sides(at):
        before, after = None, None
        for a, z, curve in pieces:
            if a < at <= z:
                before = _fraction(curve, at-a)[0]
            if a <= at < z:
                after = _fraction(curve, at-a)[0]
        if at == floor(at):
            after = model.rate(start+timedelta(days=int(at)))
        elif after is None:
            after = before
        if after is None or not isfinite(after) or after <= 0:
            raise WellkitError("numeric_range: right-side rate not representable", code="numeric_range")
        return before, after

    rows, volumes = [], []
    offset, current = 0.0, start
    while offset < end:
        if current.year == 9999 and current.month == 12:
            boundary = duration
        else:
            following = date(current.year+(current.month == 12), current.month % 12+1, 1)
            boundary = float((following-start).days)
        cell_end = min(end, boundary)
        increments = [_volume(curve, max(offset,a)-a, min(cell_end,z)-a)
                      for a, z, curve in pieces if max(offset,a) < min(cell_end,z)]
        value = fsum(increments)
        volumes.append(value)
        cumulative = fsum(volumes)
        if not isfinite(cumulative):
            raise WellkitError("numeric_range: cumulative volume overflows", code="numeric_range")
        rows.append(LimitedRow(origin+timedelta(days=offset), origin+timedelta(days=cell_end),
                               cell_end-offset, value, cumulative, sides(cell_end)[0],
                               current.day != 1 or cell_end != boundary or
                               (current.year == 9999 and current.month == 12)))
        offset = cell_end
        if offset < end:
            current = (origin+timedelta(days=offset)).date()
    volume = fsum(volumes)
    total = None if history is None else fsum((history, volume))
    if total is not None and not isfinite(total):
        raise WellkitError("numeric_range: total volume overflows", code="numeric_range")
    before, after = sides(end)
    return LimitedForecast(start, horizon, stop, end, causes, tuple(k for k in configured if k not in causes),
                  volume, before, after, history, total, tuple(rows))
