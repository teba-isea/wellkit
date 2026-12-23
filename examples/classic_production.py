"""Forecast a staged curve, fit dated totals, and solve a rate-limited volume target."""

from datetime import date, timedelta
from math import log1p

from wellkit import decline


start = date(2024, 2, 1)
curve = decline.ProductionCurve(
    start, 120, .02, .5, ramp=decline.Ramp(0, 7.25),
    plateau=decline.Plateau(4), terminal_decline_per_day=.018,
)
print(f"Terminal switch at elapsed day {curve.terminal_start_days:.4f}")
for row in decline.forecast(curve, as_of=date(2024, 1, 31), months=2):
    print(f"{row.month_end}  {row.volume_bbl:,.2f} bbl  {row.rate_bbl_day:.2f} bbl/day at close")

datum = 987
points = [
    decline.CumulativeTimePoint(start + timedelta(days=t), datum + 8000 * log1p(.01 * t))
    for t in (0, 20, 45, 90, 150)
]
fit = decline.fit_cumulative_time(points, origin=start, cumulative_origin_bbl=datum,
                                  basis="surface", b=1, decline_bounds_per_day=(0, .05))
print(f"Cumulative fit {fit.status}, {fit.identification}, RMSE {fit.rmse_bbl:.4g} bbl")
# A free b that cannot be identified, or ends on a bound, returns no model.
free = decline.fit_cumulative_time(points, origin=start, cumulative_origin_bbl=datum,
                                   basis="surface", b=None, decline_bounds_per_day=(0, .05))
print(f"Free b: {free.status}, active bounds {free.active_constraints}, model {free.model}")

inverse = decline.solve_target_eur(
    anchor=start, historical_bbl=1000, target_total_bbl=9000, q0_bbl_day=80,
    b=.5, minimum_rate_bbl_day=20, decline_bounds_per_day=(.001, .03),
)
print(f"D = {inverse.model.decline_per_day:.5f}/day, cutoff at day {inverse.elapsed_days:.1f}")
print(f"{inverse.historical_bbl:,.0f} historical + {inverse.remaining_bbl:,.0f} remaining bbl")
