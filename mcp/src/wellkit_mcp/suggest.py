"""What to send next: the likely header rows, the arguments of ``clean_table`` with their doubts, and
what each question of ``ask_field`` still lacks.

Nothing here is applied. ``clean_table`` reads only what the client sends.
"""

import csv
import re
from itertools import islice

import polars as pl

from wellkit import WellkitError, tables
from wellkit._frames import literal
from wellkit._kernels.field.needs import NEEDS  # the only account of what a question needs
from wellkit._kernels.tables.match import _find, plain
from wellkit._kernels.tables.values import TYPED
from wellkit._table_columns import KEY, MISSING, TABLES, UNITS


SCANNED = 40            # lines searched for header rows; rows further down are read from the table itself
SAMPLE = 20_000         # rows tried to find the doubts
QUESTION_LIMIT = 30
HOUR_NAMES = ("hora", "hour", "time", "time of day", "hora de prueba", "hora de la prueba", "test time")
# Words that say what an unused column may hold: such a column is asked about, never left out quietly.
FAMILIES = {
    "rate": "bopd bnpd bfpd bpd neta neto bruta bruto crudo petroleo oil gross net liquid liquido rate q caudal "
            "bn bf diluente diluent nafta gas",
    "water": "agua water bsw ays wc corte bwpd bapd",
    "speed": "rpm velocidad speed vel hz frecuencia",
    "pressure": "presion pip pdp chp thp whp psi psig psia pressure lpc lpcm",
    "level": "nivel level nf sumergencia submergence"}
FAMILIES = {name: frozenset(words.split()) for name, words in FAMILIES.items()}
# Words of a title or note above the header that may change what every value below it means.
CAUTION = re.compile(r"\b(m3|metros cubicos|kpa|bar|kg cm2|toneladas|acumulad\w*|anterior\w*|promedio\w*|average|"
                     r"cumulative|previous|plan|meta|target|programad\w*|proyect\w*|ejemplo|example|muestra|"
                     r"prueba de formato|plantilla|template)\b")
CLOCK_VALUE = rf"^{TYPED}?(\d{{1,2}}:\d\d(:\d\d(\.\d+)?)?\s*([ap]\.?m\.?)?|1(899|900)-\d\d-\d\dT\d\d:\d\d.*)$"
DATE_VALUE = rf"^{TYPED}?((19|20)\d\d-\d\d-\d\d|\d{{1,2}}[-/.]\d{{1,2}}[-/.]\d{{2,4}})"
TRIAL_ARGUMENTS = ("columns", "units", "constants", "decimal", "dates", "time_zone", "aliases", "unreadable",
                   "without_hour", "stop_row")


# ------------------------------------------------------------------ the header row


def grid(path, sheet=None, separator=None):
    """The first lines of a CSV file or a sheet as texts, the merged column spans of each line, and the
    separator of a CSV file."""
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        from python_calamine import CalamineWorkbook

        book = CalamineWorkbook.from_path(str(path))
        found = book.get_sheet_by_name(sheet if sheet is not None else book.sheet_names[0])
        lines = found.to_python(skip_empty_area=False, nrows=SCANNED)
        merged = {}
        for (top, left), (_, right) in found.merged_cell_ranges or []:
            if right > left:
                merged.setdefault(top, []).append((left, right))
        return [["" if v is None else str(v).strip() for v in line] for line in lines], merged, None
    if path.suffix.lower() == ".parquet":
        return [], {}, None
    with open(path, "rb") as handle:
        text = handle.read(1 << 16).decode("utf-8-sig", errors="replace").splitlines()[:SCANNED]
    marks = [separator] if separator else [",", ";", "\t"]
    readings = []
    for mark in marks:
        try:
            lines = [[cell.strip() for cell in line] for line in islice(csv.reader(text, delimiter=mark), SCANNED)]
        except (csv.Error, TypeError):
            continue
        readings.append((max((_known(line) for line in lines), default=0), mark == ",", lines, mark))
    if not readings:
        return [], {}, None
    _, _, lines, mark = max(readings, key=lambda item: item[:2])
    return lines, {}, mark


def _number(text):
    return text.replace(".", "", 1).replace(",", "", 1).replace("-", "").replace("/", "").replace(":", "") \
        .replace(" ", "").isdigit()


def _columns(table, text):
    return _find(table, text, text)[0] if text and not _number(text) else []


def _known(line, table=None):
    return sum(any(_columns(name, cell) for name in ([table] if table else TABLES)) for cell in line)


def _unit(text):
    return text.strip("()[] ").lower() in UNITS


