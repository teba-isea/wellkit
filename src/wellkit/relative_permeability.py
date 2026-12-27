"""Water and oil relative permeability curves of the Corey and LET forms.

``corey`` and ``let`` build the rows that ``waterflood.linear_waterflood`` takes from end
points and shape parameters. ``fit_curve`` finds the shape parameters of measured rows, with
their uncertainty. The end points are yours: they are measured, not fitted. Nothing here
knows of capillary pressure, hysteresis, temperature or a third phase.
"""
from dataclasses import dataclass
from math import exp, log, sqrt
from typing import Literal

from ._boundary import public as _public
from ._kernels import relative_permeability as _kernel
from ._validation import _iterable
from .waterflood import RelativePermeabilityPoint
from .well import _number, _rejection

__stability__ = "stable"

__all__ = [
    "LetShape", "corey", "let", "FittedParameter", "PhaseFit", "CurveInterval",
    "RelativePermeabilityFit", "fit_curve",
]

Model = Literal["corey", "let"]

_MAX_ROWS = 2000
# The same ceiling as the rows of linear_waterflood.
_MAX_END_POINT = 10
# Saturations this close to an end of the mobile range are that end.
_AT_END = 1e-9
# A row at an end of the range may differ from the declared end value by this much.
_END_VALUE = 1e-6
# Both curves are monotonic, so no row lies above its end point; the margin is for measurement noise.
_END_EXCESS = 0.05
# Lower limits of L, E and T are from the LET paper; the upper ones, and Corey's, are ours.
_BOUNDS = {
    "corey": ((0.05,), (20.0,)),
    "let": ((1.0, 1e-3, 0.5), (20.0, 1e3, 20.0)),
}
_NAMES = {"corey": ("exponent",), "let": ("l", "e", "t")}
# Degrees of freedom that a phase must keep: interior saturations less parameters.
_LEAST_FREEDOM = 2
# A 95 % interval wider than this factor on either side says the rows do not fix the value.
_WIDEST_FACTOR = 100.0
_BAND_STEPS = 20


@dataclass(frozen=True, kw_only=True)
class LetShape:
    """The L, E and T of one phase: lower part, position of the slope and upper part.

    "Lower" and "upper" are along the curve of that phase. The paper reports, from
    experience, L at least 1, E above 0 and T at least 0.5.
    """

    l: float
    e: float
    t: float

    def __post_init__(self):
        code = "invalid_shape_parameter"
        _number(self.l, code, "l", "1", minimum=1, maximum=20)
        _number(self.e, code, "e", "1", above=0, maximum=1e3)
        _number(self.t, code, "t", "1", minimum=0.5, maximum=20)


@dataclass(frozen=True, kw_only=True)
class FittedParameter:
    """A fitted value with its standard error and approximate 95 % interval.

    The interval is value times or divided by one factor: it comes from the standard error of
    the logarithm and Student's t.
    """

    value: float
    standard_error: float
    low: float
    high: float


@dataclass(frozen=True, kw_only=True)
class PhaseFit:
    """The fit of one phase.

    ``parameters`` holds the exponent for Corey, and L, E and T in this order for LET.
    ``residuals`` is fitted minus measured at ``water_saturations``, the interior rows.
    ``largest_correlation`` is the largest correlation between two parameters, in absolute
    value, and 0 for one parameter. Near 1 it says that they trade against each other.
    """

    parameters: tuple[FittedParameter, ...]
    water_saturations: tuple[float, ...]
    residuals: tuple[float, ...]
    degrees_of_freedom: int
    residual_standard_error: float
    largest_correlation: float


@dataclass(frozen=True, kw_only=True)
class CurveInterval:
    """Fitted curves at one water saturation, with approximate 95 % intervals of each mean."""

    water_saturation: float
    water: float
    water_low: float
    water_high: float
    oil: float
    oil_low: float
    oil_high: float


@dataclass(frozen=True, kw_only=True)
class RelativePermeabilityFit:
    """Both phases fitted to measured rows.

    ``curve`` runs over the whole mobile range in 20 equal steps. ``points`` are its central
    values as rows for ``linear_waterflood``. ``measured_range`` is the water saturation of the
    first and last interior row: the curve outside it is the form, not a measurement.

    The intervals cover only the scatter of the rows about the form, taken as independent and of
    equal size. They cover neither the end points, nor the error of the laboratory method, nor
    whether the sample stands for the reservoir.
    """

    model: Model
    water: PhaseFit
    oil: PhaseFit
    curve: tuple[CurveInterval, ...]
    points: tuple[RelativePermeabilityPoint, ...]
    measured_range: tuple[float, float]


