"""Calendar-month exponential Arps, using only Python's standard library."""
from calendar import monthrange
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Context, Decimal, localcontext
from fractions import Fraction
from math import exp, expm1, fsum, isfinite, nextafter, sqrt
from numbers import Rational, Real
from sys import float_info
from typing import Protocol

from ..._errors import WellkitError
from ..._validation import _iterable, point_out, shown


def _finite_number(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, Real):
        return False
    try:
        return isfinite(value)
    except OverflowError:
        return False


def _date(value: date) -> date:
    if type(value) is not date:
        raise WellkitError(f"expected datetime.date (no time component), got {shown(value)}", code="invalid_month")
    return value


def _next(month: date) -> date:
    if month.year == date.max.year and month.month == 12:
        raise WellkitError("month has no representable exclusive end", code="calendar_domain")
    return date(month.year + (month.month == 12), month.month % 12 + 1, 1)


def _first(month: date) -> date:
    _date(month)
    if month.day != 1:
        raise WellkitError(f"month must be its first calendar day, got {month}", code="invalid_month")
    return month


@dataclass(frozen=True)
class MonthlyVolume:
    month: date
    volume_bbl: float
    complete: bool = True


_FitInputs = Callable[[tuple[MonthlyVolume, ...], Sequence[float] | None], None]


@dataclass(frozen=True)
class Prepared:
    observations: tuple[MonthlyVolume, ...]
    anchor: date


def _tiny_exponential(q0: float, decline: float, offset: int, *, days: int = 0,
                      fraction: float = 1.0) -> float:
    """Evaluate only near binary64 underflow, with a single output rounding."""
    initial = Fraction(q0) if isinstance(q0, Rational) else Fraction(float(q0))
    if decline == 0:
        return float(initial * (days or 1) * Fraction(fraction))
    with localcontext(Context(prec=110)):
        d = Decimal(decline)
        rate = Decimal(initial.numerator) / Decimal(initial.denominator) * (-d * offset).exp()
        if not days:
            return float(rate)
        z = d * days
        if z < Decimal("1e-36"):
            # (1-exp(-z))/z = 1 - z/2 + z**2/6 + O(z**3).
            integral = days * (1 - z / 2 + z * z / 6)
        else:
            numerator = 1 - (-z).exp()
            if offset == 0 and numerator == 1:
                # The saturated integral approaches q0/D from below.
                # Preserve the side of the midpoint when its exact upper
                # bound is a binary64 tie.
                upper = initial * Fraction(fraction) / Fraction(decline)
                rounded = float(upper)
                if rounded > 0:
                    lower = nextafter(rounded, 0)
                    if upper == (Fraction(rounded) + Fraction(lower)) / 2:
                        return lower
                return rounded
            integral = numerator / d
        return float(rate * integral * Decimal(fraction))


def _reject_missing_months(reported: Sequence[date], first: date, last: date, period: str) -> None:
    """Refuse a gap and count it. reported holds sorted, distinct months from first through last."""
    missing = 12 * (last.year - first.year) + last.month - first.month + 1 - len(reported)
    if not missing:
        return
    absent = first
    for month in reported:
        if month != absent:
            break
        absent = _next(absent)
    count = "1 month is" if missing == 1 else f"{missing} months are"
    raise WellkitError(
        f"{count} missing from {period}, {first} through {last}. The first is {absent}",
        code="missing_month",
    )


def _validate_window(start: date | None, stop: date | None) -> None:
    if start is not None:
        _first(start)
    if stop is not None:
        _first(stop)
    if start is not None and stop is not None and start >= stop:
        raise WellkitError("empty or reversed window", code="invalid_window")


def _in_window(month: date, start: date | None, stop: date | None) -> bool:
    return (start is None or start <= month) and (stop is None or month < stop)


def _validate_volume(obs: MonthlyVolume) -> None:
    if obs.complete is not True:
        raise WellkitError(f"explicit partial month {obs.month}", code="partial_month")
    if not _finite_number(obs.volume_bbl) or obs.volume_bbl < 0:
        raise WellkitError(f"measured volumes must be finite and nonnegative, got {shown(obs.volume_bbl)} "
                           f"in {obs.month}", code="invalid_volume")


def _first_zero(observations: Sequence[MonthlyVolume]) -> date | None:
    return next((obs.month for obs in observations if obs.volume_bbl == 0), None)


