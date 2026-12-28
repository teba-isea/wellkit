"""Spreadsheets and data exports into standard tables, without losing or inventing anything.

Experimental: not validated on real files. Needs the optional extra ``tables`` (Polars and
python-calamine). Importing
this module does not. The rules are in ``specs/tables.md`` and ``docs/python-api/tables.md``.

The source file is only read. Every input row ends accepted or set aside with a reason, no blank is
filled unless the function says so, and every changed cell is logged.
"""

from dataclasses import dataclass
from typing import Any

from ._frames import frame

__stability__ = "stable"
__all__ = ["Cleaned", "read_raw", "match_columns", "clean", "match_wells", "join_nearest", "regular_steps"]


@dataclass(frozen=True)
class Cleaned:
    """The result of ``clean``.

    ``rows`` is the standard table, ``set_aside`` every other input row as it was read with its
    ``reason``, ``changes`` the log, ``columns`` how each header was understood and ``counts`` the
    rows read, accepted and set aside, the reasons, and the cells changed under each rule. ``check``
    lists the rows after which the person should check that the accepted rows are of the same table:
    ``source, source_row, kind, text, accepted_after``. ``rows``, ``set_aside``, ``changes`` and ``check``
    are Polars DataFrames, or LazyFrames over Parquet files when ``into`` was given.
    """

    rows: Any
    set_aside: Any
    changes: Any
    columns: Any
    counts: dict
    check: Any = None

    def __str__(self):
        c = self.counts
        listed = lambda items: ", ".join(f"{number} {name}" for name, number in items)
        out = [f"{c['rows_read']} rows read: {c['accepted']} accepted, {c['set_aside']} set aside"]
        if c["reasons"]:
            out.append("  set aside: " + listed(c["reasons"].items()))
        out.append(f"  cells changed: {c['cells_changed']}" + (f" ({listed(c['rules'].items())})" if c["rules"] else ""))
        if c.get("unused_aliases"):
            out.append("  aliases that match no name: " + ", ".join(map(repr, c["unused_aliases"])))
        if c.get("check"):
            from ._kernels.tables.clean import _check_lines

            out.extend("  " + line for line in _check_lines(c["check"]))
        unused = [row["header"] for row in self.columns.to_dicts() if row["status"] == "not_used"]
        if unused:
            out.append("  headers not used: " + ", ".join(map(repr, unused)))
        return "\n".join(out)


def read_raw(path, *, sheet=None, header_rows=1, cells=None, separator=None):
    """Read a spreadsheet, CSV or Parquet file as a LazyFrame of text cells.

    The columns are ``source`` (file, or ``file.xlsx#Sheet``), ``source_row`` (the row number seen
    in Excel) and one column per header. ``header_rows`` is a row number or a pair for a double
    header, whose names read ``GROUP / FIELD``; rows above it are titles and are not data. ``cells``
    picks a range of columns such as ``"B:N"``. A blank header over a filled column is named by its
    letter, ``[F]``, and a repeated header gets it, ``MARCA [F]``. Entirely blank rows are skipped.
    In a double header, a blank group cell right of a group that is not merged gives ``GROUP? / FIELD``,
    which is a doubt. A CSV is separated by commas and a ``.tsv`` file by tabs unless ``separator`` says
    otherwise.

    A cell that the file holds as a number, date or true/false starts with an invisible U+2063, so
    that the number cell 1.234 is never confused with the text ``1.234``. An Excel error such as
    ``#REF!`` and a formula that was never calculated arrive as blank cells and cannot be told from
    empty ones. A CSV must be UTF-8. A Parquet file keeps its column types.
    """
    from ._kernels.tables.read import read_raw as read

    return read(path, sheet, header_rows, cells, separator)


def match_columns(raw, table, *, columns=None, units=None):
    """Say how each header would be read into standard ``table``, without reading any value.

    ``table`` is ``"tests"``, ``"monthly"``, ``"readings"``, ``"pumps"``, ``"wells"``, ``"jobs"``
    or ``"events"``. Headers match by exact synonym after removing case, accents, punctuation and the unit: nothing is
    guessed. ``columns`` maps a header to a standard column, or to None to leave it out; ``units``
    maps a header to its unit. Returns ``header, column, unit, status, candidates, reason`` with
    status ``ok``, ``not_used``, ``ambiguous``, ``unit_missing`` or ``unit_wrong``.
    """
    from ._kernels.tables.clean import match_frame

    return match_frame(frame(raw, "raw").collect_schema().names(), table, columns, units)


