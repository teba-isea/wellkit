"""Independent checks of the activity forecast. Run with python -I against an installed wheel.

The oracle steps the two-state chain one month at a time (S' = S(1 - p) + (1 - S)m), searches the
weight by brute force and applies specs/monthly-activity-forecast.md. It uses no Wellkit helper.
"""

import random
from calendar import monthrange
from datetime import date
from math import isclose

from wellkit import decline, production


def month(index):
    return date(2016 + index // 12, index % 12 + 1, 1)


def end(index):
    first = month(index)
    return first.replace(day=monthrange(first.year, first.month)[1])


def synthetic_well(generator, length):
    on, level, rows = True, generator.uniform(50, 500), []
    for index in range(length):
        on = generator.random() > .06 if on else generator.random() < .4
        level *= .98 if generator.random() > .05 else 1.4
        rows.append(level * monthrange(month(index).year, month(index).month)[1] if on or index < 3 else 0.0)
    return [decline.MonthlyVolume(month(index), value) for index, value in enumerate(rows)]


def expected_path(rows, months):
    on = [row.volume_bbl > 0 for row in rows]
    on = on[on.index(True):][-60:]
    pairs = list(zip(on, on[1:]))
    active = sum(before for before, _ in pairs)
    stop = (sum(a and not b for a, b in pairs) + 1.44) / (active + 48)
    restart = (sum(b and not a for a, b in pairs) + .45) / (len(pairs) - active + 3)
    rates = [row.volume_bbl / monthrange(row.month.year, row.month.month)[1] for row in rows if row.volume_bbl > 0]
    share, path = float(on[-1]), []
    for index in range(len(rows), len(rows) + months):
        share = share * (1 - stop) + (1 - share) * restart
        path.append(sum(rates[-3:]) / 3 * share * monthrange(month(index).year, month(index).month)[1])
    return path


def faded(rows, weight):
    """The weight times one minus the stop and restart probabilities, once for each month without production."""
    on = [row.volume_bbl > 0 for row in rows]
    age = on[::-1].index(True)
    on = on[on.index(True):][-60:]
    pairs = list(zip(on, on[1:]))
    active = sum(before for before, _ in pairs)
    stop = (sum(a and not b for a, b in pairs) + 1.44) / (active + 48)
    restart = (sum(b and not a for a, b in pairs) + .45) / (len(pairs) - active + 3)
    for _ in range(age):
        weight *= max(0, 1 - stop - restart)
    return weight if age < 60 else 0


def close(actual, expected, tolerance):
    assert len(actual) == len(expected), (actual, expected)
    for left, right in zip(actual, expected):
        assert isclose(left, right, rel_tol=tolerance, abs_tol=0), (left, right)


def volumes(rows):
    return [row.volume_bbl for row in rows]


def main():
    generator = random.Random(20261226)
    histories = {}
    for number in range(20):
        rows = synthetic_well(generator, generator.randrange(14, 90))
        histories[f"W{number:02}"] = rows
        as_of, months = end(len(rows) - 1), generator.randrange(1, 19)
        curve = production.forecast_monthly_with_fallback(rows, as_of=as_of, months=months,
                                                          method="blended_decline")
        path = expected_path(rows, months)
        for weight in (0, .25, .7, 1):
            result = production.forecast_monthly_with_activity(rows, as_of=as_of, months=months, weight=weight)
            close(volumes(result.activity_path), path, 1e-9)
            applied = faded(rows, weight)
            mixed = [(1 - applied) * c + applied * p for c, p in zip(volumes(curve.forecast), path)]
            close(volumes(result.forecast), mixed, 1e-12 if weight == 0 else 1e-9)
            later = rows + [decline.MonthlyVolume(month(len(rows)), 1e9)]
            assert production.forecast_monthly_with_activity(later, as_of=as_of, months=months,
                                                             weight=weight) == result

    as_of = end(59)
    for months in (6, 12):
        records = production.back_forecast_activity(histories, as_of=as_of, months=months).records
        assert records
        for record in records:
            rows = histories[record.well]
            cut = (record.issued.year - 2016) * 12 + record.issued.month - 1
            assert cut + months <= 59 and record.last_target_month == month(cut + months)
            assert rows[cut].volume_bbl > 0
            close([record.observed_bbl], [sum(volumes(rows[cut + 1:cut + months + 1]))], 1e-9)
            close([record.path_bbl], [sum(expected_path(rows[:cut + 1], months))], 1e-9)
        changed = {well: rows[:60] + [decline.MonthlyVolume(month(index), 7.0) for index in range(60, 95)]
                   for well, rows in histories.items()}
        unchanged = {well: rows[:60] for well, rows in histories.items()}
        assert (production.back_forecast_activity(changed, as_of=as_of, months=months)
                == production.back_forecast_activity(unchanged, as_of=as_of, months=months))

        wells = len({record.well for record in records})
        errors = [sum(abs((1 - step / 20) * r.curve_bbl + step / 20 * r.path_bbl - r.observed_bbl)
                      for r in records) for step in range(21)]
        best = errors.index(min(errors)) / 20
        tuned = production.tune_activity_weight(records, as_of=as_of)
        assert (tuned.months, tuned.wells, tuned.cases) == (months, wells, len(records))
        close([tuned.weight], [(wells * best + 2.5) / (wells + 10)], 1e-9)
    print("monthly activity forecast: all checks passed")


if __name__ == "__main__":
    main()
