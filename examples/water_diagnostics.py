"""Water-oil ratio of a producer and Hall plot of an injector, synthetic data."""
from datetime import date

from wellkit import diagnostics, production_clock

starts = [date(2024, month, 1) for month in range(1, 13)] + [date(2025, 1, 1)]


def history(volumes, active_days):
    reports = [production_clock.MonthlyReport(month, following, following, volume, days)
               for month, following, volume, days in zip(starts, starts[1:], volumes, active_days)]
    return production_clock.prepare_monthly_history(reports, start=starts[0], cutoff=starts[-1])


active = [31, 29, 31, 30, 31, 0, 31, 31, 30, 31, 30, 31]
oil = history([50.0 * days for days in active], active)
water = history([5.0 * days * (1 + month) for month, days in enumerate(active)], active)
chan = diagnostics.chan_diagnostic(oil, water, clock="productive", gaps="bridge",
                                   smoothing_decades=0.1)
for point in chan.points:
    print(f"{point.age_days:6.1f} d  WOR {point.water_oil_ratio:.2f}  "
          f"dWOR/dt {point.water_oil_ratio_derivative_per_day:.4f}/d  "
          f"full window {point.window_complete}")
print("excluded:", [item.reason for item in chan.excluded])

injected = history([900.0 * days for days in active], active)
pressures = [2400.0 if month < 8 else 2650.0 for month in range(12)]  # bottomhole, psia
pressures[5] = None
hall = diagnostics.hall_plot(injected, pressures, reservoir_pressure_psi=1800.0,
                             prior_volume=0, smoothing_decades=0.1)
middle = hall.points[6].cumulative_volume
for window in ((0, middle), (middle, hall.points[-1].cumulative_volume)):
    fit = diagnostics.hall_slope(hall, start_volume=window[0], stop_volume=window[1])
    print(f"{fit.first_volume:8.0f} to {fit.last_volume:8.0f} bbl: "
          f"slope {fit.slope_psi_days_per_volume:.3f} psi.d/bbl")
