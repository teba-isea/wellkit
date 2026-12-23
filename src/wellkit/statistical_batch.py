"""Experimental in-memory batches of statistical oil decline forecasts."""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date
from statistics import median
from typing import Literal

from ._errors import WellkitError
from ._kernels.production_clock import (
    MonthlyHistoryRow, Interruption, MonthlyAvailability, MonthlyReport, prepare_monthly_history,
)
from ._kernels.statistical_curve import number
from ._kernels.statistical_paths import _summary
from ._validation import _iterable
from ._warnings import _warn_on_experimental_exports
from .statistical_decline import (
    _Fit as Fit, _FitOptions as FitOptions, _Prior as Prior, _VolumeSummary as VolumeSummary,
    _fit_history, _validate_path_request, _forecast_paths as forecast_paths,
)

__stability__ = "experimental"

__all__ = [
    "BatchResult", "Group", "GroupMonth", "GroupResult", "MedianPrior", "WellInput",
    "WellResult", "forecast_batch",
]


@dataclass(frozen=True)
class WellInput:
    """One well's as-of reports, fit controls, and future delivery scenario."""

    well_id: str
    start: date
    reports: Iterable[MonthlyReport]
    options: FitOptions = FitOptions()
    phase: Literal["oil"] = "oil"
    volume_unit: Literal["bbl"] = "bbl"
    calendar: Literal["gregorian"] = "gregorian"
    availability: float = 1.
    monthly: Iterable[MonthlyAvailability] | None = None
    interruptions: Iterable[Interruption] | None = None
    previous_residual: float | None = None
    restart_months: Iterable[date] = ()


@dataclass(frozen=True)
class MedianPrior:
    """Curve prior controls for a group with enough converged pilot fits."""

    strength: float
    theta_sd: tuple[float, float, float] = (1., 1., 1.)
    min_wells: int = 2

    def __post_init__(self):
        strength = number(self.strength, "strength", low=0, code="invalid_batch")
        scales = tuple(number(v, "theta_sd", low=0, code="invalid_batch")
                       for v in _iterable(self.theta_sd, "theta_sd", code="invalid_batch"))
        if (strength == 0 or len(scales) != 3 or 0 in scales
                or type(self.min_wells) is not int or self.min_wells < 2):
            raise WellkitError("median prior needs positive strength, three positive scales "
                               "and at least two wells", code="invalid_batch")
        object.__setattr__(self, "strength", strength)
        object.__setattr__(self, "theta_sd", scales)


@dataclass(frozen=True)
class Group:
    """Explicit membership and optional pooling for one group."""

    name: str
    well_ids: Iterable[str]
    pooling: MedianPrior | None = None


@dataclass(frozen=True)
class WellResult:
    """Selected history, fitting diagnostics, and forecast outcome for a requested well."""

    well_id: str
    seed: int
    history: tuple[MonthlyHistoryRow, ...] | None = None
    pilot: Fit | None = None
    fit: Fit | None = None
    error_code: str | None = None
    message: str | None = None


@dataclass(frozen=True)
class GroupMonth:
    """Monthly and forecast-to-date volume summaries in surface oil bbl."""

    month: date
    start: date
    stop: date
    monthly: VolumeSummary
    cumulative: VolumeSummary


@dataclass(frozen=True)
class GroupResult:
    """Requested wells, explicit forecast coverage, and group volume summaries."""

    name: str
    wells: tuple[WellResult, ...]
    included_ids: tuple[str, ...]
    months: tuple[GroupMonth, ...]
    median_theta: tuple[float, float, float] | None = None
    error_code: str | None = None


@dataclass(frozen=True)
class BatchResult:
    """Group forecasts sharing an issue date, horizon, and age convention."""

    cutoff: date
    horizon: date
    clock: Literal["calendar", "productive"]
    time_unit: Literal["day", "month"]
    seed: int
    simulations: int
    groups: tuple[GroupResult, ...]


def _identifier(value):
    return type(value) is str and bool(value.strip())


def _membership(wells, groups):
    inputs = {}
    for well in _iterable(wells, "wells", code="invalid_batch"):
        if (not isinstance(well, WellInput) or not _identifier(well.well_id)
                or well.well_id in inputs or not isinstance(well.options, FitOptions)):
            raise WellkitError("expected WellInput with unique nonblank ID and valid fit options",
                               code="invalid_batch")
        if (well.phase, well.volume_unit, well.calendar) != ("oil", "bbl", "gregorian"):
            raise WellkitError("batch requires Gregorian surface-oil reports in bbl",
                               code="incompatible_batch", context={"well_id": well.well_id})
        inputs[well.well_id] = well

    partition = {}
    seen = set()
    for group in _iterable(groups, "groups", code="invalid_batch"):
        if (not isinstance(group, Group) or not _identifier(group.name) or group.name in partition
                or isinstance(group.well_ids, (str, bytes))
                or (group.pooling is not None and not isinstance(group.pooling, MedianPrior))):
            raise WellkitError("expected Group with unique nonblank name and valid prior controls",
                               code="invalid_batch")
        members = []
        for key in _iterable(group.well_ids, "well_ids", code="invalid_batch"):
            if not _identifier(key) or key not in inputs or key in seen:
                raise WellkitError("group membership requires each well ID exactly once",
                                   code="invalid_batch", context={"group": group.name})
            members.append(key)
            seen.add(key)
        partition[group.name] = replace(group, well_ids=tuple(sorted(members)))
    if not partition or seen != inputs.keys():
        raise WellkitError("explicit groups must cover every requested well", code="invalid_batch",
                           context={"unassigned": tuple(sorted(inputs.keys() - seen))})
    return inputs, tuple(partition[key] for key in sorted(partition))


