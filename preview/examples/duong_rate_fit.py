"""Compare a Duong curve with Arps curves on synthetic monthly active rates."""

from datetime import date
from math import exp

from wellkit import decline
from wellkit.production_clock import MonthlyReport
from wellkit_preview import decline as preview


def main():
    start, holdout, cutoff = date(2023, 1, 1), date(2025, 1, 1), date(2025, 7, 1)
    boundaries = [date(year, month, 1) for year in (2023, 2024) for month in range(1, 13)]
    boundaries.extend(date(2025, month, 1) for month in range(1, 8))
    reports = []
    for month, stop in zip(boundaries, boundaries[1:]):
        days = (stop - month).days
        age = (month - start).days + days / 2
        rate = 500 * exp(-0.01 * age)
        reports.append(MonthlyReport(month, stop, stop, rate * days, days))

    bounds = dict(rate_bounds_bbl_day=(10, 1000), decline_bounds_per_day=(0, 0.03))
    transformed = decline.TransformedRateOptions(method="ordinary", **bounds)
    raw = decline.RateTimeOptions(**bounds)
    duong = preview.DuongRateOptions(
        origin=date(2022, 12, 1), anchor=start, a_bounds=(0.1, 10), m_bounds=(1.01, 2),
        rate_bounds_bbl_day=(10, 3000), method="ordinary",
    )
    wide_bounds = decline.TransformedRateOptions(
        method="ordinary", rate_bounds_bbl_day=(0.001, 50_000), decline_bounds_per_day=(0, 0.3),
    )
    low_bounds = decline.TransformedRateOptions(
        method="ordinary", rate_bounds_bbl_day=(1, 10), decline_bounds_per_day=(0, 0.03),
    )
    comparison = preview.compare_monthly_rate_curves(
        reports, history_start=start, test_start=holdout, test_stop=cutoff,
        candidates=(
            decline.ArpsRateCandidate(label="Exponential", options=transformed, b=0),
            decline.ArpsRateCandidate(label="Harmonic", options=raw, b=1),
            decline.ArpsRateCandidate(label="Hyperbolic", options=transformed, b=0.5),
            preview.DuongRateCandidate(label="Duong", options=duong),
            decline.ArpsRateCandidate(label="Exponential with low rate bounds", options=low_bounds, b=0),
            decline.ArpsRateCandidate(label="Reciprocal with wide bounds", options=wide_bounds, b=1),
        ),
    )
    print(f"{comparison.scored_months} test months, curves in request order")
    print("Candidate | Fit RMSE (bbl/d) | Test RMSE (bbl/d) | Test mean error (bbl/d)")
    for outcome in comparison.outcomes:
        if outcome.failure:
            print(f"{outcome.label} | {outcome.failure.stage} failed ({outcome.failure.code})")
            continue
        errors, = outcome.errors
        fit = outcome.fit
        fitted = fit.weighted_rmse_bbl_day if outcome.family == "duong" else fit.rmse_bbl_day
        print(f"{outcome.label} | {fitted:.2f} | {errors.rmse:.2f} | {errors.mean_error:.2f}")


if __name__ == "__main__":
    main()
