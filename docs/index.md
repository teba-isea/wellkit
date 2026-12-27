# Wellkit

From a field workbook to what each well makes today and who lost oil.

The table functions used here are **experimental**: not validated against measurements ([which ones](stability.md#experimental)).

`wellkit[tables]` is **not on PyPI yet**: the released 0.9.0 has no `tables` or `field`, which are experimental. Install from a copy of this repository:

```sh
git clone https://github.com/teba-isea/wellkit
cd wellkit
pip install ".[tables]"
```

```python
from datetime import date
from wellkit import field, tables

raw = tables.read_raw("field.xlsx", sheet="Pruebas", header_rows=3)
print(tables.match_columns(raw, "tests"))  # how each header was understood; doubts are listed, never guessed
tests = tables.clean(raw, "tests", columns={"Bruta (BPD)": "liquid_with_diluent_stb_day"},
                     constants={"water_cut_basis": "with_diluent", "diluent_injection": "below_pump"})
print(tests)                               # rows accepted, rows set aside with the reason, cells changed
today = date(2025, 1, 10)
print(field.rates_now(tests.rows, as_of=today, compute_missing_rates=True))     # oil today, 80 % range
print(field.rate_changes(tests.rows, as_of=today, compute_missing_rates=True))  # who lost oil, and why
```

Change the file name, the sheet, the header row, the column you name and the two constants to what your
workbook says. If the library cannot tell what a header, a date or a number means, it stops and names
the argument that settles it.

| Question | Function |
| --- | --- |
| What does each well make today, with a range? | `field.rates_now` |
| Which wells lost oil, and why? | `field.rate_changes` |
| How much oil in 6 and 12 months? | `field.forecast` |
| How much diluent does each well need? | `field.diluent_need` |
| Which tests should I check? | `field.suspect_tests` |

Have a pandas table with these column names? Pass it straight to `field`.

- [Cleaning a workbook](python-api/tables.md) and [the field questions](python-api/field.md)
- [From your workbook to the answers](getting-started.md), step by step
