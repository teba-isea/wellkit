"""How one text cell becomes a number, a date or an instant. Polars expressions only, so that it streams."""

from datetime import date

from ..._frames import optional
from .read import TYPED

# Decimal sign "," or ".": digits, optionally grouped by the other sign in threes, never after a 0.
NUMBER = {
    ",": r"^[+-]?((([1-9]\d{0,2}(\.\d{3})+|\d+)(,\d+)?)|,\d+)([eE][+-]?\d+)?$",
    ".": r"^[+-]?((([1-9]\d{0,2}(,\d{3})+|\d+)(\.\d+)?)|\.\d+)([eE][+-]?\d+)?$",
}
# Text that only one of the two readings can hold.
PROOF = {
    ",": r",(\d{1,2}|\d{4,})$|^[+-]?0?,\d+$|^[+-]?\d{4,},\d+$|\.\d{3},\d+$|^[+-]?\d{1,3}(\.\d{3}){2,}$",
    ".": r"\.(\d{1,2}|\d{4,})$|^[+-]?0?\.\d+$|^[+-]?\d{4,}\.\d+$|,\d{3}\.\d+$|^[+-]?\d{1,3}(,\d{3}){2,}$",
}
DOUBT = r"^[+-]?[1-9]\d{0,2}[.,]\d{3}$"

MONTHS = {}
for _number, _names in enumerate((
        "ene enero jan january", "feb febrero february", "mar marzo march", "abr abril apr april", "may mayo",
        "jun junio june", "jul julio july", "ago agosto aug august", "sep sept set septiembre setiembre september",
        "oct octubre october", "nov noviembre november", "dic diciembre dec december"), 1):
    MONTHS.update(dict.fromkeys(_names.split(), _number))

# A clock at the end: 7:40, 07:40:00.5, 7:40:00 p. m. (with non-breaking spaces), 7:40 pm, Z or +hh:mm.
CLOCK = (r"(?:^|[ t]+)(\d{1,2}):(\d{2})(?::(\d{2})(\.\d+)?)?"
         r"(?:\s*([ap])[\s.]{0,3}m[\s.]{0,2})?\s*(z|[+-]\d{2}:?\d{2})?$")
YMD = r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$"
NUMERIC = r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})$"
DAY_NAME_YEAR = r"^(\d{1,2})[\s/.-]*(?:de\s+)?([a-z]+)\.?[\s/.,-]*(?:de\s+|del\s+)?(\d{4}|\d{2})$"
NAME_DAY_YEAR = r"^([a-z]+)\.?\s+(\d{1,2}),?\s+(\d{4})$"
NAME_YEAR = r"^([a-z]+)\.?[\s/.-]*(?:de\s+|del\s+)?(\d{4}|\d{2})$"
MONTH_YEAR = r"^(\d{1,2})[-/.](\d{4})$"
YEAR_MONTH = r"^(\d{4})[-/.](\d{1,2})$"


def is_typed(raw):
    return raw.str.starts_with(TYPED).fill_null(False)


def bare(raw):
    """The text of a cell without the typed mark."""
    return raw.str.strip_prefix(TYPED)


def clean_text(raw):
    """Without the mark, outer spaces and non-breaking spaces."""
    return bare(raw).str.replace_all("\u00a0", " ", literal=True).str.strip_chars()


def number_body(text):
    """(text without % and without spaces beside a decimal sign, whether it ended in %)."""
    pl = optional("polars")
    percent = text.str.ends_with("%")
    # "27 ,4" and "318, 6" are read; "125, 130" stays as written, since it may be two values.
    bare_body = text.str.strip_suffix("%").str.strip_chars()
    spaced = pl.when(bare_body.str.contains(" ", literal=True)).then(bare_body)
    body = pl.coalesce(spaced.str.replace(r"\s*([.,])\s*(\d{1,2})$", "${1}${2}"), bare_body)
    return body, percent


def number(text, typed, sign):
    """Float64 or null. ``text`` is a number body and ``typed`` cells are already numbers."""
    pl = optional("polars")
    other = "." if sign == "," else ","
    plain = text.str.replace_all(other, "", literal=True)
    if sign == ",":
        plain = plain.str.replace(",", ".", literal=True)
    value = (pl.when(typed).then(text.cast(pl.Float64, strict=False))
             .when(text.str.contains(NUMBER[sign])).then(plain.cast(pl.Float64, strict=False)))
    return pl.when(value.is_finite()).then(value)


def clock_groups(text):
    """The groups of the clock at the end of a lower-case cell, and the text before it."""
    day = text.str.replace(CLOCK, "").str.strip_chars().str.strip_suffix(",").str.strip_chars()
    return text.str.extract_groups(CLOCK), day


