"""The arguments of ``clean``, checked before the file is read."""

from datetime import date, datetime, time
from math import isfinite
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ..._frames import refuse

ORDERS = ("dmy", "mdy", "ymd")
DATE_TOKENS = (*ORDERS, "excel_serial", "20yy")


def _bad(option, message):
    refuse("invalid_options", f"{option}: {message}", option)


def _by_header(option, given, headers):
    """A value for every header, from one value or a dict of them."""
    if not isinstance(given, dict):
        return dict.fromkeys(headers, given)
    unknown = [key for key in given if key not in headers]
    if unknown:
        refuse("unknown_header", f"{option} names headers that are not in the table: {unknown}", option)
    return {header: given.get(header) for header in headers}


def decimal_signs(given, headers):
    out = _by_header("decimal", given, headers)
    if any(sign not in (None, ",", ".") for sign in out.values()):
        _bad("decimal", "must be ',' or '.'")
    return out


def date_orders(given, headers):
    out = {}
    for header, value in _by_header("dates", given, headers).items():
        tokens = () if value is None else (value,) if isinstance(value, str) else value
        if (not isinstance(tokens, (tuple, list)) or any(t not in DATE_TOKENS for t in tokens)
                or sum(t in ORDERS for t in tokens) > 1):
            _bad("dates", f"say one of {', '.join(ORDERS)}, alone or with 'excel_serial' or '20yy'")
        out[header] = (next((t for t in tokens if t in ORDERS), None), "excel_serial" in tokens, "20yy" in tokens)
    return out


def time_zone(name):
    if name is None:
        return None
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        _bad("time_zone", f"{name!r} is not an IANA time zone such as 'America/Caracas'")
    return name


def aliases(given):
    if given is None:
        return {}
    if not isinstance(given, dict) or any(type(k) is not str or type(v) is not str or not v.strip()
                                          for k, v in given.items()):
        _bad("aliases", "must map a written name to the well name")
    tidy = lambda name: " ".join(name.split())
    return {tidy(k): tidy(v) for k, v in given.items()}


def constant(spec, value):
    """One value for a whole column, checked like a cell of it."""
    name, kind = spec.name, spec.type
    if kind == "clock":
        try:
            value = time.fromisoformat(value) if type(value) is str else value
        except ValueError:
            value = None
        if type(value) is not time or value.tzinfo is not None:
            _bad("constants", f"{name} must be a clock time such as '12:00'")
        return value.hour * 3600 + value.minute * 60 + value.second + value.microsecond / 1e6
    if kind == "number":
        if type(value) not in (int, float) or not isfinite(value):
            _bad("constants", f"{name} must be a number")
        if (spec.low is not None and value < spec.low) or (spec.high is not None and value > spec.high):
            _bad("constants", f"{name}={value} is outside {spec.low} to {spec.high}")
        return float(value)
    if kind == "text":
        if type(value) is not str or not value.strip() or (spec.choices and value not in spec.choices):
            _bad("constants", f"{name} must be {' or '.join(spec.choices) or 'a name'}")
        return " ".join(value.split())
    if kind == "yes_no":
        if type(value) is not bool:
            _bad("constants", f"{name} must be True or False")
        return value
    if kind in ("date", "month"):
        if type(value) is str:
            try:
                value = date.fromisoformat(value)
            except ValueError:
                _bad("constants", f"{name} must be a date")
        if type(value) is not date or (kind == "month" and value.day != 1):
            _bad("constants", f"{name} must be a date" + (", the first of a month" if kind == "month" else ""))
        return value
    if not isinstance(value, datetime) or value.tzinfo is None:
        _bad("constants", f"{name} must be a datetime with a time zone")
    return value
