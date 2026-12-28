"""The six field questions on the invented workbook. Guide: docs/field-questions.md."""

# --- The tables ---
from datetime import date
from pathlib import Path

import polars as pl

from wellkit import field, tables

WORKBOOK = Path(__file__).with_name("field.xlsx")
TODAY = date(2025, 1, 10)
pl.Config.set_float_precision(1)  # print one decimal

tests = tables.clean(
    tables.read_raw(WORKBOOK, sheet="Tests", header_rows=3), "tests",
    columns={"Gross (BPD)": "liquid_with_diluent_stb_day"},
    constants={"water_cut_basis": "with_diluent", "diluent_injection": "below_pump"}).rows
months = tables.clean(tables.read_raw(WORKBOOK, sheet="Months"), "monthly").rows
jobs = tables.clean(tables.read_raw(WORKBOOK, sheet="Jobs"), "jobs").rows

# --- suspect_tests ---
check = field.suspect_tests(tests, compute_missing_rates=True)
print(check.rows.filter(pl.col("status") != "ok").select("well", "date", "status").head(3))

# --- rates_now ---
now = field.rates_now(tests, as_of=TODAY, compute_missing_rates=True)
print(now.rows.select("well", "status", "oil_rate_stb_day", "low_oil_rate_stb_day", "high_oil_rate_stb_day").head(7))

# --- rate_changes ---
lost = field.rate_changes(tests, as_of=TODAY, monthly=months, compute_missing_rates=True)
print(lost.rows.select("well", "status", "change_stb_day", "error_stb_day", "main_cause").head(5))

# --- forecast ---
print(field.forecast(months, as_of=TODAY, months=6))

# --- diluent_need ---
print(field.diluent_need(tests, as_of=TODAY, target_api=16, crude_api=8.5, diluent_api=47,
                         compute_missing_rates=True))

# --- job_outcomes ---
events = pl.DataFrame(schema={"well": pl.String, "date": pl.Date, "kind": pl.String})  # nothing else changed
after = field.job_outcomes(jobs, as_of=TODAY, review_days=120, monthly=months, events=events)
print(after.rows.select("well", "job_date", "status", "baseline_oil_rate_stb_day", "gain_oil_rate_stb_day"))
print(after.rows.select("measured_days", "measured_gain_oil_bbl", "other_events"))
