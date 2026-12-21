"""Fit a synthetic oil well and forecast over a declared active-day interval."""

from datetime import date

from wellkit.production_clock import MonthlyReport
from wellkit.statistical_decline import fit_monthly


def main():
    edges = [date(2024, month, 1) for month in range(1, 13)] + [date(2025, 1, 1)]
    rates = (117, 105, 97, 93, 84, 80, 74, 71, 70, 64, 62, 59)
    reports = []
    for i, (left, right, rate) in enumerate(zip(edges[:-1], edges[1:], rates, strict=True)):
        active_days = (right - left).days * (.5 if i in (4, 5) else 1)
        reports.append(MonthlyReport(left, right, right, rate * active_days, active_days))

    fit = fit_monthly(reports, start=edges[0], cutoff=edges[-1], clock="productive", time_unit="day")
    active_days_next_month = 20
    age = fit.cutoff_age
    median = fit.median_rate(age)
    volume = fit.curve.integral(age, age + active_days_next_month)
    print(f"{fit.cutoff} | {fit.iterations} iterations | {len(fit.exclusions)} excluded rows")
    print(f"{median:.2f} bbl/day median active rate at issue")
    print(f"{volume:.2f} bbl integrated central curve over {active_days_next_month} active days")
    print(f"Solver status {fit.status} | bound contacts {fit.bound_contacts}")


if __name__ == "__main__":
    main()
