"""Forecast a synthetic two-well group with one scheduled well closure."""

from datetime import date
from math import log

from wellkit.production_clock import Interruption, MonthlyReport
from wellkit.statistical_batch import Group, MedianPrior, WellInput, forecast_batch
from wellkit.statistical_decline import FitOptions


def main():
    nov, dec, jan, feb, mar, apr = (date(y, m, 1) for y, m in
                                   ((2023, 11), (2023, 12), (2024, 1),
                                    (2024, 2), (2024, 3), (2024, 4)))
    wells = []
    for well_id, rates, outages in (
        ("A", (105., 88.), (Interruption(feb, mar),)),
        ("B", (82., 69.), ()),
    ):
        reports = tuple(MonthlyReport(a, b, b, rate * (b-a).days, (b-a).days)
                        for a, b, rate in zip((nov, dec), (dec, jan), rates, strict=True))
        options = FitOptions(prior=None, bounds=((8., 12.), (log(200.),)*2, (0., 0.),
                                                 (.12, .12), (.35, .35), (2., 2.)))
        wells.append(WellInput(well_id, nov, reports, options=options, interruptions=outages))
    result = forecast_batch(
        wells, (Group("North", ("A", "B"), MedianPrior(strength=.5)),),
        cutoff=jan, horizon=apr, clock="calendar", time_unit="day", seed=42,
    )
    group = result.groups[0]
    print(f"{group.name} | {len(group.included_ids)}/{len(group.wells)} wells included")
    for well in group.wells:
        if well.error_code:
            print(f"{well.well_id} | {well.error_code} | {well.message}")
    print("Month | Mean monthly bbl | Cumulative P90 / P50 / P10 bbl")
    for row in group.months:
        q = row.cumulative
        print(f"{row.month:%Y-%m} | {row.monthly.mean:.2f} | {q.p90:.2f} / {q.p50:.2f} / {q.p10:.2f}")


if __name__ == "__main__":
    main()
