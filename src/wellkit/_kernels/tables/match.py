"""Headers to standard columns by exact synonyms. Nothing is guessed: doubts are listed."""

import re
import unicodedata

from ..._frames import refuse
from ..._table_columns import TABLES, UNIT_IN_NAME, UNITS, Column

SKIP = ("source", "source_row", "computed")
# "%" and "percent" are one unit: divided by 100. Given in units=, "percent" is also the person's
# statement that every value is a percentage, so the column is not checked for fractions.
# "percent_above_one" is the statement for a mixed column: plain cells above 1 are percentages, the rest fractions.
EXTRA_UNITS = {"percent": ("fraction", 0.01, None), "percent_above_one": ("fraction", 0.01, None)}
ALL_UNITS = UNITS | EXTRA_UNITS


# Words of a group title that leave the meaning of the header below them as it is. A group with any
# other word ("Acumulado", "Anterior", "Diluente", "Plan") may change it, and is asked about.
NEUTRAL_GROUP = frozenset("""a actual bcp bomba condiciones de del datos el en fluidos fondo general informacion la las
los medicion mediciones medidas operacion operacionales parametros pcp pozo pozos presion presiones produccion prueba
pruebas resultados superficie tasas variables y bomb conditions data information last measured measurements of
operating parameters pressures production pump rates results surface test tests the ultima well wells""".split())


def _neutral_group(group):
    words = plain(group).split()
    return bool(words) and all(word in NEUTRAL_GROUP for word in words)


# The clock of a date written in another column. No synonym: only columns= or constants= give it.
TIME_OF_DAY = Column("time_of_day", "clock")


def targets(table):
    """The columns that a header of ``table`` may give."""
    clock = (TIME_OF_DAY,) if any(c.type == "time" for c in TABLES[table]) else ()
    return {c.name: c for c in (*TABLES[table], *clock)}


def plain(text):
    """Lower case without accents or punctuation."""
    text = "".join(c for c in unicodedata.normalize("NFD", text.lower()) if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def _split(text):
    """(name, unit written after it) of one header: 'Bruta (BPD)', 'AyS %', 'PIP, psig'."""
    h = " ".join(unicodedata.normalize("NFKC", text).lower().split())
    for unit in sorted(ALL_UNITS, key=len, reverse=True):
        found = re.fullmatch(r"(.+?)(?:[\s,]*[\[(]\s*%s\s*[\])]|[\s,]+%s)" % ((re.escape(unit),) * 2), h)
        if not found and unit == "%":
            found = re.fullmatch(r"(.+?)\s*%", h)
        if found:
            return plain(found[1]), unit
    found = re.fullmatch(r"(.+?)\s*[\[(]([^\[\]()]*)[\])]", h)
    if found:  # a unit that is not in the list, or a remark
        return plain(found[1]), found[2].strip() or None
    return plain(h), UNIT_IN_NAME.get(plain(h))


def _find(table, header, text):
    name, unit = _split(text)
    found = [c for c in TABLES[table] if header == c.name or text == c.name or name in c.synonyms
             or plain(text) in c.synonyms]
    return found, unit


def match(headers, table, columns, units):
    """One dict per header: header, column, unit, status, candidates, reason."""
    if not isinstance(table, str) or table not in TABLES:
        refuse("unknown_table", f"table must be one of {', '.join(TABLES)}", "table")
    columns, units = dict(columns or {}), dict(units or {})
    headers = [h for h in headers if h not in SKIP]
    for option, given in (("columns", columns), ("units", units)):
        unknown = [key for key in given if key not in headers]
        if unknown:
            refuse("unknown_header", f"{option} names headers that are not in the table: {unknown}", option)
    specs = targets(table)
    for header, target in columns.items():
        if target is not None and target not in specs:
            refuse("invalid_options", f"columns[{header!r}]: {target!r} is not a column of {table!r}; "
                   f"they are {', '.join(specs)}", "columns")
    for header, unit in units.items():
        if unit not in ALL_UNITS:
            refuse("invalid_options", f"units[{header!r}]: {unit!r} is not one of {', '.join(ALL_UNITS)}", "units")
    out = []
    for header in headers:
        text = re.sub(r" \[[A-Z]{1,3}\]$", "", header)
        grouped = None
        found, unit = _find(table, header, text)
        if not found and " / " in text:
            group, lower = text.rsplit(" / ", 1)
            found, unit = _find(table, header, lower)
            grouped = bool(found) and not _neutral_group(group)
        unit = units.get(header, "%" if unit == "percent" else unit)
        status, reason = "ok", None
        if header in columns:
            found = [specs[columns[header]]] if columns[header] else []
            grouped = False
        column = found[0] if len(found) == 1 else None
        remark = (column is not None and not column.unit and unit is not None and header not in columns
                  and plain(text) not in column.synonyms and not re.fullmatch(r"[dmayhs/.: -]+", unit))
        if not found:
            status, reason = "not_used", ("left out by columns=" if header in columns
                                          else "no standard column has this name")
        elif grouped:
            status, reason = "ambiguous", f"the group above may change its meaning: say columns={{{header!r}: ...}}"
        elif len(found) > 1:
            status, reason = "ambiguous", f"say which: columns={{{header!r}: ...}}"
        elif remark:
            status, reason = "ambiguous", f"the remark {unit!r} may change its meaning: say columns={{{header!r}: ...}}"
        elif unit == "percent_above_one" and column.high != 1:
            status, reason = "unit_wrong", (f"{column.name} can exceed 1, so a value above 1 is not surely a percentage: "
                                            f"say units={{{header!r}: 'percent'}} or 'fraction'")
        elif column.unit:
            known = ALL_UNITS.get(unit) if unit else None
            exact = header == column.name or text == column.name
            if unit is None and not exact:
                status, reason = "unit_missing", f"say the unit: units={{{header!r}: ...}}"
            elif unit is not None and known is None:
                status, reason = "unit_wrong", f"{unit!r} is not a known unit: units={{{header!r}: ...}}"
            elif known and known[0] != column.unit:
                status, reason = "unit_wrong", (f"{unit!r} is not a unit of {column.name}: "
                                                f"units={{{header!r}: ...}} or columns={{{header!r}: None}}")
        if column is None or not column.unit:
            if header in units:
                refuse("invalid_options", f"units[{header!r}]: this header gives no column with a unit", "units")
            unit = None
        out.append(dict(header=header, column=column.name if column else None, unit=unit, status=status,
                        candidates=", ".join(c.name for c in found), reason=reason))
    for row in out:
        others = [q["header"] for q in out if q["column"] == row["column"] and q is not row]
        if row["column"] and others:
            row.update(status="ambiguous", reason=f"{', '.join(map(repr, [row['header'], *others]))} all give "
                       f"{row['column']}: keep one, columns={{{row['header']!r}: None}} for the rest")
    return out
