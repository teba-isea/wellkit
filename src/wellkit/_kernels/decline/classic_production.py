"""Continuous startup stages and rate-limited classical Arps inversion."""

from dataclasses import dataclass, field
from datetime import date
from math import expm1, fsum, isclose, isfinite, log, log1p

from ..._errors import WellkitError
from .arps_general import Arps, _state_at, _unit_integral


def _got(value):
    # repr() of a huge int raises; describe it by size instead.
    if type(value) is int and value.bit_length() > 128:
        return f"a {value.bit_length()}-bit integer"
    return repr(value) if type(value) in (int, float, type(None)) else type(value).__name__


def _number(value, field, *, positive=False):
    if isinstance(value, bool) or not isinstance(value, (float, int)):
        raise WellkitError(f"{field} must be a finite number, got {_got(value)}",
                           code="invalid_number", field=field)
    try:
        number = float(value)
    except OverflowError:
        number = float("inf")
    if not isfinite(number) or number < 0 or (positive and number == 0):
        qualifier = "positive" if positive else "nonnegative"
        raise WellkitError(f"{field} must be finite and {qualifier}, got {_got(value)}",
                           code="invalid_number", field=field)
    return number


def _date(value, field=None):
    if type(value) is not date:
        raise WellkitError(f"expected {field or 'a date'} as datetime.date without a time component, "
                           f"got {_got(value)}", code="invalid_date", field=field)
    return value


def _elapsed(value, field="elapsed_days"):
    if isinstance(value, (float, int)) and not isinstance(value, bool) and value < 0:
        raise WellkitError(f"{field} must be at least 0 days, got {_got(value)}",
                           code="invalid_time", field=field)
    return _number(value, field)


def _b(value):
    b = _number(value, "b")
    if b > 1:
        raise WellkitError(f"b must be in [0, 1], got {b!r}", code="invalid_b", field="b")
    return b


def _decline_bounds(value):
    try:
        lower, upper = value
        lower = _number(lower, "lower_decline_per_day")
        upper = _number(upper, "upper_decline_per_day", positive=True)
    except (TypeError, ValueError):
        raise WellkitError("decline_bounds_per_day must be two finite bounds in 1/day, the lower "
                           "one nonnegative and the upper one positive",
                           code="invalid_bounds", field="decline_bounds_per_day") from None
    if lower >= upper:
        raise WellkitError(f"decline_bounds_per_day must increase, got ({lower!r}, {upper!r}) 1/day",
                           code="invalid_bounds", field="decline_bounds_per_day")
    return lower, upper


def _finite(value):
    if not isfinite(value):
        raise WellkitError("result exceeds floating-point range", code="numeric_range")
    return value


@dataclass(frozen=True)
class Ramp:
    """Linear startup from initial_rate_bbl_day to the curve's q0_bbl_day."""

    initial_rate_bbl_day: float
    duration_days: float

    def __post_init__(self):
        object.__setattr__(self, "initial_rate_bbl_day",
                           _number(self.initial_rate_bbl_day, "initial_rate_bbl_day"))
        object.__setattr__(self, "duration_days",
                           _number(self.duration_days, "duration_days", positive=True))


@dataclass(frozen=True)
class Plateau:
    """Constant rate q0_bbl_day between the startup ramp and the decline."""

    duration_days: float

    def __post_init__(self):
        object.__setattr__(self, "duration_days",
                           _number(self.duration_days, "duration_days", positive=True))


