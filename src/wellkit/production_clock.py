"""Monthly and declared-interval history, gap interpolation and continuous-forecast clocks."""

from ._kernels.monthly_history import (
    HistoryEstimate,
    HistoryInterpolation,
    InterpolatedHistoryRow,
    interpolate_monthly_history,
)
from ._kernels.production_clock import (
    ForecastClock,
    Interruption,
    IntervalHistoryRow,
    IntervalReport,
    MonthlyAvailability,
    MonthlyHistoryRow,
    MonthlyReport,
    prepare_interval_history,
    prepare_monthly_history,
)
from ._warnings import _warn_on_experimental_exports

__stability__ = "experimental"

__all__ = [
    "ForecastClock",
    "HistoryEstimate",
    "HistoryInterpolation",
    "InterpolatedHistoryRow",
    "Interruption",
    "IntervalHistoryRow",
    "IntervalReport",
    "MonthlyAvailability",
    "MonthlyHistoryRow",
    "MonthlyReport",
    "interpolate_monthly_history",
    "prepare_interval_history",
    "prepare_monthly_history",
]

for _record in (IntervalReport, IntervalHistoryRow, MonthlyReport, MonthlyHistoryRow,
                ForecastClock, Interruption, MonthlyAvailability):
    _record.__module__ = __name__
    _record.__stability__ = "stable"
prepare_interval_history.__stability__ = "stable"
prepare_monthly_history.__stability__ = "stable"

_warn_on_experimental_exports(__name__)
