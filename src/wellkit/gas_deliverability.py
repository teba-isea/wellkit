"""Stabilized deliverability of a gas well from a multi-rate test.

``fit_back_pressure`` fits q = C (pr^2 - pwf^2)^n and ``fit_laminar_turbulent`` fits
drawdown = a q + b q^2, on pressure squared or on pseudo-pressure you supply. Each fit holds the
open flow; ``rate_at_pressure`` and ``rate_at_pseudo_pressure`` give the rate at a flowing
sandface pressure. A line or wellhead pressure is not converted to the sandface.
"""
from dataclasses import dataclass
from math import isclose
from typing import Literal

from ._kernels import gas_deliverability as _kernel
from ._boundary import public as _public
from ._validation import _iterable
from .well import _number, _rejection

__stability__ = "stable"

__all__ = [
    "FlowPoint", "PseudoPressurePoint", "BackPressureFit", "fit_back_pressure",
    "LaminarTurbulentFit", "fit_laminar_turbulent", "DeliverabilityRate", "rate_at_pressure",
    "rate_at_pseudo_pressure",
]

Basis = Literal["pressure_squared", "pseudo_pressure"]

_RATE_MSCF_DAY = (1e-3, 1e9)
_MOST_PSIA = 1e5
_MOST_PSEUDO = 1e13
# Absorbs the rounding of a fit whose exponent or coefficient lies on its limit.
_ROUNDING = 1e-9


@dataclass(frozen=True, kw_only=True)
class FlowPoint:
    """One flow period: its rate, the flowing sandface pressure at its end, and the shut-in
    sandface pressure its drawdown is measured from (absolute pressures)."""

    gas_rate_mscf_day: float
    flowing_pressure_psia: float
    shut_in_pressure_psia: float

    def __post_init__(self):
        _rate(self.gas_rate_mscf_day)
        flowing = _pressure(self.flowing_pressure_psia, "flowing_pressure_psia")
        shut_in = _pressure(self.shut_in_pressure_psia, "shut_in_pressure_psia")
        _below(flowing, shut_in, "flowing_pressure_psia", "psia", strictly=True)


@dataclass(frozen=True, kw_only=True)
class PseudoPressurePoint:
    """A flow period in real gas pseudo-pressure, computed by you for your gas."""

    gas_rate_mscf_day: float
    flowing_pseudo_pressure_psia2_cp: float
    shut_in_pseudo_pressure_psia2_cp: float

    def __post_init__(self):
        _rate(self.gas_rate_mscf_day)
        flowing = _pseudo(self.flowing_pseudo_pressure_psia2_cp, "flowing_pseudo_pressure_psia2_cp")
        shut_in = _pseudo(self.shut_in_pseudo_pressure_psia2_cp, "shut_in_pseudo_pressure_psia2_cp")
        _below(flowing, shut_in, "flowing_pseudo_pressure_psia2_cp", "psia2/cP", strictly=True)


@dataclass(frozen=True, kw_only=True)
class BackPressureFit:
    """q = coefficient * (shut_in^2 - flowing^2)^exponent, q in Mscf/d and pressures in psia.

    ``transient_coefficient`` is the C of the line through ``points``; ``coefficient`` is the one
    through ``stabilized_point``, or the same when the points are stabilized.
    ``rate_residuals_percent`` is 100 (line / measured - 1) for each point. The open flow is the
    rate at 0 psia; ``open_flow_over_largest_rate`` says how far it lies beyond the test.
    """

    coefficient: float
    exponent: float
    transient_coefficient: float
    shut_in_pressure_psia: float
    open_flow_mscf_day: float
    open_flow_over_largest_rate: float
    rate_residuals_percent: tuple[float, ...]
    points: tuple[FlowPoint, ...]
    stabilized_point: FlowPoint | None


