"""Independent checks of monthly_volumes_from_daily. Run with python -I against an installed wheel.

The oracle walks every day of every month with calendar.monthrange and applies the rule of
specs/daily-to-monthly.md one day at a time. It uses no Wellkit helper.
"""

import random
from calendar import monthrange
from datetime import date, timedelta
from math import fsum

from wellkit import production


def expected_months(rows, through, absent_day):
    read = {day: value for day, value in rows.items() if day <= through}
    year, month = min(read).year, min(read).month
    while (year, month) <= (through.year, through.month):
        length = monthrange(year, month)[1]
        days = [date(year, month, number) for number in range(1, length + 1)]
        days = [day for day in days if day <= through]
        has_row = any(day in read for day in days)
        reported, nulls, absent, unknown = [], 0, 0, 0
        for day in days:
            if day not in read:
                absent += 1
                if not (absent_day == "closed" and has_row and min(read) < day < max(read)):
                    unknown += 1
            elif read[day] is None:
                nulls += 1
                unknown += 1
            else:
                reported.append(read[day])
        if through < date(year, month, length):
            exclusion = "in_progress"
        elif not has_row:
            exclusion = "no_reports"
        else:
            exclusion = "missing_days" if unknown else None
        yield (date(year, month, 1), len(reported), reported.count(0), nulls, absent,
               fsum(reported), exclusion)
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def synthetic(rng):
    first = date(2023, 1, 1) + timedelta(days=rng.randrange(400))
    share = rng.choice((0.05, 0.5, 0.95, 0.995, 1.0))
    rows = {}
    for offset in range(rng.randrange(1, 500)):
        if not offset or rng.random() < share:
            rows[first + timedelta(days=offset)] = rng.choice(
                (None, 0, 0.1, 12.5, rng.uniform(0, 5000))) if rng.random() < 0.1 else rng.uniform(0, 5000)
    return rows, first + timedelta(days=rng.randrange(550))


def main():
    checked = 0
    for seed in range(2000):
        rng = random.Random(seed)
        rows, through = synthetic(rng)
        pairs = rng.sample(list(rows.items()), len(rows))
        for absent_day in ("unknown", "closed"):
            totals = production.monthly_volumes_from_daily(pairs, through=through,
                                                           absent_day=absent_day)
            actual = [(row.month, row.reported_days, row.zero_days, row.null_days, row.absent_days,
                       row.reported_volume, row.exclusion) for row in totals.months]
            expected = list(expected_months(rows, through, absent_day))
            assert actual == expected, (seed, absent_day)
            assert [(row.month, row.volume_bbl) for row in totals.history] == [
                (row[0], row[5]) for row in expected if row[6] is None], (seed, absent_day)
            assert totals.as_of == max(
                day for day in (through - timedelta(days=back) for back in range(32))
                if day.day == monthrange(day.year, day.month)[1]), (seed, absent_day)
            checked += len(expected)
    print(f"daily to monthly: {checked} months agree with the oracle")


if __name__ == "__main__":
    main()
