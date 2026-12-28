"""From a workbook of well tests to today's oil and the wells that lost it. Guide: docs/getting-started.md."""

# --- Step 1: open the workbook ---
from datetime import date
from pathlib import Path

import polars as pl

from wellkit import field, tables

WORKBOOK = Path(__file__).with_name("field.xlsx")  # beside this script; put the path of yours here
TODAY = date(2025, 1, 10)

raw = tables.read_raw(WORKBOOK, sheet="Tests", header_rows=3)  # the headers are in row 3
print(tables.match_columns(raw, "tests").select("header", "column", "status"))

# --- Step 2: clean it ---
cleaned = tables.clean(
    raw, "tests",
    columns={"Gross (BPD)": "liquid_with_diluent_stb_day"},  # measured at surface, diluent included
    constants={"water_cut_basis": "with_diluent",  # the cut is of that whole stream
               "diluent_injection": "below_pump"})
print(cleaned)
print(cleaned.set_aside.select("source_row", "reason", "Well"))
tests = cleaned.rows

# --- Step 3: which tests should I check? ---
print(field.suspect_tests(tests, compute_missing_rates=True))

# You looked at the field sheets. The last test of X-05 was typed in m3/d: reject it.
# The others are right, so they stay.
typed_wrong = (pl.col("well") == "X-05") & (pl.col("date") == date(2024, 12, 31))
tests = tests.with_columns(valid=~typed_wrong)

# --- Step 4: what does each well make today? ---
print(field.rates_now(tests, as_of=TODAY, compute_missing_rates=True))

# --- Step 5: which wells lost oil, and why? ---
months = tables.clean(tables.read_raw(WORKBOOK, sheet="Months"), "monthly").rows  # oil and days on
print(field.rate_changes(tests, as_of=TODAY, monthly=months, compute_missing_rates=True))