def _group_row(above, below, spans):
    """Whether ``above`` holds titles over the headers of ``below``."""
    if spans:
        used = [i for i, cell in enumerate(below) if cell]
        over_all = used and any(left <= used[0] and right >= used[-1] for left, right in spans)
        if not (over_all and sum(bool(cell) for cell in above) == 1):
            return True
    filled = [cell for cell in above if cell]
    return (2 <= len(filled) < sum(bool(cell) for cell in below)
            and not any(_number(cell) or ":" in cell or _known([cell]) for cell in filled))


def header(lines, merged, table=None):
    """``(table, header_rows, how many headers are known)`` of the likeliest header, or None."""
    best = None
    names = [table] if table else list(TABLES)
    for name in names:
        for at, line in enumerate(lines):
            score = _known(line, name)
            rows = (at + 1,)
            if at and lines[at - 1]:
                above = lines[at - 1]
                units_below = sum(map(_unit, line)) * 2 > sum(bool(cell) for cell in line) > 0
                if units_below and _known(above, name) >= 2:
                    rows, score = (at, at + 1), _known(above, name) + 1  # the units are part of the header
                elif score >= 2 and _group_row(above, line, merged.get(at - 1)):
                    rows = (at, at + 1)
            if score < 2:
                continue
            key = _find_date(name, lines, rows)
            rank = (key, score, -rows[-1])
            if best is None or rank > best[0]:
                best = (rank, name, rows[0] if len(rows) == 1 else list(rows), score)
    return None if best is None else best[1:]


def _find_date(table, lines, rows):
    """Whether the header rows name the well and the date column of ``table``: what tells tables apart."""
    cells = [cell for row in rows for cell in lines[row - 1]]
    return sum(any(column.required and column in _columns(table, cell) for cell in cells)
               for column in TABLES[table])


def families(text):
    words = set(plain(text).split())
    return {name for name, known in FAMILIES.items() if words & known}


def candidates(lines, merged, table=None):
    """Every header among the first lines: a row number, or a pair for a group or a units row."""
    found, part_of_pair = {}, set()
    for at, line in enumerate(lines):
        filled = [cell for cell in line if cell]
        later = next((other for other in lines[at + 1:] if any(other)), [])
        labels = (len(filled) >= 3 and all(not _number(c) and not any(ch.isdigit() for ch in plain(c).replace("3", ""))
                                           and ":" not in c for c in filled) and any(map(_number, later)))
        if _known(line, table) < 2 and not labels:
            continue
        rows = at + 1
        if at and lines[at - 1]:
            above = lines[at - 1]
            units_below = sum(map(_unit, line)) * 2 > len(filled) > 0
            if units_below and _known(above, table) >= 2:
                rows = [at, at + 1]
                found.pop(at, None)
            elif _group_row(above, line, merged.get(at - 1)):
                rows = [at, at + 1]
        if isinstance(rows, list):
            part_of_pair.add(rows[0])
        found[at + 1] = rows
    return [rows for lower, rows in sorted(found.items()) if lower not in part_of_pair]


def below(raw):
    """The rows read that look like a second header."""
    names = [n for n in raw.collect_schema().names() if n not in ("source", "source_row")]
    if not names:
        return []
    cell = {n: pl.col("source_row") if n == "source_row" else literal(n).cast(pl.String).fill_null("") for n in names}
    text = {n: cell[n].str.strip_chars() for n in names}
    filled = {n: (text[n] != "") & ~text[n].str.to_lowercase().is_in(MISSING) for n in names}
    label = {n: filled[n] & ~text[n].str.starts_with(TYPED) & text[n].str.contains(r"\p{L}")
             & ~text[n].str.contains(r"\d") for n in names}
    number = {n: filled[n] & (text[n].str.starts_with(TYPED)
                              | text[n].str.contains(r"^-?[\d.,]+\s*%?$")) for n in names}
    frame = raw.select("source_row", *[text[n].alias(f"t{i}") for i, n in enumerate(names)],
                       *[label[n].alias(f"l{i}") for i, n in enumerate(names)],
                       pl.sum_horizontal([label[n].cast(pl.Int32) for n in names]).alias("labels"))
    shares = raw.select([(number[n].sum() / filled[n].sum().clip(1)).alias(f"s{i}")
                         for i, n in enumerate(names)]).collect(engine="streaming").row(0)
    numeric = [i for i, share in enumerate(shares) if share >= 0.5]
    headers = []
    for row in frame.filter(pl.col("labels") >= 2).head(5000).collect(engine="streaming").iter_rows(named=True):
        cells = [row[f"t{i}"] for i in range(len(names))]
        if _known(cells) >= 2 or sum(row[f"l{i}"] for i in numeric) >= 2:
            headers.append(row["source_row"])
    return headers


