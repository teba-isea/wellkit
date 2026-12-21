"""Audit a synthetic historical fit with a gap and a late revision."""

from datetime import date
from math import exp

from wellkit import decline
from wellkit.production_clock import MonthlyReport


def main():
    dates = [date(2024, month, 1) for month in range(1, 10)]
    history_start, cutoff = dates[0], dates[-1]
    reports = []
    for month, stop in zip(dates[:-1], dates[1:], strict=True):
        if month.month == 4:
            continue
        days = (stop - month).days
        age = (month - history_start).days + days / 2
        active_days = days / 2 if month.month == 6 else days
        rate = 125 * exp(-.003 * age)
        reports.append(MonthlyReport(month, stop, stop, rate * active_days, active_days))
    reports.append(MonthlyReport(dates[2], dates[3], date(2024, 9, 5), 9000, 31))
    fit = decline.fit_monthly_rate_window(
        reports, history_start=history_start, cutoff=cutoff, b=0, last_n=5,
        base_weight="exposure", half_life_months=4,
        options=decline.RateTimeOptions(
            rate_bounds_bbl_day=(10, 300), decline_bounds_per_day=(0, .02),
        ),
        primary=decline.FitStart(initial=(200, .01), max_nfev=1),
        alternatives=(decline.FitStart(method="dogbox"),),
    )
    print(f"Window {fit.window_start} to {fit.window_stop} exclusive, cutoff {fit.cutoff}")
    print("Excluded months", fit.exclusions)
    print("Month | Observed bbl/day | Fitted bbl/day | Effective weight")
    for row in fit.observations:
        print(f"{row.month:%Y-%m} | {row.observed_rate_bbl_day:.2f} | "
              f"{row.predicted_rate_bbl_day:.2f} | {row.effective_weight:.3f}")
    for attempt in fit.attempts:
        print(f"{attempt.method} | converged {attempt.success} | evaluations {attempt.evaluations} | "
              f"objective {attempt.objective_bbl_day2:.6g} | {attempt.message}")


if __name__ == "__main__":
    main()
