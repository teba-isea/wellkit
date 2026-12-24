"""Records and error measures shared by the reserved-month comparators."""

from dataclasses import dataclass, field
from datetime import date
from math import fsum, hypot, sqrt
from typing import Literal

from .._errors import WellkitError, _naming, _ValueRejection

_DEFINITION = (
    "d = predicted - observed at each test month and w = its test weight; "
    "rmse = sqrt(sum(w*d^2)/sum(w)); mae = sum(w*abs(d))/sum(w); mean_error = sum(w*d)/sum(w)"
)


@dataclass(frozen=True)
class ErrorMeasures:
    """Errors of one predicted quantity over one candidate's test months, in ``unit``.

    ``months`` counts the test months with a positive weight. With one month,
    rmse and mae equal its absolute difference.
    """

    quantity: Literal["associated_volume", "ratio", "active_rate"]
    unit: str
    rmse: float
    mae: float
    mean_error: float
    months: int
    definition: str = field(default=_DEFINITION, init=False)


@dataclass(frozen=True)
class ComparisonFailure:
    """Why one candidate has no errors.

    ``months`` lists the test months a fitted curve could not predict. It is
    empty for a failed fit. ``context`` holds (name, JSON value) pairs.
    """

    stage: Literal["fit", "prediction"]
    code: str
    message: str
    months: tuple[date, ...] = ()
    context: tuple[tuple[str, str], ...] = ()


def _items(values, name, code):
    try:
        return iter(values)
    except TypeError as exc:
        raise WellkitError(f"{name} must be iterable, got {type(values).__name__}", code=code,
                           field=name) from exc


def _window(history_start, test_start, test_stop):
    """Require first-of-month dates history_start < test_start < test_stop."""
    def reject(name, day, expected):
        shown = day if type(day) is date else type(day).__name__
        raise _ValueRejection("invalid_window", name, shown, expected, unit="")

    for name, day in (("history_start", history_start), ("test_start", test_start),
                      ("test_stop", test_stop)):
        if type(day) is not date or day.day != 1:
            reject(name, day, "a first-of-month datetime.date")
    for name, day, earlier, limit in (("test_start", test_start, "history_start", history_start),
                                      ("test_stop", test_stop, "test_start", test_start)):
        if day <= limit:
            reject(name, day, f"a month after {earlier} {limit}")


def _candidates(candidates, types):
    """Return at least one record of the given types, with unique nonempty labels."""
    candidates = tuple(_items(candidates, "candidates", "invalid_options"))
    names = " or ".join(kind.__name__ for kind in types)
    if not candidates:
        raise _ValueRejection("invalid_options", "candidates", 0, f"at least 1 {names}",
                              unit="candidates")
    labels = set()
    for index, candidate in enumerate(candidates):
        name = f"candidates[{index}]"
        if type(candidate) not in types:
            raise _ValueRejection("invalid_options", name, type(candidate).__name__, f"a {names}",
                                  unit="")
        label = candidate.label
        if type(label) is not str or not label.strip() or label in labels:
            shown = label if type(label) is str else type(label).__name__
            raise _ValueRejection("invalid_options", f"{name}.label", shown,
                                  "a nonempty string no other candidate uses", unit="")
        labels.add(label)
    return candidates


def _test_weights(weights, scored, test_start, test_stop):
    """Return (month, weight) for every usable test month, all 1 when weights is None."""
    if weights is None:
        return tuple((month, 1.0) for month in scored)

    def reject(value, expected, *, code="invalid_weights", name="test_weights"):
        raise _ValueRejection(code, name, value, expected, unit="")

    factors = {}
    for index, pair in enumerate(_items(weights, "test_weights", "invalid_weights")):
        name = f"test_weights[{index}]"
        if type(pair) not in (tuple, list) or len(pair) != 2:
            reject(type(pair).__name__, "a (month, weight) pair", name=name)
        month, weight = pair
        if type(month) is not date or month.day != 1 or not test_start <= month < test_stop:
            shown = month if type(month) is date else type(month).__name__
            reject(shown, f"a first-of-month date from {test_start} up to but excluding {test_stop}",
                   name=name)
        if month in factors:
            reject(month, "each month only once", name=name)
        with _naming(month):
            if type(weight) not in (int, float):
                reject(type(weight).__name__, "a finite number of 0 or more", name=name)
            try:
                number = float(weight)
            except OverflowError:
                reject(f"an integer with {weight.bit_length()} bits", "a number within floating-point range",
                       code="numeric_range", name=name)
            if not 0 <= number < float("inf"):
                reject(number, "a finite number of 0 or more", name=name)
        factors[month] = number
    if factors.keys() != set(scored):
        missing = sorted(set(scored) - factors.keys())
        unused = sorted(factors.keys() - set(scored))
        raise WellkitError(
            "invalid_weights: test_weights needs one pair for each usable test month. "
            f"Missing {[str(m) for m in missing]}, not usable {[str(m) for m in unused]}",
            code="invalid_weights", field="test_weights")
    if scored and not any(factors.values()):
        reject(0, "at least one usable test month with a positive weight")
    return tuple((month, factors[month]) for month in scored)


def _error_measures(quantity, unit, differences, weights):
    """Measures of predicted minus observed values. Zero-weight months do not count."""
    top = max(weights)
    scaled = tuple(weight / top for weight in weights)
    total = fsum(scaled)
    divisor = sqrt(total)
    pairs = tuple((d, w) for d, w in zip(differences, scaled, strict=True) if w)
    return ErrorMeasures(
        quantity, unit,
        hypot(*(d * sqrt(w) / divisor for d, w in pairs)),
        fsum(abs(d) * w / total for d, w in pairs),
        fsum(d * w / total for d, w in pairs),
        len(pairs),
    )