@dataclass(frozen=True, kw_only=True)
class LaminarTurbulentFit:
    """drawdown = a q + b q^2, q in Mscf/d.

    The drawdown is in psia^2 (``pressure_squared``) or psia^2/cP (``pseudo_pressure``), and
    ``a`` and ``b`` are per Mscf/d and per (Mscf/d)^2. ``transient_a`` is the intercept of the
    line through ``points``; ``a`` is the one through ``stabilized_point``, or the same when the
    points are stabilized. The shut-in value of the other basis is None.
    """

    drawdown_basis: Basis
    a: float
    b: float
    transient_a: float
    shut_in_pressure_psia: float | None
    shut_in_pseudo_pressure_psia2_cp: float | None
    open_flow_mscf_day: float
    open_flow_over_largest_rate: float
    rate_residuals_percent: tuple[float, ...]
    points: tuple[FlowPoint, ...] | tuple[PseudoPressurePoint, ...]
    stabilized_point: FlowPoint | PseudoPressurePoint | None


@dataclass(frozen=True, kw_only=True)
class DeliverabilityRate:
    """Stabilized rate at one flowing sandface condition.

    ``rate_over_largest_tested`` above 1 means the rate is beyond every rate of the test.
    """

    gas_rate_mscf_day: float
    rate_over_largest_tested: float


def _rate(value) -> float:
    low, high = _RATE_MSCF_DAY
    return _number(value, "invalid_rate", "gas_rate_mscf_day", "Mscf/d",
                   minimum=low, maximum=high)


def _pressure(value, field: str) -> float:
    return _number(value, "invalid_pressure", field, "psia", minimum=0, maximum=_MOST_PSIA)


def _pseudo(value, field: str) -> float:
    return _number(value, "invalid_pseudo_pressure", field, "psia2/cP",
                   minimum=0, maximum=_MOST_PSEUDO)


def _below(flowing: float, shut_in: float, field: str, unit: str, *, strictly: bool) -> None:
    if flowing > shut_in or (strictly and flowing == shut_in):
        word = "below" if strictly else "at most"
        raise _rejection("flowing_not_below_shut_in", field,
                         f"{field} must be {word} the shut-in value {shut_in:g}, got {flowing:g}",
                         value=flowing, unit=unit, limit=shut_in)


def _drawdown(point) -> float:
    if type(point) is FlowPoint:
        high, low = float(point.shut_in_pressure_psia), float(point.flowing_pressure_psia)
        return (high - low) * (high + low)
    return (float(point.shut_in_pseudo_pressure_psia2_cp)
            - float(point.flowing_pseudo_pressure_psia2_cp))


def _shut_in(point) -> float:
    return float(point.shut_in_pressure_psia if type(point) is FlowPoint
                 else point.shut_in_pseudo_pressure_psia2_cp)


def _test(points, stabilized_point, kinds: tuple[type, ...]):
    """The points, their kind and the point that sets the stabilized shut-in value."""
    rows = tuple(_iterable(points, "points", code="invalid_points"))
    names = " or ".join(kind.__name__ for kind in kinds)
    kind = type(rows[0]) if rows else kinds[0]
    if kind not in kinds or any(type(row) is not kind for row in rows):
        raise _rejection("invalid_points", "points", f"points must hold {names} records, one kind")
    if stabilized_point is not None and type(stabilized_point) is not kind:
        raise _rejection("invalid_points", "stabilized_point",
                         f"stabilized_point must be None or a {kind.__name__}")
    if len(rows) < 2:
        raise _rejection("too_few_points", "points",
                         f"a fit needs at least 2 rates, got {len(rows)}",
                         value=len(rows), limit=2)
    if stabilized_point is not None:
        return rows, kind, stabilized_point
    first = _shut_in(rows[0])
    for row in rows[1:]:
        if not isclose(_shut_in(row), first, rel_tol=_ROUNDING):
            raise _rejection("shut_in_values_differ", "points",
                             "without stabilized_point the points must be stabilized rates from "
                             "one shut-in value; an isochronal or modified isochronal test "
                             "needs its stabilized point", value=_shut_in(row), limit=first)
    return rows, kind, rows[0]


def _distinct(values: list[float], code: str, what: str) -> None:
    if isclose(min(values), max(values), rel_tol=_ROUNDING):
        raise _rejection(code, "points", f"the points must have different {what}",
                         value=values[0])


def _residuals(predicted: list[float], rates: list[float]) -> tuple[float, ...]:
    return tuple(100.0 * (p / q - 1.0) for p, q in zip(predicted, rates))


