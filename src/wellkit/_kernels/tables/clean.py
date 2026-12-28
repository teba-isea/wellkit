"""Raw text rows into a standard table, with every row accounted for and every change logged."""

import os
from datetime import time
from pathlib import Path
from shutil import rmtree

from ..._errors import WellkitError
from ..._frames import literal, optional, refuse
from ..._table_columns import KEY, MISSING, TABLES
from . import options
from .match import ALL_UNITS, SKIP, match, targets
from .values import (DOUBT, NUMBER, PROOF, bare, calendar_date, clean_text, clock_groups, clock_parts, is_typed,
                     looks_like_date, number, number_body)
from .read import TYPED

TOTAL = r"(?i)^\s*(sub\s*|gran\s+)?total(es)?\b"
# Blank, the label alone, a figure, a date, or a mark for no value.
PLAIN_TOTAL = (r"(?i)^\s*((sub\s*|gran\s+)?total(es)?\s*[:.]?|-?[\d.,\s]+%?|\d{4}-\d\d-\d\d.*"
               r"|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|-+|s/d|n/a)?\s*$")
YES = ("si", "sí", "s", "yes", "y", "true", "1", "verdadero")
NO = ("no", "n", "false", "0", "falso")
CHANGES = ("source", "source_row", "header", "column", "old", "new", "rule", "cells")
PERCENT = ("%", "percent")


def match_frame(headers, table, columns, units):
    pl = optional("polars")
    names = ("header", "column", "unit", "status", "candidates", "reason")
    return pl.DataFrame(match(headers, table, columns, units), schema=dict.fromkeys(names, pl.String))


def _as_text(name, dtype):
    """A column that is already typed, written as ``read_raw`` writes a typed cell."""
    pl = optional("polars")
    value = literal(name)
    if dtype == pl.String:
        return value
    if dtype in (pl.Categorical, pl.Enum) or dtype == pl.Null:
        return value.cast(pl.String)
    mark = lambda text: pl.lit(TYPED) + text
    if dtype.is_float():
        return pl.when(value.is_nan()).then(pl.lit("NaN")).otherwise(mark(value.cast(pl.String)))
    if isinstance(dtype, pl.Datetime):
        return mark(value.dt.strftime("%Y-%m-%d %H:%M:%S%.f" + ("%:z" if dtype.time_zone else "")))
    if dtype.is_integer() or dtype.is_decimal() or dtype in (pl.Boolean, pl.Date, pl.Time):
        return mark(value.cast(pl.String))
    refuse("column_type", f"{name}: a column of type {dtype} cannot be cleaned", name)


class _Column:
    """One header that gives a standard column, with the names of its working columns."""

    def __init__(self, index, row, spec):
        pl = optional("polars")
        self.header, self.spec, self.unit, self.index = row["header"], spec, row["unit"], index
        self.t, self.value, self.event, self.reason, self.changed, self.named, self.s, self.m, self.k = (
            f"__{key}{index}" for key in ("t", "v", "e", "r", "c", "n", "s", "m", "k"))
        self.text, self.missing, self.typed = pl.col(self.s), pl.col(self.m), pl.col(self.k)
        self.flags = {}  # rule name -> boolean expression: cells that this whole-column rule changed

    def prepare(self):
        """Text, typed mark and blankness of each cell, computed once."""
        pl = optional("polars")
        cell = pl.col(self.t)
        text = clean_text(cell)
        absent = [m for m in MISSING if not (m == "x" and self.spec.type == "yes_no")]
        return [text.alias(self.s), is_typed(cell).alias(self.k),
                (cell.is_null() | text.str.to_lowercase().is_in(absent) | (text == "")).fill_null(True).alias(self.m)]

    def temp(self, name):
        return f"__n{self.index}_{name}"


def _proofs(work, column, given_sign, given_date):
    """Aggregates that say what the column itself proves about its signs and dates."""
    pl = optional("polars")
    kind, i = column.spec.type, column.index
    text = pl.when(~column.missing).then(column.text)
    written = ~column.typed
    out = []
    if kind == "number":
        body, percent = number_body(text)
        for sign, name in ((",", "comma"), (".", "point")):
            out.append((written & body.str.contains(NUMBER[sign]) & body.str.contains(PROOF[sign])).any().alias(f"{name}{i}"))
        out.append((written & body.str.contains(DOUBT)).any().alias(f"doubt{i}"))
        if column.unit == "%":
            value = pl.when(~percent).then(body.str.replace(",", ".", literal=True).cast(pl.Float64, strict=False)).abs()
            grouped = written & ~percent & body.str.contains(r"[.,].*[.,]")
            for name, found in (("small", (value > 0) & (value <= 1)), ("big", (value > 1) | grouped)):
                out += [found.any().alias(f"{name}{i}"), found.sum().alias(f"{name}_count{i}"),
                        pl.col("source_row").filter(found.fill_null(False)).head(3).implode().alias(f"{name}_rows{i}")]
    elif kind in ("date", "month", "time"):
        groups, day = clock_groups(text.str.to_lowercase())
        clock, _, offset, _ = clock_parts(groups)
        pattern = r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})$"
        first, second = (day.str.extract(pattern, n).cast(pl.Int32) for n in (1, 2))
        out += [((first > 12) & (second <= 12)).any().alias(f"dmy{i}"),
                ((second > 12) & (first <= 12)).any().alias(f"mdy{i}"),
                ((first <= 12) & (second <= 12) & (first != second)).any().alias(f"both{i}")]
        if kind == "time":
            dated = looks_like_date(day, bool(given_date[1]))
            out.append((text.is_not_null() & offset.is_null() & (clock | column.typed | dated)).any().alias(f"naive{i}"))
            out.append((dated & ~clock).any().alias(f"noclock{i}"))
    return out


class Doubt(str):
    """The sentence of one doubt, with what settles it: ``asks`` is (option, key, possible answers)."""

    def __new__(cls, text, *asks):
        self = super().__new__(cls, text)
        self.code, self.asks = text.partition(":")[0], asks
        return self


