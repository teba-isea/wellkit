# Spreadsheets into standard tables: `wellkit.tables`

**Experimental, in the next release.** [What that means and how to install it](../status.md).

Read a workbook or a data export and get one of seven standard tables, with every row accounted for and every changed cell logged. Contract: [tables](../../specs/tables.md). Example: [examples/clean_workbook.py](../../examples/clean_workbook.py). Python only: `wellkit.call` answers these names with `table_function`.

It needs the optional extra `tables`: Polars and python-calamine. Importing `wellkit.tables` works without it; the first call raises `optional_backend_missing`.

## Six functions

```python
read_raw(path, *, sheet=None, header_rows=1, cells=None, separator=None) -> pl.LazyFrame
match_columns(raw, table, *, columns=None, units=None) -> pl.DataFrame
clean(raw, table, *, columns=None, units=None, constants=None, decimal=None, dates=None,
      time_zone=None, aliases=None, unreadable="set_aside", into=None, without_hour="refuse",
      stop_row=None) -> Cleaned
match_wells(names, known) -> pl.DataFrame
join_nearest(rows, readings, columns, *, within, direction="nearest") -> pl.DataFrame
regular_steps(rows, *, every, through=None) -> pl.DataFrame
```

A pandas DataFrame is accepted wherever a table is. Name its index or call `reset_index()` first; text columns need pyarrow. Results are always Polars: call `.to_pandas()` if you want pandas.

## The usual order

With the invented workbook [field.xlsx](../../examples/field.xlsx), as in [Getting started](../getting-started.md):

```python
from wellkit import tables

raw = tables.read_raw("field.xlsx", sheet="Tests", header_rows=3)
print(tables.match_columns(raw, "tests"))
tests = tables.clean(raw, "tests", columns={"Gross (BPD)": "liquid_with_diluent_stb_day"},
                     constants={"water_cut_basis": "with_diluent", "diluent_injection": "below_pump"})
print(tests)
tests.rows         # the standard table
tests.set_aside    # every other row, cells as read, with the reason
tests.changes      # what was changed, where, from what, by which rule
```

### Reading

- `header_rows` is the row number of the header, or a pair such as `(6, 7)` for a double header, whose names read `CABEZAL / RPM`. Rows above are titles.
- `cells="B:N"` picks one of several tables placed side by side.
- A blank header over a filled column is named `[F]`; a repeated header is `MARCA [F]`.
- In a double header, a blank group cell right of a group that is not merged reads `AGUA? / BNPD` and is a doubt: settle it with `columns=`.
- A CSV is separated by commas and a `.tsv` file by tabs; say `separator=";"` for others. A header that holds a `;` or a tab outside quotes is refused until `separator` is given, since either reading is possible.
- A file name is taken literally: `[`, `]`, `*`, `?`, `{` and `}` are not patterns. So is a column name: a header `*` or `^w.*$` is that one column.
- One sheet per well: one call per sheet, with `constants={"well": ...}`.
- A CSV must be UTF-8. Quoting that is not well formed (`6" pipe` outside quotes) is refused, because the reader underneath would join cells without saying so.
- A cell that Excel holds as a number, date or true/false starts with an invisible `U+2063`, so the number 1.234 is never read as the text `1.234`. Strip it if you compare raw cells yourself.

**Limits of the reader.** An Excel error (`#REF!`) and a formula that was never calculated arrive blank and cannot be told from an empty cell. Hidden rows and sheets are read like any other. A merged data cell has its value in the first row only. Excel files are read whole (at most 1,048,576 rows).

### Headers

