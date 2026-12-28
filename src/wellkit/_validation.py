"""Shape checks for inputs accepted by the public API."""

from collections import Counter
from datetime import date
from math import isfinite

from ._errors import WellkitError


def _iterable(value, name, *, code: str | None = None):
    try:
        return iter(value)
    except TypeError as exc:
        raise WellkitError(f"{name} must be iterable", code=code) from exc


def _pairs(values, name, *, code: str | None = None):
    for index, row in enumerate(_iterable(values, name, code=code)):
        try:
            left, right = row
        except (TypeError, ValueError) as exc:
            raise WellkitError(f"{name} must contain pairs, got {shown(row)} in {name}[{index}]", code=code) from exc
        yield left, right


def point_out(error, place):
    """Say in a refusal which row it is about. The code, field and context do not change."""
    if error.args and place not in str(error.args[0]):
        error.args = (f"{error.args[0]} ({place})", *error.args[1:])


def _each(values, name, check):
    """``check`` every item of a sequence, naming the position of the one it refuses."""
    checked = []
    for index, value in enumerate(values):
        try:
            checked.append(check(value))
        except WellkitError as error:
            point_out(error, f"{name}[{index}]")
            raise
    return tuple(checked)


def why_excluded(exclusions):
    """End a refusal with how many observations were left out and why. ``exclusions`` are (row, reason) pairs.

    A row outside the requested window was never a candidate, so it is not counted.
    """
    reasons = Counter(reason for _, reason in exclusions if reason != "outside_window").most_common()
    if not reasons:
        return ". None was excluded"
    return f". Excluded {sum(count for _, count in reasons)}: " + ", ".join(f"{count} {reason}" for reason, count in reasons)


def shown(value):
    """Describe a rejected value without letting an absurd one raise."""
    try:
        text = repr(value)
    except ValueError:
        return "an integer too large to display"
    return text if len(text) <= 60 else f"{text[:57]}..."


def _rejection(code: str, field: str, message: str, *, value=None, unit: str = "",
               limit: float | None = None, **details) -> WellkitError:
    context: dict[str, object] = {"value": value, "unit": unit, **details}
    if limit is not None:
        context["limit"] = limit
    return WellkitError(f"{code}: {message}", code=code, field=field, context=context)


def _number(value, code: str, field: str, unit: str, *, above: float | None = None,
            minimum: float | None = None, maximum: float | None = None) -> float:
    """A finite float inside the stated bounds; ``above`` is an excluded lower bound."""
    result = None
    if type(value) in (int, float):
        try:
            result = float(value)
        except OverflowError:
            pass
    if result is None or not isfinite(result):
        kind = shown(value)
        raise _rejection(code, field, f"{field} must be a finite number in {unit}, got {kind}",
                         unit=unit)
    for bound, broken, word in (
            (above, above is not None and result <= above, "above"),
            (minimum, minimum is not None and result < minimum, "at least"),
            (maximum, maximum is not None and result > maximum, "at most")):
        if broken:
            raise _rejection(code, field, f"{field} must be {word} {bound:g} {unit}, "
                             f"got {result!r}", value=result, unit=unit, limit=float(bound))
    return result


def _date(value, field: str) -> date:
    if type(value) is not date:
        raise _rejection("invalid_date", field,
                         f"{field} must be a datetime.date, got {shown(value)}")
    return value
