"""The four file tools of ``--folder``: read tables there, clean them, ask the field questions.

No reader is ever given a path that the client wrote. ``take`` walks from an open descriptor of the
folder, follows no link at any level, checks on the open file that it is a regular file within its
limit and copies it into a private folder outside the served one; everything reads that copy.

The model never receives a whole table: counts, statuses, a few values per column and at most 20
distinct rows of one file's content, remembered in the results folder. Writing happens only in a new
folder under the results folder. There is no delete tool.
"""

import errno
import fcntl
import hashlib
import inspect
import json
import math
import os
import re
import stat
import tempfile
import unicodedata
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path, PurePosixPath
from shutil import rmtree

import polars as pl
from wellkit import WellkitError, field, tables
from wellkit._frames import literal
from wellkit._kernels.tables.clean import _check_lines
from wellkit._kernels.field.show import NOTES, _tally
from wellkit._kernels.tables.clean import NO, YES
from wellkit._table_columns import TABLES
from wellkit.last_test import _spec

from . import suggest

SUFFIXES = (".csv", ".xlsx", ".xlsm", ".parquet")
TEXT_LIMIT = 4_000_000_000
BOOK_LIMIT = 200_000_000
UNPACKED_LIMIT = 1_000_000_000
ANSWER_LIMIT = 12_000
CELL_LIMIT = 60
ROW_LIMIT = 20
CSV_ROWS = 1_000_000
PARQUET_ROWS = 20_000_000  # a small Parquet file can hold billions of rows; its footer says how many
HEADER_LINES = 10
QUESTION_LIMIT = suggest.QUESTION_LIMIT
ENVIRONMENTS = ("node_modules", "site-packages", "__pycache__")
NOTE_LIMIT = 50_000_000  # the server's own small files in the results folder
LEDGER = ".rows-shown.json"
RESULT_ID = re.compile(r"\d{8}T\d{6}Z-[0-9a-f]{12}")
PARTS = ("rows", "set_aside", "changes", "check")
QUESTIONS = ("rates_now", "rate_changes", "forecast", "diluent_need", "suspect_tests")
TABLE_ARGUMENTS = ("tests", "monthly", "readings", "pumps", "wells")
READ_OPTIONS = ("sheet", "header_rows", "cells", "separator")
CLEAN_OPTIONS = ("columns", "units", "constants", "decimal", "dates", "time_zone", "aliases", "unreadable",
                 "without_hour", "stop_row")


def refuse(code, message):
    raise WellkitError(message, code=code)


def take(root, parts, limit, target, avoid=None):
    """Copy the regular file ``parts`` under the open folder ``root`` to ``target``; return its SHA-256.

    This is the only way the server reads a file. Each level is opened from the level above without
    following a link, so a name cannot lead outside ``root`` even while it is being changed, and what
    is checked is the open file that is then copied. ``avoid`` is a folder, as ``(device, inode)``,
    that must not be passed through.
    """
    held = os.dup(root)
    try:
        for position, part in enumerate(parts):
            if part in ("", ".", "..") or "/" in part or "\x00" in part:
                refuse("path_refused", "only names inside the folder: no absolute path and no '..'")
            last = position == len(parts) - 1
            flags = os.O_RDONLY | os.O_NOFOLLOW | (os.O_NONBLOCK if last else os.O_DIRECTORY)
            try:
                opened = os.open(part, flags, dir_fd=held)
            except OSError as error:
                if error.errno in (errno.ELOOP, errno.ENOTDIR):
                    if stat.S_ISLNK(os.lstat(part, dir_fd=held).st_mode):
                        refuse("path_refused", "links are not followed")
                    refuse("file_not_found", "there is no such file in the folder")
                if error.errno in (errno.ENOENT, errno.ENAMETOOLONG):
                    refuse("file_not_found", "there is no such file in the folder")
                raise
            os.close(held)
            held = opened
            found = os.fstat(held)
            if avoid is not None and (found.st_dev, found.st_ino) == avoid:
                refuse("path_refused", "results are read by their result id, not by path")
        if not stat.S_ISREG(found.st_mode):
            refuse("path_refused", "only regular files are read")
        if found.st_size > limit:
            refuse("file_too_large", f"the limit for this kind of file is {limit // 1_000_000} MB")
        digest, size = hashlib.sha256(), 0
        with open(target, "xb") as copy:
            while block := os.read(held, 1 << 22):
                size += len(block)
                if size > limit:  # it grew while it was read
                    refuse("file_too_large", f"the limit for this kind of file is {limit // 1_000_000} MB")
                digest.update(block)
                copy.write(block)
        return digest.hexdigest()
    finally:
        os.close(held)


def numbered(rows):
    """``rows`` of a Parquet file of the folder with numbers that tell them apart, for the row budget.

    The one rule for every tool: the file's own ``source_row`` is kept when it is a whole number,
    never blank and never repeated; otherwise the rows are numbered in order.
    """
    schema = rows.collect_schema()
    if "source_row" in schema:
        if schema["source_row"].is_integer():
            number = pl.col("source_row")
            found = rows.select(pl.len().alias("all"), number.n_unique().alias("apart"),
                                number.null_count().alias("blank")).collect()
            if found["all"][0] == found["apart"][0] and not found["blank"][0]:
                return rows
        rows = rows.drop("source_row")
    return rows.with_row_index("source_row", 1)


def shown(value, limit=CELL_LIMIT):
    """One cell as the model may see it: short, without control or invisible characters."""
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    text = "".join(" " if c in "\n\r\t" else c for c in str(value)
                   if c in "\n\r\t" or not unicodedata.category(c).startswith("C"))
    return text if len(text) <= limit else text[:limit - 1] + "…"


