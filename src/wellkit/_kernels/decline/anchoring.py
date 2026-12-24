"""Explicit forward Arps reanchoring and amplitude scaling; never edits history."""
from dataclasses import replace
from datetime import date
from math import isfinite
from typing import TypeVar

from ..._errors import WellkitError, _naming
from .arps_general import Arps as GeneralModel
from .arps_monthly import Model as ExponentialModel
from .arps_monthly import MonthlyVolume

__all__ = ["AnchoringError", "reanchor", "scale_to_monthly_volume", "scale_to_rate"]

_Model = TypeVar("_Model", GeneralModel, ExponentialModel)


class AnchoringError(WellkitError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(f"{code}: {message}")


def _number(value, *, positive):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise AnchoringError("invalid_number", "expected a finite declared number, not missing/bool/text")
    try:
        value = float(value)
    except OverflowError:
        raise AnchoringError("invalid_number", "number outside finite range") from None
    if not isfinite(value) or (value <= 0 if positive else value < 0):
        raise AnchoringError("invalid_number", "expected positive value" if positive else "expected nonnegative value")
    return value


def _parameters(model):
    if type(model) not in (GeneralModel, ExponentialModel):
        raise AnchoringError("unsupported_model", "only the two existing Arps Model types are supported")
    if type(model.anchor) is not date:
        raise AnchoringError("invalid_date", "model anchor must be a date without time")
    _number(model.q0_bbl_day, positive=True)
    d = _number(model.decline_per_day, positive=False)
    b = _number(model.b, positive=False) if type(model) is GeneralModel else 0.0
    if b > 1:
        raise AnchoringError("invalid_number", "Arps b must be in [0,1]")
    return d, b


def _build(model: _Model, at, q, d) -> _Model:
    try:
        if not isfinite(q) or q <= 0 or not isfinite(d) or d < 0:
            raise WellkitError("nonrepresentable parameters", code="numeric_range")
        return replace(model, anchor=at, q0_bbl_day=q, decline_per_day=d)
    except (ValueError, OverflowError) as exc:
        raise AnchoringError("numeric_range", "finite positive rate/decline cannot be represented") from exc


def reanchor(model: _Model, *, at: date) -> _Model:
    """Move the origin forward, preserving rates/integrals on the remaining domain.

    D_new = D_old/(1+b*D_old*elapsed_days), q_new = q_old(at).
    Returns the same Model type; does not retain historical cumulative production.
    """
    d, b = _parameters(model)
    if type(at) is not date:
        raise AnchoringError("invalid_date", "at must be date without time")
    if at < model.anchor:
        raise AnchoringError("before_anchor", "backward extrapolation outside source domain is not supported")
    days = (at-model.anchor).days
    try:
        denominator = 1+b*d*days
        local = d/denominator
        if not isfinite(denominator) or (d > 0 and local == 0):
            raise WellkitError("local decline lost to range", code="numeric_range")
        q = model.rate(at)
    except (ValueError, OverflowError) as exc:
        raise AnchoringError("numeric_range", "source curve not evaluable at requested anchor") from exc
    return _build(model, at, q, local)


def scale_to_rate(model: _Model, *, at: date, rate_bbl_day: float) -> _Model:
    """Change amplitude to a positive instantaneous rate at the date's start.

    Preserves local D and b; this changes predictions and performs no fitting.
    A monthly volume or average daily rate is not an instantaneous observation.
    """
    observed = _number(rate_bbl_day, positive=True)
    shifted = reanchor(model, at=at)
    return _build(shifted, at, observed, shifted.decline_per_day)


def scale_to_monthly_volume(model: _Model, *, observation: MonthlyVolume) -> _Model:
    """Explicit amplitude scaling to one positive full-calendar-month integral.

    New origin is observation.month. q0 = volume / integral(unit-rate curve),
    never volume/days. Missing/zero/partial observations are rejected.
    """
    if type(observation) is not MonthlyVolume:
        raise AnchoringError("invalid_observation", "expected an explicit MonthlyVolume")
    if observation.complete is not True:
        raise AnchoringError("invalid_observation", f"observation must declare a complete month, got {observation.month}")
    month = observation.month
    if type(month) is not date or month.day != 1:
        raise AnchoringError("invalid_date", "month must be its first calendar day without time")
    with _naming(month):
        observed = _number(observation.volume_bbl, positive=True)
    try:
        stop = date(month.year+(month.month == 12), month.month % 12+1, 1)
    except ValueError:
        raise AnchoringError("invalid_date", "month has no representable exclusive end") from None
    shifted = reanchor(model, at=month)
    unit = _build(shifted, month, 1.0, shifted.decline_per_day)
    try:
        integral = unit.volume(month, stop)
        if not isfinite(integral) or integral <= 0:
            raise WellkitError("unit integral is not finite and positive", code="numeric_range")
        q = observed/integral
    except (ValueError, OverflowError, ZeroDivisionError) as exc:
        raise AnchoringError("numeric_range", f"unit integral of month {month} cannot support scaling") from exc
    with _naming(month):
        return _build(shifted, month, q, shifted.decline_per_day)
