"""Check wellkit.forecast_range through the installed public API with synthetic wells.

The rule is repeated here in other code. The coverage is measured on invented wells, once with
independent stops and once with stops that all wells share. No field data is used.
"""

from calendar import monthrange
from datetime import date
from math import sqrt
from random import Random

from wellkit import decline, forecast_range, production

MONTHS, FIRST_YEAR = 6, 2015
SHUTDOWN = range(66, 72)


def month(index):
    return date(FIRST_YEAR + index // 12, index % 12 + 1, 1)


def end(day):
    return day.replace(day=monthrange(day.year, day.month)[1])


def field(seed, shutdown, wells=20, length=84):
    """Wells that stop on their own, and optionally one six-month shutdown of all of them."""
    random = Random(seed)
    out = {}
    for w in range(wells):
        level, stopped, rows = random.uniform(50, 500), False, []
        for i in range(length):
            stopped = random.random() < (0.4 if stopped else 0.03)
            down = stopped or (shutdown and i in SHUTDOWN)
            rate = 0.0 if down else level * 0.99**i * random.lognormvariate(0, 0.1)
            rows.append(decline.MonthlyVolume(month(i), rate * monthrange(month(i).year, month(i).month)[1]))
        out[f"w{w:02d}"] = rows
    return out


def by_hand(past, forecasts, result):
    """Repeat the limits and the total from the records."""
    last_rate = result.centre == "last_rate_mix"
    misses = []
    for record in past:
        sent = 0.75 * (record.last_rate_bbl if last_rate else record.curve_bbl) + 0.25 * record.path_bbl
        misses.append((record.observed_bbl - sent) / sent**0.65)
    ordered = sorted(misses)
    n = len(ordered)
    counted = len({(r.well, r.issued.year, (r.issued.month - 1) // 3) for r in past})
    rank = (counted + 1) // 10 * (n + 1) // (counted + 1)
    middle = (ordered[(n - 1) // 2] + ordered[n // 2]) / 2
    first, last = {}, {}
    for position, miss in enumerate(ordered):
        first.setdefault(miss, position)
        last[miss] = position
    ranks = [(first[miss] + last[miss]) / 2 - (n - 1) / 2 for miss in misses]
    by_date = {}
    for record, value in zip(past, ranks, strict=True):
        by_date.setdefault(record.issued, []).append(value)
    between = sum(sum(group) ** 2 / len(group) for group in by_date.values())
    rho = max(0.25, between / sum(value**2 for value in ranks))
    centres, below, above = [], [], []
    for row in result.wells:
        forecast = forecasts[row.well]
        volume = sum(item.volume_bbl for item in forecast.forecast[:MONTHS])
        if last_rate:
            days = sum(item.month_end.day for item in forecast.forecast[:MONTHS])
            volume = (0.75 * forecast.last_rate_bbl_day * days
                      + 0.25 * sum(item.volume_bbl for item in forecast.activity_path[:MONTHS]))
        assert abs(row.centre_bbl - volume) <= 1e-9 * volume
        low, high = (max(0.0, volume + e * volume**0.65) for e in (ordered[rank - 1], ordered[-rank]))
        assert abs(row.lower_bbl - low) <= 1e-9 * volume and abs(row.upper_bbl - high) <= 1e-9 * volume
        centre = max(0.0, volume + middle * volume**0.65)
        centres.append(centre)
        below.append(centre - low)
        above.append(high - centre)
    lower, upper = (sum(centres) + sign * sqrt((1 - rho) * sum(d * d for d in side) + rho * sum(side) ** 2)
                    for sign, side in ((-1, below), (1, above)))
    assert abs(result.total_lower_bbl - max(0.0, lower)) <= 1e-9 * sum(centres)
    assert abs(result.total_upper_bbl - upper) <= 1e-9 * sum(centres)
    assert abs(result.dependence - rho) <= 1e-9


def run(shutdown, seeds=range(3)):
    wells_in = wells_all = totals_in = totals_all = 0
    flagged = hit_in = hit_all = 0
    for seed in seeds:
        histories = field(seed, shutdown)
        for cutoff in range(53, 78, 6):
            as_of = end(month(cutoff))
            past = production.back_forecast_activity(histories, as_of=as_of, months=MONTHS).records
            forecasts = {}
            for name, rows in histories.items():
                if rows[cutoff].volume_bbl > 0:
                    forecasts[name] = production.forecast_monthly_with_activity(
                        rows[:cutoff + 1], as_of=as_of, months=MONTHS)
            if len(forecasts) < 5:
                continue
            result = forecast_range.monthly_forecast_ranges(past, forecasts)
            by_hand(past, forecasts, result)
            flagged += "past_coverage_outside_70_90" in result.diagnostics
            total = 0.0
            for row in result.wells:
                observed = sum(r.volume_bbl for r in histories[row.well][cutoff + 1:cutoff + 1 + MONTHS])
                total += observed
                wells_in += row.lower_bbl <= observed <= row.upper_bbl
                if cutoff + 1 == SHUTDOWN.start:
                    hit_in += row.lower_bbl <= observed <= row.upper_bbl
                    hit_all += 1
                wells_all += 1
            totals_in += result.total_lower_bbl <= total <= result.total_upper_bbl
            totals_all += 1
    return wells_in / wells_all, totals_in / totals_all, hit_in / hit_all, flagged, totals_all


def main():
    for label, shutdown in (("independent stops", False), ("with one shutdown of all wells", True)):
        wells, totals, hit, flagged, calls = run(shutdown)
        print(f"{label}: coverage of one well {wells:.1%}, of the total {totals:.1%}, of one well in the "
              f"window {SHUTDOWN.start}-{SHUTDOWN[-1]} {hit:.1%}; {flagged} of {calls} results flag "
              "their past coverage")


if __name__ == "__main__":
    main()