def prepare(observations, *, start: date | None = None,
            stop: date | None = None) -> Prepared:
    """Select complete months in [start, stop), preserving measured zeros."""
    _validate_window(start, stop)
    selected = []
    seen = set()
    for index, obs in enumerate(_iterable(observations, "observations", code="invalid_observation")):
        if not isinstance(obs, MonthlyVolume):
            raise WellkitError("observations must contain MonthlyVolume records, but row "
                               f"{index} is {shown(obs)}", code="invalid_observation")
        try:
            _first(obs.month)
        except WellkitError as error:
            point_out(error, f"observation in row {index}")
            raise
        if not _in_window(obs.month, start, stop):
            continue
        if obs.month in seen:
            raise WellkitError(f"duplicate month {obs.month}", code="duplicate_month")
        seen.add(obs.month)
        _validate_volume(obs)
        selected.append(obs)
    selected.sort(key=lambda obs: obs.month)
    if not selected:
        raise WellkitError("no monthly observations in preparation window", code="insufficient_data")
    return Prepared(tuple(selected), start or selected[0].month)


@dataclass(frozen=True)
class Model:
    anchor: date
    q0_bbl_day: float
    decline_per_day: float

    def __post_init__(self):
        _date(self.anchor)
        if not _finite_number(self.q0_bbl_day) or self.q0_bbl_day <= 0:
            raise WellkitError("q0 must be finite and positive", code="invalid_model")
        if not _finite_number(self.decline_per_day) or self.decline_per_day < 0:
            raise WellkitError("D must be finite and nonnegative", code="invalid_model")

    def rate(self, at: date) -> float:
        _date(at)
        if at < self.anchor:
            raise WellkitError("date precedes model anchor", code="before_anchor")
        q0 = float(self.q0_bbl_day)
        if q0 == 0:
            return 0.0
        exponent = -float(self.decline_per_day) * (at - self.anchor).days
        decay = exp(exponent)
        if decay < float_info.min:
            return _tiny_exponential(self.q0_bbl_day, float(self.decline_per_day),
                                     (at - self.anchor).days)
        return q0 * decay

    def volume(self, start: date, stop: date) -> float:
        return self._scaled_volume(start, stop, 1.0)

    def _scaled_volume(self, start: date, stop: date, fraction: float) -> float:
        _date(start)
        _date(stop)
        if stop <= start:
            raise WellkitError("volume interval must have positive duration", code="invalid_interval")
        days = (stop - start).days
        d = float(self.decline_per_day)
        integral = days if d == 0 else -expm1(-d * days) / d
        rate = self.rate(start)
        if fraction == 0:
            return 0.0
        volume = rate * integral * fraction
        if rate < float_info.min or volume < float_info.min:
            volume = _tiny_exponential(self.q0_bbl_day, d, (start - self.anchor).days,
                                       days=days, fraction=fraction)
        if not isfinite(volume):
            raise WellkitError("volume exceeds floating-point range", code="numeric_range")
        return volume


class FitError(WellkitError):
    """No trustworthy finite fit within the specified identification limits."""


@dataclass(frozen=True)
class FitResult:
    model: Model
    sse_bbl2: float
    max_decline_per_day: float
    at_zero_boundary: bool
    identification: str


def _validate_max_decline(upper: float) -> None:
    if not _finite_number(upper) or upper <= 0:
        raise WellkitError("max_decline_per_day must be finite and positive", code="invalid_model")