@dataclass(frozen=True)
class ProductionCurve:
    """Continuous ramp, plateau and Arps decline on an elapsed-day clock."""

    anchor: date
    q0_bbl_day: float
    decline_per_day: float
    b: float
    ramp: Ramp | None = field(default=None, kw_only=True)
    plateau: Plateau | None = field(default=None, kw_only=True)
    terminal_decline_per_day: float | None = field(default=None, kw_only=True)
    _ramp_end: float = field(init=False, repr=False, compare=False)
    _decline_start: float = field(init=False, repr=False, compare=False)
    _terminal_start: float | None = field(init=False, repr=False, compare=False)
    _terminal_rate: float | None = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        _date(self.anchor, "anchor")
        peak = _number(self.q0_bbl_day, "q0_bbl_day", positive=True)
        decline = _number(self.decline_per_day, "decline_per_day")
        b = _b(self.b)
        if self.ramp is not None and type(self.ramp) is not Ramp:
            raise WellkitError(f"ramp must be a Ramp or None, got {_got(self.ramp)}",
                               code="invalid_ramp", field="ramp")
        if self.ramp is not None and self.ramp.initial_rate_bbl_day > peak:
            raise WellkitError(f"ramp.initial_rate_bbl_day must be at most q0_bbl_day {peak!r} "
                               f"bbl/day, got {self.ramp.initial_rate_bbl_day!r}",
                               code="invalid_ramp", field="ramp.initial_rate_bbl_day")
        if self.plateau is not None and type(self.plateau) is not Plateau:
            raise WellkitError(f"plateau must be a Plateau or None, got {_got(self.plateau)}",
                               code="invalid_plateau", field="plateau")
        ramp_end = self.ramp.duration_days if self.ramp else 0.0
        plateau_days = self.plateau.duration_days if self.plateau else 0.0
        decline_start = _finite(ramp_end + plateau_days)
        if plateau_days and decline_start <= ramp_end:
            raise WellkitError("plateau width is lost at the ramp end", code="numeric_range")

        terminal = self.terminal_decline_per_day
        terminal_start = terminal_rate = None
        if terminal is not None:
            terminal = _number(terminal, "terminal_decline_per_day")
            if not (b > 0 and 0 < terminal < decline):
                raise WellkitError(
                    f"terminal_decline_per_day needs b > 0 and a value above 0 and below "
                    f"decline_per_day {decline!r} 1/day, got {terminal!r} 1/day with b={b!r}",
                    code="invalid_terminal_decline", field="terminal_decline_per_day")
            denominator = b * terminal
            relative_drop = (decline - terminal) / decline
            switch_age = relative_drop / denominator if denominator else (relative_drop / b) / terminal
            terminal_start = _finite(decline_start + switch_age)
            if terminal_start <= decline_start:
                raise WellkitError("terminal knot is lost on the elapsed-day clock", code="numeric_range")
            terminal_rate, switch_decline = _state_at(peak, decline, b, terminal_start - decline_start)
            if not isclose(switch_decline, terminal, rel_tol=2e-12, abs_tol=0):
                raise WellkitError("terminal age lacks precision on the elapsed-day clock",
                                   code="numeric_range")
        object.__setattr__(self, "q0_bbl_day", peak)
        object.__setattr__(self, "decline_per_day", decline)
        object.__setattr__(self, "b", b)
        object.__setattr__(self, "terminal_decline_per_day", terminal)
        object.__setattr__(self, "_ramp_end", ramp_end)
        object.__setattr__(self, "_decline_start", decline_start)
        object.__setattr__(self, "_terminal_start", terminal_start)
        object.__setattr__(self, "_terminal_rate", terminal_rate)

    @property
    def decline_start_days(self):
        """Elapsed day at the start of the Arps decline."""
        return self._decline_start

    @property
    def terminal_start_days(self):
        """Elapsed day at the terminal switch, if specified."""
        return self._terminal_start

    def _ramp_rate(self, days):
        initial = self.ramp.initial_rate_bbl_day
        return initial + (self.q0_bbl_day - initial) * (days / self._ramp_end)

    def rate_at_days(self, elapsed_days):
        """Instantaneous rate in bbl/day."""
        days = _elapsed(elapsed_days)
        if days < self._ramp_end:
            return self._ramp_rate(days)
        if days < self._decline_start:
            return self.q0_bbl_day
        if self._terminal_start is not None and days >= self._terminal_start:
            return _state_at(self._terminal_rate, self.terminal_decline_per_day, 0,
                             days - self._terminal_start)[0]
        return _state_at(self.q0_bbl_day, self.decline_per_day, self.b,
                         days - self._decline_start)[0]

    def volume_between_days(self, start, stop):
        """Direct integration in bbl over an elapsed-day interval."""
        start, stop = _elapsed(start, "start"), _elapsed(stop, "stop")
        if stop < start:
            raise WellkitError(f"stop must be at least start {start!r} days, got {stop!r}",
                               code="invalid_interval", field="stop")
        if stop == start:
            return 0.0
        parts = []
        left, right = start, min(stop, self._ramp_end)
        if left < right:
            q_left, q_right = self._ramp_rate(left), self._ramp_rate(right)
            parts.append((q_left + (q_right - q_left) / 2) * (right - left))
        left, right = max(start, self._ramp_end), min(stop, self._decline_start)
        if left < right:
            parts.append(self.q0_bbl_day * (right - left))
        left = max(start, self._decline_start)
        right = stop if self._terminal_start is None else min(stop, self._terminal_start)
        if left < right:
            rate, decline = _state_at(self.q0_bbl_day, self.decline_per_day, self.b,
                                      left - self._decline_start)
            parts.append(rate * _unit_integral(decline, self.b, right - left))
        if self._terminal_start is not None and stop > self._terminal_start:
            left = max(start, self._terminal_start)
            rate = self.rate_at_days(left)
            parts.append(rate * _unit_integral(self.terminal_decline_per_day, 0, stop - left))
        try:
            return _finite(fsum(parts))
        except OverflowError:
            raise WellkitError("volume exceeds floating-point range", code="numeric_range") from None

    def cumulative_at_days(self, elapsed_days):
        """Cumulative surface volume in bbl since elapsed day zero."""
        return self.volume_between_days(0, elapsed_days)

    def rate(self, at: date) -> float:
        """Instantaneous rate in bbl/day at the start of a calendar date."""
        return self.rate_at_days(self._days(at, "at"))

    def volume(self, start: date, stop: date) -> float:
        """Surface volume in bbl between the starts of two calendar dates."""
        return self.volume_between_days(self._days(start, "start"), self._days(stop, "stop"))

    def _days(self, at, field):
        days = (_date(at, field) - self.anchor).days
        if days < 0:
            raise WellkitError(f"{field} must be on or after anchor {self.anchor}, got {at}",
                               code="before_anchor", field=field)
        return days


