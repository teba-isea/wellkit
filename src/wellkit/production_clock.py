"""Declared interval history, monthly history and continuous-forecast clock controls."""

from ._kernels.monthly_history import (
    HistoryEstimate,
    HistoryInterpolation,
    HistoryWindow,
    PreparedHistory,
    PreparedHistoryRow,
    prepare_monthly_windows,
)
from ._kernels.production_clock import (
    ForecastClock,
    HistoryRow,
    Interruption,
    IntervalHistoryRow,
    IntervalReport,
    MonthlyAvailability,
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
    "HistoryRow",
    "HistoryWindow",
    "Interruption",
    "IntervalHistoryRow",
    "IntervalReport",
    "MonthlyAvailability",
    "MonthlyReport",
    "PreparedHistory",
    "PreparedHistoryRow",
    "prepare_interval_history",
    "prepare_monthly_history",
    "prepare_monthly_windows",
]

for _record in (IntervalReport, IntervalHistoryRow):
    _record.__module__ = __name__
    _record.__stability__ = "stable"
prepare_interval_history.__stability__ = "stable"

_warn_on_experimental_exports(__name__)