def _settle(column, seen, given_sign, given_date, zone, doubts):
    """The decimal sign or day/month order of one column, or a doubt that says which argument settles it."""
    kind, i, h = column.spec.type, column.index, column.header
    found = lambda name: bool(seen.get(f"{name}{i}"))
    if kind == "number":
        proven = [sign for sign, name in ((",", "comma"), (".", "point")) if found(name)]
        if given_sign:
            if proven and given_sign not in proven:
                doubts.append(Doubt(f"decimal_contradicted: {h!r} holds {proven[0]!r} decimals: decimal={{{h!r}: {proven[0]!r}}}", ("decimal", h, [proven[0]])))
            column.sign = given_sign
        elif len(proven) == 2:
            doubts.append(Doubt(f"mixed_decimals: {h!r} holds both 1,5 and 1.5: say decimal={{{h!r}: ','}} or '.'", ("decimal", h, [",", "."])))
            column.sign = ","
        elif not proven and found("doubt"):
            doubts.append(Doubt(f"ambiguous_decimal: {h!r}: 1.234 or 1,234 can be read two ways: say decimal=',' or '.'", ("decimal", h, [",", "."])))
            column.sign = "."
        else:
            column.sign = proven[0] if proven else "."
        if found("small"):
            if found("big"):
                kinds = " and ".join(
                    f"{seen[f'{name}_count{i}']} {said} (row{'s' * (seen[f'{name}_count{i}'] > 1)} "
                    f"{', '.join(map(str, seen[f'{name}_rows{i}']))}{', ...' if seen[f'{name}_count{i}'] > 3 else ''})"
                    for name, said in (("small", "cell(s) above 0 and at most 1"), ("big", "above 1")))
                doubts.append(Doubt(
                    f"mixed_percent: {h!r} says % and holds {kinds}. Two readings are possible. If the small cells are "
                    f"fractions (0.37 is 37 %) and the others percentages, say units={{{h!r}: 'percent_above_one'}}, "
                    f"correct them in a copy of the file, or leave the column out with columns={{{h!r}: None}}. If "
                    f"every cell is a percentage (0.37 is 0.37 %), say units={{{h!r}: 'percent'}}", ("units", h, ["percent_above_one", "percent"]), ("columns", h, [None])))
            else:
                doubts.append(Doubt(f"unit_contradicted: {h!r} says % but no value is above 1: say units={{{h!r}: 'fraction'}} "
                              f"if they are fractions, or units={{{h!r}: 'percent'}} if they are percentages", ("units", h, ["fraction", "percent"])))
    elif kind in ("date", "month", "time"):
        order, column.serial, column.century = given_date
        proven = [name for name in ("dmy", "mdy") if found(name)]
        if order is None:
            if len(proven) == 2:
                doubts.append(Doubt(f"mixed_date_order: {h!r} holds day/month and month/day dates: say dates={{{h!r}: 'dmy'}} or 'mdy'", ("dates", h, ["dmy", "mdy"])))
            elif not proven and found("both"):
                doubts.append(Doubt(f"ambiguous_date_order: {h!r}: 03/02/2025 can be read two ways: say dates='dmy' or 'mdy'", ("dates", h, ["dmy", "mdy"])))
            order = proven[0] if proven else "dmy"  # without doubt, every cell has day equal to month
        elif order != "ymd" and proven and order not in proven:
            doubts.append(Doubt(f"date_order_contradicted: {h!r} holds {proven[0]} dates: say dates={{{h!r}: {proven[0]!r}}}", ("dates", h, [proven[0]])))
        column.order = None if order == "ymd" else order
        if kind == "time" and zone is None and found("naive"):
            doubts.append(Doubt(f"time_zone_required: {h!r} holds clock times without an offset: say time_zone='America/Caracas' "
                          "(the zone they were written in)", ("time_zone", None, ["an IANA zone such as America/Caracas"])))


def _units_of(spec):
    """The units that give a column of this kind, as ``units=`` takes them."""
    return [name for name, (unit, _, _) in ALL_UNITS.items() if unit == spec.unit and name != "percent_above_one"]


def _number(column):
    pl = optional("polars")
    spec, unit, sign = column.spec, column.unit, column.sign
    body_expr, percent_expr = number_body(pl.col(column.named))
    body, percent = pl.col(column.temp("body")), pl.col(column.temp("percent"))
    parsed = pl.col(column.temp("number"))
    stages = [[body_expr.alias(column.temp("body")), percent_expr.alias(column.temp("percent"))],
              [number(body, column.typed, sign).alias(column.temp("number"))]]
    value = parsed
    factor = ALL_UNITS[unit][1] if unit else 1
    above_one = unit == "percent_above_one"  # the person's statement about a mixed column
    if above_one:
        value = pl.when(percent | (value > 1)).then(value / 100).otherwise(value)
        sign_of_percent = percent
    elif spec.unit == "fraction":
        value = pl.when(percent | pl.lit(unit in PERCENT)).then(value / 100).otherwise(value * (1 if unit in PERCENT else factor))
        sign_of_percent = percent
    else:
        value = pl.when(~percent).then(value * factor)
        sign_of_percent = pl.lit(False)
    stages.append([pl.when(~column.missing).then(value).alias(column.value)])
    value = pl.col(column.value)
    other = "." if sign == "," else ","
    grouped = ~column.typed & body.str.contains(other, literal=True)
    event = (pl.when(value.is_not_null() & sign_of_percent).then(pl.lit("percent_sign"))
             .when(value.is_not_null() & grouped).then(pl.lit("thousands_separator"))
             .when(value.is_not_null() & pl.lit(above_one) & (parsed > 1)).then(pl.lit("percent_above_one / 100"))
             .when(value.is_not_null() & (body != column.text.str.strip_suffix("%").str.strip_chars()))
             .then(pl.lit("spaces_in_number")))
    column.flags["spaces"] = value.is_not_null() & (bare(pl.col(column.t)) != column.text)
    if sign == ",":
        column.flags["decimal_comma"] = value.is_not_null() & ~column.typed & body.str.contains(",", literal=True)
    if above_one:
        column.flags["percent_above_one read as fraction"] = value.is_not_null() & percent.not_() & (parsed <= 1) & (parsed != 0)
    elif factor != 1:
        rule = f"unit {unit} x {factor!r}" if unit not in PERCENT else "unit % / 100"
        column.flags[rule] = value.is_not_null() & (percent.not_() | pl.lit(unit in PERCENT))
    reason = pl.when(value.is_null()).then(pl.lit("not_a_number"))
    outside = None
    if spec.low is not None:
        outside = pl.when(value < spec.low).then(pl.lit("below_lowest"))
    if spec.high is not None:
        high = pl.when(value > spec.high).then(pl.lit("above_highest"))
        outside = high if outside is None else pl.coalesce(outside, high)
    return stages, reason, outside, event


