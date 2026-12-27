"""Fit dated rates and compare curves on reserved monthly volumes."""

from datetime import date, timedelta
from math import exp

from wellkit import decline
from wellkit.production_clock import MonthlyReport


origin = date(2022, 1, 1)


def synthetic_rate(age_days):
    return 460 * exp(-(age_days / 135)**.52)


rate_bounds = (10, 1500)
arps = decline.RateTimeOptions(rate_bounds_bbl_day=rate_bounds, decline_bounds_per_day=(0, .08))
duong = decline.DuongFitOptions(anchor=origin + timedelta(days=45), rate_bounds_bbl_day=rate_bounds,
                               a_bounds=(.2, 8), m_bounds=(1.02, 2.6))
sepd = decline.SEPDFitOptions(rate_bounds_bbl_day=rate_bounds, tau_bounds_days=(10, 5000),
                             n_bounds=(.12, 1))
ple = decline.PLEFitOptions(rate_bounds_bbl_day=rate_bounds, d_hat_bounds_per_day_n=(0, .5),
                           d_infinity_bounds_per_day=(0, .03), n_bounds=(.12, 1))
points = [decline.RatePoint(origin + timedelta(days=age), synthetic_rate(age))
          for age in range(5, 900, 25)]
print("Dated SEPD", decline.fit_rate_time(points, sepd, origin=origin).status)

months = [date(2022 + i // 12, i % 12 + 1, 1) for i in range(37)]
reports = []
for start, stop in zip(months, months[1:]):
    days = (stop - start).days
    rate = synthetic_rate((start - origin).days + days / 2)
    reports.append(MonthlyReport(start, stop, stop, rate * days, days))

comparison = decline.compare_monthly_rate_curves(
    reports, history_start=origin, test_start=months[24], test_stop=months[-1],
    candidates=(
        decline.ArpsRateCandidate(label="Arps, b=0.5", options=arps, b=.5),
        decline.DeclineRateCandidate(label="Duong", options=duong),
        decline.DeclineRateCandidate(label="SEPD", options=sepd),
        decline.DeclineRateCandidate(label="PLE", options=ple),
    ),
)
for outcome in comparison.outcomes:
    if outcome.errors:
        print(outcome.label, outcome.fit.status, f"{outcome.errors[0].rmse:.3f} bbl/day RMSE")
    else:
        print(outcome.label, outcome.failure)
