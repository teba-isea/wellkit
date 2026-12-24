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
from ._warnings import _warn_on_experimental_exports

__stability__ = "experimental"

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

_warn_on_experimental_exports(__name__)
