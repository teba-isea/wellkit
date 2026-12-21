"""Scalar Arps profiles on a continuous elapsed-day clock."""

from bisect import bisect_right
from dataclasses import dataclass, field
from datetime import date
from math import exp, expm1, frexp, fsum, isclose, isfinite, ldexp, log, log1p
from sys import float_info

from ..._errors import WellkitError
from .arps_general import _log_ratio


def _number(value: float, name: str, code: str) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            value = float(value)
            if isfinite(value):
                return value
        except OverflowError:
            pass
    raise WellkitError(f"{name} must be finite", code=code, field=name)


def _date(value: date) -> date:
    if type(value) is not date:
        raise WellkitError("expected datetime.date", code="invalid_date")
    return value


def _age(value: float) -> float:
    value = _number(value, "elapsed_days", "invalid_time")
    if value < 0:
        raise WellkitError("elapsed days must be nonnegative", code="invalid_time")
    return value


def _exp_result(exponent: float, quantity: str) -> float:
    try:
        return exp(exponent)
    except OverflowError:
        raise WellkitError(f"{quantity} exceeds floating-point range", code="numeric_range") from None


@dataclass(frozen=True)
class ArpsDiagnostics:
    """Local nominal daily decline, global-age beta, and Arps exponent."""

    __stability__ = "experimental"
    __python_only__ = True

    decline_per_day: float
    beta: float
    b: float | None


@dataclass(frozen=True)
class ArpsTransition:
    """A new exponent, with a declared D only for the end of growth."""

    __stability__ = "experimental"
    __python_only__ = True

    at_days: float
    b: float
    decline_per_day: float | None = field(default=None, kw_only=True)

    def __post_init__(self):
        age = _number(self.at_days, "at_days", "invalid_transition")
        b = _number(self.b, "b", "invalid_transition")
        decline = self.decline_per_day
        if decline is not None:
            decline = _number(decline, "decline_per_day", "invalid_transition")
        if age <= 0 or b < 0 or (decline is not None and decline < 0):
            raise WellkitError("transition needs positive age, nonnegative b and nonnegative new D",
                               code="invalid_transition")
        object.__setattr__(self, "at_days", age)
        object.__setattr__(self, "b", b)
        object.__setattr__(self, "decline_per_day", decline)


@dataclass(frozen=True)
class ArpsParameter:
    """Name, units and domain of an Arps profile or segment input."""

    __stability__ = "experimental"
    __python_only__ = True

    name: str
    unit: str
    domain: str


@dataclass(frozen=True)
class ArpsSegment:
    """Fractional knot with optional right-hand rate, decline and exponent."""

    __stability__ = "experimental"
    __python_only__ = True

    at_days: float
    q0_bbl_day: float | None = field(default=None, kw_only=True)
    decline_per_day: float | None = field(default=None, kw_only=True)
    b: float | None = field(default=None, kw_only=True)

    def __post_init__(self):
        age = _number(self.at_days, "at_days", "invalid_transition")
        if age <= 0:
            raise WellkitError("segment age must be positive", code="invalid_transition")
        object.__setattr__(self, "at_days", age)
        for name in ("q0_bbl_day", "decline_per_day", "b"):
            value = getattr(self, name)
            if value is not None:
                object.__setattr__(self, name, _number(value, name, "invalid_transition"))
        if self.q0_bbl_day is not None and self.q0_bbl_day < 0:
            raise WellkitError("segment rate must be nonnegative", code="invalid_transition")

    @classmethod
    def parameter_descriptors(cls) -> tuple[ArpsParameter, ...]:
        return (
            ArpsParameter("at_days", "day", "Finite positive age, increasing and before the endpoint."),
            ArpsParameter("q0_bbl_day", "bbl/day", "Inherit the incoming rate or specify a finite nonnegative rate."),
            ArpsParameter("decline_per_day", "1/day", "Inherit local D or specify a finite signed D. A restart needs D."),
            ArpsParameter("b", "dimensionless", "Inherit or specify finite b. Nonzero b shares the sign of nonzero D."),
        )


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
        raise WellkitError("terminal decline must be positive and reachable",
                           code="invalid_terminal_decline")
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


class _ElapsedArps:
    anchor: date
    end_days: float | None
    _branches: tuple[_ArpsBranch, ...]

    @property
    def knots_days(self) -> tuple[float, ...]:
        """Start days of the active segments, including elapsed day zero."""
        return tuple(branch.start for branch in self._branches)

    def _checked_age(self, elapsed_days: float) -> float:
        days = _age(elapsed_days)
        if self.end_days is not None and days > self.end_days:
            raise WellkitError("elapsed day exceeds profile endpoint", code="outside_profile")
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
        start, stop = self._checked_age(start), self._checked_age(stop)
        if stop < start:
            raise WellkitError("stop precedes start", code="invalid_interval")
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

    def _elapsed(self, at: date) -> int:
        elapsed = (_date(at) - self.anchor).days
        if elapsed < 0:
            raise WellkitError("date precedes profile anchor", code="before_anchor")
        return elapsed

    def rate(self, at: date) -> float:
        """Instantaneous rate in bbl/day at the start of a calendar date."""
        return self.rate_at_days(self._elapsed(at))

    def volume(self, start: date, stop: date) -> float:
        """Surface volume in bbl between the starts of two calendar dates."""
        return self.volume_between_days(self._elapsed(start), self._elapsed(stop))


