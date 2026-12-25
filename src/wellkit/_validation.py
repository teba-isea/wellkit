"""Shape checks for inputs accepted by the public API."""

from collections import Counter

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
