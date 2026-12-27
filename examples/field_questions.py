"""Five questions about an invented field, from tables. All data is invented.

Needs the tables extra, from a copy of this repository: pip install ".[tables]"
"""

import calendar
from datetime import date, timedelta

import polars as pl

from wellkit import field

TODAY = date(2025, 1, 10)
tests, months = [], []
for i in range(12):
    well = f"X-{i + 1:02d}"
    for k in range(14):
        worn = 1 - 0.035 * max(0, k - 7) * (i < 3)  # three pumps wear in the second half
        wobble = 1 + ((5 * i + 3 * k) % 7 - 3) / 100
        tests.append({"well": well, "date": date(2023, 12, 3) + timedelta(days=30 * k + i),
                      "speed_rpm": 150.0 + 5 * (i % 3),
                      "liquid_with_diluent_stb_day": round((500 + 20 * i) * worn * wobble, 1),
                      "water_cut": 0.10 + 0.01 * (i % 5), "water_cut_basis": "with_diluent",
                      "diluent_rate_stb_day": 100.0 + i, "diluent_injection": "below_pump",
                      "displacement_bbl_day_per_rpm": 5.0,
                      "intake_pressure_psi": 330.0 + 8 * i - 2 * k, "pressure_basis": "gauge"})
    for k in range(48):
        year, month = 2021 + k // 12, k % 12 + 1
        rate = (300 + 12 * i) * 0.99**k * (1 + ((7 * i + 3 * k) % 9 - 4) / 40)
        months.append({"well": well, "month": date(year, month, 1),
                       "oil_stb": float(round(rate * calendar.monthrange(year, month)[1]))})
tests, months = pl.DataFrame(tests), pl.DataFrame(months)

given = {"compute_missing_rates": True}  # oil and water are computed from liquid and water cut
print(field.suspect_tests(tests, **given), end="\n\n")
print(field.rates_now(tests, as_of=TODAY, **given), end="\n\n")
print(field.rate_changes(tests, as_of=TODAY, **given), end="\n\n")
print(field.forecast(months, as_of=TODAY), end="\n\n")
print(field.diluent_need(tests, as_of=TODAY, target_api=16, crude_api=8.5, diluent_api=47, **given))
