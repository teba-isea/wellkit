"""Compare caller-declared decline curves on synthetic monthly active rates."""

from datetime import date
from json import loads
from math import exp

from wellkit import decline
from wellkit.production_clock import MonthlyReport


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
    duong = decline.DuongRateOptions(
        origin=date(2022, 12, 1), anchor=start, a_bounds=(0.1, 10), m_bounds=(1.01, 2),
        rate_bounds_bbl_day=(10, 3000), method="ordinary",
    )
    wide_bounds = decline.TransformedRateOptions(
        method="ordinary", rate_bounds_bbl_day=(0.001, 50_000), decline_bounds_per_day=(0, 0.3),
    )
    low_bounds = decline.TransformedRateOptions(
        method="ordinary", rate_bounds_bbl_day=(1, 10), decline_bounds_per_day=(0, 0.03),
    )
    comparison = decline.compare_monthly_rate_curves(
        reports, history_start=start, holdout_start=holdout, cutoff=cutoff,
        include_refit=False,
        candidates=(
            decline.TransformedRateCandidate(label="Exponential", options=transformed, b=0),
            decline.ArpsRateCandidate(label="Harmonic", options=raw, b=1),
            decline.TransformedRateCandidate(label="Hyperbolic grid", options=transformed,
                                             b_grid=(0.25, 0.5, 0.75)),
            decline.DuongRateCandidate(label="Duong", options=duong),
            decline.TransformedRateCandidate(label="Exponential with low rate bounds", options=low_bounds, b=0),
            decline.TransformedRateCandidate(label="Reciprocal with wide bounds", options=wide_bounds, b=1),
        ),
    )
    print(f"Order status {comparison.order_status} across {comparison.scored_months} reserved months")
    print("Candidate | Weighted training RMSE (bbl/d) | Reserved RMSE (bbl/d) | Rank | Training warnings")
    for outcome in comparison.outcomes:
        if outcome.failure:
            failure = outcome.failure
            print(f"{outcome.label} | {failure.stage} failed ({failure.code}) | {failure.message}")
            trials = loads(dict(failure.context).get("trials", "[]"))
            for trial in trials:
                print(f"  b={trial['b']:g} | {trial['status']}")
        else:
            warnings = ", ".join(outcome.warnings) or "-"
            print(f"{outcome.label} | {outcome.training_weighted_rmse_bbl_day:.2f} | "
                  f"{outcome.evaluation.rmse_bbl_day:.2f} | {outcome.rank} | {warnings}")


if __name__ == "__main__":
    main()