def _clock(column):
    """A column that holds only the hour: seconds after midnight."""
    pl = optional("polars")
    col = lambda name: pl.col(column.temp(name))
    text = pl.col(column.named).str.to_lowercase()
    groups, day = clock_groups(text)
    clock, seconds, offset, bad = clock_parts(col("groups"))
    # A bare Excel number is a fraction of a day; a typed date and time gives its time.
    fraction = pl.when(column.typed).then(text.cast(pl.Float64, strict=False))
    fraction = pl.when((fraction >= 0) & (fraction < 1)).then((fraction * 86400).round(0))
    stages = [[groups.alias(column.temp("groups")), day.alias(column.temp("day"))],
              [pl.coalesce(pl.when(~column.missing & clock & ~bad & (column.typed | (col("day") == "")))
                           .then(seconds), pl.when(~column.missing).then(fraction)).alias(column.value),
               offset.alias(column.temp("offset"))]]
    # A typed date and time names a day; Excel writes a bare hour on a day before 1901.
    written = col("day").str.to_date("%Y-%m-%d", strict=False)
    stages[1].append(pl.when(column.typed & (written.dt.year() > 1900)).then(written).alias(column.temp("on")))
    column.flags["time_of_day_column"] = pl.col(column.value).is_not_null()
    reason = pl.when(pl.col(column.value).is_null()).then(pl.lit("not_a_time"))
    return stages, reason, None, pl.lit(None, pl.String)


def _calendar(column, zone, hour=None, stated=None):
    pl = optional("polars")
    kind = column.spec.type
    col = lambda name: pl.col(column.temp(name))
    groups, day_text = clock_groups(pl.col(column.named).str.to_lowercase())
    clock_expr, seconds_expr, offset_expr, bad_expr = clock_parts(col("groups"))
    clock, seconds, offset, bad_clock = col("clock"), col("seconds"), col("offset"), col("bad")
    date_value, rule_expr, short_expr = calendar_date(col("day"), column.typed, column.order, column.serial,
                                                      column.century, kind == "month")
    stages = [[groups.alias(column.temp("groups")), day_text.alias(column.temp("day"))],
              [clock_expr.alias(column.temp("clock")), seconds_expr.alias(column.temp("seconds")),
               offset_expr.alias(column.temp("offset")), bad_expr.alias(column.temp("bad")),
               date_value.alias(column.temp("date")), rule_expr.alias(column.temp("rule")),
               short_expr.alias(column.temp("short"))]]
    rule, short = col("rule"), col("short")
    value = pl.when(~column.missing & ~bad_clock).then(col("date"))
    serial = column.text.str.contains(r"^\d{5}(\.\d+)?$") & pl.lit(column.serial)
    for name in ("dmy", "mdy", "month_name", "month_year", "excel_serial"):
        column.flags["date_" + name if name in ("dmy", "mdy") else name] = value.is_not_null() & (rule == name)
    column.flags["spaces"] = value.is_not_null() & (bare(pl.col(column.t)) != column.text)
    reason = pl.when(short).then(pl.lit("two_digit_year")).when(value.is_null()).then(pl.lit("not_a_date"))
    outside = pl.when(~value.dt.year().is_between(1900, 2100)).then(pl.lit("outside_1900_2100"))
    if kind != "time":
        column.flags["time_of_day_dropped"] = value.is_not_null() & (
            (clock & (seconds > 0)) | (serial & column.text.str.contains(r"\.0*[1-9]")))
        if kind == "month":
            column.flags["month_start"] = value.is_not_null() & (value.dt.day() != 1)
        stages.append([(value.dt.month_start() if kind == "month" else value).alias(column.value)])
        # The flags and reasons above speak of the date as written, so they read it before month_start.
        return stages, reason, outside, pl.lit(None, pl.String)
    fraction = pl.when(serial & column.text.str.contains(r"\.")).then(
        (column.text.cast(pl.Float64, strict=False) % 1 * 86400).round(0))
    # A date without a clock is never midnight: the hour comes from its own column or from the person.
    own = pl.coalesce(pl.when(clock).then(seconds), fraction)
    if hour is None and stated is None:
        column.two_clocks = column.stated = pl.lit(False)
        stages.append([value.alias(column.temp("on")), own.alias(column.temp("at"))])
        value, seconds = col("on"), col("at")
    else:  # the extra columns are built only here: they cost memory on a large export
        other = pl.lit(None, pl.Float64) if hour is None else pl.col(hour.value)
        if hour is not None:
            offset = pl.coalesce(offset, pl.col(hour.temp("offset")))
        stages.append([value.alias(column.temp("on")),
                       pl.coalesce(own, other, pl.lit(stated, pl.Float64)).alias(column.temp("at")),
                       offset.alias(column.temp("shift")),
                       ((own.is_not_null() & other.is_not_null() & (own != other)).fill_null(False)
                        | (pl.lit(False) if hour is None else (pl.col(hour.temp("on")) != value).fill_null(False))
                        ).alias(column.temp("two")),
                       (own.is_null() & other.is_null() & pl.lit(stated is not None)).fill_null(False).alias(
                           column.temp("stated"))])
        value, seconds, offset = col("on"), col("at"), col("shift")
        column.two_clocks, column.stated = col("two"), col("stated")
    local = value.cast(pl.Datetime("us")) + pl.duration(microseconds=(seconds * 1e6).round(0).cast(pl.Int64))
    nothing = pl.lit(None, pl.Datetime("us", "UTC"))
    shifted = (local - pl.duration(minutes=offset)).dt.replace_time_zone("UTC")
    if zone is None:
        early = late = nothing
    else:
        early, late = (local.dt.replace_time_zone(zone, ambiguous=side, non_existent="null").dt.convert_time_zone("UTC")
                       for side in ("earliest", "latest"))
    stages.append([early.alias(column.temp("early")), late.alias(column.temp("late"))])
    early, late = col("early"), col("late")
    stages.append([pl.when(column.two_clocks).then(None).when(offset.is_not_null()).then(shifted)
                   .when(early == late).then(early).alias(column.value)])
    instant = pl.col(column.value)
    column.flags["utc_offset"] = instant.is_not_null() & offset.is_not_null() & ~column.typed
    if stated is not None:
        column.flags["time_of_day_stated"] = instant.is_not_null() & column.stated
    if zone is not None:
        column.flags[f"time_zone {zone}"] = instant.is_not_null() & offset.is_null()
    reason = (pl.when(short).then(pl.lit("two_digit_year")).when(value.is_null()).then(pl.lit("not_a_date"))
              .when(seconds.is_null()).then(pl.lit("no_time_of_day"))
              .when(column.two_clocks).then(pl.lit("two_clocks"))
              .when(offset.is_null() & early.is_null()).then(pl.lit("does_not_exist"))
              .when(offset.is_null() & (early != late)).then(pl.lit("happens_twice")))
    return stages, reason, outside, pl.lit(None, pl.String)


