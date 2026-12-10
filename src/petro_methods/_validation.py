"""Shape checks for inputs accepted by the public API."""

from ._errors import PetroMethodsError


def _iterable(value, name):
    try:
        return iter(value)
    except TypeError as exc:
        raise PetroMethodsError(f"{name} must be iterable") from exc


def _pairs(values, name):
    for row in _iterable(values, name):
        try:
            left, right = row
        except (TypeError, ValueError) as exc:
            raise PetroMethodsError(f"{name} must contain pairs") from exc
        yield left, right
