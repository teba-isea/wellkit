"""Segmented Arps profile on a continuous elapsed-day clock."""

from bisect import bisect_right
from dataclasses import dataclass, field
from datetime import date
from math import exp, expm1, frexp, fsum, isclose, isfinite, ldexp, log, log1p
from sys import float_info

from ..._errors import WellkitError
from .arps_general import _log_ratio
from .classic_production import _got


def _number(value: float, name: str, code: str, unit: str) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            number = float(value)
            if isfinite(number):
                return number
        except OverflowError:
            pass
    raise WellkitError(f"{name} must be a finite number in {unit}, got {_got(value)}",
                       code=code, field=name)


def _date(value: date, name: str) -> date:
    if type(value) is not date:
        raise WellkitError(f"{name} must be a datetime.date without a time, got {_got(value)}",
                           code="invalid_date", field=name)
    return value


def _age(value: float, name: str = "elapsed_days") -> float:
    number = _number(value, name, "invalid_time", "days")
    if number < 0:
        raise WellkitError(f"{name} must be at least 0 days, got {number!r}",
                           code="invalid_time", field=name)
    return number


def _exp_result(exponent: float, quantity: str) -> float:
    try:
        return exp(exponent)
    except OverflowError:
        raise WellkitError(f"{quantity} exceeds floating-point range", code="numeric_range") from None


@dataclass(frozen=True)
class ArpsDiagnostics:
    """Local nominal daily decline, global-age beta, and Arps exponent."""

    decline_per_day: float
    beta: float
    b: float | None


@dataclass(frozen=True)
class ArpsSegment:
    """A segment from at_days. An omitted value is inherited from the segment before."""

    at_days: float
    q0_bbl_day: float | None = field(default=None, kw_only=True)
    decline_per_day: float | None = field(default=None, kw_only=True)
    b: float | None = field(default=None, kw_only=True)

    def __post_init__(self):
        age = _number(self.at_days, "at_days", "invalid_transition", "days")
        if age <= 0:
            raise WellkitError(f"at_days must be above 0 days, got {age!r}",
                               code="invalid_transition", field="at_days")
        object.__setattr__(self, "at_days", age)
        for name, unit in (("q0_bbl_day", "bbl/day"), ("decline_per_day", "1/day"),
                           ("b", "dimensionless units")):
            value = getattr(self, name)
            if value is not None:
                object.__setattr__(self, name, _number(value, name, "invalid_transition", unit))
        if self.q0_bbl_day is not None and self.q0_bbl_day < 0:
            raise WellkitError(f"q0_bbl_day must be at least 0 bbl/day, got {self.q0_bbl_day!r}",
                               code="invalid_transition", field="q0_bbl_day")


@dataclass(frozen=True)
class _ArpsBranch:
    start: float
    rate: float
    decline: float
    b: float

    def _shape(self, age: float, decline: float) -> tuple[float, float, float]:
        exposure = decline * age
        shape = self.b * exposure
        if not isfinite(shape):
            raise WellkitError("scaled age exceeds floating-point range", code="numeric_range")
        ratio = _log_ratio(shape)
        loss = log1p(shape) / self.b if shape > 0.5 else exposure * ratio
        return loss, ratio, shape

    def state(self, age: float) -> tuple[float, float]:
        loss, _, shape = self._shape(age, self.decline)
        return loss, self.decline / (1 + shape)

    def _rate_from_loss(self, loss: float) -> float:
        if -700 < loss < 700:
            value = self.rate * exp(-loss)
            if not isfinite(value):
                raise WellkitError("rate exceeds floating-point range", code="numeric_range")
            return value
        return _exp_result(log(self.rate) - loss, "rate")

    def rate_at(self, age: float) -> float:
        if not self.rate:
            return 0.0
        loss, _ = self.state(age)
        return self._rate_from_loss(loss)

    def volume(self, age: float, width: float) -> float:
        if not self.rate:
            return 0.0
        loss, decline = self.state(age)
        increment, ratio, _ = self._shape(width, decline)
        power = (self.b - 1) * increment
        if not isfinite(power):
            raise WellkitError("integral exponent exceeds floating-point range", code="numeric_range")
        if abs(loss) < 700 and power < 700:
            mean = expm1(power) / power if power else 1.0
            local_rate = self.rate * exp(-loss)
            effective_width = width * (ratio * mean)
            volume = local_rate * effective_width
            if (float_info.min <= local_rate < float("inf")
                    and float_info.min <= effective_width < float("inf")):
                if not isfinite(volume):
                    raise WellkitError("volume exceeds floating-point range", code="numeric_range")
                if volume >= float_info.min:
                    return volume
        # Evaluate the same integral in log space if a factor leaves normal float range.
        log_mean = (power + log(-expm1(-power)) - log(power) if power > 1
                    else log(expm1(power) / power) if power else 0.0)
        try:
            exponent = fsum((log(self.rate), -loss, log(width), log(ratio), log_mean))
        except OverflowError:
            raise WellkitError("volume exceeds floating-point range", code="numeric_range") from None
        return _exp_result(exponent, "volume")

    def age_at_rate(self, rate: float) -> float:
        difference = self.rate - rate
        if abs(difference) <= self.rate * 0.5:
            loss = -log1p(-difference / self.rate)
        else:
            loss = log(self.rate) - log(rate)
        shape = self.b * loss
        if shape > 700:
            age = _exp_result(shape - log(abs(self.b)) - log(abs(self.decline)), "inverse age")
        else:
            exposure = loss * (expm1(shape) / shape if shape else 1.0)
            age = exposure / self.decline
        if not isfinite(age) or age <= 0:
            raise WellkitError("inverse age is outside floating-point range", code="numeric_range")
        return age