def _end_points(connate, residual, water_end, oil_end):
    code = "invalid_end_point"
    connate = _number(connate, code, "connate_water_saturation", "fraction", minimum=0,
                      maximum=1)
    residual = _number(residual, code, "residual_oil_saturation", "fraction", minimum=0,
                       maximum=1)
    if not 1.0 - residual - connate > _AT_END:
        raise _rejection(code, "residual_oil_saturation",
                         "connate water and residual oil leave no saturation that moves",
                         value=residual, unit="fraction", limit=1.0 - connate)
    water_end, oil_end = (
        _number(value, code, field, "fraction", above=0, maximum=_MAX_END_POINT)
        for value, field in ((water_end, "water_end_point"), (oil_end, "oil_end_point")))
    return connate, residual, water_end, oil_end


def _normalized(saturation: float, connate: float, residual: float, field: str) -> float:
    """Eq. 3 of the paper; refuses a saturation outside the mobile range."""
    highest = 1.0 - residual
    s = (saturation - connate) / (highest - connate)
    if saturation < connate - _AT_END or saturation > highest + _AT_END:
        raise _rejection("saturation_outside_curve", field,
                         f"the curve runs from water saturation {connate:g} to {highest:g}, "
                         f"got {saturation!r}", value=saturation, unit="fraction",
                         limit=connate if saturation < connate else highest)
    if saturation <= connate + _AT_END:
        return 0.0
    return 1.0 if saturation >= highest - _AT_END else s


def _saturations(values) -> tuple[float, ...]:
    field = "water_saturations"
    rows = tuple(_iterable(values, field, code="invalid_saturations"))
    if not 1 <= len(rows) <= _MAX_ROWS:
        raise _rejection("invalid_saturations", field,
                         f"{field} must hold 1 to {_MAX_ROWS} values", value=len(rows),
                         unit="rows")
    rows = tuple(_number(value, "invalid_saturations", field, "fraction", minimum=0, maximum=1)
                 for value in rows)
    if any(high <= low for low, high in zip(rows, rows[1:])):
        raise _rejection("invalid_saturations", field, f"{field} must increase")
    return rows


def _rows(saturations, ends, model, water, oil) -> tuple[RelativePermeabilityPoint, ...]:
    connate, residual, water_end, oil_end = ends
    found = []
    for value in saturations:
        s = _normalized(value, connate, residual, "water_saturations")
        found.append(RelativePermeabilityPoint(
            water_saturation=value,
            water=water_end * _kernel.shape(model, s, water, "water"),
            oil=oil_end * _kernel.shape(model, s, oil, "oil")))
    return tuple(found)


def corey(*, water_saturations: tuple[float, ...], connate_water_saturation: float,
          residual_oil_saturation: float, water_end_point: float, oil_end_point: float,
          water_exponent: float, oil_exponent: float) -> tuple[RelativePermeabilityPoint, ...]:
    """Corey curves: each end point times a power of the normalized saturation of its phase.

    ``water_end_point`` is the water relative permeability at residual oil and
    ``oil_end_point`` the oil one at connate water, both on one base permeability. Saturations
    increase and stay between connate water and one minus residual oil.
    """
    ends = _end_points(connate_water_saturation, residual_oil_saturation, water_end_point,
                       oil_end_point)
    water, oil = (
        _number(value, "invalid_shape_parameter", field, "1", above=0, maximum=20)
        for value, field in ((water_exponent, "water_exponent"), (oil_exponent, "oil_exponent")))
    return _rows(_saturations(water_saturations), ends, "corey", (water,), (oil,))


