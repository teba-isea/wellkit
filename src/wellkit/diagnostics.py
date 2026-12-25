"""Water production and water injection diagnostics that return numbers, not causes."""

from ._kernels.diagnostics import (
    ChanDiagnostic,
    ChanPoint,
    ExcludedPeriod,
    HallPlot,
    HallPoint,
    HallSlope,
    chan_diagnostic,
    hall_plot,
    hall_slope,
)
from ._boundary import public as _public

__stability__ = "stable"

__all__ = [
    "ChanDiagnostic",
    "ChanPoint",
    "ExcludedPeriod",
    "HallPlot",
    "HallPoint",
    "HallSlope",
    "chan_diagnostic",
    "hall_plot",
    "hall_slope",
]

for _record in (ChanDiagnostic, ChanPoint, ExcludedPeriod, HallPlot, HallPoint, HallSlope):
    _record.__module__ = __name__


_public(__name__)