def _splice(previous: _ArpsBranch, age: float, b: float,
            decline: float | None = None) -> _ArpsBranch:
    loss, local_decline = previous.state(age - previous.start)
    rate = previous._rate_from_loss(loss)
    if rate <= 0 or (previous.decline and not local_decline):
        raise WellkitError("incoming splice state rounds to zero", code="numeric_range")
    return _ArpsBranch(age, rate, local_decline if decline is None else decline, b)


def _terminal(previous: _ArpsBranch, target: float) -> _ArpsBranch:
    if not 0 < target <= previous.decline or (target < previous.decline and not previous.b):
        limit = ("at most" if previous.b > 0 else "equal to")
        raise WellkitError(
            f"terminal_decline_per_day must be above 0 and {limit} {previous.decline!r} 1/day, "
            f"the decline of the last segment (b={previous.b!r}), got {target!r} 1/day",
            code="invalid_terminal_decline", field="terminal_decline_per_day")
    if target == previous.decline:
        return _ArpsBranch(previous.start, previous.rate, target, 0.0)

    drop = (previous.decline - target) / previous.decline
    shape, shape_exp = frexp(previous.b)
    floor, floor_exp = frexp(target)
    try:
        age = previous.start + ldexp(drop / (shape * floor), -shape_exp - floor_exp)
    except OverflowError:
        age = float("inf")
    if not isfinite(age) or age <= previous.start:
        raise WellkitError("terminal knot is outside elapsed-day precision", code="numeric_range")
    branch = _splice(previous, age, 0.0)
    if not isclose(branch.decline, target, rel_tol=2e-12):
        raise WellkitError("terminal decline is unresolved on the elapsed-day clock",
                           code="numeric_range")
    return _ArpsBranch(branch.start, branch.rate, target, 0.0)


def _check_branch(branch: _ArpsBranch, code: str, where: str) -> None:
    rate, decline, b = branch.rate, branch.decline, branch.b
    if rate < 0:
        name, limit = "q0_bbl_day", f"must be at least 0 bbl/day, got {rate!r}"
    elif rate == 0 and (decline or b):
        name = "decline_per_day" if decline else "b"
        limit = (f"must be 0 when q0_bbl_day is 0 bbl/day, got {getattr(branch, name.split('_')[0])!r}"
                 + (" 1/day" if decline else ""))
    elif b > 0 and decline < 0:
        name, limit = "b", f"must be at most 0 when decline_per_day is {decline!r} 1/day, got {b!r}"
    elif b < 0 and decline >= 0:
        name, limit = "b", f"must be at least 0 when decline_per_day is {decline!r} 1/day, got {b!r}"
    else:
        return
    raise WellkitError(f"{where}{name} {limit}", code=code, field=where + name)