def let(*, water_saturations: tuple[float, ...], connate_water_saturation: float,
        residual_oil_saturation: float, water_end_point: float, oil_end_point: float,
        water: LetShape, oil: LetShape) -> tuple[RelativePermeabilityPoint, ...]:
    """LET curves of Lomeland, Ebeltoft and Thomas (2005).

    The end points and saturations are as in ``corey``; ``water`` and ``oil`` give the three
    shape parameters of each phase.
    """
    ends = _end_points(connate_water_saturation, residual_oil_saturation, water_end_point,
                       oil_end_point)
    for name, value in (("water", water), ("oil", oil)):
        if type(value) is not LetShape:
            raise _rejection("invalid_shape_parameter", name, f"{name} must be a LetShape")
    return _rows(_saturations(water_saturations), ends, "let",
                 (water.l, water.e, water.t), (oil.l, oil.e, oil.t))


def _interior(rows, ends) -> list[tuple[float, float, float, float]]:
    """(saturation, normalized, water, oil) of the rows strictly inside the mobile range."""
    connate, residual, water_end, oil_end = ends
    found = []
    for row in rows:
        s = _normalized(row.water_saturation, connate, residual, "rows")
        if 0.0 < s < 1.0:
            for name, measured, end_point in (("water", row.water, water_end),
                                              ("oil", row.oil, oil_end)):
                if measured > end_point * (1.0 + _END_EXCESS):
                    raise _rejection("end_point_mismatch", f"rows.{name}",
                                     f"at water saturation {row.water_saturation!r} {name} is "
                                     f"{measured!r}, above its end point {end_point:g}; check "
                                     "that the water and oil end points are not swapped",
                                     value=measured, unit="fraction", limit=float(end_point))
            found.append((float(row.water_saturation), s, float(row.water), float(row.oil)))
            continue
        for name, measured, declared in (("water", row.water, water_end * s),
                                         ("oil", row.oil, oil_end * (1.0 - s))):
            if abs(measured - declared) > _END_VALUE:
                raise _rejection("end_point_mismatch", f"rows.{name}",
                                 f"at water saturation {row.water_saturation!r} the end points "
                                 f"say {name} is {declared:g}, and the row says {measured!r}",
                                 value=measured, unit="fraction", limit=float(declared))
    return found


def _phase(model, phase, saturations, normalized, measured, end_point):
    """Fit one phase; returns the record, the parameters and the covariance of their logarithms."""
    lower, upper = _BOUNDS[model]
    names = _NAMES[model]
    parameters, residuals, jacobian, converged = _kernel.fit(
        model, normalized, measured, phase, end_point, lower, upper)
    if not converged:
        raise _rejection("fit_not_converged", phase, f"the {phase} fit did not converge")
    for name, value, low, high in zip(names, parameters, lower, upper):
        if not log(low) + 1e-6 < log(value) < log(high) - 1e-6:
            raise _rejection("fit_at_limit", f"{phase}.{name}",
                             f"the best {phase} {name} is at the limit {value:.4g} of the range "
                             f"{low:g} to {high:g}: the form does not describe these rows",
                             value=value, unit="1", limit=low if value < sqrt(low * high) else high)
    covariance = _kernel.covariance(jacobian, residuals)
    if covariance is None:
        raise _rejection("parameters_not_determined", phase,
                         f"the {phase} rows do not determine the parameters separately")
    # Imported here: only the fit needs it.
    from scipy.stats import t as student
    freedom = len(measured) - len(parameters)
    reach = float(student.ppf(0.975, freedom))
    errors = [sqrt(max(float(covariance[i, i]), 0.0)) for i in range(len(parameters))]
    for name, error in zip(names, errors):
        if reach * error > log(_WIDEST_FACTOR):
            raise _rejection("parameters_not_determined", f"{phase}.{name}",
                             f"the 95 % interval of the {phase} {name} is wider than a factor "
                             f"of {_WIDEST_FACTOR:g} on each side", value=error, unit="1")
    correlation = max((abs(float(covariance[i, j])) / (errors[i] * errors[j])
                       for i in range(len(errors)) for j in range(i)
                       if errors[i] * errors[j] > 0), default=0.0)
    record = PhaseFit(
        parameters=tuple(FittedParameter(
            value=value, standard_error=value * error, low=value * exp(-reach * error),
            high=value * exp(reach * error)) for value, error in zip(parameters, errors)),
        water_saturations=saturations, residuals=tuple(residuals), degrees_of_freedom=freedom,
        residual_standard_error=sqrt(sum(r * r for r in residuals) / freedom),
        largest_correlation=min(correlation, 1.0))
    return record, parameters, covariance, reach


