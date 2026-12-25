"""Monthly and declared-interval history and continuous-forecast clocks."""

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
from ._removed import refuse_removed_attribute as _refuse_removed_attribute
from ._warnings import _warn_on_experimental_exports

__stability__ = "stable"

__all__ = [
    "ForecastClock",
    "Interruption",
    "IntervalHistoryRow",
    "IntervalReport",
    "MonthlyAvailability",
    "MonthlyHistoryRow",
    "MonthlyReport",
    "prepare_interval_history",
    "prepare_monthly_history",
]

for _record in (IntervalReport, IntervalHistoryRow, MonthlyReport, MonthlyHistoryRow,
                ForecastClock, Interruption, MonthlyAvailability):
    _record.__module__ = __name__

_warn_on_experimental_exports(__name__)


def __getattr__(name):
    _refuse_removed_attribute(__name__, name)
