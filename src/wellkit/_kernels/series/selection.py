"""Explicit selection from one resolved, date-ordered numeric series."""
from ..._validation import _iterable, _pairs
from ._error import SeriesError
from datetime import date

from .comparison import _number

__all__ = ["select_positions", "select_dates"]


def _observations(observations):
    rows = []
    previous = date.min
    for at, value in _pairs(observations, "observations", code="invalid_pairs"):
        if type(at) is not date:
            raise SeriesError("date_required")
        if at < previous:
            raise SeriesError("unordered_observations")
        _number(value)
        rows.append((at, value))
        previous = at
    return tuple(rows)


def select_positions(observations, *, positions, missing):
    """Zero-based nonnegative positions in requested order; repeats are retained.

    missing='raise' rejects absent positions; 'null' returns None for each absent
    position, distinct from an existing (date, None) observation.
    """
    if missing not in ("raise", "null"):
        raise SeriesError("invalid_missing_policy")
    rows = _observations(observations)
    result = []
    for index in _iterable(positions, "positions", code="invalid_iterable"):
        if type(index) is not int or index < 0:
            raise SeriesError("invalid_position")
        if index >= len(rows):
            if missing == "raise":
                raise SeriesError("position_absent")
            result.append(None)
        else:
            result.append(rows[index])
    return tuple(result)


def select_dates(observations, *, dates, duplicates, missing):
    """One tuple of observations per exact requested date, in query order.

    duplicates='all'/'first'/'last'/'raise' controls multiple matches at a queried
    date. missing='empty' returns (); 'raise' rejects an absent date. No nearest
    date, parsing, timezone conversion or observation filling is performed.
    """
    if duplicates not in ("all", "first", "last", "raise"):
        raise SeriesError("invalid_duplicates_policy")
    if missing not in ("raise", "empty"):
        raise SeriesError("invalid_missing_policy")
    grouped = {}
    for row in _observations(observations):
        grouped.setdefault(row[0], []).append(row)
    result = []
    for at in _iterable(dates, "dates", code="invalid_iterable"):
        if type(at) is not date:
            raise SeriesError("date_required")
        matches = tuple(grouped.get(at, ()))
        if not matches and missing == "raise":
            raise SeriesError("date_absent")
        if len(matches) > 1 and duplicates == "raise":
            raise SeriesError("duplicate_date")
        if duplicates == "first":
            matches = matches[:1]
        elif duplicates == "last":
            matches = matches[-1:]
        result.append(matches)
    return tuple(result)