def reading(lines, rows):
    """What a header on ``rows`` would read: its names and how many filled lines above it are left out."""
    rows = rows if isinstance(rows, list) else [rows]
    names = [cell for cell in lines[rows[-1] - 1] if cell]
    above = sum(any(line) for line in lines[:rows[0] - 1])
    return f"columns {', '.join(names[:12])}; {above} filled line(s) above are not read"


def tables_that_fit(cells):
    """The standard tables the header cells can be: one, or several to ask about."""
    held = set().union(*(families(c) for c in cells)) if cells else set()
    if not held & {"rate", "water"} and held & {"pressure", "level"}:
        return ["readings"]
    score = {name: (_find_date(name, [cells], (1,)), _known(cells, name)) for name in TABLES if name != "wells"}
    best = max(score.values())
    fit = [name for name, value in score.items() if value == best]
    if held & {"rate"} and "level" in held and "readings" not in fit:
        fit.append("readings")
    return fit


def sheets(path, table=None):
    """The likely header of each sheet of a workbook that has one."""
    from python_calamine import CalamineWorkbook

    found = {}
    for name in CalamineWorkbook.from_path(str(path)).sheet_names[:30]:
        seen = header(*grid(path, name)[:2], table)
        if seen:
            found[name] = seen
    return found


# ------------------------------------------------------------------ keys the client can copy


def _same(text):
    return " ".join(text.replace("?", "").removesuffix("…").split()).casefold()


def resolve(headers, key):
    """The header that ``key`` means: itself, itself without the doubt mark or cut short, or the one
    header whose lower line it is. Unknown keys stay, for the library to refuse."""
    if key in headers:
        return key
    wanted = _same(key)
    for matches in (lambda h: _same(h) == wanted,
                    lambda h: _same(h.rsplit(" / ", 1)[-1]) == wanted,
                    lambda h: key.endswith("…") and _same(h).startswith(wanted)):
        found = [h for h in headers if matches(h)]
        if len(found) == 1:
            return found[0]
    return key


def resolve_options(headers, arguments):
    """``arguments`` with the header keys of each option made exact."""
    for option in ("columns", "units", "decimal", "dates"):
        given = arguments.get(option)
        if isinstance(given, dict):
            arguments[option] = {resolve(headers, key): value for key, value in given.items()}
    return arguments


# ------------------------------------------------------------------ doubts


def _well_columns(sample, unused):
    """Unused columns that look like well names: several codes, repeated or not."""
    found = []
    for name in unused:
        values = sample[name]
        texts = [str(v).strip() for v in values if v is not None and str(v).strip()][:200]
        codes = sum(any(c.isdigit() for c in t) and any(c.isalpha() for c in t) and len(t) <= 20 for t in texts)
        if texts and codes * 10 >= len(texts) * 8 and len(set(texts)) > 1:
            found.append(name)
    return found


def sheet_names(path):
    if path.suffix.lower() not in (".xlsx", ".xlsm"):
        return []
    from python_calamine import CalamineWorkbook

    return list(CalamineWorkbook.from_path(str(path)).sheet_names)


def data_line(line, wide):
    """Whether a line above the header looks like a row of values: ``wide`` cells or more, one a number or date."""
    cells = [cell for cell in line if cell]
    return len(cells) >= wide and any(_number(c) or re.match(DATE_VALUE, c, re.IGNORECASE) for c in cells)


def _values(sample, name, limit=200):
    found = []
    for value in sample[name]:
        text = "" if value is None else str(value).strip()
        if text.replace(TYPED, "") and text.lower() not in MISSING:
            found.append(text)
            if len(found) == limit:
                break
    return found


def _looks(sample, name, pattern, words):
    """Whether a column holds clocks or dates: by its name, or by most of its values."""
    if set(plain(name).split()) & set(words.split()):
        return True
    values = _values(sample, name)
    return bool(values) and sum(bool(re.match(pattern, v, re.IGNORECASE)) for v in values) * 10 >= len(values) * 8


def _clocks(sample, headers):
    return [n for n in headers if _looks(sample, n, CLOCK_VALUE, "hora hour time reloj clock")]


def _date_like(sample, headers):
    clocks = set(_clocks(sample, headers))
    return [n for n in headers if n not in clocks and _looks(sample, n, DATE_VALUE, "fecha date dia")]