def _interval(model, phase, s, end_point, parameters, covariance, reach):
    """Central value and interval of one curve at one saturation, inside 0 and the end point.

    Corey's curve is monotonic in its exponent, so the ends of the exponent's interval are the
    ends of the curve's. For LET it is the delta method on log(k / (end - k)), where the form
    is linear in log E.
    """
    shape = _kernel.shape(model, s, parameters, phase)
    value = end_point * shape
    if not 0.0 < shape < 1.0:
        return value, value, value
    if model == "corey":
        factor = exp(reach * sqrt(float(covariance[0, 0])))
        low, high = (end_point * _kernel.shape(model, s, (parameters[0] * f,), phase)
                     for f in (factor, 1.0 / factor))
        return value, low, high
    slope = [g / (shape * (1.0 - shape))
             for g in _kernel.gradient(model, s, parameters, phase)]
    variance = sum(a * b * float(covariance[i, j])
                   for i, a in enumerate(slope) for j, b in enumerate(slope))
    half = reach * sqrt(max(variance, 0.0))
    logit = log(shape / (1.0 - shape))
    low, high = (end_point * _kernel.logistic(logit + step) for step in (-half, half))
    return value, low, high


def fit_curve(rows: tuple[RelativePermeabilityPoint, ...], *, model: Model,
              connate_water_saturation: float, residual_oil_saturation: float,
              water_end_point: float, oil_end_point: float) -> RelativePermeabilityFit:
    """Shape parameters of each phase by least squares on relative permeability.

    The end points are not fitted. Rows strictly between connate water and one minus residual
    oil count; each phase needs two more distinct saturations among them than it has
    parameters, so 3 for Corey and 5 for LET. A row at either end must agree with the end
    points, and a row inside the range with a value more than 5 % above its end point is
    refused.

    Raises ``WellkitError`` for too few rows, a best fit at the limit of a parameter and rows
    that leave a parameter undetermined.
    """
    if type(model) is not str or model not in _BOUNDS:
        raise _rejection("unknown_model", "model", "model must be 'corey' or 'let'")
    ends = _end_points(connate_water_saturation, residual_oil_saturation, water_end_point,
                       oil_end_point)
    given = tuple(_iterable(rows, "rows", code="invalid_relative_permeability"))
    if len(given) > _MAX_ROWS or any(type(row) is not RelativePermeabilityPoint for row in given):
        raise _rejection("invalid_relative_permeability", "rows",
                         f"rows must hold at most {_MAX_ROWS} RelativePermeabilityPoint rows")
    interior = sorted(_interior(given, ends))
    needed = len(_NAMES[model]) + _LEAST_FREEDOM
    distinct = len({s for _, s, _, _ in interior})
    if distinct < needed:
        raise _rejection("too_few_points", "rows",
                         f"a {model} fit with uncertainty needs {needed} distinct saturations "
                         f"inside the mobile range, got {distinct}", value=distinct,
                         unit="rows", limit=needed)
    saturations, normalized, water_values, oil_values = map(tuple, zip(*interior))
    connate, residual, water_end, oil_end = ends
    fits = {}
    for phase, measured, end_point in (("water", water_values, water_end),
                                       ("oil", oil_values, oil_end)):
        fits[phase] = (*_phase(model, phase, saturations, list(normalized), list(measured),
                               end_point), end_point)
    width = 1.0 - residual - connate
    curve, points = [], []
    for step in range(_BAND_STEPS + 1):
        s = step / _BAND_STEPS
        saturation = connate + s * width
        bands = {}
        for phase, (_, parameters, covariance, reach, end_point) in fits.items():
            bands[phase] = _interval(model, phase, s, end_point, parameters, covariance, reach)
        water, oil = bands["water"], bands["oil"]
        curve.append(CurveInterval(
            water_saturation=saturation, water=water[0], water_low=water[1], water_high=water[2],
            oil=oil[0], oil_low=oil[1], oil_high=oil[2]))
        points.append(RelativePermeabilityPoint(saturation, water[0], oil[0]))
    return RelativePermeabilityFit(
        model=model, water=fits["water"][0], oil=fits["oil"][0], curve=tuple(curve),
        points=tuple(points), measured_range=(saturations[0], saturations[-1]))


_public(__name__)