@dataclass(frozen=True)
class ArpsProfile(_ElapsedArps):
    """Experimental Arps rate and volume with fractional elapsed days."""

    __stability__ = "experimental"
    __python_only__ = True

    anchor: date
    q0_bbl_day: float
    decline_per_day: float
    b: float
    end_days: float | None = field(default=None, kw_only=True)
    transitions: tuple[ArpsTransition, ...] = field(default=(), kw_only=True)
    terminal_decline_per_day: float | None = field(default=None, kw_only=True)
    _branches: tuple[_ArpsBranch, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        _date(self.anchor)
        for name in ("q0_bbl_day", "decline_per_day", "b"):
            object.__setattr__(self, name, _number(getattr(self, name), name, "invalid_model"))
        if self.q0_bbl_day <= 0 or (self.decline_per_day < 0) != (self.b < 0):
            raise WellkitError("expected q0 > 0 and either nonnegative D and b or negative D and b",
                               code="invalid_model")
        end = self.end_days
        if end is not None:
            end = _age(end)
            if end == 0:
                raise WellkitError("profile endpoint must be positive", code="invalid_time")
            object.__setattr__(self, "end_days", end)
        if type(self.transitions) is not tuple:
            raise WellkitError("transitions must be a tuple of ArpsTransition records",
                               code="invalid_transition")

        branches = [_ArpsBranch(0.0, self.q0_bbl_day, self.decline_per_day, self.b)]
        for transition in self.transitions:
            previous = branches[-1]
            if (type(transition) is not ArpsTransition or transition.at_days <= previous.start
                    or (end is not None and transition.at_days >= end)):
                raise WellkitError("transition knots must increase strictly within the profile",
                                   code="invalid_transition")
            decline = transition.decline_per_day
            if previous.decline < 0:
                if decline is None:
                    raise WellkitError("growth splice needs a declared nonnegative D",
                                       code="invalid_transition")
            elif decline is not None or transition.b > previous.b:
                raise WellkitError("declining transitions inherit D and cannot increase b",
                                   code="invalid_transition")
            branches.append(_splice(previous, transition.at_days, transition.b, decline))

        last = branches[-1]
        if self.terminal_decline_per_day is not None:
            target = _number(self.terminal_decline_per_day, "terminal_decline_per_day",
                             "invalid_terminal_decline")
            terminal = _terminal(last, target)
            if end is not None and terminal.start >= end:
                raise WellkitError("terminal knot must be inside the profile",
                                   code="invalid_terminal_decline")
            if terminal.start == last.start:
                branches[-1] = terminal
            else:
                branches.append(terminal)
            object.__setattr__(self, "terminal_decline_per_day", target)
        if last.decline < 0:
            if end is None:
                raise WellkitError("an unspliced growth profile needs an endpoint", code="invalid_model")
            last.rate_at(end)
        object.__setattr__(self, "_branches", tuple(branches))

    @classmethod
    def parameter_descriptors(cls) -> tuple[ArpsParameter, ...]:
        return (
            ArpsParameter("anchor", "date", "Calendar date at elapsed day zero."),
            ArpsParameter("q0_bbl_day", "bbl/day", "Finite and strictly positive."),
            ArpsParameter("decline_per_day", "1/day", "Finite signed nominal D; negative for bounded growth or a growth splice."),
            ArpsParameter("b", "dimensionless", "Finite; negative for growth, otherwise nonnegative."),
            ArpsParameter("end_days", "day", "Optional finite positive endpoint, required for unspliced growth."),
            ArpsParameter("transitions", "ArpsTransition", "Tuple of increasing knots with nonincreasing b in decline."),
            ArpsParameter("terminal_decline_per_day", "1/day", "Optional positive decline reachable on the final branch."),
        )

    def time_at_rate(self, rate_bbl_day: float) -> float:
        """Return the elapsed day of a positive rate on a strictly monotone profile."""
        rate = _number(rate_bbl_day, "rate_bbl_day", "invalid_rate")
        if rate <= 0:
            raise WellkitError("inverse rate must be positive", code="invalid_rate")
        growing = self.decline_per_day < 0 and len(self._branches) == 1
        if not growing and any(branch.decline <= 0 for branch in self._branches):
            raise WellkitError("inverse requires a strictly monotone profile", code="nonmonotone_rate")
        if (growing and rate < self.q0_bbl_day) or (not growing and rate > self.q0_bbl_day):
            raise WellkitError("rate is outside the forward profile", code="unreachable_rate")
        if rate == self.q0_bbl_day:
            return 0.0
        if self.end_days is not None:
            end_rate = self.rate_at_days(self.end_days)
            if (growing and rate > end_rate) or (not growing and rate < end_rate):
                raise WellkitError("rate is outside the bounded profile", code="unreachable_rate")
            if rate == end_rate:
                return self.end_days

        branch = self._branches[0]
        upper = self.end_days
        for next_branch in self._branches[1:]:
            if rate == next_branch.rate:
                return next_branch.start
            if rate > next_branch.rate:
                upper = next_branch.start
                break
            branch = next_branch
        elapsed = branch.start + branch.age_at_rate(rate)
        if not isfinite(elapsed) or elapsed <= branch.start:
            raise WellkitError("inverse is unresolved on the elapsed-day clock", code="numeric_range")
        return min(elapsed, upper) if upper is not None else elapsed


@dataclass(frozen=True)
class GeneralArpsProfile(_ElapsedArps):
    """Experimental Arps profile with fractional resets, flat spans and shut-ins."""

    __stability__ = "experimental"
    __python_only__ = True

    anchor: date
    q0_bbl_day: float
    decline_per_day: float
    b: float
    segments: tuple[ArpsSegment, ...] = field(default=(), kw_only=True)
    end_days: float | None = field(default=None, kw_only=True)
    _branches: tuple[_ArpsBranch, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        _date(self.anchor)
        for name in ("q0_bbl_day", "decline_per_day", "b"):
            object.__setattr__(self, name, _number(getattr(self, name), name, "invalid_model"))
        end = self.end_days
        if end is not None:
            end = _age(end)
            if not end:
                raise WellkitError("profile endpoint must be positive", code="invalid_time")
            object.__setattr__(self, "end_days", end)
        first = _ArpsBranch(0.0, self.q0_bbl_day, self.decline_per_day, self.b)
        self._validate_branch(first, "invalid_model")
        if type(self.segments) is not tuple:
            raise WellkitError("segments must be a tuple of ArpsSegment records", code="invalid_transition")
        branches = [first]
        for segment in self.segments:
            previous = branches[-1]
            if (type(segment) is not ArpsSegment or segment.at_days <= previous.start
                    or (end is not None and segment.at_days >= end)):
                raise WellkitError("segment knots must increase strictly within the profile",
                                   code="invalid_transition")
            age = segment.at_days - previous.start
            rate = segment.q0_bbl_day
            d, b = segment.decline_per_day, segment.b
            if rate == 0:
                d = 0.0 if d is None else d
                b = 0.0 if b is None else b
            else:
                if rate is None:
                    rate = previous.rate_at(age)
                    if not rate and previous.rate:
                        raise WellkitError("incoming splice rate rounds to zero", code="numeric_range")
                elif not previous.rate and d is None:
                    raise WellkitError("a restart needs an explicit decline", code="invalid_transition")
                if d is None:
                    _, d = previous.state(age)
                    if not d and previous.decline:
                        raise WellkitError("incoming splice decline rounds to zero", code="numeric_range")
                b = previous.b if b is None else b
            branch = _ArpsBranch(segment.at_days, rate, d, b)
            self._validate_branch(branch, "invalid_transition")
            branches.append(branch)
        object.__setattr__(self, "_branches", tuple(branches))

    @staticmethod
    def _validate_branch(branch, code):
        q, d, b = branch.rate, branch.decline, branch.b
        if q < 0 or (q == 0 and d) or (b and (not d or (d < 0) != (b < 0))):
            raise WellkitError("segment requires nonnegative rate and compatible decline and exponent",
                               code=code)

    @classmethod
    def parameter_descriptors(cls) -> tuple[ArpsParameter, ...]:
        return (
            ArpsParameter("anchor", "date", "Calendar date at elapsed day zero."),
            ArpsParameter("q0_bbl_day", "bbl/day", "Finite and nonnegative. Zero requires flat decline."),
            ArpsParameter("decline_per_day", "1/day", "Finite signed nominal D. Zero requires b=0."),
            ArpsParameter("b", "dimensionless", "Finite; nonzero values share the sign of nonzero D."),
            ArpsParameter("segments", "ArpsSegment", "Tuple of fractional knots in increasing order."),
            ArpsParameter("end_days", "day", "Optional finite positive endpoint."),
        )

    def time_at_rate(self, rate_bbl_day: float) -> float:
        """Return the unique age that attains the target on the forward profile."""
        rate = _number(rate_bbl_day, "rate_bbl_day", "invalid_rate")
        if rate < 0:
            raise WellkitError("inverse rate must be nonnegative", code="invalid_rate")
        matches = []
        for branch, following in zip(self._branches, (*self._branches[1:], None), strict=True):
            if branch.decline == 0:
                if rate == branch.rate:
                    raise WellkitError("the requested rate occurs on a flat segment", code="flat_rate")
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
            if elapsed <= branch.start or (stop is not None and elapsed >= stop) or not isfinite(elapsed):
                raise WellkitError("inverse is unresolved on the elapsed-day clock", code="numeric_range")
            matches.append(elapsed)

        if not matches:
            raise WellkitError("rate is outside the active segment windows", code="unreachable_rate")
        if len(matches) > 1:
            raise WellkitError("rate occurs more than once", code="ambiguous_rate")
        return matches[0]