def _family_columns(table, family):
    """The columns of ``table`` that a word of ``family`` may mean."""
    ends = {"rate": ("_stb_day", "oil_stb", "_mscf_day"), "water": ("water_cut", "water_rate_stb_day", "water_stb"),
            "speed": ("speed_rpm",), "pressure": ("_psi", "_psia"), "level": ("fluid_level_md_ft",)}[family]
    names = [c.name for c in TABLES[table] if c.name.endswith(ends)]
    return [n for n in names if family != "rate" or not n.startswith("water")]


def _one_per_column(questions):
    """One question per column or constant: the answers of its several doubts are put together."""
    out, seen = [], {}
    for entry in questions:
        key = ("header", entry["header"]) if "header" in entry else (
            ("constant", entry["constant"]) if "constant" in entry else None)
        first = seen.get(key) if key else None
        if first is None:
            seen[key] = entry
            out.append(entry)
            continue
        if entry["option"] == "columns" != first["option"]:
            first["option"], entry["option"] = entry["option"], "columns"
            first["answers"], entry["answers"] = entry["answers"], first["answers"]
        if entry["option"] == first["option"]:
            first["answers"] = first["answers"] + [a for a in entry["answers"] if a not in first["answers"]]
        else:
            also = first.setdefault("also", {})
            also[entry["option"]] = also.get(entry["option"], []) + [
                a for a in entry["answers"] if a not in also.get(entry["option"], [])]
        if entry["option"] != first["option"] and "answer also" not in first["why"]:
            first["why"] += " (answer also what is under `also`, for the same header)"
        if entry["why"] not in first["why"]:
            first["why"] += " | " + entry["why"]
    return out


def _trial_answer(option, key, answers):
    given = next((a for a in answers if a is not None), None)
    if option == "time_zone":
        return "UTC"
    if option == "without_hour":
        return "set_aside"
    return given