def clock_parts(groups):
    """(has a clock, seconds after midnight, offset in minutes or null, bad) from ``clock_groups``."""
    pl = optional("polars")
    part = lambda i: groups.struct.field(str(i))
    hour, minute = part(1).cast(pl.Int32), part(2).cast(pl.Int32)
    second = part(3).cast(pl.Int32).fill_null(0)
    fraction = ("0" + part(4)).cast(pl.Float64).fill_null(0.0)
    half = part(5)
    bad = (minute > 59) | (second > 59) | (half.is_null() & (hour > 23)) | (half.is_not_null() & ((hour < 1) | (hour > 12)))
    hours = pl.when(half.is_null()).then(hour).otherwise(hour % 12 + pl.when(half == "p").then(12).otherwise(0))
    seconds = hours.cast(pl.Float64) * 3600 + minute * 60 + second + fraction
    offset = part(6)
    minutes = (pl.when(offset == "z").then(0).otherwise(
        pl.when(offset.str.starts_with("-")).then(-1).otherwise(1)
        * (offset.str.slice(1, 2).cast(pl.Int32, strict=False) * 60 + offset.str.slice(-2).cast(pl.Int32, strict=False))))
    return hour.is_not_null(), seconds, pl.when(offset.is_not_null()).then(minutes), bad.fill_null(False)


def looks_like_date(day, serial):
    """A date in any written form, whether or not it is a possible one."""
    pl = optional("polars")
    found = pl.any_horizontal([day.str.contains(p) for p in (YMD, NUMERIC, DAY_NAME_YEAR, NAME_DAY_YEAR)])
    return (found | (pl.lit(serial) & day.str.contains(r"^\d{5}$"))).fill_null(False)


def _year(text, century):
    pl = optional("polars")
    return (pl.when(text.str.len_chars() == 4).then(text.cast(pl.Int32, strict=False))
            .when(pl.lit(century)).then(text.cast(pl.Int32, strict=False) + 2000))


def _date(year, month, day):
    pl = optional("polars")
    return pl.concat_str([year.cast(pl.String), month.cast(pl.String), day.cast(pl.String)], separator="-").str.to_date(
        "%Y-%m-%d", strict=False)


def _month_of(name):
    pl = optional("polars")
    return name.replace_strict(MONTHS, default=None, return_dtype=pl.Int32)


def calendar_date(day, typed, order, serial, century, month_only):
    """(Date or null, the rule that read it or null, two-digit year without permission).

    ``day`` is lower-case text without a clock; ``order`` is "dmy", "mdy" or None.
    """
    pl = optional("polars")
    iso = day.str.contains(YMD)
    other = pl.when(~iso).then(day)
    group = lambda pattern, i: (day if pattern == YMD else other).str.extract(pattern, i)
    whole = lambda pattern, i: group(pattern, i).cast(pl.Int32, strict=False)
    one = pl.lit(1)
    forms = [("ymd", _date(whole(YMD, 1), whole(YMD, 2), whole(YMD, 3)), iso, None),
             ("month_name", _date(_year(group(DAY_NAME_YEAR, 3), century), _month_of(group(DAY_NAME_YEAR, 2)),
                                  whole(DAY_NAME_YEAR, 1)), other.str.contains(DAY_NAME_YEAR).fill_null(False), group(DAY_NAME_YEAR, 3)),
             ("month_name", _date(whole(NAME_DAY_YEAR, 3), _month_of(group(NAME_DAY_YEAR, 1)), whole(NAME_DAY_YEAR, 2)),
              other.str.contains(NAME_DAY_YEAR).fill_null(False), None)]
    if order:
        first, second = whole(NUMERIC, 1), whole(NUMERIC, 2)
        d, m = (first, second) if order == "dmy" else (second, first)
        forms.append((order, _date(_year(group(NUMERIC, 3), century), m, d), other.str.contains(NUMERIC).fill_null(False),
                      group(NUMERIC, 3)))
    if month_only:
        forms += [("month_name", _date(_year(group(NAME_YEAR, 2), century), _month_of(group(NAME_YEAR, 1)), one),
                   other.str.contains(NAME_YEAR).fill_null(False), group(NAME_YEAR, 2)),
                  ("month_year", _date(whole(MONTH_YEAR, 2), whole(MONTH_YEAR, 1), one),
                   other.str.contains(MONTH_YEAR).fill_null(False), None),
                  ("month_year", _date(whole(YEAR_MONTH, 1), whole(YEAR_MONTH, 2), one),
                   other.str.contains(YEAR_MONTH).fill_null(False), None)]
    if serial:
        looks = day.str.contains(r"^\d{5}(\.\d+)?$")
        days = day.cast(pl.Float64, strict=False).floor().cast(pl.Int32, strict=False)
        forms.append(("excel_serial", pl.lit(date(1899, 12, 30)) + pl.duration(days=days), looks, None))
    value, rule, short = pl.lit(None, pl.Date), pl.lit(None, pl.String), pl.lit(False)
    for name, parsed, matches, year in reversed(forms):
        value = pl.when(matches).then(parsed).otherwise(value)
        rule = pl.when(matches & ~typed).then(pl.lit(None if name == "ymd" else name, pl.String)).otherwise(rule)
        if year is not None and not century:
            short = pl.when(matches).then(year.str.len_chars() == 2).otherwise(short)
    return value, rule, short.fill_null(False)
