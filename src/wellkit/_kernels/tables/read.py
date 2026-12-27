"""A spreadsheet or CSV as text cells, each with the file, sheet and row it came from."""

import csv
import re
from datetime import date, datetime, time
from itertools import islice
from pathlib import Path

from ..._frames import optional, refuse

# Invisible prefix of a cell that the file holds as a number, date or true/false instead of text.
# The text "1.234" can mean 1234; the number cell 1.234 cannot.
TYPED = "\u2063"
SHEETS = (".xlsx", ".xlsm", ".xls", ".xlsb", ".ods")
TEXT = (".csv", ".tsv", ".txt")
RESERVED = ("source", "source_row")


def _letter(index):
    """Excel column letters of a 0-based column index."""
    out, number = "", index + 1
    while number:
        number, rest = divmod(number - 1, 26)
        out = chr(65 + rest) + out
    return out


def _index(letters):
    number = 0
    for character in letters:
        number = number * 26 + ord(character) - 64
    return number - 1


def _cell(value):
    if value is None or value == "":
        return None
    if isinstance(value, str):
        return value.replace(TYPED, "")
    if isinstance(value, bool):
        return TYPED + ("true" if value else "false")
    if isinstance(value, (int, float)):
        return TYPED + (str(int(value)) if value == value and abs(value) < 1e15 and value == int(value)
                        else repr(float(value)))
    if isinstance(value, (datetime, date, time)):
        return TYPED + value.isoformat()
    return TYPED + str(value)


def _header_rows(header_rows):
    rows = (header_rows,) if type(header_rows) is int else header_rows
    if (type(rows) is not tuple or len(rows) not in (1, 2) or any(type(r) is not int or r < 1 for r in rows)
            or list(rows) != sorted(set(rows))):
        refuse("invalid_options", "header_rows must be a row number or a pair such as (6, 7)", "header_rows")
    return rows


def _span(cells, width):
    if cells is None:
        return range(width)
    found = re.fullmatch(r"([A-Za-z]{1,3}):([A-Za-z]{1,3})", cells) if type(cells) is str else None
    if not found:
        refuse("invalid_options", 'cells must name a range of columns such as "B:N"', "cells")
    first, last = (_index(part.upper()) for part in found.groups())
    if first > last or first >= width:
        refuse("invalid_options", f"cells {cells!r} holds no column of this table", "cells")
    return range(first, min(last + 1, width))


def _names(header_cells, columns, has_data):
    """Column index to name. Blank and repeated headers get their column letter."""
    names = {}
    for index in columns:
        parts = []
        for row in header_cells:
            text = row[index] if index < len(row) else None
            text = " ".join(text.replace(TYPED, "").split()) if text else ""
            if text and text not in parts:
                parts.append(text)
        if parts or index in has_data:
            names[index] = " / ".join(parts)
    seen = list(names.values())
    out = {}
    for index, name in names.items():
        if not name:
            name = f"[{_letter(index)}]"
        elif seen.count(name) > 1 or name in RESERVED:
            name = f"{name} [{_letter(index)}]"
        out[index] = name
    if len(set(out.values())) != len(out):
        refuse("invalid_file", "two columns end with the same header; change one in a copy of the file", "path")
    return out


def _open_groups(header_cells, merged, width):
    """A blank group right of a filled one may or may not belong to it: the name says so, "AGUA? / BPD"."""
    group, sub = header_cells
    last = None
    for column in range(width):
        above = group[column] if column < len(group) else None
        below = sub[column] if column < len(sub) else None
        if above and above.strip():
            last = None if column in merged else above
        elif not (below and below.strip()):
            last = None
        elif last is not None:
            group.extend([None] * (column + 1 - len(group)))
            group[column] = " ".join(last.replace(TYPED, "").split()) + "?"


