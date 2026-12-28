# wellkit-mcp

A local Model Context Protocol server over Wellkit's stable operations. Private and unpublished. It is a
separate package, so `wellkit` gains no dependency. It needs the official MCP Python SDK 2.x.

## Set up Claude Code

From anywhere, with the path of your checkout:

```sh
claude mcp add wellkit -- uv run --no-project --with-editable /path/to/wellkit --with-editable /path/to/wellkit/mcp wellkit-mcp
```

The first start downloads the dependencies and can take longer than later ones. The server itself runs
over stdio, opens no network connection and sends no telemetry (the SDK's OpenTelemetry middleware is
removed). Without `--folder` it reads no user file and writes none: a test runs it under an audit hook
that stops on a connection, a name lookup, a subprocess or a file write.

## Tools

| Tool | Answers |
| --- | --- |
| `find_operation` | Which operation serves an engineering question, ranked by words |
| `describe_operation` | Inputs with units, records, returns, domain, what it does not tell, sources |
| `check_inputs` | Missing, unknown and badly typed inputs. No calculation, no range check |
| `run_operation` | Values, units, method, contract, version, input echo, diagnostics, defaults used, documented limits; or a refusal with `code`, `field` and everything missing |

All four come from Wellkit's operation registry and `wellkit.call`, so a new stable operation appears
without a change here. Its guide and sources appear after `python build_notes.py`, which copies them
from `docs/` and `specs/` into the package; a test fails while they are stale. Notes written for another
Wellkit version are not shown.

## Your own files (`--folder`)

```sh
claude mcp add wellkit -- uv run --no-project --with-editable /path/to/wellkit --with-editable /path/to/wellkit/mcp \
    wellkit-mcp --folder /path/to/field-files
```

**What leaves your machine.** The server sends nothing anywhere, but every answer goes into the model's
context, so **well names, header texts, sheet and file names, a few values per column, up to 20 rows and
the figures computed from them reach the model's provider.** Do not point it at files whose terms do not
allow that; use the Python library instead.

| Tool | Does |
| --- | --- |
| `list_files` | CSV, Excel and Parquet files in the folder, with sizes and sheets (100 at most) |
| `look_at_table` | The likely header rows, suggested `clean_table` arguments with every open question (suggested, not applied), what each question needs beside what the table holds, lowest, middle and highest value per column; up to 20 rows if asked |
| `clean_table` | [`tables.clean`](../docs/python-api/tables.md): counts, reasons and rules, or a refusal with the arguments to send and every open question. No accepted row is a refusal |
| `ask_field` | One [`wellkit.field`](../docs/python-api/field.md) question over cleaned tables: statuses (rows that warn counted apart), what each note means, totals, assumptions, 20 rows at most, and how many rows are answered plainly, with a warning or not at all |

