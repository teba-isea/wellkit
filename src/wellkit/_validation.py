"""Shape checks for inputs accepted by the public API."""

from ._errors import WellkitError


def _iterable(value, name, *, code: str | None = None):
    try:
        return iter(value)
    except TypeError as exc:
        raise WellkitError(f"{name} must be iterable", code=code) from exc


def _pairs(values, name, *, code: str | None = None):
    for row in _iterable(values, name, code=code):
        try:
            left, right = row
        except (TypeError, ValueError) as exc:
            raise WellkitError(f"{name} must contain pairs", code=code) from exc
        yield left, right
