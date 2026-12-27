"""Pairs of well names that may be the same well. Proposals only."""

import re

from ..._frames import optional, refuse
from .match import plain


def _parts(name):
    """Letter and digit runs, without separators or leading zeros: X5 and X-05 are both ('x', '5')."""
    return tuple(part.lstrip("0") or "0" for part in re.findall(r"\d+|[a-z]+", plain(name)))


def _list(option, given):
    if isinstance(given, str) or not hasattr(given, "__iter__"):
        refuse("invalid_options", f"{option} must be a list of well names", option)
    values = list(given)
    if any(value is not None and type(value) is not str for value in values):
        refuse("invalid_options", f"{option} must hold text", option)
    return list(dict.fromkeys(value for value in values if value and value.strip()))


def match_wells(names, known):
    pl = optional("polars")
    names, known = _list("names", names), _list("known", known)
    by_parts = {}
    for well in known:
        by_parts.setdefault(_parts(well), []).append(well)
    tidy = lambda name: " ".join(name.split()).casefold()
    out = []
    for name in names:
        found = by_parts.get(_parts(name), []) if _parts(name) else []
        if not found:
            row = (None, "no_match", None)
        elif len(found) > 1:
            row = (None, "conflict", f"{', '.join(found)} read alike")
        elif name == found[0]:
            row = (found[0], "same", "exact")
        else:
            rule = "spaces_or_case" if tidy(name) == tidy(found[0]) else "punctuation_or_zeros"
            row = (found[0], "proposed", rule)
        out.append((name, *row))
    return pl.DataFrame(out, schema=dict.fromkeys(("name", "well", "status", "rule"), pl.String), orient="row")