@dataclass(frozen=True)
class ArpsProfile:
    """Arps rate and volume over one or more segments with fractional elapsed days.

    Rates are in bbl/day, volumes in bbl and nominal declines in 1/day. A
    negative decline is growth.
    """

    anchor: date
    q0_bbl_day: float
    decline_per_day: float
    b: float
    segments: tuple[ArpsSegment, ...] = field(default=(), kw_only=True)
    end_days: float | None = field(default=None, kw_only=True)
    terminal_decline_per_day: float | None = field(default=None, kw_only=True)
    _branches: tuple[_ArpsBranch, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        _date(self.anchor, "anchor")
        for name, unit in (("q0_bbl_day", "bbl/day"), ("decline_per_day", "1/day"),
                           ("b", "dimensionless units")):
            object.__setattr__(self, name, _number(getattr(self, name), name, "invalid_model", unit))
        end = self.end_days
        if end is not None:
            end = _age(end, "end_days")
            if end == 0:
                raise WellkitError("end_days must be above 0 days, got 0.0",
                                   code="invalid_time", field="end_days")
            object.__setattr__(self, "end_days", end)
        first = _ArpsBranch(0.0, self.q0_bbl_day, self.decline_per_day, self.b)
        _check_branch(first, "invalid_model", "")
        if type(self.segments) is not tuple:
            raise WellkitError(f"segments must be a tuple of ArpsSegment records, got {_got(self.segments)}",
                               code="invalid_transition", field="segments")

        branches = [first]
        for index, segment in enumerate(self.segments):
            previous = branches[-1]
            where = f"segments[{index}]."
            if type(segment) is not ArpsSegment:
                raise WellkitError(f"segments[{index}] must be an ArpsSegment, got {_got(segment)}",
                                   code="invalid_transition", field=f"segments[{index}]")
            if segment.at_days <= previous.start or (end is not None and segment.at_days >= end):
                limit = f"above {previous.start!r}" + (f" and below {end!r}" if end is not None else "")
                raise WellkitError(f"{where}at_days must be {limit} days, got {segment.at_days!r}",
                                   code="invalid_transition", field=where + "at_days")
            age = segment.at_days - previous.start
            rate = segment.q0_bbl_day
            decline, b = segment.decline_per_day, segment.b
            if rate == 0:
                decline = 0.0 if decline is None else decline
                b = 0.0 if b is None else b
            else:
                if rate is None:
                    rate = previous.rate_at(age)
                    if not rate and previous.rate:
                        raise WellkitError("incoming splice rate rounds to zero", code="numeric_range")
                elif not previous.rate and decline is None:
                    raise WellkitError(f"{where}decline_per_day is required, in 1/day, to restart from "
                                       "0 bbl/day", code="invalid_transition",
                                       field=where + "decline_per_day")
                if decline is None:
                    _, decline = previous.state(age)
                    if not decline and previous.decline:
                        raise WellkitError("incoming splice decline rounds to zero", code="numeric_range")
                b = previous.b if b is None else b
            branch = _ArpsBranch(segment.at_days, rate, decline, b)
            _check_branch(branch, "invalid_transition", where)
            branches.append(branch)

        last = branches[-1]
        if self.terminal_decline_per_day is not None:
            target = _number(self.terminal_decline_per_day, "terminal_decline_per_day",
                             "invalid_terminal_decline", "1/day")
            terminal = _terminal(last, target)
            if end is not None and terminal.start >= end:
                raise WellkitError(
                    f"terminal_decline_per_day {target!r} 1/day is reached at {terminal.start!r} days, "
                    f"which must be before end_days {end!r}",
                    code="invalid_terminal_decline", field="terminal_decline_per_day")
            if terminal.start == last.start:
                branches[-1] = terminal
            else:
                branches.append(terminal)
            object.__setattr__(self, "terminal_decline_per_day", target)
        elif last.decline < 0:
            if end is None:
                raise WellkitError("end_days is required, in days, when the last segment grows: "
                                   "set it or add a later segment", code="invalid_model",
                                   field="end_days")
            last.rate_at(end - last.start)
        object.__setattr__(self, "_branches", tuple(branches))

    @property
    def knots_days(self) -> tuple[float, ...]:
        """Start days of the active segments, including elapsed day zero."""
        return tuple(branch.start for branch in self._branches)

    def _checked_age(self, elapsed_days: float, name: str = "elapsed_days") -> float:
        days = _age(elapsed_days, name)
        if self.end_days is not None and days > self.end_days:
            raise WellkitError(f"{name} must be at most end_days {self.end_days!r}, got {days!r}",
                               code="outside_profile", field=name)
        return days

    def _branch_at(self, days: float) -> _ArpsBranch:
        index = bisect_right(self._branches, days, key=lambda branch: branch.start) - 1
        return self._branches[index]

    def rate_at_days(self, elapsed_days: float) -> float:
        """Instantaneous surface rate in bbl/day."""
        days = self._checked_age(elapsed_days)
        branch = self._branch_at(days)
        return branch.rate_at(days - branch.start)

    def volume_between_days(self, start: float, stop: float) -> float:
        """Integrate surface volume in bbl over [start, stop)."""
        start, stop = self._checked_age(start, "start"), self._checked_age(stop, "stop")
        if stop < start:
            raise WellkitError(f"stop must be at least start {start!r} days, got {stop!r}",
                               code="invalid_interval", field="stop")
        if stop == start:
            return 0.0
        edges = (start, *(knot for knot in self.knots_days if start < knot < stop), stop)
        areas = []
        for left, right in zip(edges, edges[1:]):
            branch = self._branch_at(left)
            areas.append(branch.volume(left - branch.start, right - left))
        try:
            return fsum(areas)
        except OverflowError:
            raise WellkitError("volume exceeds floating-point range", code="numeric_range") from None

    def cumulative_at_days(self, elapsed_days: float) -> float:
        """Cumulative surface volume in bbl from elapsed day zero."""
        return self.volume_between_days(0, elapsed_days)

    def diagnostics_at_days(self, elapsed_days: float) -> ArpsDiagnostics:
        """Evaluate D, beta and b at a fractional elapsed day."""
        days = self._checked_age(elapsed_days)
        branch = self._branch_at(days)
        _, decline = branch.state(days - branch.start)
        beta = days * decline
        if not isfinite(beta):
            raise WellkitError("beta exceeds floating-point range", code="numeric_range")
        return ArpsDiagnostics(decline, beta, branch.b if branch.decline else None)

    def _elapsed(self, at: date, name: str) -> int:
        elapsed = (_date(at, name) - self.anchor).days
        if elapsed < 0:
            raise WellkitError(f"{name} must be on or after anchor {self.anchor}, got {at}",
                               code="before_anchor", field=name)
        return elapsed

    def rate(self, at: date) -> float:
        """Instantaneous rate in bbl/day at the start of a calendar date."""
        return self.rate_at_days(self._elapsed(at, "at"))

    def volume(self, start: date, stop: date) -> float:
        """Surface volume in bbl between the starts of two calendar dates."""
        return self.volume_between_days(self._elapsed(start, "start"), self._elapsed(stop, "stop"))

    def time_at_rate(self, rate_bbl_day: float) -> float:
        """Return the single elapsed day at which the profile has this rate."""
        rate = _number(rate_bbl_day, "rate_bbl_day", "invalid_rate", "bbl/day")
        if rate < 0:
            raise WellkitError(f"rate_bbl_day must be at least 0 bbl/day, got {rate!r}",
                               code="invalid_rate", field="rate_bbl_day")

        matches = []
        for branch, following in zip(self._branches, (*self._branches[1:], None), strict=True):
            if branch.decline == 0:
                if rate == branch.rate:
                    raise WellkitError(f"rate_bbl_day {rate!r} bbl/day is held over a flat segment, "
                                       "so no single day has it", code="flat_rate", field="rate_bbl_day")
                continue
            if rate == 0:
                continue
            if rate == branch.rate:
                matches.append(branch.start)
                continue
            growing = branch.decline < 0
            if growing != (rate > branch.rate):
                continue
            stop = following.start if following is not None else self.end_days
            if stop is not None:
                limit = branch.rate_at(stop - branch.start)
                if rate == limit:
                    if following is None:
                        matches.append(stop)
                    continue
                if growing != (rate < limit):
                    continue
            elapsed = branch.start + branch.age_at_rate(rate)
            if elapsed <= branch.start or not isfinite(elapsed):
                raise WellkitError("inverse is unresolved on the elapsed-day clock", code="numeric_range")
            if stop is not None and elapsed >= stop:
                # Rounding past the edge is the edge itself only where the rate is continuous.
                if following is not None and following.rate != limit:
                    raise WellkitError("inverse is unresolved on the elapsed-day clock",
                                       code="numeric_range")
                elapsed = stop
            matches.append(elapsed)

        if not matches:
            raise WellkitError(f"rate_bbl_day {rate!r} bbl/day is not reached by the profile",
                               code="unreachable_rate", field="rate_bbl_day")
        if len(matches) > 1:
            raise WellkitError(f"rate_bbl_day {rate!r} bbl/day is reached {len(matches)} times, first "
                               f"at day {matches[0]!r}", code="ambiguous_rate", field="rate_bbl_day")
        return matches[0]