def fit_back_pressure(points: tuple[FlowPoint, ...], *,
                      stabilized_point: FlowPoint | None) -> BackPressureFit:
    """C and n of q = C (pr^2 - pwf^2)^n, by least squares of ln q on ln drawdown.

    ``stabilized_point=None`` says the points are stabilized rates from one shut-in pressure (a
    flow-after-flow test). For an isochronal or modified isochronal test give the points of the
    short periods, which set n, and the extended flow as ``stabilized_point``, which sets C.
    """
    rows, _, anchor = _test(points, stabilized_point, (FlowPoint,))
    rates = [float(row.gas_rate_mscf_day) for row in rows]
    drawdowns = [_drawdown(row) for row in rows]
    _distinct(drawdowns, "drawdowns_not_distinct", "drawdowns")
    _, slope = _kernel.back_pressure_line(rates, drawdowns)
    if not 0.5 - _ROUNDING <= slope <= 1.0 + _ROUNDING:
        raise _rejection("exponent_outside_range", "points",
                         f"the exponent n must lie from 0.5 to 1, the fit gives {slope:.4g}: "
                         "check that the rates are stabilized and the well unloaded",
                         value=slope, unit="1", limit=0.5 if slope < 0.5 else 1.0)
    exponent = min(1.0, max(0.5, slope))
    transient = _kernel.intercept_at(rates, drawdowns, exponent)
    coefficient = transient
    if stabilized_point is not None:
        coefficient = _kernel.coefficient_through(
            float(anchor.gas_rate_mscf_day), _drawdown(anchor), exponent)
    pressure = _shut_in(anchor)
    open_flow = _kernel.back_pressure_rate(coefficient, exponent, pressure * pressure)
    largest = max([*rates, float(anchor.gas_rate_mscf_day)])
    return BackPressureFit(
        coefficient=coefficient, exponent=exponent, transient_coefficient=transient,
        shut_in_pressure_psia=pressure, open_flow_mscf_day=open_flow,
        open_flow_over_largest_rate=open_flow / largest,
        rate_residuals_percent=_residuals(
            [_kernel.back_pressure_rate(transient, exponent, d) for d in drawdowns], rates),
        points=rows, stabilized_point=stabilized_point)


def _nonnegative(value: float, scale: float, name: str, code: str) -> float:
    """``value``, or zero when it is below zero only by rounding."""
    if value >= 0.0:
        return value
    if -value <= _ROUNDING * scale:
        return 0.0
    raise _rejection(code, "points",
                     f"the fit gives a negative {name} ({value:.4g}): the rates do not follow "
                     "a q + b q^2", value=value, limit=0.0)


def fit_laminar_turbulent(
        points: tuple[FlowPoint, ...] | tuple[PseudoPressurePoint, ...], *,
        stabilized_point: FlowPoint | PseudoPressurePoint | None) -> LaminarTurbulentFit:
    """a and b of drawdown = a q + b q^2, by least squares of drawdown / q on q.

    ``FlowPoint`` records use pressure squared and ``PseudoPressurePoint`` records
    pseudo-pressure. ``stabilized_point`` is as in ``fit_back_pressure``: None for stabilized
    points, and the extended flow of an isochronal or modified isochronal test, whose short
    periods set b and whose extended flow sets a.
    """
    rows, kind, anchor = _test(points, stabilized_point, (FlowPoint, PseudoPressurePoint))
    rates = [float(row.gas_rate_mscf_day) for row in rows]
    drawdowns = [_drawdown(row) for row in rows]
    _distinct(rates, "rates_not_distinct", "rates")
    transient, b = _kernel.lit_line(rates, drawdowns)
    scale = max(d / q for q, d in zip(rates, drawdowns))
    transient = _nonnegative(transient, scale, "a", "negative_laminar_coefficient")
    b = _nonnegative(b, scale / max(rates), "b", "negative_turbulent_coefficient")
    a = transient
    if stabilized_point is not None:
        rate, drawdown = float(anchor.gas_rate_mscf_day), _drawdown(anchor)
        a = _nonnegative((drawdown - b * rate * rate) / rate, drawdown / rate,
                         "stabilized a", "negative_laminar_coefficient")
    shut_in = _shut_in(anchor)
    pressure_squared = kind is FlowPoint
    open_flow = _kernel.lit_rate(a, b, shut_in * shut_in if pressure_squared else shut_in)
    largest = max([*rates, float(anchor.gas_rate_mscf_day)])
    return LaminarTurbulentFit(
        drawdown_basis="pressure_squared" if pressure_squared else "pseudo_pressure",
        a=a, b=b, transient_a=transient,
        shut_in_pressure_psia=shut_in if pressure_squared else None,
        shut_in_pseudo_pressure_psia2_cp=None if pressure_squared else shut_in,
        open_flow_mscf_day=open_flow, open_flow_over_largest_rate=open_flow / largest,
        rate_residuals_percent=_residuals(
            [_kernel.lit_rate(transient, b, d) for d in drawdowns], rates),
        points=rows, stabilized_point=stabilized_point)


