"""Pattern membership, monthly allocation and aggregation, and pattern geometry."""
from dataclasses import dataclass
from itertools import groupby
from math import fsum, isfinite
from typing import Literal, Never

from ._errors import WellkitError
from ._kernels.patterns.aggregation import (
    MonthlyAggregate,
    MonthlyContribution,
    PatternKey,
    Selection,
    filter_completions,
    intersect,
    monthly_average,
    monthly_sum,
    select_pattern,
    union,
)
from ._kernels.patterns.allocation import (
    AllocatedVolume,
    Assignment,
    CompletionVolume,
    Membership,
    allocate_monthly,
    assign_monthly,
)
from ._kernels.patterns.geodesic import (
    GeodesicDistance,
    GeodesicGeometry,
    GeographicLibBackend,
    GeographicMember,
    InverseGeodesic,
    geodesic_geometry,
)
from ._kernels.patterns.geometry import (
    MemberDistance,
    PlanarGeometry,
    ProjectedMember,
    planar_geometry,
)
from ._validation import _iterable

from ._warnings import _warn_on_experimental_exports

__stability__ = "experimental"

__all__ = [
    "AllocatedVolume",
    "AllocationBalance",
    "Assignment",
    "CompletionVolume",
    "GeodesicDistance",
    "GeodesicGeometry",
    "GeographicLibBackend",
    "GeographicMember",
    "InverseGeodesic",
    "Mean",
    "MemberDistance",
    "Membership",
    "MonthlyAggregate",
    "MonthlyContribution",
    "PatternKey",
    "PlanarGeometry",
    "ProjectedMember",
    "Selection",
    "Sum",
    "aggregate_monthly",
    "allocate_monthly",
    "assign_monthly",
    "filter_completions",
    "geodesic_geometry",
    "intersect",
    "planar_geometry",
    "reconcile_monthly",
    "select_pattern",
    "union",
]


def _reject(code, message) -> Never:
    error = WellkitError(f"{code}: {message}")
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


@dataclass(frozen=True)
class AllocationBalance:
    """Residuals before losses, in the input volume unit. Negative means overallocated."""

    source: CompletionVolume
    allocations: tuple[AllocatedVolume, ...]
    factor_sum: float | None
    production_residual: float | None
    injection_residual: float | None
    injection_loss: float | None
    volume_unit: str


def reconcile_monthly(volumes, memberships, *, volume_unit: str) -> tuple[AllocationBalance, ...]:
    """Reconcile gross inputs against all active memberships, retaining unknowns."""
    volumes = tuple(_iterable(volumes, "volumes"))
    allocated = allocate_monthly(volumes, memberships, volume_unit=volume_unit)
    sources = {(row.month, row.completion_id): row for row in volumes}
    balances = []
    for key, group in groupby(allocated, key=lambda row: (row.month, row.completion_id)):
        source = sources[key]
        rows = tuple(group)
        factors = production = injection = loss = None
        known = [row.factor for row in rows if row.factor is not None]
        if len(known) == len(rows):
            try:
                factors = fsum(known)
                if source.production is not None:
                    production = source.production * (1 - factors)
                if source.injection is not None:
                    injection = source.injection * (1 - factors)
                    if all(row.injection_loss is not None for row in rows):
                        loss = fsum(source.injection * row.factor * row.injection_loss for row in rows)
                if any(v is not None and not isfinite(v) for v in (production, injection)):
                    _reject("nonfinite_result", "residual exceeds float range")
            except OverflowError:
                _reject("nonfinite_result", "allocated total exceeds float range")
        balances.append(AllocationBalance(source, rows, factors, production, injection,
                                          loss, volume_unit))
    return tuple(balances)


_warn_on_experimental_exports(__name__)