Matching removes case, accents, punctuation and the unit, then looks for an exact synonym in English or Spanish. There is no fuzzy match. The [accepted headers](#accepted-headers) are listed below. Settle doubts with `columns={header: column or None}` and `units={header: unit}`.

| status | meaning |
|---|---|
| `ok` | will be read into `column` |
| `not_used` | no standard column has this name; the column is left out, and `print(cleaned)` lists it |
| `ambiguous` | it may be two columns (`Bruta (BPD)`: with or without diluent), two headers give one, a group title that may change the meaning (`ACUMULADO`, `ANTERIOR`; neutral ones such as `PRODUCCION` or `TEST DATA` are read) or a remark in brackets |
| `unit_missing` | a number column without a unit |
| `unit_wrong` | the written unit is unknown or is not a unit of the column |

Units: `bpd`, `bbl/d`, `stb/d`, `bls/d`, `m3/d`; `bbl`, `stb`, `bls`, `mbbl`, `m3`; `%`, `percent`, `percent_above_one`, `fraction`; `psi`, `lpc` (basis not stated), `psig`, `lpcm`, `psia`, `lpca`; `rpm`, `ft`, `pies`, `m`, `days`, `dias`, `api`, `mscf/d`, `mpcpd`, `scf/stb`, `pcn/bn`, `pcn/bbl`, `bbl/d/rpm`, `bpd/rpm`, `bn` (stock-tank barrels).

Excel stores a cell shown as 37 % as 0.37, so `%` (written in the header or given in `units=`) is checked against the cells without their own `%` sign:

- all above 0 and at most 1: refused (`unit_contradicted`). Say `units={header: "fraction"}`, or `units={header: "percent"}` if they really are below 1 %.
- some at most 1 and some above 1: refused (`mixed_percent`), with the number of each and up to three row numbers. There are two readings, and the library does not choose. If the small cells are fractions (0.37 is 37 %), say `units={header: "percent_above_one"}` (only for quantities that cannot exceed 1, so not `volumetric_efficiency`): plain cells above 1 are divided by 100, the others are kept as fractions (a plain 1 is 100 %), each divided cell is logged and both counts are printed. Or correct them in a copy of the file, or leave the column out with `columns={header: None}`. If every cell is a percentage (0.37 is 0.37 %), say `"percent"`.

`units={header: "percent"}` is your statement that every cell is a percentage; `"%"` only names the unit and is checked. `percent` written in a header counts as `%`. A cell written with `%` is always a percentage.

### Numbers and dates

The decimal sign and the day/month order are proved from each column: one `12,5` shows the comma, one `25/03/2025` shows day/month. If nothing proves it and a cell could be read two ways, the file is refused: say `decimal=","` or `"."`, `dates="dmy"` or `"mdy"` (both also take a dict by header). Add `"excel_serial"` for dates left as serial numbers, `"20yy"` for two-digit years: `dates=("dmy", "20yy")`. Clock times without an offset need `time_zone="America/Caracas"`. Spanish and English month names and `a. m.`, `p. m.` are read.

A date without a clock is never read as midnight, and Excel hands a midnight date cell over as a plain date, so a `time` column needs a clock in every cell. If the hour is in its own column, say `columns={"Hora": "time_of_day"}`: it is joined to the date, and 00:00 is valid there. If the sheet has no hour, you may state one with `constants={"time_of_day": "12:00"}`; those rows list `time` in `computed`. Otherwise the file is refused once (`time_of_day_required`); `without_hour="set_aside"` sets the rows without a clock aside instead. A typed date and time in the hour column that names another day is `two_clocks`.

`monthly` takes one row per well and month: different dates in one month refuse the file (`several_dates_in_month`); sum or choose the days first.

### Rows to check: where the table may end

The library does not guess where a second table starts, and refuses nothing for it: a bad row is set aside and the good rows around it stay. It warns instead. Whenever a row that is not blank could not be read, and accepted rows follow it, or accepted rows follow a blank gap, the result says so, for example:

```
CHECK row 4 could not be read (Equipo | Vigencia | 2025); 1 accepted row(s) follow it: check that they belong to the same table
```

Repeated rows and conflicting rows are not listed, nor is a total with nothing accepted after it. Total rows with accepted rows after them stay out of the data and are warned of in one line of their own, those that are more than a total label and figures first, since a heading such as `Total (kWh)` reads as a total. Everything else is listed, whether or not it looks like a date or a number, so an ordinary sheet with a few bad rows carries the warning too. `check` holds every place (`source, source_row, kind, text, accepted_after`), `counts["check"]` how many and the first three (`total`, `first`; `total_rows`, `total_first` for total rows), and the printed result shows them. If the rows from one on are not the same table, say `stop_row=12`: that row and those after it are set aside as `after_stop_row`, take part in no check (dates, conflicts, decimals) and the choice is a line of the log.

**An unheaded second table glued to the first cannot be detected.** With no blank line and no row that fails to read, its rows look like rows of the first table. Look at the counts and the dates.

### What sets a row aside

The reason is `column:code`, or one of the codes about the whole row.

| reason | row |
|---|---|
| `missing` | a required cell is blank or holds a placeholder (`-`, `S/D`, `N/D`, `N/A`, `x`...; in a yes/no column `x` is not missing and is set aside as `not_a_choice`). Zero stays zero |
| `not_a_number`, `not_a_date`, `not_a_choice`, `not_text` | the cell cannot be read: `1450/1210` and `6.5/8` are never split or evaluated |
| `two_digit_year`, `no_time_of_day`, `two_clocks`, `does_not_exist`, `happens_twice` | the date or clock time cannot be placed |
| `below_lowest`, `above_highest`, `outside_1900_2100` | an impossible value |
| `pressure_basis:contradicts_header`, `pressure_basis:missing` | gauge or absolute cannot be settled for this row |
| `total_row` | a total or subtotal |
| `after_stop_row` | on or after the `stop_row` given |
| `blank_row` | no standard column has anything |
| `no_values` | the well and date are there, every value is blank or not reported. A stated constant counts as a value, a label such as a basis does not, and a row of `pumps`, `jobs` or `events` is never set aside for this |
| `repeated_row` | same well and date and same values as an earlier row, which stays |
| `repeated_row_other_columns_differ: 'Arena'` | the standard values repeat an earlier row, which stays, but a column that is not read differs |
| `conflicting_rows` | same well and date, different values: all of them; the library does not choose |

`unreadable="blank"` keeps a row whose unreadable cell is optional, blanks it and logs it.

Excel may have turned `03/02` typed under another locale into 2 March before the file reached you; a date cell is taken as it is. Look for a column whose date cells all have a day of 12 or less while its text dates do not.

An alias that matches no name is listed when you print the result. Not covered: a yes/no verdict split into two columns cannot be given to `valid`, and `match_wells` gives `no_match` for a repeat suffix such as `X-30(2)`.

A total written as an ordinary number in the well column, with a date, cannot be recognised. A scale mixed inside one column (some torques in thousands) is not detected either.

### The log

`changes` has `source, source_row, header, column, old, new, rule, cells`. A rule that is the same for a whole column (unit factor, decimal comma, date order, one alias, a constant) is one line with a blank `source_row` and the number of cells. Changes to a single cell (a placeholder, `%`, a thousands separator, a space inside a number, a blanked cell) have one line each. Applying the log to the raw cells gives `rows` exactly.

### Large files

`into="clean/"` writes `rows`, `set_aside` and `changes` as Parquet into a new folder and returns lazy tables. An existing folder is never replaced; a failed or interrupted call leaves nothing behind. A process that is killed leaves `clean.partial`, which you can delete. CSV and Parquet stream: see [evaluation/large_table.py](../../evaluation/large_table.py) for the measurement of 10 million rows. Sorting, filtering, grouping, resampling and writing CSV are Polars' own: use them on the result.

## Well names

`match_wells(names, known)` proposes pairs whose letter and number runs agree without case, separators or leading zeros (`X5`, `X-05`), and marks names that could be two wells as `conflict`. Nothing is renamed until you pass `aliases={written: well}` to `clean`.

## Readings beside rows

`join_nearest(rows, readings, ["speed_rpm"], within=timedelta(days=2))` fills only blank cells, from the nearest reading of the same well that has that value. A date in `rows` is compared as 12:00 UTC of that day. `direction` can be `"backward"` or `"forward"`. Filled cells are named in `computed`; `speed_rpm_read_at` says when the value was read and `speed_rpm_not_joined` why a blank stayed blank: `none_within`, `equally_near_differ`, `pressure_basis_differs`, `pressure_basis_unknown`. A pressure is never put into a row whose other pressures have another or an unstated basis.

`regular_steps(rows, every="1d")` adds the missing instants of each well with blank values and `gap=True`. A row that is not on the grid is refused.

## Standard tables

**Bold** is required. A blank cell means not reported. Every table may also carry `source`, `source_row` and `computed`. All pressures of a row share one basis.

| table | columns |
|---|---|
| `tests`, one row per well and test date | **`well`**, **`date`**, `oil_rate_stb_day`, `water_rate_stb_day`, `diluent_rate_stb_day`, `liquid_without_diluent_stb_day`, `liquid_with_diluent_stb_day`, `water_cut` (fraction), `speed_rpm`, `displacement_bbl_day_per_rpm`, `intake_pressure_psi`, `pressure_basis` (`gauge`, `absolute`), `water_cut_basis` (`without_diluent`, `with_diluent`), `diluent_injection` (`below_pump`, `above_pump`), `uptime_fraction`, `gas_rate_mscf_day`, `gor_scf_stb`, `volumetric_efficiency`, `pump_discharge_pressure_psi`, `reservoir_pressure_psi`, `casing_pressure_psi`, `wellhead_pressure_psi`, `valid` |
| `monthly`, per well and month | **`well`**, **`month`** (first day), `oil_stb`, `water_stb`, `producing_days`, `complete` (blank is complete) |
| `readings`, per well and instant | **`well`**, **`time`** (UTC), `speed_rpm`, `intake_pressure_psi`, `pressure_basis`, `fluid_level_md_ft` |
| `pumps`, per pump run in | **`well`**, **`installed_on`**, `displacement_bbl_day_per_rpm` |
| `wells`, per well | **`well`**, `crude_api`, `diluent_api` |
| `jobs`, per well and job | **`well`**, **`job_date`**, `job_end_date` |
| `events`, per dated change | **`well`**, **`date`**, **`kind`**, `end_date` |

## Accepted headers

Every column also accepts its own name. A header that is listed for two columns of one table is a doubt that you settle with `columns=`.

| table | column | headers |
| --- | --- | --- |
| `tests` | `well` | pozo, pozos, nombre del pozo, well, well name |
| `tests` | `date` | fecha, fecha de prueba, date, test date |
| `tests` | `oil_rate_stb_day` | bopd, bnpd, neta, petroleo, crudo, oil, net oil, oil rate |
| `tests` | `water_rate_stb_day` | bwpd, bapd, agua, water, water rate |
| `tests` | `diluent_rate_stb_day` | diluente, diluent, nafta, diluent rate |
| `tests` | `liquid_without_diluent_stb_day` | bfpd, bbpd, bruta, liquido, liquid, gross |
| `tests` | `liquid_with_diluent_stb_day` | bfpd, bbpd, bruta, liquido, liquid, gross |
| `tests` | `water_cut` | ays, corte de agua, water cut, wc, bsw, bs w |
| `tests` | `speed_rpm` | rpm, velocidad, speed, vel |
| `tests` | `displacement_bbl_day_per_rpm` | desplazamiento, displacement |
| `tests` | `intake_pressure_psi` | pip, presion de entrada, intake pressure, intake |
| `tests` | `gas_rate_mscf_day` | gas, gas rate |
| `tests` | `gor_scf_stb` | rgp, gor |
| `tests` | `volumetric_efficiency` | eficiencia volumetrica, volumetric efficiency |
| `tests` | `pump_discharge_pressure_psi` | pdp, presion de descarga, discharge pressure |
| `tests` | `reservoir_pressure_psi` | presion de yacimiento, reservoir pressure |
| `tests` | `casing_pressure_psi` | chp, presion de casing, casing pressure |
| `tests` | `wellhead_pressure_psi` | thp, whp, presion de cabezal, wellhead pressure |
| `tests` | `valid` | valida, valid, aceptada |
| `monthly` | `well` | pozo, pozos, nombre del pozo, well, well name |
| `monthly` | `month` | mes, fecha, month, date |
| `monthly` | `oil_stb` | petroleo, crudo, neta, oil, np mensual |
| `monthly` | `water_stb` | agua, water |
| `monthly` | `producing_days` | dias, dias producidos, dias prod, days on |
| `readings` | `well` | pozo, pozos, nombre del pozo, well, well name |
| `readings` | `time` | fecha, fecha hora, timestamp, time |
| `readings` | `speed_rpm` | rpm, velocidad, speed, vel |
| `readings` | `intake_pressure_psi` | pip, presion de entrada, intake pressure, intake |
| `readings` | `fluid_level_md_ft` | nivel, nivel de fluido, fluid level, nf |
| `pumps` | `well` | pozo, pozos, nombre del pozo, well, well name |
| `pumps` | `installed_on` | fecha de instalacion, instalacion, installed, run date |
| `pumps` | `displacement_bbl_day_per_rpm` | desplazamiento, displacement |
| `jobs` | `well` | pozo, pozos, nombre del pozo, well, well name |
| `jobs` | `job_date` | fecha del trabajo, fecha trabajo, job date |
| `jobs` | `job_end_date` | fin del trabajo, job end date |
| `events` | `well` | pozo, pozos, nombre del pozo, well, well name |
| `events` | `date` | fecha, date |
| `events` | `kind` | tipo, evento, kind, event |
| `events` | `end_date` | fecha fin, end date |
| `wells` | `well` | pozo, pozos, nombre del pozo, well, well name |
| `wells` | `crude_api` | api, api crudo, crude api |
| `wells` | `diluent_api` | api diluente, diluent api |

## Refusals

| code | cause |
|---|---|
| `file_not_settled` | one message names every doubt and the argument that settles it |
| `invalid_file`, `file_not_found`, `sheet_not_found` | the file cannot be read as it is |
| `invalid_options`, `unknown_header`, `unknown_table` | a wrong argument; an option is never silently ignored |
| `output_exists` | the `into` folder, or its `.partial` folder, is already there |
| `invalid_table`, `index_not_a_column`, `missing_columns`, `column_type`, `column_exists`, `missing_value`, `off_grid`, `conflicting_rows` | the table given cannot be used |
| `optional_backend_missing` | install the extra |