def _text(column, names):
    pl = optional("polars")
    spec = column.spec
    named = pl.col(column.named)
    outside = None
    if spec.type == "yes_no":
        lower = named.str.to_lowercase()
        value = pl.when(lower.is_in(YES)).then(True).when(lower.is_in(NO)).then(False)
        value = pl.when(~column.missing).then(value)
        column.flags["yes_no"] = value.is_not_null() & ~column.typed
        reason = pl.when(value.is_null()).then(pl.lit("not_a_choice"))
    elif spec.choices:
        lower = named.str.to_lowercase()
        value = pl.when(~column.missing & lower.is_in(spec.choices)).then(lower)
        column.flags["choice"] = value.is_not_null() & (bare(pl.col(column.t)) != value)
        reason = pl.when(value.is_null()).then(pl.lit("not_a_choice"))
    else:
        tidy = named.str.replace_all(r"\s{2,}", " ")
        tidy = pl.when(column.typed).then(tidy.str.replace(r"\.0$", "")).otherwise(tidy)
        # Excel turns a code such as 1-12 into a date; what it then holds is not the name that was typed.
        converted = column.typed & named.str.contains(r"^(\d{4}-\d\d-\d\d|\d\d:\d\d|true$|false$)")
        value = pl.when(~column.missing & ~converted).then(tidy)
        column.flags["spaces"] = value.is_not_null() & (bare(pl.col(column.t)).str.replace(r"\.0$", "") != tidy) & (
            bare(pl.col(column.t)) != tidy)
        if names and spec.name == "well":
            for index, (written, target) in enumerate(names.items()):
                if written != target:
                    column.flags[f"alias\x00{written}\x00{target}"] = (value == written).fill_null(False)
            value = value.replace(names)
        reason = pl.when(value.is_null()).then(pl.lit("not_text"))
    return [[value.alias(column.value)]], reason, outside, pl.lit(None, pl.String)


def _written(dtype):
    """Whether cells of this type can be written as text."""
    pl = optional("polars")
    if dtype in (pl.String, pl.Categorical, pl.Enum, pl.Boolean, pl.Null):
        return True
    return dtype.is_numeric() or dtype.is_temporal() and dtype != pl.Duration


def _check_lines(places):
    """The warning about rows that may not be of the same table, from ``counts["check"]``: a line for each
    of the first three, and one line for all the total rows, so that subtotals do not bury the rest."""
    say = "check that they belong to the same table"
    shown = lambda item: f" ({item['text']})" if item.get("text") else ""
    lines = []
    for item in places["first"]:
        what = (f"could not be read{shown(item)}; {item['accepted_after']} accepted row(s) follow it"
                if item["kind"] == "unread"
                else f"follows a blank gap{shown(item)}; {item['accepted_after']} accepted row(s) from there on")
        lines.append(f"CHECK row {item['source_row']} {what}: {say}")
    if places["total"] > len(places["first"]):
        lines.insert(0, f"CHECK {places['total']} rows could not be read or follow a blank gap, with accepted rows "
                        f"after them: {say}. The full list is in check; the first three:")
    if places["total_rows"]:
        first = "; ".join(f"row {item['source_row']}{shown(item)}" for item in places["total_first"])
        lines.append(f"CHECK {places['total_rows']} total row(s), left out of the data, have accepted rows after "
                     f"them; {'the first three' if places['total_rows'] > 3 else 'they are'}: {first}. Check that "
                     "each is a subtotal and not the heading of another table. The full list is in check")
    return lines


def _places_to_check(parsed, rest, schema):
    """Rows that could not be read, total rows, and first rows after a blank gap, that accepted rows follow.
    No word, date or number excuses a row: only repeats, conflicts and rows past ``stop_row`` are left out.
    Total rows come last, and among them first those that are more than a total label and its figures."""
    pl = optional("polars")
    reason = pl.col("reason")
    unread = (reason.is_not_null() & reason.is_in(["total_row", "conflicting_rows", "after_stop_row"]).not_()
              & reason.str.starts_with("repeated_row").not_() & pl.col("__blank").not_())
    marks = parsed.select("__row", "source_row", "__blank", reason.is_null().alias("__ok"),
                          unread.fill_null(False).alias("__unread"),
                          (reason == "total_row").fill_null(False).alias("__total")).collect(engine="streaming")
    seen = pl.col("__ok").cast(pl.Int64).cum_sum()
    gap = (((pl.col("source_row") - pl.col("source_row").shift(1) > 1) | pl.col("__blank").shift(1))
           & (seen.shift(1) > 0) & pl.col("__blank").not_()).fill_null(False)
    marks = marks.with_columns(gap.alias("__gap"), (pl.col("__ok").sum() - seen).alias("__after"))
    after_gap = pl.col("__after") + pl.col("__ok").cast(pl.Int64)
    named = (pl.col("__unread") | pl.col("__total")) & (pl.col("__after") > 0)
    listed = marks.filter(named | (pl.col("__gap") & pl.col("__total").not_() & (after_gap > 0))).select(
        "__row", pl.when(pl.col("__total")).then(pl.lit("total_row")).when(pl.col("__unread"))
        .then(pl.lit("unread")).otherwise(pl.lit("blank_gap")).alias("kind"),
        pl.when(pl.col("__unread") | pl.col("__total")).then(pl.col("__after")).otherwise(after_gap)
        .cast(pl.Int64).alias("accepted_after"))
    cells = [bare(pl.col(f"__raw{j}").cast(pl.String)) for j, name in enumerate(rest)
             if name != "computed" and _written(schema[name])]
    # A label such as TOTAL, and figures or dates beside it: nothing that could head a column.
    ordinary = pl.all_horizontal([cell.is_null() | cell.str.contains(PLAIN_TOTAL) for cell in cells]) if cells else (
        pl.lit(True))
    cells = [pl.when(cell != "").then(cell) for cell in cells]
    text = pl.concat_str(cells, separator=" | ", ignore_nulls=True) if cells else pl.lit("")
    text = pl.when(text.str.len_chars() > 60).then(text.str.slice(0, 59) + "…").otherwise(text)
    return (parsed.join(listed.lazy(), on="__row", how="inner", maintain_order="left")
            .sort(pl.col("kind") == "total_row", (pl.col("kind") == "total_row") & ordinary, "__row")
            .select("source", "source_row", "kind", text.alias("text"), "accepted_after"))


