# tables

## Status and scope

**Experimental** (see [API stability](../docs/stability.md#experimental)): not validated against measurements.

Implemented in `wellkit.tables` behind the optional extra `wellkit[tables]`. It turns a spreadsheet or a data export into one of the standard tables `tests`, `monthly`, `readings`, `pumps`, `wells`, `jobs` and `events`, without computing any petroleum quantity. It never writes the source file and never invents a value.

## Inputs

A file (xlsx, xlsm, xls, xlsb, ods, csv, tsv, txt or parquet) or a Polars or pandas table of cells. The standard columns, their units, their limits and the accepted header synonyms are data in one module of the package, listed in [the reference](../docs/python-api/tables.md#standard-tables). Text is UTF-8. A CSV follows the quoting of RFC 4180; other quoting is refused.

## Rules

- Headers match by exact synonym after removing case, accents, punctuation and a trailing unit. No approximate match.
- A cell that a spreadsheet holds as a number, date or boolean stays distinct from text, so that a number is never read with a thousands separator.
- The decimal sign and the day/month order come from the column itself or from an argument. An argument that the column contradicts is refused.
- A unit or a pressure basis is never assumed. A column in percent with any value above zero and at most one is refused until the caller says what those values are; for a column that mixes them with larger values the caller may state that only values above one are percentages. A date without a clock is never read as midnight: the hour comes from its own column or from the caller, and a stated hour is marked as computed. A monthly table takes one date per well and month.
- Spaces at the ends of a cell and repeated spaces in a well name are removed. Placeholders for missing become blank. Zero stays zero. No other value of a text changes without an alias given by the caller.
- Rows with one key (well, plus date, month, time or installation date) and equal values keep the first. With different values none is kept. A repeat whose unread columns differ says which. A row with no value is set aside, except a pump run.
- A row that is not blank and could not be read (any reason but a repeat, a conflict or `stop_row`), and the first row after a blank gap, are listed when accepted rows follow them; total rows are warned of together, apart from the rest, and stay out of the data. The rule uses no words and excuses no date or number. Rows from `stop_row` on are set aside and take part in no check. A second table with no heading of its own, glued to the first, cannot be detected.
- Every input row is accepted or set aside with a reason, and the two counts add up to the rows read. A row set aside keeps its cells as read.
- Every change to a cell of an accepted row is in the log, as one line per cell or as one line per column rule. Applying the log to the raw cells gives the accepted rows exactly.
- The same input gives the same output.
- A join fills only blank cells, never beyond the stated time distance. Two readings equally near with different values leave the cell blank. A time step function marks added rows and refuses a row off the grid.

## Conversions

| from | to | factor | source |
|---|---|---|---|
| `m3`, `m3/d` | `bbl`, `bbl/d` | 6.289810770432105 | exact from 1 barrel = 0.158987294928 `m3` (NIST SP 811, appendix B) |
| `m` | `ft` | 1/0.3048 | exact, international foot (NIST SP 811, appendix B) |
| percent | fraction | divided by 100 | definition |
| `mbbl` | `bbl` | 1000 | definition |

A spreadsheet serial number counts days from 1899-12-30, the 1900 date system of ECMA-376; serials are read only when the caller says so. The 1904 system is not read from serial text. Time zones are those of the IANA database.

## Outputs

`Cleaned(rows, set_aside, changes, columns, counts)`. Text, 64-bit float, boolean and date columns; `time` is in UTC. `source_row` is the row number seen in the file. With `into`, three Parquet files in a new folder, written beside it and renamed at the end.

## Rejections

`file_not_settled` names every doubt of the file at once: `ambiguous`, `unit_missing`, `unit_wrong`, `unit_contradicted`, `mixed_percent`, `missing_column`, `constant_conflicts`, `pressure_basis_unknown`, `pressure_basis_conflict`, `ambiguous_decimal`, `mixed_decimals`, `decimal_contradicted`, `ambiguous_date_order`, `mixed_date_order`, `date_order_contradicted`, `time_zone_required`, `time_of_day_required`, `several_dates_in_month`. The other codes are `invalid_file`, `file_not_found`, `sheet_not_found`, `invalid_options`, `unknown_header`, `unknown_table`, `invalid_table`, `index_not_a_column`, `missing_columns`, `missing_value`, `column_type`, `column_exists`, `conflicting_rows`, `off_grid`, `output_exists` and `optional_backend_missing`.

## Cases and acceptance

The cases are invented and live in [the cleaning tests](../tests/test_tables_clean.py) and [the join tests](../tests/test_tables_join.py). A replay of the log written apart from the parser must give the accepted rows exactly. The [large table measurement](../evaluation/large_table.py) cleans ten million generated rows in a new process and compares the counts with those of the generator, with a limit of 2.0 GB of memory.

## Sources and decisions

- NIST Special Publication 811, Guide for the Use of the International System of Units, appendix B.
- ECMA-376, Office Open XML, date systems of SpreadsheetML.
- RFC 4180, Common Format and MIME Type for CSV Files.
- Decisions of this contract, not taken from a source: exact matching only; no default unit, basis, decimal sign or date order or hour; contradicting rows are all set aside.