def _check_quotes(path, separator):
    """Refuse a CSV whose quoting is malformed: Polars can join or alter such cells without saying so."""
    sep = re.escape(separator.encode())
    field = rb'(?:"(?:[^"]++|"")*+"|[^"\r\n' + sep + rb']*+)'
    complete = re.compile(rb"(?:" + field + rb"(?:" + sep + rb"|\r?\n))*+")
    last = re.compile(rb"(?:" + field + rb"(?:" + sep + rb"|\r?\n))*+(?:" + field + rb"\r?)?")
    left, line, quoted = b"", 1, False
    with open(path, "rb") as handle:
        if handle.read(3) != b"\xef\xbb\xbf":
            handle.seek(0)
        while True:
            block = handle.read(1 << 24)
            quoted = quoted or b'"' in block
            if not quoted:  # nothing to check until the first quote; keep only the unfinished line
                if not block:
                    return
                line += block.count(b"\n")
                left = block[block.rfind(b"\n") + 1:] if b"\n" in block else left + block
                continue
            text = left + block
            if not block:
                if last.fullmatch(text):
                    return
            end = text.rfind(b"\n") + 1
            done = complete.match(text, 0, end).end()
            line += text.count(b"\n", 0, done)
            left = text[done:]
            if not block or len(left) > 1 << 26:
                refuse("invalid_file", f"{path.name}: the quoting is wrong at or after line {line}. A quote may only "
                       'open and close a whole field, and is doubled inside it ("6"" pipe"); save the file again '
                       "as CSV UTF-8", "path")


def _csv(path, header_rows, cells, separator):
    pl = optional("polars")
    stated = separator is not None
    if not stated:
        separator = "\t" if path.suffix.lower() == ".tsv" else ","
    if type(separator) is not str or len(separator.encode()) != 1 or separator in '"\r\n':
        refuse("invalid_options", "separator must be one character", "separator")
    with open(path, "rb") as handle:
        start = handle.read(1 << 16)
    if b"\r" in start and b"\n" not in start:
        refuse("invalid_file", f"{path.name} ends its lines with a carriage return only (an old Mac export); "
               "save it again as CSV UTF-8", "path")
    try:
        with open(path, encoding="utf-8-sig", newline="") as handle:
            head = list(islice(csv.reader(handle, delimiter=separator), header_rows[-1]))
    except UnicodeDecodeError:
        refuse("invalid_file", f"{path.name} is not UTF-8 text; save it as CSV UTF-8", "path")
    except csv.Error as error:
        refuse("invalid_file", f"{path.name} cannot be read as CSV: {error}", "path")
    if len(head) < header_rows[-1]:
        refuse("invalid_file", f"{path.name} ends before header row {header_rows[-1]}", "header_rows")
    if not stated and separator == ",":
        with open(path, encoding="utf-8-sig", errors="replace") as handle:
            line = list(islice(handle, header_rows[-1]))[-1]
        mark = next((m for m in (";", "\t") if m in re.sub(r'"[^"]*"', "", line)), None)
        if mark:
            refuse("invalid_options", f"{path.name}: the header holds {mark!r}, so the columns may be separated by it: "
                   f"say separator={mark!r}, or separator=',' if commas separate them", "separator")
    _check_quotes(path, separator)
    width = max(len(row) for row in head)
    keys = [f"c{index}" for index in range(width)]
    table = pl.scan_csv(path, glob=False, separator=separator, has_header=False, schema=dict.fromkeys(keys, pl.String),
                        missing_columns="insert").with_row_index("source_row", 1)
    body = table.filter(pl.col("source_row") > header_rows[-1])
    span = _span(cells, width)
    header_cells = [list(head[row - 1]) for row in header_rows]
    if len(header_rows) == 2:
        _open_groups(header_cells, (), width)
    blank = [i for i in span if not any(i < len(r) and r[i].strip() for r in header_cells)]
    has_data = set()
    try:
        if blank:
            found = body.select((pl.col(keys[i]).str.strip_chars() != "").any().alias(keys[i])
                                for i in blank).collect(engine="streaming")
            has_data = {i for i in blank if found[keys[i]][0]}
    except pl.exceptions.PolarsError as error:
        _unreadable(path, error)
    names = _names(header_cells, span, has_data)
    if not names:
        refuse("invalid_file", f"{path.name} has no column", "path")
    filled = pl.any_horizontal((pl.col(keys[i]).str.strip_chars() != "").fill_null(False) for i in names)
    return body.filter(filled).select(
        pl.lit(path.name).alias("source"), pl.col("source_row").cast(pl.Int64),
        *[pl.col(keys[i]).str.replace_all(TYPED, "", literal=True).alias(name) for i, name in names.items()])