def clean(raw, table, *, columns, units, constants, decimal, dates, time_zone, aliases, unreadable, into,
          without_hour="refuse", stop_row=None):
    pl = optional("polars")
    if stop_row is not None and (type(stop_row) is not int or stop_row < 1):
        refuse("invalid_options", "stop_row must be a row number", "stop_row")
    if without_hour not in ("refuse", "set_aside"):
        refuse("invalid_options", "without_hour must be 'refuse' or 'set_aside'", "without_hour")
    if unreadable not in ("set_aside", "blank"):
        refuse("invalid_options", "unreadable must be 'set_aside' or 'blank'", "unreadable")
    schema = raw.collect_schema()
    matched = match_frame(schema.names(), table, columns, units)
    specs = targets(table)
    headers = matched["header"].to_list()
    signs, orders = options.decimal_signs(decimal, headers), options.date_orders(dates, headers)
    zone, names = options.time_zone(time_zone), options.aliases(aliases)
    rows_of = matched.to_dicts()
    used = [_Column(i, row, specs[row["column"]]) for i, row in enumerate(rows_of) if row["status"] == "ok"]
    by_name = {c.spec.name: c for c in used}

    settles = {"ambiguous": lambda r: [("columns", r["header"], [*r["candidates"].split(", "), None])],
               "unit_missing": lambda r: [("units", r["header"], _units_of(specs[r["column"]]))],
               "unit_wrong": lambda r: [("units", r["header"], _units_of(specs[r["column"]])),
                                        ("columns", r["header"], [None])]}
    doubts = [Doubt(f"{r['status']}: {r['header']!r}: {r['reason']}", *settles[r["status"]](r)) for r in rows_of
              if r["status"] not in ("ok", "not_used")]
    fixed = {}
    for name, value in (constants or {}).items():
        if name not in specs:
            refuse("invalid_options", f"constants: {name!r} is not a column of {table!r}", "constants")
        if name in by_name:
            doubts.append(Doubt(f"constant_conflicts: {name} is given by {by_name[name].header!r} and by constants: keep one", ("constants", name, [None]), ("columns", by_name[name].header, [None])))
        fixed[name] = options.constant(specs[name], value)
    candidates = {r["column"] for r in rows_of if r["column"]} | {
        name for r in rows_of for name in r["candidates"].split(", ") if r["status"] == "ambiguous"}
    for spec in TABLES[table]:
        if spec.required and spec.name not in candidates and spec.name not in fixed:
            hint = ("columns={header: 'well'} with the column that holds the well names, or constants={'well': ...} "
                    "only if the whole table is one well" if spec.name == "well" else "columns={header: %r}" % spec.name)
            doubts.append(Doubt(f"missing_column: no header gives {spec.name}: say {hint}", ("constants" if spec.name == "well" else "columns", spec.name, [])))

    # Pressures: one basis per row, and an absolute column takes only absolute pressure.
    implied = {}
    for column in used:
        basis = ALL_UNITS[column.unit][2] if column.unit else None
        if column.spec.name.endswith("_psia"):
            if basis != "absolute" and not (column.unit is None and column.header == column.spec.name):
                doubts.append(Doubt(f"pressure_basis_unknown: {column.header!r} goes into the absolute column "
                              f"{column.spec.name}: say units={{{column.header!r}: 'psia'}} only if it is absolute", ("units", column.header, ["psia"]), ("columns", column.header, [None])))
        elif column.spec.name.endswith("_psi"):
            implied[column.header] = basis
    from_header = None
    if "pressure_basis" in specs and implied:
        known = sorted({b for b in implied.values() if b})
        if "pressure_basis" in fixed:
            if any(b != fixed["pressure_basis"] for b in known):
                doubts.append(Doubt(f"pressure_basis_conflict: constants says {fixed['pressure_basis']}, the headers "
                              f"{', '.join(map(repr, implied))} say {' and '.join(known)}: leave constants out, or say what a header "
                              "holds with units={header: 'psig' or 'psia'}", *(("units", header, ["psig", "psia"]) for header in implied), ("constants", "pressure_basis", [None])))
        elif len(known) > 1:
            doubts.append(Doubt(f"pressure_basis_conflict: {', '.join(map(repr, implied))} are {' and '.join(known)}: "
                          "leave out all but one basis with columns={header: None}", *(("columns", header, [None]) for header in implied)))
        elif "pressure_basis" in by_name:
            from_header = known[0] if known else None
        elif None in implied.values():
            unknown = [h for h, b in implied.items() if b is None]
            doubts.append(Doubt(f"pressure_basis_unknown: {', '.join(map(repr, unknown))} do not say gauge or absolute: "
                          "say constants={'pressure_basis': 'gauge'} or 'absolute'", ("constants", "pressure_basis", ["gauge", "absolute"])))
        else:
            from_header = known[0]

    # Working frame: every input column is kept, so that a row set aside keeps what it said.
    has = set(schema.names())
    index = lambda: pl.int_range(pl.len(), dtype=pl.Int64)
    rest = [name for name in schema.names() if name not in ("source", "source_row")]
    work = raw.with_row_index("__row").select(
        pl.col("__row").cast(pl.Int64),
        (pl.col("source").cast(pl.String) if "source" in has else pl.lit(None, pl.String)).alias("source"),
        (pl.col("source_row").cast(pl.Int64) if "source_row" in has else pl.col("__row").cast(pl.Int64) + 1).alias("source_row"),
        *[literal(name).alias(f"__raw{j}") for j, name in enumerate(rest)],
        *[_as_text(c.header, schema[c.header]).alias(c.t) for c in used])

    cells = [bare(pl.col(f"__raw{j}").cast(pl.String)) for j, name in enumerate(rest)
             if name != "computed" and _written(schema[name])]
    blank = pl.all_horizontal([(cell.is_null() | (cell == "")) for cell in cells]) if cells else pl.lit(False)
    work = work.with_columns(blank.alias("__blank"), *[e for c in used for e in c.prepare()])
    aggregates = [e for c in used for e in _proofs(work, c, signs[c.header], orders[c.header])]
    table_rows = work if stop_row is None else work.filter(pl.col("source_row") < stop_row)
    try:
        seen = table_rows.select(aggregates).collect(engine="streaming").row(0, named=True) if aggregates else {}
    except (pl.exceptions.ComputeError, pl.exceptions.SchemaError) as error:
        refuse("invalid_file", f"the file cannot be read: {str(error).splitlines()[0]}. It must be UTF-8 and no line "
               "may have more fields than the header rows", "path")
    for column in used:
        if column.spec.type == "clock":
            continue
        _settle(column, seen, signs[column.header], orders[column.header], zone, doubts)
        if (column.spec.type == "time" and seen.get(f"noclock{column.index}") and without_hour == "refuse"
                and "time_of_day" not in by_name and "time_of_day" not in fixed):
            doubts.append(Doubt(f"time_of_day_required: {column.header!r} holds dates without a clock, and midnight is never "
                          "assumed: name the hour column, columns={header: 'time_of_day'}, or state the hour, "
                          "constants={'time_of_day': '12:00'}; or set such rows aside with without_hour='set_aside'", ("columns", None, ["time_of_day"]), ("constants", "time_of_day", ["12:00"]), ("without_hour", None, ["set_aside"])))
    if ("time_of_day" in by_name or "time_of_day" in fixed) and "time" not in by_name:
        refuse("invalid_options", "time_of_day needs a time column", "columns")
    if doubts:
        raise WellkitError(f"{table}: the file is refused until {len(doubts)} doubt(s) are settled. "
                           + "; ".join(doubts), code="file_not_settled", field="raw", context={"doubts": doubts})

    # Parse, one stage at a time, so that no pattern is matched twice.
    work = work.with_columns([pl.when(~c.missing).then(c.text).alias(c.named) for c in used])
    unused_aliases = []
    wells = [c for c in used if c.spec.name == "well"]
    if names and wells:
        written = pl.col(wells[0].named).str.replace_all(r"\s{2,}", " ")
        found = table_rows.with_columns([pl.when(~c.missing).then(c.text).alias(c.named) for c in wells]).select(
            [written.eq(key).any().alias(f"__a{n}") for n, key in enumerate(names)]).collect(
            engine="streaming").row(0, named=True)
        unused_aliases = [key for n, key in enumerate(names) if not found[f"__a{n}"]]
    built = {}
    for column in used:
        kind = column.spec.type
        if kind == "number":
            built[column.index] = _number(column)
        elif kind == "clock":
            built[column.index] = _clock(column)
        elif kind == "time":
            built[column.index] = _calendar(column, zone, by_name.get("time_of_day"), fixed.get("time_of_day"))
        elif kind in ("date", "month"):
            built[column.index] = _calendar(column, zone)
        else:
            built[column.index] = _text(column, names)
    for step in range(max((len(b[0]) for b in built.values()), default=0)):
        work = work.with_columns([e for b in built.values() if step < len(b[0]) for e in b[0][step]])
    parsed_columns, reasons = [], []
    for column in used:
        _, reason, outside, event = built[column.index]
        value, required = pl.col(column.value), column.spec.required
        unread = ~column.missing & value.is_null()
        blank = unreadable == "blank" and not required
        event = (pl.when(column.missing & pl.col(column.t).is_not_null() & (bare(pl.col(column.t)) != ""))
                 .then(pl.lit("missing_marker")).when(unread & pl.lit(blank)).then(pl.lit("unreadable_blanked"))
                 .otherwise(event))
        parts = []
        if required:
            parts.append(pl.when(column.missing).then(pl.lit("missing")))
        if not blank:
            parts.append(pl.when(unread).then(reason))
        if outside is not None:
            parts.append(pl.when(value.is_not_null()).then(outside))
        full = pl.coalesce(parts) if parts else pl.lit(None, pl.String)
        parsed_columns += [event.alias(column.event), (pl.lit(column.spec.name + ":") + full).alias(column.reason)]
        parsed_columns += [flag.fill_null(False).alias(f"__f{column.index}_{k}")
                           for k, flag in enumerate(column.flags.values())]
        reasons.append(pl.col(column.reason))
    work = work.with_columns(parsed_columns)
    work = work.with_columns([
        pl.any_horizontal(pl.col(c.event).is_not_null(), *[pl.col(f"__f{c.index}_{k}") for k in range(len(c.flags))])
        .alias(c.changed) for c in used])

    # Standard columns.
    types = {"text": pl.String, "number": pl.Float64, "yes_no": pl.Boolean, "date": pl.Date, "month": pl.Date,
             "time": pl.Datetime("us", "UTC")}
    outputs, filled = {}, None
    for spec in TABLES[table]:
        if spec.name in by_name:
            outputs[spec.name] = pl.col(by_name[spec.name].value)
        elif spec.name in fixed:
            outputs[spec.name] = pl.lit(fixed[spec.name], types[spec.type])
    pressures = [by_name[c.spec.name].value for c in used if c.header in implied]
    if "pressure_basis" in specs and implied and "pressure_basis" not in fixed:
        any_pressure = pl.any_horizontal([pl.col(v).is_not_null() for v in pressures])
        if "pressure_basis" in by_name:
            stated = pl.col(by_name["pressure_basis"].value)
            if from_header:
                stated_by = [by_name[c.spec.name].value for c in used if implied.get(c.header)]
                silent = [by_name[c.spec.name].value for c in used if c.header in implied and not implied[c.header]]
                borrowed = pl.any_horizontal([pl.col(v).is_not_null() for v in silent]) if silent else pl.lit(False)
                filled = (pl.any_horizontal([pl.col(v).is_not_null() for v in stated_by]) & borrowed.not_()
                          & stated.is_null() & by_name["pressure_basis"].missing)
                outputs["pressure_basis"] = pl.when(filled).then(pl.lit(from_header)).otherwise(stated)
                reasons.append(pl.when(any_pressure & (stated != from_header)).then(pl.lit("pressure_basis:contradicts_header")))
            reasons.append(pl.when(any_pressure & outputs.get("pressure_basis", stated).is_null()
                                   & by_name["pressure_basis"].missing).then(pl.lit("pressure_basis:missing")))
        elif from_header:
            outputs["pressure_basis"] = pl.lit(from_header)
    order = [c.name for c in TABLES[table] if c.name in outputs]

    # Rows that are not data.
    texts = [pl.col(f"__raw{j}") for j, name in enumerate(rest) if schema[name] == pl.String and name != "computed"]
    total = pl.lit(False)
    if texts:
        keys = [by_name[k] for k in KEY[table] if k in by_name]
        in_key = pl.any_horizontal([pl.col(c.t).str.contains(TOTAL).fill_null(False) for c in keys]) if keys else pl.lit(False)
        anywhere = pl.any_horizontal([t.str.contains(TOTAL).fill_null(False) for t in texts])
        lost = pl.any_horizontal([pl.col(c.value).is_null() for c in keys]) if keys else pl.lit(False)
        total = in_key | (anywhere & lost)
    empty = pl.all_horizontal([c.missing for c in used]) if used else pl.lit(False)
    reason = pl.concat_str(reasons, separator="; ", ignore_nulls=True) if reasons else pl.lit("")
    # A label such as a basis is not a value. A stated constant is one. A pump run needs none: a new pump
    # with an unknown constant still ends the old one. A job or an event is complete with its key.
    measures = [e for name, e in outputs.items() if name not in KEY[table] and not specs[name].choices]
    nothing = pl.all_horizontal([e.is_null() for e in measures]) if measures else pl.lit(True)
    if table in ("pumps", "jobs", "events"):
        nothing = pl.lit(False)
    reason = (pl.when(total).then(pl.lit("total_row")).when(empty).then(pl.lit("blank_row"))
              .when(reason != "").then(reason).when(nothing).then(pl.lit("no_values")))
    computed = pl.col(f"__raw{rest.index('computed')}").cast(pl.String) if "computed" in rest else pl.lit(None, pl.String)
    if "time_of_day" in fixed:
        both = pl.when(computed.is_null() | (computed == "")).then(pl.lit("time")).otherwise(computed + "; time")
        computed = pl.when(pl.col(by_name["time"].temp("stated"))).then(both).otherwise(computed)

    partial = None
    if into is not None:
        into = Path(into).absolute()
        partial = into.with_name(into.name + ".partial")
        for folder in (into, partial):
            if os.path.lexists(folder):  # a link that leads nowhere is in the way too
                left = (" is left by an interrupted run, or another run is writing it now: delete it only if none is"
                        " running") if folder == partial else (
                    " already exists and is never replaced")
                refuse("output_exists", f"{folder}{left}", "into")
        partial.mkdir(parents=True)
    try:
        parsed = work.select("__row", "source", "source_row", *[e.alias(n) for n, e in outputs.items()],
                             computed.alias("computed"), reason.alias("reason"), "__blank",
                             *[pl.col(c.temp("date")).alias("__written") for c in used if c.spec.type == "month"],
                             *[f"__raw{j}" for j in range(len(rest))],
                             pl.col(r"^__[tvecf]\d+(_\d+)?$"),
                             *([filled.fill_null(False).alias("__filled")] if filled is not None else []))
        if partial is not None:
            parsed.sink_parquet(partial / "_parsed.parquet", engine="streaming")
            parsed = pl.scan_parquet(partial / "_parsed.parquet", glob=False, hive_partitioning=False)
        else:
            parsed = parsed.collect(engine="streaming").lazy()

        if stop_row is not None:  # rows from there on are not the table: they take part in no check
            parsed = parsed.with_columns(reason=pl.when(pl.col("source_row") >= stop_row)
                                         .then(pl.lit("after_stop_row")).otherwise(pl.col("reason")))

        # A month is one row per well: days written one by one are not summed or picked from.
        if "month" in KEY[table]:
            several = (parsed.filter(pl.col("well").is_not_null() & pl.col("month").is_not_null()
                                     & pl.col("reason").fill_null("").is_in(["total_row", "blank_row", "after_stop_row"]).not_())
                       .group_by("well", "month")
                       .agg(pl.col("__written").n_unique().alias("__dates")).filter(pl.col("__dates") > 1)
                       .collect(engine="streaming").sort("well", "month"))
            if several.height:
                well, month = several.row(0)[:2]
                refuse("file_not_settled", f"{table}: several_dates_in_month: {several.height} well-month(s) have rows "
                       f"with different dates, first well {well!r} in {month:%Y-%m}; the table takes one row per well "
                       "and month, so sum or choose the days first, for example with Polars group_by", "raw")

        # Rows with one key: equal rows keep the first, different ones are all set aside.
        key = [k for k in KEY[table] if k in outputs]
        same = pl.struct(order).hash()
        # First one sorted column of key hashes; then an exact comparison of the few rows that share one.
        hashed = pl.struct(key).hash()
        hashes = parsed.filter(pl.col("reason").is_null()).select(hashed.alias("__h")).collect(engine="streaming")["__h"]
        hashes = hashes.sort()
        shared = hashes.filter(hashes == hashes.shift(1)).unique()
        del hashes
        taken = {column.header for column in used}
        unused = [(j, name) for j, name in enumerate(rest) if name not in taken and name != "computed"]
        repeats = (parsed.filter(pl.col("reason").is_null() & hashed.is_in(shared.implode())).group_by(key)
                   .agg(pl.len().alias("__size"), same.min().alias("__low"), same.max().alias("__high"),
                        pl.col("__row").min().alias("__first"),
                        *[pl.col(f"__raw{j}").sort_by("__row").first().alias(f"__like{j}") for j, _ in unused])
                   .filter(pl.col("__size") > 1).drop("__size").collect(engine="streaming"))
        if repeats.height:
            # The first of equal rows stays. A later one says which columns, not read, differ from it.
            differs = pl.concat_str(
                [pl.when(pl.col(f"__raw{j}").ne_missing(pl.col(f"__like{j}")))
                 .then(pl.lit(repr(name))) for j, name in unused],
                separator=", ", ignore_nulls=True) if unused else pl.lit("")
            later = pl.col("__first").is_not_null() & (pl.col("__row") != pl.col("__first"))
            twin = (pl.when(pl.col("__low") != pl.col("__high")).then(pl.lit("conflicting_rows"))
                    .when(later & (differs != "")).then(pl.lit("repeated_row_other_columns_differ: ") + differs)
                    .when(later).then(pl.lit("repeated_row")))
            parsed = (parsed.join(repeats.lazy(), on=key, how="left", maintain_order="left")
                      .with_columns(reason=pl.coalesce("reason", twin)))
        good = parsed.filter(pl.col("reason").is_null())

        # Totals and the whole-column lines of the log, over the accepted rows.
        counted = [pl.len().alias("accepted"),
                   pl.sum_horizontal([pl.col(c.changed).cast(pl.Int64) for c in used]).sum().alias("cells_changed")]
        for c in used:
            counted += [pl.col(f"__f{c.index}_{k}").sum().alias(f"__f{c.index}_{k}") for k in range(len(c.flags))]
        if filled is not None:
            counted.append(pl.col("__filled").sum().alias("__filled"))
        totals = good.select(counted).collect(engine="streaming").row(0, named=True)
        accepted = totals["accepted"]
        aside = parsed.filter(pl.col("reason").is_not_null())
        why = aside.group_by("reason").len().collect(engine="streaming")
        why = dict(why.sort(["len", "reason"], descending=[True, False]).rows())

        lines = []
        def line(header, column, rule, cells, old=None, new=None):
            if cells:
                lines.append((None, None, header, column, old, new, rule, cells))
        # The person's word on where the table ends is part of the record.
        if stop_row is not None:
            line(None, None, "stop_row", why.get("after_stop_row", 0), new=str(stop_row))
        for c in used:
            for k, name in enumerate(c.flags):
                rule, _, pair = name.partition("\x00")
                old, _, new = pair.partition("\x00")
                line(c.header, c.spec.name, rule, totals[f"__f{c.index}_{k}"], old or None, new or None)
        for name, value in fixed.items():
            if name == "time_of_day":  # logged above, with the cells that it completed
                value = time(int(value // 3600), int(value % 3600 // 60), int(value % 60))
                line(None, name, "time_of_day_constant", totals[f"__f{by_name['time'].index}_{list(by_name['time'].flags).index('time_of_day_stated')}"],
                     new=value.isoformat())
                continue
            line(None, name, "constant", accepted, new=str(value))
        if "pressure_basis" in outputs and from_header:
            cells = totals["__filled"] if filled is not None else accepted
            line(None, "pressure_basis", "basis_from_unit", cells, new=from_header)
        kinds = dict.fromkeys(CHANGES, pl.String) | {"source_row": pl.Int64, "cells": pl.Int64}
        logs = [pl.DataFrame(lines, schema=kinds, orient="row").lazy()]
        for c in used:
            logs.append(good.filter(pl.col(c.event).is_not_null()).select(
                "source", "source_row", pl.lit(c.header).alias("header"), pl.lit(c.spec.name).alias("column"),
                bare(pl.col(c.t)).alias("old"), pl.col(c.value).cast(pl.String).alias("new"),
                pl.col(c.event).alias("rule"), pl.lit(1, pl.Int64).alias("cells")))

        rules = {}
        labels = ["reason"] + [name if name != "reason" else "reason [raw]" for name in rest]
        final = {
            "rows": good.select("source", "source_row", *order, "computed"),
            "set_aside": aside.select("source", "source_row", pl.col("reason"),
                                      *[pl.col(f"__raw{j}").alias(label) for j, label in enumerate(labels[1:])]),
            "changes": pl.concat(logs),
            "check": _places_to_check(parsed, rest, schema),
        }
        out = {}
        for name, frame in final.items():
            if partial is None:
                out[name] = frame.collect(engine="streaming")
            else:
                frame.sink_parquet(partial / f"{name}.parquet", engine="streaming")
        if partial is not None:
            (partial / "_parsed.parquet").unlink()
            partial.rename(into)
            out = {name: pl.scan_parquet(into / f"{name}.parquet", glob=False, hive_partitioning=False) for name in final}
    except BaseException:
        # Inline, with no call before the try: Polars raises on Ctrl-C and the pending signal raises again at
        # the next call, which would otherwise be the one that removes the folder.
        try:
            if partial is not None:
                rmtree(partial, ignore_errors=True)
        except KeyboardInterrupt:
            rmtree(partial, ignore_errors=True)
            raise
        raise
    summary = out["changes"].lazy().group_by("rule").agg(pl.col("cells").sum()).sort("rule").collect()
    set_aside = sum(why.values())
    counts = dict(rows_read=accepted + set_aside, accepted=accepted, set_aside=set_aside,
                  cells_changed=totals["cells_changed"] or 0, reasons=why, rules=dict(summary.rows()),
                  unused_aliases=unused_aliases)
    listed = out["check"].lazy()
    totals_kind = pl.col("kind") == "total_row"
    parts = [listed.filter(totals_kind.not_()), listed.filter(totals_kind)]
    sizes = [part.select(pl.len()).collect(engine="streaming").item() for part in parts]
    if any(sizes):
        first = [part.head(3).collect(engine="streaming").to_dicts() for part in parts]
        counts["check"] = {"total": sizes[0], "first": first[0], "total_rows": sizes[1], "total_first": first[1]}
    return out["rows"], out["set_aside"], out["changes"], matched, counts, out["check"]