def fit(data: Prepared, *, start: date | None = None,
        stop: date | None = None, max_decline_per_day: float = 1.0,
        _on_fit_inputs: _FitInputs | None = None) -> FitResult:
    """Unweighted monthly-volume least squares; profile q0 analytically.

    Search D in [0, max_decline_per_day]. Raise FitError at the upper bound
    or when the numerical profile is indistinguishable from a flat profile.
    """
    # Revalidate even manually constructed Prepared instances.
    checked = prepare(data.observations, start=data.anchor)
    if checked != data:
        raise WellkitError("Prepared must be sorted with a valid anchor", code="invalid_observation")
    data = prepare(data.observations, start=start or data.anchor, stop=stop)
    zero = _first_zero(data.observations)
    if zero is not None:
        raise FitError(f"measured zero inside fit window, first in {zero}", code="measured_zero")
    if len(data.observations) < 3:
        raise FitError(f"at least three positive monthly observations required, got {len(data.observations)}", code="insufficient_data")
    upper = max_decline_per_day
    _validate_max_decline(upper)
    y = [o.volume_bbl for o in data.observations]
    scale = max(y)
    y = [v / scale for v in y]
    intervals = [((o.month - data.anchor).days, (_next(o.month) - o.month).days)
                 for o in data.observations]
    # Shift profiling to first observation to avoid underflow for a distant anchor.
    shift = intervals[0][0]
    if _on_fit_inputs is not None:
        _on_fit_inputs(data.observations, None)

    def profile(d):
        a = [exp(-d * (t - shift)) * (n if d == 0 else -expm1(-d * n) / d)
             for t, n in intervals]
        norm = fsum(v*v for v in a)
        if not norm or not isfinite(norm):
            raise FitError("profile underflow/overflow", code="numeric_range")
        q = fsum(v*w for v, w in zip(a, y)) / norm
        sse = fsum((q*v-w)**2 for v, w in zip(a, y))
        return sse, q

    # Resolve small declines independently of the chosen upper bound, then
    # refine every sampled local minimum; no log-rate regression is performed.
    grid = sorted({0.0, upper, *(upper*i/256 for i in range(1, 256)),
                   *(upper*2.0**(-i) for i in range(1, 53))})
    values = [profile(d)[0] for d in grid]
    if max(values) - min(values) <= 1e-14 * fsum(v*v for v in y):
        raise FitError("D is numerically unidentifiable within search limits", code="unidentifiable")
    candidates = [(values[0], 0.0), (values[-1], upper)]
    ratio = (sqrt(5)-1)/2
    for i in range(1, len(grid)-1):
        if values[i] <= values[i-1] and values[i] <= values[i+1]:
            lo, hi = grid[i-1], grid[i+1]
            x = hi-ratio*(hi-lo)
            z = lo+ratio*(hi-lo)
            fx, fz = profile(x)[0], profile(z)[0]
            for _ in range(100):
                if fx < fz:
                    hi, z, fz = z, x, fx
                    x = hi-ratio*(hi-lo)
                    fx = profile(x)[0]
                else:
                    lo, x, fx = x, z, fz
                    z = lo+ratio*(hi-lo)
                    fz = profile(z)[0]
            d = (lo+hi)/2
            candidates.append((profile(d)[0], d))
    sse, d = min(candidates)
    # Treat roundoff-level improvements over an exact constant as D=0.
    if values[0] <= 1e-28 and sse <= values[0]:
        d, sse = 0.0, values[0]
    if d >= upper * (1-1e-8):
        raise FitError("D reaches upper search limit; enlarge limit or review identification",
                       code="upper_boundary")
    try:
        q0 = profile(d)[1] * scale * exp(d * shift)
        model = Model(data.anchor, q0, d)
        total = sse * scale * scale
        if not isfinite(total):
            raise WellkitError("nonfinite SSE", code="numeric_range")
    except (OverflowError, ValueError) as exc:
        raise FitError("finite q0/SSE cannot be identified at requested anchor", code="numeric_range") from exc
    return FitResult(model, total, upper, d == 0,
                     "bounded numerical profile; no confidence interval or uniqueness guarantee")


@dataclass(frozen=True)
class ForecastRow:
    month_end: date
    volume_bbl: float
    cumulative_bbl: float
    rate_bbl_day: float


def _forecast_start(as_of: date, months: int) -> date:
    """Return the first projected day when every requested month has an end."""
    _date(as_of)
    if as_of.day != monthrange(as_of.year, as_of.month)[1]:
        raise WellkitError("as_of must be a month end", code="invalid_month")
    if type(months) is not int or months < 0:
        raise WellkitError("months must be a nonnegative integer", code="invalid_horizon")
    start = _next(as_of)
    if months > (date.max.year - start.year) * 12 + 12 - start.month:
        raise WellkitError("forecast end exceeds the calendar domain", code="calendar_domain")
    return start


class _Curve(Protocol):
    def rate(self, at: date, /) -> float: ...
    def volume(self, start: date, stop: date, /) -> float: ...


def forecast(model: _Curve, *, as_of: date, months: int) -> tuple[ForecastRow, ...]:
    """Initial zero-increment row, followed by full calendar-month integrals.

    A close label denotes the instant immediately after that calendar day.
    """
    if not (callable(getattr(model, "rate", None)) and callable(getattr(model, "volume", None))):
        raise WellkitError("model must be a decline curve with rate and volume", code="invalid_model")
    start = _forecast_start(as_of, months)
    rows = []
    cumulative = 0.0
    try:
        for index in range(months + 1):
            stop = _next(start) if index else start
            volume = model.volume(start, stop) if index else 0.0
            cumulative = fsum((cumulative, volume))
            rate = model.rate(stop)
            if not all(map(isfinite, (volume, cumulative, rate))):
                raise WellkitError("nonfinite monthly projection", code="numeric_range")
            rows.append(ForecastRow(stop - timedelta(days=1), volume, cumulative, rate))
            start = stop
    except OverflowError as exc:
        raise WellkitError("monthly projection exceeds floating-point range", code="numeric_range") from exc
    return tuple(rows)
