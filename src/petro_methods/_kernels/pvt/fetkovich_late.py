"""Declared BDF decline branch of Fetkovich (1980), not radial transients.

Calendar days and instantaneous surface oil rates in bbl/day are explicit.
The origin is a mathematical decline origin; bdf_since is a caller assertion.
"""
from ..._errors import PetroMethodsError
from dataclasses import dataclass
from datetime import date
from fractions import Fraction
from math import exp, isclose, isfinite, log1p

from ..decline.arps_general import Model as ArpsModel
from ..decline.classic_rate_time import RateTimeFit, fit_rate_time

__all__ = ["FetkovichError", "LateModel", "LateFit", "from_match", "fit_late"]


class FetkovichError(PetroMethodsError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _number(value):
    if type(value) not in (int, float):
        raise FetkovichError("invalid_number")
    try:
        value = float(value)
    except OverflowError:
        raise FetkovichError("invalid_number") from None
    if not isfinite(value):
        raise FetkovichError("invalid_number")
    return value


def _positive(value):
    value = _number(value)
    if value <= 0:
        raise FetkovichError("positive_required")
    return value


def _finite_result(value):
    try:
        result = float(value)
    except OverflowError:
        raise FetkovichError("numeric_range") from None
    if not isfinite(result) or (value != 0 and result == 0):
        raise FetkovichError("numeric_range")
    return result


def _date(value):
    if type(value) is not date:
        raise FetkovichError("date_required")
    return value


def _curve(t_dd, b):
    x = b * t_dd
    if not isfinite(x):
        raise FetkovichError("numeric_range")
    # Continuous limit, including a product rounded to zero.
    ratio = 1.0 if x == 0 else log1p(x) / x
    value = exp(-t_dd * ratio)
    if value == 0:
        raise FetkovichError("numeric_range")
    return value


@dataclass(frozen=True)
class LateModel:
    origin: date
    bdf_since: date
    rate_scale_bbl_day: float
    decline_scale_per_day: float
    b: float
    basis: str

    def __post_init__(self):
        _date(self.origin)
        _date(self.bdf_since)
        if self.bdf_since < self.origin:
            raise FetkovichError("bdf_before_origin")
        q, d, b = _positive(self.rate_scale_bbl_day), _positive(self.decline_scale_per_day), _number(self.b)
        if not 0 <= b <= 1:
            raise FetkovichError("invalid_b")
        if self.basis not in ("single_phase_constant_pwf", "empirical_arps_bdf"):
            raise FetkovichError("invalid_basis")
        if self.basis == "single_phase_constant_pwf" and b != 0:
            raise FetkovichError("single_phase_requires_exponential")
        object.__setattr__(self, "rate_scale_bbl_day", q)
        object.__setattr__(self, "decline_scale_per_day", d)
        object.__setattr__(self, "b", b)

    def _check(self, at):
        _date(at)
        if at < self.bdf_since:
            raise FetkovichError("outside_declared_bdf")

    def _arps(self):
        return ArpsModel(self.origin, self.rate_scale_bbl_day, self.decline_scale_per_day, self.b)

    def rate(self, at):
        """Instantaneous surface bbl/day, only in the caller-declared BDF window."""
        self._check(at)
        try:
            value = self._arps().rate(at)
        except (ValueError, OverflowError) as exc:
            raise FetkovichError("numeric_range") from exc
        if not isfinite(value) or value <= 0:
            raise FetkovichError("numeric_range")
        return value

    def volume(self, start, stop):
        """Surface bbl over [start, stop); exact calendar duration, no mean-rate fit."""
        self._check(start)
        self._check(stop)
        if stop <= start:
            raise FetkovichError("invalid_interval")
        try:
            value = self._arps().volume(start, stop)
        except (ValueError, OverflowError) as exc:
            raise FetkovichError("numeric_range") from exc
        if not isfinite(value) or value <= 0:
            raise FetkovichError("numeric_range")
        return value

    def dimensionless(self, at):
        """(t_Dd, q_Dd) = (D_i * elapsed days, q/q_i), not radial t_D/q_D."""
        self._check(at)
        days = (at - self.origin).days
        t_dd = _finite_result(Fraction(self.decline_scale_per_day) * days)
        return t_dd, _curve(t_dd, self.b)


def from_match(*, origin, bdf_since, at, rate_bbl_day, t_dd, q_dd, b, basis):
    """Scale a caller-selected point on a declared late curve, not a regime fit.

    q_i=q_match/q_Dd and D_i=t_Dd/(at-origin). No physical property inversion.
    Supplied q_Dd must agree with the selected curve to relative 1e-10.
    """
    checked = LateModel(origin, bdf_since, 1, 1, b, basis)
    checked._check(at)
    days = (at-origin).days
    if days <= 0:
        raise FetkovichError("positive_match_elapsed_required")
    rate, t_dd, q_dd = map(_positive, (rate_bbl_day, t_dd, q_dd))
    if q_dd > 1 or not isclose(q_dd, _curve(t_dd, checked.b), rel_tol=1e-10, abs_tol=0):
        raise FetkovichError("inconsistent_match")
    qi = _finite_result(Fraction(rate)/Fraction(q_dd))
    decline = _finite_result(Fraction(t_dd)/days)
    return LateModel(origin, bdf_since, qi, decline, checked.b, basis)


@dataclass(frozen=True)
class LateFit:
    model: LateModel
    transformed_fit: RateTimeFit
    rate_sse_bbl2_day2: float
    diagnostics: tuple[str, ...]


def fit_late(observations, *, origin, bdf_since, b, basis,
             reference_rate_bbl_day, rate_bounds_bbl_day, decline_bounds_per_day):
    """Fixed-b constrained transformed LS on explicit (date, instantaneous rate).

    Delegates to public fit_rate_time. No automatic b, time origin or BDF start.
    At least three distinct dates; missing/zero/negative rates are rejected.
    Bounds are mandatory; a fitted D=0 cannot define t_Dd and is rejected.
    """
    checked = LateModel(origin, bdf_since, 1, 1, b, basis)
    reference = _positive(reference_rate_bbl_day)
    if checked.b != 0 and checked.b < 1e-6:
        raise FetkovichError("unsupported_fit_b")
    rows = []
    for at, rate in observations:
        checked._check(at)
        rows.append((at, _positive(rate)))
    if len(rows) < 3:
        raise FetkovichError("insufficient_points")
    if len({at for at, _ in rows}) != len(rows):
        raise FetkovichError("duplicate_date")
    rows.sort()
    times = [((at-origin).days, rate) for at, rate in rows]
    result = fit_rate_time(times, anchor=0, b=checked.b, reference_rate=reference,
                          rate_bounds=rate_bounds_bbl_day, decline_bounds=decline_bounds_per_day,
                          missing="raise")
    if result.decline <= 0:
        raise FetkovichError("zero_decline_no_time_scale")
    model = LateModel(origin, bdf_since, result.initial_rate, result.decline, checked.b, basis)
    residuals = [(Fraction(model.rate(at))-Fraction(rate))**2 for at, rate in rows]
    sse = _finite_result(sum(residuals, Fraction(0)))
    diagnostics = ("b_fixed_not_identified", "bdf_and_origin_declared_not_detected",
                   *result.active_constraints)
    return LateFit(model, result, sse, diagnostics)