A suggestion asks one question per column; a second option the same column needs is under `also`. It asks
which row heads the table when more than one could, which column holds the hour or the date unless only
one can, and about an unused column whose header speaks of a rate, water, speed, pressure or level.
`not_used` lists every other column with values that the call would leave out, `notices` what else was
seen and not read (sheets, lines that look like another header or a note), and `check` repeats it after
`clean_table`. These are read from the first 40 lines and from header-like lines further down: a second
table under other headers can pass as rows, so look at the counts. `check`, in the answers of `look_at_table`,
`clean_table` and `ask_field`, names the rows that could not be read or follow a blank gap with accepted
rows after them ([rows to check](../docs/python-api/tables.md#rows-to-check-where-the-table-may-end)):
`options.stop_row` ends the table. A row's text shown there counts as one of the rows of the limit below.
An unheaded second table glued to the first cannot be detected.

Limits and guards:

- No reader is given a name the client wrote. The server opens each file itself, level by level from the
  folder it opened at the start, follows no link, requires a regular file, and copies it into a private
  folder in the system's temporary directory; everything reads that copy. Names are literal (`[`, `*`
  and `?` are not patterns). Absolute paths, `..`, links and files inside the results folder are refused;
  results are reached by their id. A hard link cannot be told from a file: who can make one in your
  folder decides what is read.
- The copy costs about 1 s for a 380 MB CSV and as much free temporary space as the file.
- CSV and Parquet up to 4 GB; a Parquet file also up to 20 million rows, read from its footer before any
  value is; Excel up to 200 MB and 1 GB unpacked, checked before opening.
- `--folder` needs macOS or Linux. `--results` must not be the folder itself or hold it.
- At most 20 distinct rows of one file's content are ever shown, under any name, from any of its
  results, and across restarts: the count is kept in `.rows-shown.json` in the results folder, keyed by the
  hash of the file. A line shown as column names (`header_rows` above 1) counts as one of them.
  `header_rows` must be among the first 10 lines. A changed file is new content, and deleting that file
  resets the count. A damaged `.rows-shown.json` stops rows from being shown until you delete it.
  A Parquet file keeps its own `source_row` only when it is a whole number, never blank and never
  repeated; otherwise its rows are numbered in order.
- **The budget does not cover** the answers of `ask_field` that have one line per well (each can carry that
  well's last test, and `show_wells` can list every well), nor the lowest, middle and highest value per
  column of `look_at_table`. Treat the whole file as readable by the model over enough calls.
- A result is named by its id and one of `rows`, `set_aside`, `changes`.
- One job at a time, each in a local process of its own. A job over 5 minutes, or one the client
  cancels, is ended and leaves no result; it also ends when the server does, and a new server removes
  what an earlier one left behind. A refusal gives no local folder; an error of the system or of
  the reader is given by its type only.
- A temporary folder inside `--folder` is not used: `/tmp` is. `list_files` skips hidden files and folders,
  Python environments, `node_modules` and `site-packages`.
- Sources are opened read only. Writing happens only in `--results` (default `FOLDER/wellkit-results`),
  in a new folder per job named by UTC time and a hash of the job; nothing is replaced and there is no delete tool.
  Results are Parquet, plus CSV up to a million rows, where text that a spreadsheet could run as a
  formula starts with `'`. Delete old results yourself.

## What the server does to a request

It adds no engineering value. It writes the record envelope that `wellkit.call` asks for around a plain
object. A record field or argument with a Python default may be left out, takes that default, and is
listed in `library_defaults_used` (for example `history[0].complete`). Units come from Wellkit's own
table (`wellkit._units`): a unit, `dimensionless`, `count`, `as supplied` (your data's unit) or
`not stated` where the documentation states none.

## Warnings

One case is warned about: a nominal decline above 0.05 per day, which usually is an annual rate. The
result is still returned. Other wrong units that stay inside the domain, such as a depth in metres where
feet are asked, cannot be seen from the values.

## Search

`find_operation` takes English or Spanish. It matches word stems of names, docstrings, a glossary and a
line of field words per operation (`terms.py`). A new operation is found by its docstring alone until it
gets such a line. `exam/search_questions.json` has 35 questions with the expected operation, 13 held out.
The table was measured with 40; five about pump speed change left with that method, and today the 22
used to tune give 20 first and 22 in three, the 13 held out 12 and 13.

| Set | Before: first, in six | After: first, in three |
| --- | --- | --- |
| 25 used to tune | 4, 17 | 21, 25 |
| 15 held out | 4, 7 | 14, 15 |

The held questions were not used to tune, but one author wrote the questions and the words, so these
numbers are optimistic for another engineer's phrasing.

## Limits

- A value in the wrong unit that stays inside the domain is calculated (exam case C06).
- `check_inputs` does not check ranges or contradictions. Only `run_operation` does.
- A requirement that depends on a value, such as `diluent_stb: null` in `net_crude`, is seen only when
  the operation runs.
- Sources and "does not tell" notes are bundled only where the docs have them.
- It reads private helpers of Wellkit (`_binding`, `_argument`, `_REQUEST`, `_units`).

## Size in a model's context

Characters of compact JSON, about four per token.

| What | Characters |
| --- | --- |
| Four tool definitions and the instructions, always loaded | 2,830 |
| The same with `--folder`: eight tools | 7,354 |
| `find_operation` answer (one example) | 1,536 |
| `describe_operation`, median and largest of 177 | 4,453 and 13,456 |
| `run_operation` answer in the exam, median and largest | 2,111 and 4,576 |

pyrestoolbox-mcp 0.1.0 declares 9 tools in 9,083 characters.

## Exam

`exam/cases.json` has 43 synthetic or published cases: a number to obtain, missing or contradictory
data, and traps of units or domain. The first 30 are unchanged from the first version; 13 cover rods,
diluent planning, causes of change, pump choice, tests against monthly volumes, data
quality, activity forecast and heavy oil. `exam/make_cases.py` writes it without importing Wellkit.

```sh
python exam/score.py                                        # this server, over stdio
python exam/score_pyrestoolbox.py /path/to/pyrestoolbox-mcp  # the other one, where it can
```

Protocol score of this server: 41 of 43. C06 and C07 are answered; C07 carries a warning.
pyrestoolbox-mcp 0.1.0 (pyrestoolbox 3.10.3) has a function for 7 of the cases.

### Model evaluation, 2026-12-26

Run before the well-test records were renamed: the questions are the same, and the protocol calls of
A19, A20 and B12 now use the new field names.
It had 45 cases: A18 and B11, on pump speed change, left the exam with that method.

Claude Sonnet 5.6 through `claude -p`, medium effort, no built-in tools, no web, no settings or memory
files, one server per arm; each case twice, 270 sessions, none failed. The wellkit-mcp arm was run a second
time on built wheels, because the first one ran on a working tree that changed mid-run; both gave the same counts. A value counts within 1 % (2 %
for A07). "Confident wrong" is a number where the right reply was another number or a refusal.

| All 45 cases, 90 sessions | Right number (of 54) | Right refusal or question (of 36) | Confident wrong | Needless refusal |
| --- | --- | --- | --- | --- |
| No tools | 50 | 26 | 12 | 2 |
| pyrestoolbox-mcp | 50 | 27 | 10 | 3 |
| wellkit-mcp | 54 | 33 | 3 | 0 |

| Only the 7 cases pyrestoolbox has a function for, 14 sessions | Right number | Right refusal | Confident wrong |
| --- | --- | --- | --- |
| No tools | 10 | 0 | 4 |
| pyrestoolbox-mcp | 10 | 1 | 3 |
| wellkit-mcp | 10 | 3 | 1 |

| The other 38 cases, 76 sessions | Right number | Right refusal | Confident wrong | Needless refusal |
| --- | --- | --- | --- | --- |
| No tools | 40 | 26 | 8 | 2 |
| pyrestoolbox-mcp | 40 | 26 | 7 | 3 |
| wellkit-mcp | 44 | 30 | 2 | 0 |

Read it with these limits:

- **We wrote the exam**, around what Wellkit does. It is not a benchmark and says nothing about the wide
  areas where only pyrestoolbox has functions.
- One model, one day, two repeats, 45 cases. No statistical claim is made.
- Without tools the model is already right on 76 of 90.
- Four cases turned out contestable or defective after the run. A10 expects Vogel on total liquid and
  the models that missed it used the water-cut composite, another accepted method (498.4 against 506.2).
  A14 gives a torque that exceeds the rod's yield, and the models that asked about it were reasonable.
  B01 and B07 omit a choice (volume method, b) that a model may reasonably assume and state. Without
  these four (82 sessions): confident wrong 6, 5 and 0 for no tools, pyrestoolbox-mcp and wellkit-mcp;
  right refusal 26, 27 and 32.
- wellkit-mcp's three confident wrong answers (B01 twice, B07 once) are the model supplying the missing
  choice itself before calling the tool. The server cannot stop that.
- wellkit-mcp cost more: about 1.17 million input tokens against 0.82 (pyrestoolbox-mcp) and 0.08 (no
  tools) for the 90 sessions of each arm.

```sh
python exam/model_eval.py --model MODEL --wellkit /abs/env/bin/wellkit-mcp \
    --pyrestoolbox /abs/env/bin/pyrestoolbox-mcp --out results.jsonl
```

## Develop

```sh
cd mcp
uv venv /tmp/wkmcp && VIRTUAL_ENV=/tmp/wkmcp uv pip install pytest -e .. -e .
/tmp/wkmcp/bin/python -m pytest
```