@dataclass(frozen=True)
class TargetEUR:
    """Historical and projected volumes at the stated rate cutoff."""

    model: Arps
    historical_bbl: float
    remaining_bbl: float
    total_bbl: float
    elapsed_days: float
    end_rate_bbl_day: float
    residual_bbl: float


def solve_target_eur(*, anchor: date, historical_bbl: float, target_total_bbl: float,
                     q0_bbl_day: float, b: float, minimum_rate_bbl_day: float,
                     decline_bounds_per_day: tuple[float, float]) -> TargetEUR:
    """Solve initial nominal Arps decline from total volume at a positive rate floor."""
    _date(anchor, "anchor")
    history = _number(historical_bbl, "historical_bbl")
    target = _number(target_total_bbl, "target_total_bbl")
    q0 = _number(q0_bbl_day, "q0_bbl_day", positive=True)
    floor = _number(minimum_rate_bbl_day, "minimum_rate_bbl_day")
    b = _b(b)
    lower, upper = _decline_bounds(decline_bounds_per_day)
    if floor == 0:
        raise WellkitError("minimum_rate_bbl_day must be above 0 bbl/day: a zero rate has no finite "
                           "crossing", code="asymptotic_target", field="minimum_rate_bbl_day")
    if floor == q0:
        raise WellkitError(f"minimum_rate_bbl_day equals q0_bbl_day ({q0!r} bbl/day), so the "
                           "crossing does not identify the decline",
                           code="ambiguous_target", field="minimum_rate_bbl_day")
    if floor > q0:
        raise WellkitError(f"minimum_rate_bbl_day ({floor!r} bbl/day) must be below q0_bbl_day "
                           f"({q0!r} bbl/day)", code="infeasible_target",
                           field="minimum_rate_bbl_day")
    if target <= history:
        raise WellkitError(f"target_total_bbl ({target!r} bbl) must be above historical_bbl "
                           f"({history!r} bbl)", code="infeasible_target", field="target_total_bbl")

    relative_drop = (q0 - floor) / floor
    log_drop = log1p(relative_drop) if isfinite(relative_drop) else log(q0) - log(floor)
    exponent = (1 - b) * log_drop
    factor = -expm1(-exponent) / (1 - b) if exponent else log_drop
    remaining_target = target - history
    decline = _finite((q0 / remaining_target) * factor)
    if not lower <= decline <= upper:
        # Arithmetic inversion may shift a feasible boundary solution by an ulp.
        boundary = lower if decline < lower else upper
        if not isclose(decline, boundary, rel_tol=4e-15, abs_tol=0):
            raise WellkitError(f"target_total_bbl requires a decline of {decline!r} 1/day, outside "
                               f"decline_bounds_per_day ({lower!r}, {upper!r})",
                               code="infeasible_target", field="decline_bounds_per_day")
        decline = boundary
    if decline == 0:
        raise WellkitError("solved decline has no representable positive value", code="numeric_range")
    try:
        power = b * log_drop
        elapsed = _finite((expm1(power) / b if power else log_drop) / decline)
    except OverflowError:
        raise WellkitError("cutoff age exceeds floating-point range", code="numeric_range") from None
    model = Arps(anchor, q0, decline, b)
    rate = _state_at(q0, decline, b, elapsed)[0]
    remaining = _finite(q0 * _unit_integral(decline, b, elapsed))
    total = _finite(history + remaining)
    if elapsed <= 0 or not isclose(rate, floor, rel_tol=2e-10, abs_tol=0) or not isclose(
            remaining, remaining_target, rel_tol=2e-10, abs_tol=0):
        raise WellkitError("forward check at the rate floor did not reproduce the target",
                           code="numeric_range")
    return TargetEUR(model, history, remaining, total, elapsed, rate, total - target)
