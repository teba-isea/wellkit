"""Fit a synthetic oil well and simulate delivery over a scheduled closure."""

from datetime import date

from wellkit.production_clock import MonthlyAvailability, MonthlyReport
from wellkit.statistical_decline import fit_monthly, forecast_paths


def main():
    edges = [date(2024, month, 1) for month in range(1, 13)] + [date(2025, 1, 1)]
    rates = (117, 105, 97, 93, 84, 80, 74, 71, 70, 64, 62, 59)
    reports = []
    for i, (left, right, rate) in enumerate(zip(edges[:-1], edges[1:], rates, strict=True)):
        active_days = (right - left).days * (.5 if i in (4, 5) else 1)
        reports.append(MonthlyReport(left, right, right, rate * active_days, active_days))

    fit = fit_monthly(reports, start=edges[0], cutoff=edges[-1], clock="productive", time_unit="day")
    scenario = tuple(MonthlyAvailability(date(2025, month, 1), fraction)
                     for month, fraction in ((1, 20/31), (2, 0), (3, 1)))
    forecast = forecast_paths(fit, horizon=date(2025, 4, 1), seed=42, monthly=scenario)
    print(f"{fit.cutoff} | {fit.iterations} iterations | {len(fit.exclusions)} excluded rows")
    print(f"Solver status {fit.status} | bound contacts {fit.bound_contacts}")
    print("Month | Active days | Mean monthly bbl | Cumulative P90 / P50 / P10 bbl")
    for row in forecast.months:
        volumes = row.cumulative
        print(f"{row.month:%Y-%m} | {row.active_days:g} | {row.monthly.mean:.2f} | "
              f"{volumes.p90:.2f} / {volumes.p50:.2f} / {volumes.p10:.2f}")


if __name__ == "__main__":
    main()
