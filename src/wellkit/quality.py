"""Flags for well tests and dated series: errors apart from events, and nothing edited."""

from ._boundary import public as _public
from ._kernels.quality import (
    DefinitionMismatch,
    Event,
    EventReport,
    Flag,
    FlagReport,
    LineFit,
    OutlierReport,
    Repeatability,
    ReviewedRow,
    SeriesReview,
    check_series,
    check_tests,
    find_level_shifts,
    find_outliers,
    find_stops,
    fit_line,
    repeatability,
    review_series,
)

__stability__ = "stable"

__all__ = [
    "DefinitionMismatch",
    "Event",
    "EventReport",
    "Flag",
    "FlagReport",
    "LineFit",
    "OutlierReport",
    "Repeatability",
    "ReviewedRow",
    "SeriesReview",
    "check_series",
    "check_tests",
    "find_level_shifts",
    "find_outliers",
    "find_stops",
    "fit_line",
    "repeatability",
    "review_series",
]

for _record in (DefinitionMismatch, Flag, FlagReport, OutlierReport, Event, EventReport, ReviewedRow, SeriesReview, LineFit, Repeatability):
    _record.__module__ = __name__


_public(__name__)