def _unreadable(path, error):
    refuse("invalid_file", f"{path.name} cannot be read: {str(error).splitlines()[0]}. It must be UTF-8 and no "
           "line may have more fields than the header rows", "path")


def _sheet(path, sheet, header_rows, cells):
    pl = optional("polars")
    calamine = optional("python_calamine")
    try:
        book = calamine.CalamineWorkbook.from_path(str(path))
        names = book.sheet_names
        if sheet is None and len(names) == 1:
            sheet = names[0]
        if sheet not in names:
            refuse("sheet_not_found", f"say which sheet: sheet= one of {', '.join(map(repr, names))}", "sheet")
        found = book.get_sheet_by_name(sheet)
        grid = found.to_python(skip_empty_area=False)
        merged = found.merged_cell_ranges or []
    except calamine.CalamineError as error:
        refuse("invalid_file", f"{path.name} cannot be read as a spreadsheet: {error}", "path")
    if len(grid) < header_rows[-1]:
        refuse("invalid_file", f"sheet {sheet!r} ends before header row {header_rows[-1]}", "header_rows")
    width = max(map(len, grid), default=0)
    header_cells = [[_cell(v) for v in grid[row - 1]] for row in header_rows]
    if len(header_rows) == 2:  # a merged group title covers several columns
        grouped = set()
        for (top, left), (bottom, right) in merged:
            if top <= header_rows[0] - 1 <= bottom:
                grouped.update(range(left, min(right + 1, width)))
                for column in range(left + 1, min(right + 1, width)):
                    header_cells[0][column] = header_cells[0][left]
        _open_groups(header_cells, grouped, width)
    span = _span(cells, width)
    body = [(number, row) for number, row in enumerate(grid[header_rows[-1]:], header_rows[-1] + 1)]
    columns = {i: [_cell(row[i]) for _, row in body] for i in span}
    has_data = {i for i in span if any(value and value.strip() for value in columns[i])}
    names = _names(header_cells, span, has_data)
    if not names:
        refuse("invalid_file", f"sheet {sheet!r} has no column", "path")
    keep = [at for at in range(len(body)) if any((columns[i][at] or "").strip() for i in names)]
    data = {"source": [f"{path.name}#{sheet}"] * len(keep), "source_row": [body[at][0] for at in keep]}
    data.update({name: [columns[i][at] for at in keep] for i, name in names.items()})
    schema = {"source": pl.String, "source_row": pl.Int64, **dict.fromkeys(names.values(), pl.String)}
    return pl.DataFrame(data, schema=schema).lazy()


def read_raw(path, sheet, header_rows, cells, separator):
    pl = optional("polars")
    try:
        path = Path(path)
    except TypeError:
        refuse("invalid_options", "path must be a file path", "path")
    if not path.is_file():
        refuse("file_not_found", f"there is no file {path}", "path")
    path = path.absolute()  # so that Polars does not read a leading "~" or a scheme into the name
    suffix = path.suffix.lower()
    rows = _header_rows(header_rows)
    if suffix not in SHEETS and sheet is not None:
        refuse("invalid_options", f"{path.name} has no sheets; leave sheet out", "sheet")
    if suffix in TEXT:
        return _csv(path, rows, cells, separator)
    if suffix in SHEETS:
        return _sheet(path, sheet, rows, cells)
    if suffix == ".parquet":
        if rows != (1,) or cells is not None:
            refuse("invalid_options", "a Parquet file has no header rows or cell range to choose", "header_rows")
        table = pl.scan_parquet(path, glob=False, hive_partitioning=False)
        if set(RESERVED) & set(table.collect_schema().names()):
            return table
        return table.with_row_index("source_row", 1).select(
            pl.lit(path.name).alias("source"), pl.col("source_row").cast(pl.Int64), pl.all().exclude("source_row"))
    refuse("invalid_file", f"{path.name}: read {', '.join(SHEETS + TEXT)} or .parquet", "path")
