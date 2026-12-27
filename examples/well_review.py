"""From a table of well tests and a table of monthly volumes to a review of each well.

Data review, current rate, causes of the last change and a forecast. Every well,
number and pump here is synthetic. The diluent entry is left unrecorded on two wells on purpose.
Needs the tables extra, from a copy of this repository: pip install ".[tables]"
"""
import random
from datetime import date, timedelta
from math import exp

import polars as pl

from wellkit import field

TODAY = date(2025, 12, 31)
WELLS = [f"W-{i:02d}" for i in range(16)]


def tables():
    """Three tables as a field keeps them: tests, monthly volumes and pumps run in."""
    rng = random.Random(11)
    tests, months, pumps = [], [], []
    for number, well in enumerate(WELLS):
        constant, speed = 2.0 + 0.25 * (number % 3), 110.0 + 5 * (number % 4)
        rate, cut = rng.uniform(90, 150), rng.uniform(0.05, 0.3)
        pumps.append(dict(well=well, installed_on=date(2022, 1, 1),
                          displacement_bbl_day_per_rpm=constant))
        day = date(2024, 1, 3) + timedelta(number)
        while day <= TODAY - timedelta(10):
            if rng.random() < 0.15:
                speed = max(60.0, speed + rng.choice((-20, 20)))
            oil = rate * speed / 120 * exp(rng.gauss(0, 0.04))
            water = oil * cut / (1 - cut) * exp(rng.gauss(0, 0.08))
            diluent = 0.35 * oil * exp(rng.gauss(0, 0.03))
            tests.append(dict(
                well=well, date=day, oil_rate_stb_day=round(oil, 1),
                water_rate_stb_day=round(water, 1), diluent_rate_stb_day=round(diluent, 1),
                liquid_without_diluent_stb_day=round(oil + water, 1),
                liquid_with_diluent_stb_day=round(oil + water + diluent, 1),
                diluent_injection=None if number in (3, 4) else "above_pump",
                speed_rpm=speed, intake_pressure_psi=float(round(620 - 2.6 * speed + rng.gauss(0, 8))),
                pressure_basis="gauge",
                volumetric_efficiency=round((oil + water) / (constant * speed), 3)))
            rate *= exp(-0.012)
            day += timedelta(rng.randint(12, 45))
        volume = rng.uniform(5000, 9000)
        for k in range(48):
            volume *= exp(-0.015 + rng.gauss(0, 0.05))
            months.append(dict(well=well, month=date(2022 + k // 12, k % 12 + 1, 1),
                               oil_stb=0.0 if rng.random() < 0.03 else float(round(volume))))
    return pl.DataFrame(tests), pl.DataFrame(months), pl.DataFrame(pumps)


tests, monthly, pumps = tables()

print(field.suspect_tests(tests, pumps=pumps), end="\n\n")
print(field.rates_now(tests, as_of=TODAY), end="\n\n")
print(field.rate_changes(tests, as_of=TODAY, pumps=pumps, min_days=60, max_days=365,
                         maximum_test_age_days=120), end="\n\n")
print(field.forecast(monthly, as_of=TODAY))
