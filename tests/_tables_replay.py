"""An independent replay of the change log: raw cells plus ``changes`` must give ``rows`` exactly.

It reads only the public results and the rules named in the log, not the library's parser. Used by
the other table tests.
"""

import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

MARK = "\u2063"


def _number(text, rules):
    text = text.rstrip("%").strip()
    if "decimal_comma" in rules:
        text = text.replace(",", ".")
    value = float(text)
    for rule in rules:
        if rule == "unit % / 100":
            value = value / 100
        elif rule.startswith("unit "):
            value = value * float(rule.rsplit(" x ", 1)[1])
    return value


NAMES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")


def _named(text):
    """14-mar-2025, 15 de marzo de 2025, 15-abr-2025, ene 2025."""
    found = re.match(r"(?:(\d{1,2})[\s-]+(?:de )?)?([a-z]{3})[a-z]*[\s-]+(?:de )?(\d{4})", text.lower())
    return found and date(int(found[3]), NAMES.index(found[2]) + 1, int(found[1] or 1))


def _date(text, rules):
    text = text.strip()
    if "month_name" in rules and _named(text):
        return _named(text)
    if "month_year" in rules and re.fullmatch(r"\d{1,2}/\d{4}", text):
        month, year = map(int, text.split("/"))
        return date(year, month, 1)
    found = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", text)
    if found:
        year, month, day = map(int, found.groups())
    elif "excel_serial" in rules and re.fullmatch(r"\d{5}(\.\d+)?", text):
        return date(1899, 12, 30) + timedelta(days=int(float(text)))
    else:
        first, second, year = map(int, re.match(r"(\d+)[/.-](\d+)[/.-](\d+)", text).groups())
        day, month = (first, second) if "date_dmy" in rules else (second, first)
        year += 2000 if year < 100 else 0
    return date(year, month, day)


def _instant(text, rules):
    day = _date(text, rules)
    clock = re.search(r"(\d{1,2}):(\d\d)(?::(\d\d))?\s*(?:([ap])[\s.,]*m[\s.,]*)?(Z|[+-]\d\d:?\d\d)?$", text.strip(), re.I)
    hour = minute = second = 0
    offset = None
    if clock:
        hour, minute, second = int(clock[1]), int(clock[2]), int(clock[3] or 0)
        if clock[4]:
            hour = hour % 12 + (12 if clock[4].lower() == "p" else 0)
        offset = clock[5]
    local = datetime(day.year, day.month, day.day, hour, minute, second)
    if offset:
        sign = -1 if offset[0] == "-" else 1
        minutes = 0 if offset in "Zz" else sign * (int(offset[1:3]) * 60 + int(offset[-2:]))
        return (local - timedelta(minutes=minutes)).replace(tzinfo=timezone.utc)
    zone = next(rule.split(" ", 1)[1] for rule in rules if rule.startswith("time_zone "))
    return local.replace(tzinfo=ZoneInfo(zone)).astimezone(timezone.utc)


def _value(kind, text, rules):
    if kind == "number":
        return _number(text, rules)
    if kind == "yes_no":
        return text.strip().lower() in ("si", "sí", "s", "yes", "y", "true", "1", "verdadero")
    if kind == "date":
        return _date(text, rules)
    if kind == "month":
        return _date(text, rules).replace(day=1)
    if kind == "time":
        return _instant(text, rules)
    return text


def _from_log(kind, new):
    if new is None:
        return None
    return float(new) if kind == "number" else new


def check_replay(tables, raw, table, cleaned):
    from wellkit._table_columns import MISSING, TABLES

    kinds = {column.name: column.type for column in TABLES[table]}
    raw, rows, changes = raw.lazy().collect(), cleaned.rows.lazy().collect(), cleaned.changes.lazy().collect()
    columns = {r["header"]: r["column"] for r in cleaned.columns.to_dicts() if r["status"] == "ok"}
    whole, cells, constants, basis, aliases = {}, {}, {}, None, {}
    for line in changes.to_dicts():
        if line["source_row"] is not None:
            cells[line["source"], line["source_row"], line["header"]] = line["new"]
        elif line["rule"] in ("constant", "time_of_day_constant"):
            constants[line["column"]] = line["new"]
        elif line["rule"] == "basis_from_unit":
            basis = line["new"]
        elif line["rule"] == "alias":
            aliases[line["old"]] = line["new"]
        else:
            whole.setdefault(line["header"], set()).add(line["rule"])
    by_row = {(r["source"], r["source_row"]): r for r in raw.to_dicts()}
    for row in rows.to_dicts():
        key = row["source"], row["source_row"]
        replayed = {}
        for header, column in columns.items():
            old = by_row[key][header]
            if (*key, header) in cells:
                replayed[column] = _from_log(kinds[column], cells[(*key, header)])
                continue
            text = None if old is None else str(old).replace(MARK, "").replace("\u00a0", " ").strip()
            if text is None or text == "" or text.lower() in MISSING:
                replayed[column] = None
                continue
            if column == "well":
                text = re.sub(r"\s{2,}", " ", text)
                text = aliases.get(text, text)
            if column in ("pressure_basis", "water_cut_basis", "diluent_injection"):
                text = text.lower()
            replayed[column] = _value(kinds[column], text, whole.get(header, set()))
        for column, text in constants.items():
            if column == "time_of_day":  # the stated hour moves the rows that say their time was computed
                if "time" in (row["computed"] or ""):
                    hour, minute, *_ = map(int, text.split(":")) if ":" in text else (int(text) // 3600, int(text) % 3600 // 60)
                    replayed["time"] = replayed["time"] + timedelta(hours=hour, minutes=minute)
                continue
            replayed[column] = (float(text) if kinds[column] == "number" else
                                date.fromisoformat(text) if kinds[column] in ("date", "month") else
                                text == "True" if kinds[column] == "yes_no" else text)
        if basis is not None and replayed.get("pressure_basis") is None:
            replayed["pressure_basis"] = basis
        expected = {name: value for name, value in row.items() if name not in ("source", "source_row", "computed")}
        assert replayed == expected, (key, replayed, expected)