def _failed(result, error):
    return replace(result, error_code=error.code, message=str(error))


def _check_fit(fit):
    if not fit.success:
        raise WellkitError(fit.message, code="fit_not_converged")
    if fit.cutoff_age is None:
        raise WellkitError("productive age is unknown at cutoff", code="unknown_cutoff_age")


def _pilot(well, seed, cutoff, clock, time_unit):
    result = WellResult(well.well_id, seed)
    try:
        history = prepare_monthly_history(well.reports, start=well.start, cutoff=cutoff)
        result = replace(result, history=history)
        fit = _fit_history(history, well.start, cutoff, clock, time_unit, well.options)
        result = replace(result, pilot=fit)
        _check_fit(fit)
    except WellkitError as error:
        return _failed(result, error)
    return result


def _pooled_fit(pilot, center, pooling):
    prior = pilot.options.prior
    if prior is None:
        prior = Prior(sigma_gamma=None, phi_beta=None, p_beta=None)
    prior = replace(prior, theta_mean=center, theta_sd=pooling.theta_sd,
                    theta_strength=pooling.strength)
    options = replace(pilot.options, prior=prior)
    return _fit_history(pilot.history, pilot.start, pilot.cutoff, pilot.clock, pilot.time_unit,
                        options)


def _group_forecast(group, inputs, seeds, cutoff, horizon, clock, time_unit, simulations):
    import numpy as np

    results = [_pilot(inputs[key], seeds[key], cutoff, clock, time_unit) for key in group.well_ids]
    center = None
    if group.pooling is not None:
        eligible = [item.pilot.theta for item in results if item.error_code is None]
        if len(eligible) < group.pooling.min_wells:
            error = WellkitError("too few eligible pilot wells for the median prior",
                                 code="insufficient_pool")
            results = [item if item.error_code else _failed(item, error) for item in results]
            return GroupResult(group.name, tuple(results), (), (), error_code=error.code)
        center = tuple(median(axis) for axis in zip(*eligible, strict=True))

    summed = None
    calendar = ()
    included = []
    for i, item in enumerate(results):
        if item.error_code is not None:
            continue
        well = inputs[item.well_id]
        try:
            fit = item.pilot if center is None else _pooled_fit(item.pilot, center, group.pooling)
            item = replace(item, fit=fit)
            paths = forecast_paths(
                fit, horizon=horizon, seed=item.seed, simulations=simulations,
                availability=well.availability, monthly=well.monthly,
                interruptions=well.interruptions, previous_residual=well.previous_residual,
                restart_months=well.restart_months,
            )
        except WellkitError as error:
            results[i] = _failed(item, error)
            continue
        results[i] = item
        if summed is None:
            calendar = tuple((row.month, row.start, row.stop) for row in paths.months)
            summed = paths.monthly_paths.copy(order="F")
        else:
            with np.errstate(over="ignore"):
                summed += paths.monthly_paths
        included.append(item.well_id)
        del paths

    months = []
    if summed is not None:
        running = np.zeros(simulations)
        for i, edges in enumerate(calendar):
            values = summed[:, i]
            with np.errstate(over="ignore"):
                running += values
            if not np.isfinite(running).all():
                raise WellkitError("group volumes exceed floating-point range", code="numeric_range",
                                   context={"group": group.name, "month": edges[0]})
            months.append(GroupMonth(*edges, _summary(values), _summary(running)))
    return GroupResult(group.name, tuple(results), tuple(included), tuple(months), center)


def forecast_batch(wells: Iterable[WellInput], groups: Iterable[Group], *,
                   cutoff: date, horizon: date, clock: Literal["calendar", "productive"],
                   time_unit: Literal["day", "month"], seed: int,
                   simulations: int = 1000) -> BatchResult:
    """Fit as of one cutoff and summarize independent paths within explicit groups."""
    if (type(cutoff) is not date or clock not in ("calendar", "productive")
            or time_unit not in ("day", "month")):
        raise WellkitError("batch requires a cutoff date, clock and time unit", code="invalid_batch")
    _validate_path_request(cutoff, horizon, seed, simulations)
    inputs, partition = _membership(wells, groups)
    seeds = {key: (seed + index) % 2**64 for index, key in enumerate(sorted(inputs))}
    results = tuple(_group_forecast(group, inputs, seeds, cutoff, horizon, clock, time_unit, simulations)
                    for group in partition)
    return BatchResult(cutoff, horizon, clock, time_unit, seed, simulations, results)


_warn_on_experimental_exports(__name__)