def short_names(text):
    """A library sentence with no quoted name longer than a cell and no endless list of names."""
    for quote in "'\"":
        text = re.sub(rf"{quote}([^{quote}\n]{{57}})[^{quote}\n]{{4,}}{quote}", rf"{quote}\1…{quote}", text)
    return re.sub(r"((?:'[^'\n]*', ){10})(?:'[^'\n]*', )*'[^'\n]*'", r"\1and more", text)


def tidy(value):
    """A whole structure made safe for JSON, every text and key passed through ``shown``."""
    if isinstance(value, dict):
        # A reason is the library's own sentence, longer than a cell.
        return {str(shown(str(key))): (shown(short_names(str(item)), 400) if key in ("reason", "range_reason", "notes") and item is not None else tidy(item))
                for key, item in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [tidy(item) for item in value]
    return shown(value)


def offered(value, limit=600):
    """What the server suggests, safe for JSON and not cut where a client would copy it."""
    if isinstance(value, dict):
        return {shown(str(key), 200): offered(item, limit) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [offered(item, limit) for item in value]
    return shown(value, limit)


def fit(answer):
    """``answer`` in at most ``ANSWER_LIMIT`` characters: shorten the longest parts and say so."""
    size = lambda item: len(json.dumps(item, ensure_ascii=False, separators=(",", ":")))
    while size(answer) > ANSWER_LIMIT - 100:
        answer["shortened"] = "parts were left out to keep the answer small"
        kept = ("ok", "check", "shortened", "wellkit", "status_counts", "answered", "suggested", "refused", "field_questions")
        holders = [(answer, key) for key in answer if key not in kept]
        holders += [(answer[k], key) for k in ("used", "counts") if isinstance(answer.get(k), dict) for key in answer[k]]
        holder, key = max(((h, k) for h, k in holders if size(h[k]) > 40), key=lambda pair: size(pair[0][pair[1]]),
                          default=(None, None))
        if holder is None:
            # Last of all the questions, and only whole ones: an option is never cut in two.
            asked = next((answer[key]["suggested"] if "suggested" in answer[key] else answer[key]
                          for key in ("refused", "suggested") if isinstance(answer.get(key), dict)), {})
            if len(asked.get("questions", ())) <= 1:
                break
            half = len(asked["questions"]) // 2
            asked["more_questions"] = asked.get("more_questions", 0) + len(asked["questions"]) - half
            asked["questions"] = asked["questions"][:half]
            continue
        item = holder[key]
        if isinstance(item, list) and len(item) > 1:
            holder[key] = item[:len(item) // 2]
        elif isinstance(item, str):
            holder[key] = item[:len(item) // 2]
        elif isinstance(item, dict) and holder is not answer:
            holder[key] = "too long to show: see the result folder"
        elif isinstance(item, dict):
            holder[key] = dict(list(item.items())[:len(item) // 2])
        else:
            holder[key] = "too long to show"
    return answer


class Source:
    """The private copy of one file of the folder, its content hash and the name it was asked by."""

    def __init__(self, path, digest, label):
        self.path, self.digest, self.label = path, digest, label
        self.workbook = path.suffix in (".xlsx", ".xlsm")


class Files:
    """The tools over one folder. Both folders are resolved once, here."""

    def __init__(self, folder, results=None, root=None):
        self.folder = Path(folder).resolve(strict=True)
        if not self.folder.is_dir():
            raise SystemExit(f"--folder {folder} is not a folder")
        self.root = os.open(self.folder, os.O_RDONLY | os.O_DIRECTORY) if root is None else root
        if results is None:
            results = self.folder / "wellkit-results"
            if results.is_symlink():
                raise SystemExit(f"{results} is a link: name the results folder with --results")
        self.results = Path(results).resolve()
        if self.results.exists() and any(os.path.samefile(self.results, part)
                                         for part in (self.folder, *self.folder.parents)):
            raise SystemExit("--results must not be --folder or hold it: the results would be read by path")
        if Path(tempfile.gettempdir()).resolve().is_relative_to(self.folder):
            # A temporary folder inside the served one would put copies among the user's files.
            other = next((p for p in ("/tmp", "/var/tmp") if os.access(p, os.W_OK)
                          and not Path(p).resolve().is_relative_to(self.folder)), None)
            if other is None:
                raise SystemExit("the temporary folder lies inside --folder: serve a smaller folder or set TMPDIR")
            tempfile.tempdir = other
        self.private = None  # the job's own folder for copies, outside the served one
        self.staging = None  # where a job writes before its result is published
        self.made = None     # the result folder that the last call wrote
        self.labels = {}     # name of a private copy -> the name the client used
        self.hint = {}       # what a refusal hands back: the next step, ready to use

    # ---------------------------------------------------------------- reading

    def _copy(self, root, parts, suffix, limit, avoid=None):
        target = Path(tempfile.mkdtemp(dir=self.private)) / f"input{suffix}"
        return target, take(root, parts, limit, target, avoid)

    def source(self, name):
        """The private copy of the file of the folder that a relative name means, or a refusal."""
        if type(name) is not str or not name or "\x00" in name:
            refuse("path_refused", "name a file relative to the folder")
        path = PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts or not path.parts:
            refuse("path_refused", "only names inside the folder: no absolute path and no '..'")
        suffix = path.suffix.lower()
        if suffix not in SUFFIXES:
            refuse("path_refused", f"only {', '.join(SUFFIXES)} files are read")
        workbook = suffix in (".xlsx", ".xlsm")
        try:
            found = os.stat(self.results)
            avoid = (found.st_dev, found.st_ino)
        except OSError:
            avoid = None
        target, digest = self._copy(self.root, path.parts, suffix, BOOK_LIMIT if workbook else TEXT_LIMIT, avoid)
        if workbook:
            try:
                with zipfile.ZipFile(target) as book:  # the directory only: nothing is unpacked
                    unpacked = sum(item.file_size for item in book.infolist())
            except (zipfile.BadZipFile, OSError):
                refuse("invalid_file", "this is not a readable Excel workbook")
            if unpacked > UNPACKED_LIMIT:
                refuse("file_too_large", "the workbook holds more than 1 GB once unpacked")
        elif suffix == ".parquet":  # the count comes from the footer: no value is read
            count = pl.scan_parquet(target, glob=False, hive_partitioning=False).select(pl.len()).collect().item()
            if count > PARQUET_ROWS:
                refuse("file_too_large", f"the limit for a Parquet file is {PARQUET_ROWS:,} rows")
        self.labels[target.name] = path.name
        return Source(target, digest, path.name)

    def _own(self, parts, suffix, limit):
        """The private copy of a file of the results folder, or None."""
        try:
            root = os.open(self.results, os.O_RDONLY | os.O_DIRECTORY)
        except FileNotFoundError:
            return None
        try:
            return self._copy(root, parts, suffix, limit)[0]
        except WellkitError as error:
            if error.code == "file_not_found":
                return None
            raise
        finally:
            os.close(root)

    def result(self, identifier, part="rows"):
        """A private copy of one part of an earlier result. Neither argument can name a path."""
        if type(identifier) is not str or not RESULT_ID.fullmatch(identifier) or part not in PARTS:
            refuse("result_not_found", f"a result id from this server, and part one of {', '.join(PARTS)}")
        path = self._own((identifier, f"{part}.parquet"), ".parquet", TEXT_LIMIT)
        if path is None:
            refuse("result_not_found", f"result {identifier} has no part {part}")
        return path

    def note(self, identifier):
        """What a result was made from: its table and the hash of its source."""
        path = self._own((identifier, "result.json"), ".json", NOTE_LIMIT)
        return {} if path is None else json.loads(path.read_text(encoding="utf-8"))

    # ---------------------------------------------------------------- writing

    def new_result(self, *content):
        # The job is part of the name, so that two equal jobs never ask for the same folder.
        job = self.staging.name if self.staging else os.urandom(8).hex()
        digest = hashlib.sha256(json.dumps([job, *content], sort_keys=True, default=str).encode())
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        identifier = f"{stamp}-{digest.hexdigest()[:12]}"
        if (self.results / identifier).exists():
            refuse("output_exists", f"result {identifier} already exists and is never replaced")
        where = self.staging or self.results
        where.mkdir(parents=True, exist_ok=True)
        self.made = identifier
        return identifier, where / identifier

    # ---------------------------------------------------------------- the row budget

    def _shown_rows(self):
        path = self._own((LEDGER,), ".json", NOTE_LIMIT)
        if path is None:
            return {}
        try:
            ledger = json.loads(path.read_text(encoding="utf-8"))
            if all(type(key) is str for keys in ledger.values() for key in keys):
                return ledger
        except (ValueError, AttributeError, TypeError, RecursionError):
            pass
        refuse("damaged_ledger", f"the file {LEDGER} in the results folder is damaged, so no row is shown: "
               "delete that file (the count of rows shown then starts again)")

    def budget(self, digest, keys):
        """Which of ``keys``, rows of the content ``digest``, may be shown: 20 distinct ones, ever."""
        keys = list(keys)
        if all(key is None for key in keys):
            return [True] * len(keys)
        self.results.mkdir(parents=True, exist_ok=True)
        held = os.open(self.results, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(held, fcntl.LOCK_EX)  # another server on this folder must not lose a count
            ledger = self._shown_rows()
            seen = set(ledger.get(digest, ()))
            allowed, before = [], len(seen)
            for key in keys:
                if key is None:
                    allowed.append(True)  # not a row of the file: a column rule of the log, an answer per well
                    continue
                fits = key in seen or len(seen) < ROW_LIMIT
                if fits:
                    seen.add(key)
                allowed.append(fits)
            if len(seen) > before:
                ledger[digest] = sorted(seen)
                handle, partial = tempfile.mkstemp(dir=self.results, prefix=".rows-")
                with os.fdopen(handle, "w", encoding="utf-8") as out:
                    json.dump(ledger, out)
                os.replace(partial, self.results / LEDGER)
            return allowed
        finally:
            os.close(held)

    def shown_of(self, digest, label, rows, unnumbered=False):
        """``rows`` that may be shown, each counted by its sheet and row number.

        ``label`` is the name of the workbook, or None: the sheet is what follows ``label#``, and a
        sheet name may hold ``#`` itself. With ``unnumbered``, a row without a number counts too.
        """
        keys = []
        for row in rows:
            number = row.get("source_row")
            sheet = _sheet_of(row.get("source"), label)
            if number is None and unnumbered:
                number = f"?{row.get('well')}|{row.get('date')}"
            keys.append(None if number is None else f"{sheet}|{number}")
        return [row for row, may in zip(rows, self.budget(digest, keys)) if may]

    # ---------------------------------------------------------------- tools

    @staticmethod
    def _environment(name, held):
        """Whether a folder is a Python environment: its data files are not the user's."""
        try:
            os.stat(f"{name}/pyvenv.cfg", dir_fd=held)
        except OSError:
            return False
        return True

    def list_files(self):
        found = []
        try:
            results = os.stat(self.results)
            results = (results.st_dev, results.st_ino)
        except OSError:
            results = None
        for root, folders, names, held in os.fwalk(".", dir_fd=self.root, follow_symlinks=False):
            keep = []
            for name in sorted(folders):
                entry = os.stat(name, dir_fd=held, follow_symlinks=False)
                if (not name.startswith(".") and name not in ENVIRONMENTS
                        and (entry.st_dev, entry.st_ino) != results and not self._environment(name, held)):
                    keep.append(name)
            folders[:] = keep
            for name in sorted(names):
                if PurePosixPath(name).suffix.lower() in SUFFIXES and not name.startswith((".", "~$")):
                    entry = os.stat(name, dir_fd=held, follow_symlinks=False)
                    if stat.S_ISREG(entry.st_mode):
                        found.append(((PurePosixPath(root) / name).as_posix(), entry.st_size))
        listed = []
        for relative, size in found[:100]:
            entry = {"file": shown(relative), "bytes": size}
            if PurePosixPath(relative).suffix.lower() in (".xlsx", ".xlsm"):
                try:
                    from python_calamine import CalamineWorkbook

                    source = self.source(relative)
                    entry["sheets"] = [shown(s) for s in
                                       CalamineWorkbook.from_path(str(source.path)).sheet_names[:50]]
                    source.path.unlink()
                except Exception as error:  # noqa: BLE001  One bad workbook must not hide the rest.
                    entry["problem"] = shown(getattr(error, "code", type(error).__name__))
            listed.append(entry)
        return {"files": listed, "file_count": len(found)}

    def _raw(self, source, options):
        """The rows of one file of the folder as ``read_raw`` gives them."""
        options = {k: v for k, v in options.items() if v is not None}
        if isinstance(options.get("header_rows"), list):
            options["header_rows"] = tuple(options["header_rows"])
        header = options.get("header_rows", 1)
        header = header if isinstance(header, tuple) else (header,)
        for line in header:
            if type(line) is not int or line > HEADER_LINES:
                refuse("invalid_request", f"header_rows must be among the first {HEADER_LINES} lines")
        raw = tables.read_raw(source.path, **options)
        names = raw.collect_schema()
        if names.get("source") == pl.String:
            raw = raw.with_columns(pl.col("source").str.replace(source.path.name, source.label, literal=True))
        if source.path.suffix == ".parquet":
            raw = numbered(raw)
        # A line taken as a header is a line of the file shown as column names: it counts too.
        charged = [line for line in header if line > 1]
        if charged:
            sheet = ""
            if source.workbook:
                first = raw.head(1).collect()
                sheet = (_sheet_of(first["source"][0], source.label) if first.height
                         else str(options.get("sheet") or ""))
            if not all(self.budget(source.digest, [f"{sheet}|{line}" for line in charged])):
                refuse("row_budget", f"at most {ROW_LIMIT} distinct rows of one file's content are shown, header "
                       "rows below the first line included")
        return raw

    def _likely(self, source, options, table):
        """``options`` with the sheet, header rows and separator the file seems to have, and the table."""
        options = dict(options)
        if source.path.suffix == ".parquet" or options.get("header_rows") is not None:
            return options, table
        try:
            if source.workbook and options.get("sheet") is None:
                found = suggest.sheets(source.path, table)
                if len(found) == 1:
                    options["sheet"] = next(iter(found))
                elif found:
                    self.hint["sheets"] = offered({name: {"table": seen[0], "header_rows": seen[1]}
                                                   for name, seen in found.items()})
                    return options, table
            lines, merged, mark = suggest.grid(source.path, options.get("sheet"), options.get("separator"))
        except Exception:  # noqa: BLE001  Without a readable grid the reader says what is wrong.
            return options, table
        seen = suggest.header(lines, merged, table)
        if seen:
            if table is None:
                rows = seen[1] if isinstance(seen[1], list) else [seen[1]]
                fit = suggest.tables_that_fit([cell for row in rows for cell in lines[row - 1] if cell])
                if len(fit) > 1:
                    self.hint["tables"] = fit
                if fit[0] != seen[0]:
                    seen = (fit[0], *seen[1:]) if seen[0] not in fit else seen
            table = table or seen[0]
            if seen[1] != 1:
                options["header_rows"] = seen[1]
        if mark and mark != ("\t" if source.path.suffix == ".tsv" else ","):
            options["separator"] = options.get("separator") or mark
        return options, table

    def _layout(self, source, options, raw, table):
        """What else in the sheet reads like a header, a note or data outside what ``options`` reads."""
        found = {"others": [], "cautions": [], "above": 0, "lines": [], "unread_sheets": []}
        if source.path.suffix == ".parquet":
            return found
        lines, merged, _ = suggest.grid(source.path, options.get("sheet"), options.get("separator"))
        names = suggest.sheet_names(source.path)
        found["unread_sheets"] = [name for name in names if name != (options.get("sheet") or names[0])]
        chosen = options.get("header_rows") or 1
        chosen = chosen if isinstance(chosen, (list, tuple)) else [chosen]
        headers = suggest.below(raw)
        above = [rows for rows in suggest.candidates(lines, merged, table)
                 if (rows[-1] if isinstance(rows, list) else rows) not in chosen]
        lower = {rows[-1] if isinstance(rows, list) else rows for rows in above}
        found.update(others=above + [row for row in headers if row not in lower], lines=lines)
        before = lines[:chosen[0] - 1]
        wide = min(3, sum(map(bool, lines[chosen[-1] - 1]))) if chosen[-1] <= len(lines) else 3
        found["above"] = sum(suggest.data_line(line, wide) for line in before)
        found["cautions"] = [number for number, line in enumerate(before, 1)
                             if suggest.CAUTION.search(suggest.plain(" ".join(line)))]
        return found

    def _layout_questions(self, source, found, options, header_given):
        """``(questions, notices)``: a choice of header is asked unless the client has stated one."""
        questions, notices = [], []
        chosen = options.get("header_rows") or 1
        others, lines = found["others"], found["lines"]
        if others:
            later = [rows for rows in others if (rows[-1] if isinstance(rows, list) else rows) >
                     (chosen[-1] if isinstance(chosen, (list, tuple)) else chosen)]
            if later:
                notices.append(f"line(s) {', '.join(str(r) for r in later[:8])} read like another header: reading "
                               f"from row(s) {chosen} takes them and the lines after them as rows of this table. "
                               "If they are not, remove them in a copy of the file")
        if (others or found["above"]) and not header_given:
            answers = []
            for rows in sorted([chosen, *others][:6], key=lambda r: r[-1] if isinstance(r, (list, tuple)) else r):
                last = rows[-1] if isinstance(rows, (list, tuple)) else rows
                if last <= min(HEADER_LINES, len(lines)):
                    # A line shown as column names counts among the rows shown.
                    if last > 1 and not all(self.budget(source.digest, [
                            f"{options.get('sheet') or ''}|{last}"])):
                        continue
                    answers.append({"header_rows": list(rows) if isinstance(rows, (list, tuple)) else rows,
                                    "reads": shown(suggest.reading(lines, rows), 300)})
            questions.append({"option": "header_rows", "answers": answers,
                              "why": "header_rows: more than one line can be the header, or data lies above it: "
                                     "say which row(s) head the table"})
            if any((r[-1] if isinstance(r, list) else r) > HEADER_LINES for r in others):
                notices.append(f"a header below line {HEADER_LINES} cannot be selected: to read from it, remove "
                               "the lines above it in a copy of the file")
        elif found["above"]:
            notices.append(f"{found['above']} line(s) above the header hold numbers and are not read")
        if found["unread_sheets"]:
            notices.append("sheet(s) not read: " + ", ".join(map(repr, found["unread_sheets"][:8])))
        if found["cautions"]:
            text = (f"line(s) {', '.join(map(str, found['cautions'][:8]))} above the header may state a unit or "
                    "say what the values are (cumulative, average, plan, example): read them and confirm")
            notices.append(text)
            if not header_given:
                questions.append({"option": "units", "answers": ["the headers say it rightly",
                                                                 {"header": "its unit"}], "why": "title: " + text})
        return questions, notices

    def _warning(self, digest, label, places):
        """The lines of ``counts["check"]``; a row's text is shown only within the budget of rows."""
        if not places:
            return []
        places = {**places, "first": [dict(item) for item in places["first"]],
                  "total_first": [dict(item) for item in places["total_first"]]}
        first = [*places["first"], *places["total_first"]]
        allowed = self.budget(digest, [f"{_sheet_of(item['source'], label)}|{item['source_row']}" for item in first])
        for item, fits in zip(first, allowed, strict=True):
            item["text"] = shown(item["text"]) if fits else None
        return offered(_check_lines(places))

    def _tried(self, source, raw, table, arguments):
        """What cleaning the whole file as tried would warn about. Nothing is kept."""
        with tempfile.TemporaryDirectory(dir=source.path.parent) as temporary:
            try:
                cleaned = tables.clean(raw, table, into=Path(temporary) / "tried", **arguments)
            except WellkitError:
                return []  # the questions come first
            return self._warning(source.digest, source.label if source.workbook else None, cleaned.counts.get("check"))

    def _suggestion(self, source, file, raw, table, options, header_given=False):
        """The call of ``clean_table`` that would come next. It is not made."""
        found = self._layout(source, options, raw, table)
        first, notices = self._layout_questions(source, found, options, header_given)
        settled, why, questions, columns, unused, trial = suggest.doubts(raw, table, options)
        self.hint["check"] = self._tried(source, raw, table, trial)
        if self.hint.get("tables"):
            first.append({"option": "table", "answers": self.hint.pop("tables"),
                          "why": "table: the headers fit more than one standard table"})
        questions = first + questions
        arguments = {key: value for key, value in options.items() if value is not None}
        if any(q["option"] == "header_rows" and len(q["answers"]) > 1 for q in first):
            arguments.pop("header_rows", None)  # the person's to say
        for key, value in settled.items():
            arguments[key] = {**arguments.get(key, {}), **value}
        reasons = []
        if "header_rows" in arguments:
            reasons.append(f"header_rows: the column names are on row(s) {arguments['header_rows']}")
        if "sheet" in arguments:
            reasons.append(f"sheet: the table is on {arguments['sheet']!r}")
        reasons.append(f"table: the headers are those of a {table} table")
        out = {"arguments": {"file": source.label if file is None else file, "table": table, "options": arguments},
               "why": reasons + why,
               "questions": questions[:QUESTION_LIMIT],
               "next": ("answer each question (ask the person where the file does not say), add the answers to "
                        "options and call clean_table" if questions else "call clean_table with these arguments")}
        if len(questions) > QUESTION_LIMIT:
            out["more_questions"] = len(questions) - QUESTION_LIMIT
        if unused:
            out["not_used"] = unused[:60]
        if notices:
            out["notices"] = notices
        out = offered(out)
        ready = suggest.readiness(columns) if table == "tests" else None
        return out, ready

    def look_at_table(self, file, sheet=None, header_rows=None, table=None, first_rows=0, cells=None,
                      separator=None):
        if type(first_rows) is not int or not 0 <= first_rows <= ROW_LIMIT:
            refuse("invalid_request", f"first_rows must be 0 to {ROW_LIMIT}")
        source = options = None
        if table is not None and (type(table) is not str or table not in TABLES):
            refuse("unknown_table", f"table must be one of {', '.join(TABLES)}")
        _check_types(dict(sheet=sheet, header_rows=header_rows, cells=cells, separator=separator), _CLEAN_TYPES, "")
        if type(file) is str and RESULT_ID.fullmatch(file):
            lazy = pl.scan_parquet(self.result(file, sheet or "rows"), glob=False, hive_partitioning=False)
            note = self.note(file)
            origin, label = note.get("source", file), note.get("workbook")
        else:
            source = self.source(file)
            given = dict(sheet=sheet, header_rows=header_rows, cells=cells, separator=separator)
            options, likely = self._likely(source, given, table)
            lazy = self._raw(source, options)
            origin, label = source.digest, source.label if source.workbook else None
        schema = lazy.collect_schema()
        count = lazy.select(pl.len()).collect(engine="streaming").item()
        out = {"row_count": count, "column_count": len(schema.names())}
        if source is not None and header_rows is None and source.path.suffix != ".parquet":
            out["likely_header_rows"] = offered(options.get("header_rows") or 1)
        if table is not None:
            out["columns_understood"] = tidy(tables.match_columns(lazy, table).to_dicts())
        if source is not None:
            try:
                out["suggested"], ready = self._suggestion(source, file, lazy, likely or "tests", options,
                                                           header_rows is not None)
                if ready:
                    out["field_questions"] = offered(ready)
                warned = self.hint.pop("check", None)
                if warned:
                    out["check"] = warned
            except WellkitError:
                pass  # the look itself stands
        summary = []
        for name in [n for n in schema.names() if n not in ("source", "source_row")][:60]:
            # Renamed: a Series method can read its own name as a pattern too.
            values = _plain(lazy.select(literal(name).alias("value")).collect(engine="streaming"))["value"]
            if values.dtype == pl.String:
                values = values.str.strip_prefix("\u2063")
                values = values.filter(values.str.strip_chars() != "")
                numbers = values.str.replace(",", ".", literal=True).cast(pl.Float64, strict=False)
                if len(values) and not numbers.null_count():
                    values = values.gather(numbers.arg_sort())
                else:
                    values = values.sort()
            else:
                values = values.drop_nulls().sort()
            entry = {"column": shown(name), "blank": count - len(values)}
            if len(values):
                entry.update(lowest=shown(values[0]), middle=shown(values[len(values) // 2]), highest=shown(values[-1]))
            summary.append(entry)
        out["values"] = summary
        if first_rows:
            rows = _plain(lazy.head(first_rows).collect()).to_dicts()
            out["first_rows"] = tidy(self.shown_of(origin, label, rows))
            if len(out["first_rows"]) < len(rows):
                out["rows_withheld"] = f"at most {ROW_LIMIT} distinct rows of one file's content are ever shown"
        return out

    def _hand_back(self, source, file, table, options):
        """After a refusal: the next call, ready to send, with every question at once."""
        given = {key: value for key, value in options.items() if value is not None}
        read = {key: given.get(key) for key in READ_OPTIONS}
        likely, _ = self._likely(source, read, table)
        moved = given.get("header_rows") is None and likely.get("header_rows") is not None
        given.update({key: value for key, value in likely.items() if value is not None})
        raw = self._raw(source, {key: given.get(key) for key in READ_OPTIONS})
        suggestion, ready = self._suggestion(source, file, raw, table, given,
                                             options.get("header_rows") is not None)
        self.hint["suggested"] = suggestion
        if ready:
            self.hint["field_questions"] = offered(ready)
        return f"the header seems to be on row(s) {likely['header_rows']}, not 1. " if moved else ""

    def clean_table(self, file, table, options=None):
        options = {} if options is None else options
        if not isinstance(options, dict) or set(options) - set(READ_OPTIONS + CLEAN_OPTIONS):
            refuse("invalid_request", f"options takes: {', '.join(READ_OPTIONS + CLEAN_OPTIONS)}")
        _check_types(options, _CLEAN_TYPES, "options.")
        if not isinstance(table, str) or table not in TABLES:
            refuse("unknown_table", f"table must be one of {', '.join(TABLES)}")
        source = self.source(file)
        try:
            return self._clean(source, table, options)
        except WellkitError as error:
            if error.code in ("row_budget", "output_exists", "no_rows_accepted"):
                raise
            try:
                moved = self._hand_back(source, file, table, options)
            except Exception:  # noqa: BLE001  The refusal itself matters more than the suggestion.
                raise error from None
            doubts = (error.context or {}).get("doubts")
            if moved:
                refuse(error.code, moved + "Send suggested.arguments, with its questions answered")
            if doubts:
                refuse(error.code, f"{table}: the file is refused until the questions in suggested are answered")
            raise

    def _clean(self, source, table, options):
        arguments = {k: v for k, v in options.items() if k in CLEAN_OPTIONS and v is not None}
        if isinstance(arguments.get("dates"), list):
            arguments["dates"] = tuple(arguments["dates"])
        raw = self._raw(source, {k: v for k, v in options.items() if k in READ_OPTIONS})
        suggest.resolve_options(raw.collect_schema().names(), arguments)
        identifier, folder = self.new_result(source.digest, table, options)
        cleaned = tables.clean(raw, table, into=folder, **arguments)
        columns = cleaned.columns.to_dicts()
        unused = [r["header"] for r in columns if r["status"] == "not_used"]
        counts = dict(cleaned.counts)
        places = counts.pop("check", None)
        if not counts["accepted"]:
            rmtree(folder)
            self.made = None
            reasons = "; ".join(f"{number} {name}" for name, number in counts["reasons"].items())
            self.hint.update(headers_not_used=offered(unused),
                             table_holds=[column.name for column in TABLES[table]])
            refuse("no_rows_accepted", f"{table}: none of {counts['rows_read']} rows was accepted ({reasons}). "
                   "Map the columns that hold the values with options.columns, or use the table type that "
                   "holds them; no result was kept")
        for part in PARTS:
            _write_csv(getattr(cleaned, part), folder / f"{part}.csv")
        read = {key: value for key, value in options.items() if key in READ_OPTIONS and value is not None}
        notices = self._layout_questions(source, self._layout(source, read, raw, table), read, True)[1]
        note = {"table": table, "source": source.digest, "workbook": source.label if source.workbook else None,
                "check": places}
        (folder / "result.json").write_text(json.dumps(note), encoding="utf-8")
        out = {"result_id": identifier, "path": str(self.results / identifier), "counts": tidy(counts),
               "columns_used": tidy({r["header"]: r["column"] for r in columns if r["status"] == "ok"}),
               "headers_not_used": tidy(unused)}
        warned = self._warning(source.digest, note["workbook"], places)
        if warned or notices:
            out["check"] = warned + offered(notices)
        if places:
            brief = lambda items: [{key: item[key] for key in ("source_row", "kind", "accepted_after")}
                                   for item in items]
            out["rows_to_check"] = {"total": places["total"], "first": brief(places["first"]),
                                    "total_rows": places["total_rows"], "total_first": brief(places["total_first"]),
                                    "full_list": "check.csv in the result folder"}
        choices = {column.name: list(column.choices) or (sorted({*YES, *NO}) if column.type == "yes_no" else None)
                   for column in TABLES[table]}
        wrong = {name: choices[name] for reason in counts["reasons"] for part in reason.split("; ")
                 for name, _, why in [part.partition(":")] if why == "not_a_choice"}
        if wrong:
            out["allowed_values"] = wrong
        if table == "tests":
            out["field_questions"] = offered(suggest.readiness(
                cleaned.rows.collect_schema().names(), cleaned.rows.select("well", "date").collect()))
        return out

    def _table(self, name, reference):
        """One input table of a question, with its row numbers, and where those rows come from."""
        if type(reference) is str and RESULT_ID.fullmatch(reference):
            path = self.result(reference)
            note = self.note(reference)
            kind = note.get("table")
            if kind is None:
                refuse("invalid_request", f"result {reference} is an answer, not a cleaned table")
            if kind != name:
                refuse("invalid_request", f"result {reference} is a {shown(kind)} table, not {name}")
            origin = (note["source"], note["workbook"])
            frame = pl.read_parquet(path, glob=False, hive_partitioning=False)
        else:
            if type(reference) is not str or not reference.lower().endswith(".parquet"):
                refuse("invalid_request", f"{name}: give a result id from clean_table, or a Parquet file that is "
                       "already a standard table")
            source = self.source(reference)
            origin = (source.digest, None)
            frame = numbered(pl.scan_parquet(source.path, glob=False, hive_partitioning=False)).collect()
        return frame, origin

    def ask_field(self, question, tables, options=None):
        if question not in QUESTIONS:
            refuse("invalid_request", f"question must be one of {', '.join(QUESTIONS)}")
        function = getattr(field, question)
        parameters = inspect.signature(function).parameters
        wanted = [name for name in parameters if name in TABLE_ARGUMENTS]
        others = [name for name in parameters if name not in TABLE_ARGUMENTS]
        options = dict(options or {}) if isinstance(options, (dict, type(None))) else refuse(
            "invalid_request", "options must be an object")
        _check_types(options, _ASK_TYPES, "options.")
        wells = options.pop("show_wells", None)
        if not isinstance(tables, dict) or set(tables) - set(wanted) or wanted[0] not in tables:
            refuse("invalid_request", f"{question} takes the tables {', '.join(wanted)}; {wanted[0]} is required")
        if set(options) - set(others):
            refuse("invalid_request", f"{question} takes the options {', '.join(others)} and show_wells")
        if "as_of" in others:
            try:
                options["as_of"] = date.fromisoformat(options.get("as_of"))
            except (TypeError, ValueError):
                refuse("invalid_request", "as_of is required, as YYYY-MM-DD")
        if isinstance(options.get("months"), list):
            options["months"] = tuple(options["months"])
        loaded = {name: self._table(name, reference) for name, reference in tables.items()}
        identifier, folder = self.new_result(question, options, wells, {n: loaded[n][1] for n in loaded})
        frames = {name: frame for name, (frame, _) in loaded.items()}
        first = frames.pop(wanted[0])
        answer = function(first, **frames, **options)
        folder.mkdir(parents=True)
        rows = answer.rows
        frame, (origin, label) = loaded[wanted[0]]
        per_row = "date" in rows.columns and "test_date" not in rows.columns  # one row per test: rows of the file
        if per_row:
            rows = _with_rows(rows, frame)
        for name, part in (("rows", rows), ("total", answer.total)):
            if part is not None:
                part.write_parquet(folder / f"{name}.parquet")
                _write_csv(part.lazy(), folder / f"{name}.csv")
        (folder / "used.json").write_text(json.dumps(answer.used, default=str, ensure_ascii=False), encoding="utf-8")
        (folder / "result.json").write_text(json.dumps({"source": origin, "workbook": label}), encoding="utf-8")
        picked = rows if wells is None else rows.filter(pl.col("well").is_in([str(w) for w in wells]))
        records = rows.to_dicts()
        noted = records + ([] if answer.total is None else answer.total.to_dicts())
        codes = dict.fromkeys(code for row in noted for code in (row.get("notes") or "").split("; ") if code)
        listed = picked.head(ROW_LIMIT).to_dicts()
        if per_row:
            listed = self.shown_of(origin, label, listed, unnumbered=True)
        out = {"result_id": identifier, "path": str(self.results / identifier), "row_count": rows.height,
               # The library's own count: a row that warns is not counted with the plain ok ones.
               "status_counts": tidy(dict(_tally(records).most_common())),
               "answered": _answered(question, answer, records),
               "note_meanings": {code: shown(NOTES[code], 200) for code in codes if code in NOTES},
               "rows": tidy(listed), "used": tidy(answer.used)}
        missing = out["answered"]["no_value"]
        if missing:
            out["needs"] = suggest.requirements()["questions"].get(question, {})
        if missing and "compute_missing_rates" in others and not options.get("compute_missing_rates"):
            # Counted, not applied: the client is told what the option would give.
            tried = function(first, **frames, **{**options, "compute_missing_rates": True})
            left = _answered(question, tried, tried.rows.to_dicts())["no_value"]
            if left < missing:
                out["next"] = (f"options.compute_missing_rates=true gives a value to {missing - left} more row(s): "
                               "rates computed from the others the tests report, and marked as computed")
        if len(listed) < min(picked.height, ROW_LIMIT):
            out["rows_withheld"] = f"at most {ROW_LIMIT} distinct rows of one file's content are ever shown"
        if answer.total is not None:
            out["total"] = tidy(answer.total.head(ROW_LIMIT).to_dicts())
        warned = []
        for name, reference in tables.items():
            if RESULT_ID.fullmatch(str(reference)):
                note = self.note(reference)
                warned += [f"{name}: {line}" for line in self._warning(note["source"], note["workbook"], note.get("check"))]
        if warned:
            out["check"] = warned
        return out


_OBJECT, _TEXT, _NUMBER, _WHOLE = (dict,), (str,), (int, float), (int,)
_CLEAN_TYPES = {"sheet": _TEXT, "header_rows": (int, list), "cells": _TEXT, "separator": _TEXT, "columns": _OBJECT,
                "units": _OBJECT, "constants": _OBJECT, "aliases": _OBJECT, "decimal": (str, dict),
                "dates": (str, list, dict), "time_zone": _TEXT, "unreadable": _TEXT, "without_hour": _TEXT,
                "stop_row": (int,)}
_ASK_TYPES = {"compute_missing_rates": (bool,), "level": _NUMBER, "target_api": _NUMBER, "crude_api": _NUMBER,
              "diluent_api": _NUMBER, "balance_tolerance": _NUMBER,
              "min_days": _WHOLE, "max_days": _WHOLE, "maximum_test_age_days": _WHOLE, "quantity": _TEXT,
              "volume_method": _TEXT, "months": (int, list, tuple),
              "relative_errors": _OBJECT, "show_wells": (list,)}
_SAID = {dict: "an object", str: "text", int: "a whole number", float: "a number", bool: "true or false",
         list: "a list", tuple: "a list", type(None): "null"}


def _check_types(options, types, prefix):
    """Refuse an option of the wrong kind by its name and the kind it takes."""
    for name, value in options.items():
        wanted = types.get(name)
        if value is None or wanted is None:
            continue
        if not isinstance(value, wanted) or isinstance(value, bool) and bool not in wanted:
            said = "a number" if wanted == _NUMBER else " or ".join(dict.fromkeys(_SAID[kind] for kind in wanted))
            refuse("invalid_request", f"{prefix}{name} must be {said}, not {_SAID.get(type(value), 'that')}")
    if any(type(well) is not str for well in options.get("show_wells") or ()):
        refuse("invalid_request", f"{prefix}show_wells must be a list of well names as text")


# The column that carries the value each question asks for; every row of suspect_tests is an answer.
_VALUE = {"rate_changes": "change_stb_day", "forecast": "oil_stb",
          "diluent_need": "needed_stb_day", "suspect_tests": None}


def _answered(question, answer, records):
    """How many rows give the value: plainly, with a warning (a status or a note that qualifies it) or
    not at all."""
    column = _VALUE.get(question, "")
    if column == "":  # rates_now: the column is named after the quantity asked
        column = _spec(answer.used.get("quantity", "oil"))[0]
    found = {"ok": 0, "with_a_warning": 0, "no_value": 0}
    for row in records:
        if column is not None and row.get(column) is None:
            found["no_value"] += 1
        elif row["status"] == "ok" and not _tally([row])["ok with a warning (see notes)"]:
            found["ok"] += 1
        else:
            found["with_a_warning"] += 1
    return found


def _sheet_of(source, label):
    return "" if label is None else str(source or "").removeprefix(f"{label}#")


def _with_rows(rows, frame):
    """A per-test answer with the row of the input table that each of its tests came from."""
    found = {}
    keys = frame.select("well", pl.col("date").cast(pl.Date), "source_row",
                        pl.col("source") if "source" in frame.columns else pl.lit(None, pl.String).alias("source"))
    for well, day, number, source in keys.iter_rows():
        found.setdefault((well, day), []).append((number, source))
    matched = [found.get((row["well"], row["date"]), []) for row in rows.select("well", "date").to_dicts()]
    taken = [(m.pop(0) if len(m) > 1 else m[0]) if m else (None, None) for m in matched]
    return rows.with_columns(pl.Series("source", [s for _, s in taken], pl.String),
                             pl.Series("source_row", [n for n, _ in taken], pl.Int64))


def _plain(data):
    """``data`` with every column that is not a number, date or true/false as text."""
    changed = []
    for name, kind in data.schema.items():
        if kind.is_numeric() or kind.is_temporal() and kind != pl.Duration or kind in (pl.Boolean, pl.String, pl.Null):
            continue
        if kind in (pl.Categorical, pl.Enum):
            changed.append(data[name].cast(pl.String))
        else:  # nested, binary and duration values have no other text form that a CSV takes
            changed.append(pl.Series(name, [None if v is None else str(v) for v in data[name].to_list()], pl.String))
    return data.with_columns(changed)


def _write_csv(frame, path):
    """A CSV beside the Parquet file, for a spreadsheet: a text that could run as a formula is quoted."""
    if frame.select(pl.len()).collect().item() > CSV_ROWS:
        return
    data = _plain(frame.collect())

    def safe(name):
        value = literal(name)
        typed = value.str.starts_with("\u2063")
        bare = value.str.strip_prefix("\u2063")
        number = typed & bare.cast(pl.Float64, strict=False).is_not_null()
        return pl.when(bare.str.contains(r"^[=+\-@\t\r]") & number.not_()).then(pl.lit("'") + bare).otherwise(bare)

    data = data.with_columns([safe(n).alias(n) for n, t in data.schema.items() if t == pl.String])
    header = {n: "'" + n for n in data.columns if n.startswith(("=", "+", "-", "@"))}
    data = data.rename(header)
    with open(path, "xb") as handle:
        data.write_csv(handle)
