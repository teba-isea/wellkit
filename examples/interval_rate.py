"""Prepare mixed reporting periods and fit midpoint active rates."""

from datetime import date
from itertools import pairwise

from wellkit.decline import RateTimeOptions, fit_interval_rate
from wellkit.production_clock import IntervalReport, prepare_interval_history
from wellkit.series import Period

edges = [date(2024, 1, 17), date(2024, 2, 1), date(2024, 2, 8),
         date(2024, 2, 15), date(2024, 3, 1)]
periods = [Period(left, right) for left, right in pairwise(edges)]
reports = [IntervalReport(p.start, p.stop, p.stop, volume, p.days)
           for p, volume in zip(periods, [1500, 658, 637, 1260], strict=True)]
history = prepare_interval_history(reports, periods=periods, start=edges[0], cutoff=edges[-1])
print(f"First interval: {history[0].active_rate:g} bbl/day at age {history[0].calendar_age_days:g} days")

fit = fit_interval_rate(
    reports, periods=periods, history_start=edges[0], cutoff=edges[-1],
    options=RateTimeOptions(rate_bounds_bbl_day=(1, 1000), decline_bounds_per_day=(0, 0.1)),
    b=0.6, weights=[(p.start, p.days) for p in periods],  # exposure in active days
)
print(f"Arps: q0={fit.model.q0_bbl_day:.2f} bbl/day, D={fit.model.decline_per_day:.5f}/day")