def _checked(fit):
    """The fit, refused unless its numbers are those of its own points."""
    if type(fit) is BackPressureFit:
        again = fit_back_pressure(fit.points, stabilized_point=fit.stabilized_point)
        names = ("coefficient", "exponent", "shut_in_pressure_psia")
    elif type(fit) is LaminarTurbulentFit:
        again = fit_laminar_turbulent(fit.points, stabilized_point=fit.stabilized_point)
        if fit.drawdown_basis != again.drawdown_basis:
            raise _rejection("inconsistent_fit", "fit",
                             "drawdown_basis is not that of the points")
        names = ("a", "b", "shut_in_pressure_psia" if again.drawdown_basis == "pressure_squared"
                 else "shut_in_pseudo_pressure_psia2_cp")
    else:
        raise _rejection("invalid_fit", "fit",
                         "fit must come from fit_back_pressure or fit_laminar_turbulent")
    for name in names:
        given = _number(getattr(fit, name), "invalid_fit", name, "1")
        if not isclose(given, getattr(again, name), rel_tol=_ROUNDING):
            raise _rejection("inconsistent_fit", "fit",
                             f"{name} is not that of the points of the fit", value=given)
    return again


def _answer(fit, rate: float) -> DeliverabilityRate:
    largest = fit.open_flow_mscf_day / fit.open_flow_over_largest_rate
    return DeliverabilityRate(gas_rate_mscf_day=rate, rate_over_largest_tested=rate / largest)


def rate_at_pressure(fit: BackPressureFit | LaminarTurbulentFit, *,
                     flowing_pressure_psia: float) -> DeliverabilityRate:
    """Stabilized rate at a flowing sandface pressure, from 0 to the shut-in pressure.

    For a fit on pressure; a fit on pseudo-pressure is read with ``rate_at_pseudo_pressure``.
    """
    again = _checked(fit)
    if type(again) is LaminarTurbulentFit and again.drawdown_basis != "pressure_squared":
        raise _rejection("wrong_drawdown_basis", "fit",
                         "the fit is on pseudo-pressure: use rate_at_pseudo_pressure")
    flowing = _pressure(flowing_pressure_psia, "flowing_pressure_psia")
    shut_in = again.shut_in_pressure_psia
    _below(flowing, shut_in, "flowing_pressure_psia", "psia", strictly=False)
    drawdown = (shut_in - flowing) * (shut_in + flowing)
    if type(again) is BackPressureFit:
        return _answer(again, _kernel.back_pressure_rate(again.coefficient, again.exponent,
                                                         drawdown))
    return _answer(again, _kernel.lit_rate(again.a, again.b, drawdown))


def rate_at_pseudo_pressure(fit: LaminarTurbulentFit, *,
                            flowing_pseudo_pressure_psia2_cp: float) -> DeliverabilityRate:
    """Stabilized rate at the pseudo-pressure of a flowing sandface pressure."""
    again = _checked(fit)
    if type(again) is not LaminarTurbulentFit or again.drawdown_basis != "pseudo_pressure":
        raise _rejection("wrong_drawdown_basis", "fit",
                         "the fit is on pressure squared: use rate_at_pressure")
    flowing = _pseudo(flowing_pseudo_pressure_psia2_cp, "flowing_pseudo_pressure_psia2_cp")
    shut_in = again.shut_in_pseudo_pressure_psia2_cp
    _below(flowing, shut_in, "flowing_pseudo_pressure_psia2_cp", "psia2/cP", strictly=False)
    return _answer(again, _kernel.lit_rate(again.a, again.b, shut_in - flowing))


_public(__name__)