def clean(raw, table, *, columns=None, units=None, constants=None, decimal=None, dates=None, time_zone=None,
          aliases=None, unreadable="set_aside", into=None, without_hour="refuse", stop_row=None):
    """Turn raw rows into standard ``table`` and account for every row and change.

    Refuses the whole table, naming every doubt and the argument that settles it, when a header is
    ambiguous, a unit or pressure basis is unknown, a required column is absent, or the decimal sign,
    the day/month order or the time zone cannot be proved from the data. Sets single rows aside when
    a required cell is missing, a cell cannot be read, a value is impossible, the row is a total, or
    it repeats or contradicts another row with the same well and date.

    ``constants`` gives whole columns (one value each); ``decimal`` is ``","`` or ``"."``; ``dates``
    is ``"dmy"``, ``"mdy"`` or ``"ymd"``, alone or in a tuple with ``"excel_serial"`` or ``"20yy"``
    (two-digit years); both also take a dict by header. ``time_zone`` is the IANA zone of clock
    times. ``aliases`` maps a written well name to the well. ``unreadable="blank"`` blanks an
    unreadable optional cell instead of setting its row aside. ``into`` is a new folder for the
    Parquet files ``rows``, ``set_aside`` and ``changes``; CSV and Parquet then stream.

    A ``time`` column with dates that have no clock refuses the table; ``without_hour="set_aside"`` sets
    those rows aside instead.

    Rows that could not be read, total rows, and rows after a blank gap, that accepted rows follow are listed in
    ``check`` and printed: they may start another table. ``stop_row`` ends the table before that row number:
    the rows from it on are set aside as ``after_stop_row`` and take part in no check. A second table with no
    heading of its own, glued to the first, cannot be detected.
    """
    from ._kernels.tables.clean import clean as run

    return Cleaned(*run(frame(raw, "raw"), table, columns=columns, units=units, constants=constants,
                        decimal=decimal, dates=dates, time_zone=time_zone, aliases=aliases,
                        unreadable=unreadable, into=into, without_hour=without_hour, stop_row=stop_row))


def match_wells(names, known):
    """Propose which of ``known`` each name in ``names`` is. Nothing is renamed.

    Names match when their letter and number runs are equal without case, accents, separators or
    leading zeros (``X5`` and ``X-05``). Returns ``name, well, status, rule`` with status ``same``,
    ``proposed``, ``conflict`` (several known wells read alike) or ``no_match``. Pass the pairs you
    accept to ``clean(..., aliases=...)``.
    """
    from ._kernels.tables.wells import match_wells as match

    return match(names, known)


def join_nearest(rows, readings, columns, *, within, direction="nearest"):
    """Fill blank cells of ``rows`` with the nearest reading of the same well, never past ``within``.

    ``rows`` has ``well`` and ``time`` or ``date``; a date is compared as 12:00 UTC of that day.
    Each name in ``columns`` is looked up on its own, among readings that have that value. Filled
    cells are named in ``computed``; ``<column>_read_at`` says when the value was read and
    ``<column>_not_joined`` why a blank stayed blank: ``none_within``, ``equally_near_differ``,
    ``pressure_basis_differs`` or ``pressure_basis_unknown``.
    """
    from ._kernels.tables.join import join_nearest as join

    return join(rows, readings, columns, within, direction)


def regular_steps(rows, *, every, through=None):
    """Add the missing instants of each well, with blank values and ``gap=True``.

    ``every`` is a timedelta or a step such as ``"1d"`` or ``"1mo"``, counted from the well's first
    row; ``through`` extends every well to that date or time. A row off that grid is refused rather
    than dropped.
    """
    from ._kernels.tables.join import regular_steps as steps

    return steps(rows, every, through)

from ._boundary import public  # noqa: E402

public(__name__)
