# wellkit-mcp

Ask [Wellkit](https://github.com/teba-isea/wellkit/blob/main/README.md) about your wells from Claude or another assistant that starts local [Model Context Protocol](https://modelcontextprotocol.io) servers. It reads a workbook of well tests, cleans it and calculates. It is experimental.

**What leaves your computer.** The server opens no network connection and sends no telemetry. But every answer goes to the model, so **well names, header texts, sheet and file names, a few values per column, up to 20 rows of each file and the figures computed from them reach the model's provider.** Do not point it at files whose terms do not allow that: use the [Python library](https://github.com/teba-isea/wellkit/blob/main/docs/getting-started.md) instead.

## Set up

```sh
claude mcp add --scope user wellkit -- uvx wellkit-mcp --folder /path/to/field-files
```

[Ask your questions from Claude](https://github.com/teba-isea/wellkit/blob/main/docs/ask-from-claude.md) has the steps for Claude Desktop, how to install it before it is on PyPI, a first question to try and what to check in an answer.

Without `--folder` the server reads no user file and writes none: a test runs it under an audit hook that stops on a connection, a name lookup, a subprocess or a file write.

## Calculation tools

| Tool | Answers |
| --- | --- |
| `find_operation` | Which operation serves an engineering question, ranked by words |
| `describe_operation` | Inputs with units, records, returns, domain, what it does not tell, sources |
| `check_inputs` | Missing, unknown and badly typed inputs. No calculation, no range check |
| `run_operation` | Values, units, method, contract, version, input echo, diagnostics, defaults used, documented limits; or a refusal with `code`, `field` and everything missing |

All four come from Wellkit's operation registry and `wellkit.call`, so a new operation appears
without a change here. Its guide and sources appear after `python mcp/build_notes.py`, which copies them
from `docs/` and `specs/` into the package; a test fails while they are stale. Notes written for another
Wellkit version are not shown.

`maturity` appears in an answer when the operation is [experimental](https://github.com/teba-isea/wellkit/blob/main/docs/status.md#experimental).

## File tools (`--folder`)

| Tool | Does |
| --- | --- |
| `list_files` | CSV, Excel and Parquet files in the folder, with sizes and sheets (100 at most) |
| `look_at_table` | The likely header rows, suggested `clean_table` arguments with every open question (suggested, not applied), what each question needs beside what the table holds, lowest, middle and highest value per column; up to 20 rows if asked |
| `clean_table` | [`tables.clean`](https://github.com/teba-isea/wellkit/blob/main/docs/python-api/tables.md): counts, reasons and rules, or a refusal with the arguments to send and every open question. No accepted row is a refusal |
| `ask_field` | One [`wellkit.field`](https://github.com/teba-isea/wellkit/blob/main/docs/python-api/field.md) question over cleaned tables: statuses (rows that warn counted apart), what each note means, totals, assumptions, 20 rows at most, and how many rows are answered plainly, with a warning or not at all |

A suggestion asks one question per column; a second option the same column needs is under `also`. It asks
which row heads the table when more than one could, which column holds the hour or the date unless only
one can, and about an unused column whose header speaks of a rate, water, speed, pressure or level.
`not_used` lists every other column with values that the call would leave out, `notices` what else was
seen and not read (sheets, lines that look like another header or a note), and `check` repeats it after
`clean_table`. These are read from the first 40 lines and from header-like lines further down: a second
table under other headers can pass as rows, so look at the counts. `check`, in the answers of `look_at_table`,
`clean_table` and `ask_field`, names the rows that could not be read or follow a blank gap with accepted
rows after them ([rows to check](https://github.com/teba-isea/wellkit/blob/main/docs/python-api/tables.md#rows-to-check-where-the-table-may-end)):
`options.stop_row` ends the table. A row's text shown there counts as one of the rows of the limit below.
An unheaded second table glued to the first cannot be detected.

Limits and guards (on Windows the server opens the file, asks the system for the final path of what it opened, and
reads it only if that is the path that was named):

- No reader is given a name the client wrote. The server opens each file itself, level by level from the
  folder it opened at the start, follows no link, requires a regular file, and copies it into a private
  folder in the system's temporary directory; everything reads that copy. Names are literal (`[`, `*`
  and `?` are not patterns). Absolute paths, `..`, links and files inside the results folder are refused;
  results are reached by their id. A hard link cannot be told from a file: who can make one in your
  folder decides what is read.
- The copy costs about 1 s for a 380 MB CSV and as much free temporary space as the file.
- CSV and Parquet up to 4 GB; a Parquet file also up to 20 million rows, read from its footer before any
  value is; Excel up to 200 MB and 1 GB unpacked, checked before opening.
- `--results` must not be the folder itself or hold it.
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
- A temporary folder inside `--folder` is not used: `/tmp` is, and on Windows the server does not start. `list_files` skips hidden files and folders,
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
gets such a line.

## Limits

- A value in the wrong unit that stays inside the domain is calculated (exam case C06).
- `check_inputs` does not check ranges or contradictions. Only `run_operation` does.
- A requirement that depends on a value, such as `diluent_stb: null` in `net_crude`, is seen only when
  the operation runs.
- Sources and "does not tell" notes are bundled only where the docs have them.
- It reads private helpers of Wellkit (`_binding`, `_argument`, `_REQUEST`, `_units`).

## Evidence

[The exam](https://github.com/teba-isea/wellkit/blob/main/mcp/exam/README.md) has 43 cases with a known answer or a right refusal. The server answers 41 as it should; the other two are traps of units that it cannot see. The same page has the search results and one comparison of a model with and without the server.

## Develop

From the root of the repository:

```sh
uv venv /tmp/wkmcp
uv pip install --python /tmp/wkmcp/bin/python pytest openpyxl -e ".[tables]" -e mcp
cd mcp && /tmp/wkmcp/bin/python -m pytest
```

The package has the version number of the Wellkit it was tested with, needs exactly that one and is released with it.
