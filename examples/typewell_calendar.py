"""Project a cohort's calendar-day intensity on a new calendar."""

from datetime import date

from wellkit import typewell

observations = [
    typewell.MonthlyValue(well, date(2024, month, 1), days * rate)
    for well, rate in zip("ABC", (8, 10, 12))
    for month, days in enumerate((31, 29, 31), 1)
]
base = date(2024, 2, 1)
rows = typewell.cohort_volumes(
    observations, typewell.FirstValid(), base_month=base, preserve="daily_rate"
)
result = typewell.forecast_p50(
    rows,
    value_unit="bbl",
    base_month=base,
    min_count=3,
    fit_start=base,
    fit_stop=date(2024, 5, 1),
    as_of=date(2024, 4, 30),
    months=1,
)
for row in result.history:
    print(row.month, row.count, "wells", row.volume_bbl, "bbl")
print("May forecast of the median series:", result.projection[-1].volume_bbl, "bbl")