def doubts(raw, table, arguments):
    """``(arguments that need no person, why, questions for the person, columns understood, unused headers,
    arguments tried)``.

    The cleaning is tried on the first rows. Each doubt is answered provisionally, only to find the
    doubts that come after it, so that all are asked in one go.
    """
    sample = raw.head(SAMPLE).collect()
    headers = [n for n in sample.columns if n not in ("source", "source_row")]
    given = resolve_options(headers, {k: v for k, v in arguments.items() if k in TRIAL_ARGUMENTS})
    trial = {k: dict(v) if isinstance(v, dict) else v for k, v in given.items()}
    settled, why, questions, asked = {}, [], [], set()

    def ask(option, key, answers, reason):
        if (option, key, reason.split(":")[0]) not in asked:
            asked.add((option, key, reason.split(":")[0]))
            entry = {"option": option, "answers": answers, "why": reason}
            if key is not None:
                entry["constant" if option == "constants" else "header"] = key
            questions.append(entry)

    matched = tables.match_columns(sample.lazy(), table, columns=trial.get("columns"),
                                   units=trial.get("units")).to_dicts()
    used = {row["column"] for row in matched if row["status"] != "not_used"}
    fixed = trial.get("constants") or {}
    if "well" not in used and "well" not in fixed:
        unused = [row["header"] for row in matched if row["status"] == "not_used"]
        likely = _well_columns(sample, unused)
        if likely:
            ask("columns", likely[0], ["well"], f"well_column: no header is known as the well name; "
                f"{', '.join(map(repr, likely))} hold several codes: say which names the well")
            trial.setdefault("columns", {})[likely[0]] = "well"
        elif unused:
            ask("columns", None, [{name: "well"} for name in unused[:10]],
                "well_column: no header is known as the well name: say which column holds it")
        else:
            ask("constants", "well", ["the name of the well, only if every row is of one well"],
                "well_column: no column holds well names")
        if not likely:
            trial.setdefault("constants", {})["well"] = "one well"
    for _ in range(6):
        try:
            tables.clean(sample.lazy(), table, **trial)
            break
        except WellkitError as error:
            found = (error.context or {}).get("doubts")
            if not found:
                if error.code != "file_not_settled":
                    why.append(f"{error.code}: {error}")
                break
        progress = False
        for doubt in found:
            if doubt.code == "missing_column":
                continue  # asked below, with the columns that could be it
            if doubt.code == "time_of_day_required":
                unused_now = [row["header"] for row in matched if row["status"] == "not_used"]
                hours = _clocks(sample, unused_now)
                if len(hours) == 1 and plain(hours[0].rsplit(" / ", 1)[-1]) in HOUR_NAMES:
                    settled.setdefault("columns", {})[hours[0]] = "time_of_day"
                    why.append(f"columns[{hours[0]!r}]: the dates have no clock and this column holds the hour")
                    trial.setdefault("columns", {})[hours[0]] = "time_of_day"
                    progress = True
                    continue
                if len(hours) > 1 or hours:
                    ask("columns", None, [{name: "time_of_day"} for name in hours],
                        "clock_column: say which column is the hour of the measurement: "
                        + ", ".join(map(repr, hours)))
                for option, key, answers in doubt.asks[1:]:
                    ask(option, key, answers, str(doubt))
                trial["without_hour"] = "set_aside"
                progress = True
                continue
            for option, key, answers in doubt.asks:
                ask(option, key, list(answers), str(doubt))
            option, key, answers = doubt.asks[0]
            answer = _trial_answer(option, key, answers)
            if option in ("time_zone", "without_hour"):
                progress |= trial.get(option) != answer
                trial[option] = answer
                continue
            current = trial.get(option)
            current = dict(current) if isinstance(current, dict) else {}
            if option == "columns" and answer in current.values():
                answer = None  # two headers give one column: try with the first
            if key in current and current[key] == answer:
                continue
            current[key] = answer
            trial[option] = current
            progress = True
        if not progress:
            break
    final = tables.match_columns(sample.lazy(), table, columns=trial.get("columns"),
                                 units=trial.get("units")).to_dicts()
    columns = {row["column"] for row in final if row["column"] and row["status"] != "not_used"}
    columns |= set(trial.get("constants") or {})
    # Every column with values that the call would not use is said, and the telling ones are asked about.
    left_out = given.get("columns") or {}
    unused = [row["header"] for row in final if row["status"] == "not_used" and row["header"] not in left_out
              and _values(sample, row["header"], 1)]
    when = KEY[table][1] if len(KEY[table]) > 1 else None
    asked_about = {q.get("header") for q in questions}
    if when and when not in columns:
        found = _date_like(sample, unused)
        questions.append({"option": "columns", "answers": [{name: when} for name in found],
                          "or_constant": {when: "the date of every row, YYYY-MM-DD, only if they share one"},
                          "why": f"missing_column: no header is known as {when}: say which column holds it, "
                                 "or give constants"})
        asked_about |= set(found)
    elif when:
        others = _date_like(sample, unused)
        used_date = next((row["header"] for row in final if row["column"] == when), None)
        if others and used_date:
            questions.append({"option": "columns", "answers": [{name: when} for name in (used_date, *others)],
                              "why": f"date_column: more than one column holds dates: say which is the {when} of "
                                     "the measurement, and null for the column it replaces"})
            asked_about |= set(others)
    for name in unused:
        kinds = families(name)
        if name in asked_about or not kinds:
            continue
        offered = sorted({column for kind in kinds for column in _family_columns(table, kind)} - columns)
        questions.append({"option": "columns", "header": name, "answers": [*offered, None],
                          "why": f"unused_column: {name!r} may hold values the table takes: say which column it "
                                 "is, or null to leave it out"})
    return settled, why, _one_per_column(questions), columns, unused, trial


# ------------------------------------------------------------------ what each question needs


def requirements():
    """What each question of ``ask_field`` takes, needs and still gives with less, all from ``NEEDS``."""
    shared = set.intersection(*(set(item["needs"]) for item in NEEDS.values()))
    return {"every_question": sorted(shared),
            "questions": {name: {"tables": item["tables"],
                                 "needs": [text for text in item["needs"] if text not in shared],
                                 "with_less": [f"without {less['missing']}: {less['gives']}"
                                               for less in item["with_less"]]}
                          for name, item in NEEDS.items()}}


def readiness(columns, rows=None):
    """``requirements`` beside what a tests table with ``columns`` holds, and what only the person can
    still say about it. ``rows`` is the cleaned table where there is one."""
    has = set(columns)
    holds = {"columns": sorted(has)}
    if rows is not None and {"well", "date"} <= set(rows.columns) and rows.height:
        per_well = rows.group_by("well").len()["len"]
        holds.update(wells=len(per_well), tests_per_well=[per_well.min(), per_well.max()],
                     first_test=str(rows["date"].min()), last_test=str(rows["date"].max()))
    open_facts = []
    if ("water_cut" in has and "water_cut_basis" not in has
            and has & {"diluent_rate_stb_day", "liquid_with_diluent_stb_day"}):
        open_facts.append("the water cut has no basis: ask the person, then clean again with "
                          "constants.water_cut_basis, without_diluent (water over oil plus water) or "
                          "with_diluent (water over all the liquid at surface)")
    return {"table_holds": holds, "open_facts": open_facts, **requirements()}
