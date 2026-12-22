"""Compare two declared WOR fits against common reserved volumes."""

from datetime import date
from itertools import pairwise

from wellkit.multiphase import GasStandard
from wellkit.production_clock import MonthlyReport
from wellkit.ratio_fit import RatioCandidate, compare_monthly_ratio_fits

months = tuple(date(2025, month, 1) for month in range(1, 11))
oil, water = [], []
cumulative_oil = 0
for index, (month, following) in enumerate(pairwise(months)):
    oil_stb = 350 - index**2
    wor = 0.05 + (cumulative_oil + oil_stb / 2) / 10_000
    water_stb = oil_stb * wor
    oil.append(MonthlyReport(month, following, following, oil_stb, None))
    water.append(MonthlyReport(month, following, following, water_stb, None))
    cumulative_oil += oil_stb

comparison = compare_monthly_ratio_fits(
    "WOR", oil, water,
    gas_basis=GasStandard(14.73, 60),
    history_start=months[0], holdout_start=months[6], cutoff=months[-1],
    candidates=(
        RatioCandidate(label="calendar", domain="time", method="linear"),
        RatioCandidate(label="cumulative", domain="cumulative", method="linear"),
    ),
)
print(f"{comparison.scored_months} reserved months scored, {comparison.scoring_basis}")
for outcome in comparison.outcomes:
    if outcome.failure:
        print(f"{outcome.label}: {outcome.failure.stage} failed ({outcome.failure.code})")
    elif outcome.evaluation.associated_volume_rmse is not None:
        print(f"{outcome.label}: rank {outcome.rank}, "
              f"water RMSE {outcome.evaluation.associated_volume_rmse:.4f} STB, "
              f"WOR RMSE {outcome.evaluation.ratio_rmse:.6f} STB/STB")
