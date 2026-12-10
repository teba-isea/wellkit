"""Pattern membership, monthly allocation and aggregation, and pattern geometry."""
from dataclasses import dataclass
from typing import Literal

from ._errors import PetroMethodsError
from ._kernels.patterns.aggregation import (
    MonthlyAggregate, MonthlyContribution, PatternKey, Selection, filter_completions, intersect,
    monthly_average, monthly_sum, select_pattern, union,
)
from ._kernels.patterns.allocation import (
    AllocatedVolume, Assignment, CompletionVolume, Membership, allocate_monthly, assign_monthly,
)
from ._kernels.patterns.geodesic import (
    GeodesicDistance, GeodesicGeometry, GeographicLibBackend, GeographicMember, InverseGeodesic,
    geodesic_geometry,
)
from ._kernels.patterns.geometry import MemberDistance, PlanarGeometry, ProjectedMember, planar_geometry

__all__ = [
    "Membership", "Assignment", "CompletionVolume", "AllocatedVolume", "assign_monthly", "allocate_monthly",
    "PatternKey", "Selection", "select_pattern", "union", "intersect", "filter_completions",
    "MonthlyContribution", "MonthlyAggregate", "Sum", "Mean", "aggregate_monthly",
    "ProjectedMember", "MemberDistance", "PlanarGeometry", "planar_geometry",
    "GeographicMember", "GeodesicDistance", "GeodesicGeometry", "InverseGeodesic",
    "GeographicLibBackend", "geodesic_geometry",
]


def _reject(code, message):
    error = PetroMethodsError(f"{code}: {message}")
    error.code = code
    raise error


@dataclass(frozen=True, kw_only=True)
class Sum:
    """Sum of the known contributions; all missing gives None."""


@dataclass(frozen=True, kw_only=True)
class Mean:
    """Mean of the known contributions; ``zero_policy`` says whether measured zeros count."""

    zero_policy: Literal["include", "exclude"]

    def __post_init__(self):
        if self.zero_policy not in ("include", "exclude"):
            _reject("invalid_zero_policy", "choose include or exclude explicitly")


def aggregate_monthly(contributions, selection, reducer, *, unit) -> tuple[MonthlyAggregate, ...]:
    """Reduce the selected contributions per month and pattern with ``Sum()`` or ``Mean(...)``."""
    if type(reducer) is Sum:
        return monthly_sum(contributions, selection, unit=unit)
    if type(reducer) is Mean:
        return monthly_average(contributions, selection, unit=unit, zero_policy=reducer.zero_policy)
    _reject("invalid_reducer", "choose Sum() or Mean(zero_policy=...)")
