"""Filling short gaps of monthly history. See preview/docs/monthly-interpolation.md."""

from calendar import monthrange
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date
from itertools import groupby, pairwise
from math import isfinite
from typing import Literal

from wellkit import WellkitError
from wellkit.production_clock import MonthlyHistoryRow

from ._boundary import public as _public
from ._validation import _iterable

__all__ = ["HistoryEstimate", "HistoryInterpolation", "InterpolatedHistoryRow",
           "interpolate_monthly_history"]


def _next(month: date) -> date:
    if month.year == date.max.year and month.month == 12:
        raise WellkitError("month has no representable exclusive end", code="calendar_domain")
    return date(month.year + (month.month == 12), month.month % 12 + 1, 1)


def _divide(value, days):
    result = value / days
    if not isfinite(result) or (result == 0 and value > 0):
        raise WellkitError("normalized rate or fraction outside floating-point range",
                           code="numeric_range")
    return result


@dataclass(frozen=True)
class HistoryInterpolation:
    """Maximum run length and optional inference of missing exposure."""

    max_gap_months: int
    estimate_exposure: bool = False

    def __post_init__(self):
        if type(self.max_gap_months) is not int or self.max_gap_months < 1:
            raise WellkitError("max_gap_months must be a positive integer", code="invalid_history",
                               field="max_gap_months")
        if type(self.estimate_exposure) is not bool:
            raise WellkitError("estimate_exposure must be a boolean", code="invalid_history",
                               field="estimate_exposure")


@dataclass(frozen=True)
class HistoryEstimate:
    """One reconstructed value, its normalized rates, and its two measured anchors."""

    volume: float | None
    active_days: float | None
    calendar_rate: float
    active_rate: float
    anchor_months: tuple[date, date]


@dataclass(frozen=True)
class InterpolatedHistoryRow:
    """One measured row, unchanged, beside its estimate or the reason there is none."""

    observed: MonthlyHistoryRow
    estimate: HistoryEstimate | None = None
    interpolation_exclusion: Literal[
        "unbracketed", "gap_too_long", "exposure_out_of_bounds",
    ] | None = None


def _interpolation_role(row, policy):
    observed = row.observed
    month = observed.month
    if observed.calendar_days != monthrange(month.year, month.month)[1]:
        return "barrier"
    if observed.exclusion is None:
        return "anchor"
    if ((observed.exclusion == "missing_volume" and not observed.missing_exposure)
            or (observed.exclusion == "missing_exposure" and policy.estimate_exposure)):
        return "gap"
    return "barrier"


def _interpolate(row, left, right):
    weight = ((row.observed.calendar_age_days - left.observed.calendar_age_days)
              / (right.observed.calendar_age_days - left.observed.calendar_age_days))
    rate = (1 - weight) * left.observed.active_rate + weight * right.observed.active_rate
    if not isfinite(rate) or rate <= 0:
        raise WellkitError("interpolated rate outside floating-point range", code="numeric_range")

    observed = row.observed
    anchors = left.observed.month, right.observed.month
    if observed.missing_volume:
        volume = rate * observed.active_days
        if not isfinite(volume) or volume <= 0:
            raise WellkitError("interpolated volume outside floating-point range", code="numeric_range")
        estimate = HistoryEstimate(volume, None, _divide(volume, observed.calendar_days), rate, anchors)
    else:
        if rate < observed.calendar_rate:
            return replace(row, interpolation_exclusion="exposure_out_of_bounds")
        active_days = _divide(observed.volume, rate)
        if active_days > observed.calendar_days:
            return replace(row, interpolation_exclusion="exposure_out_of_bounds")
        estimate = HistoryEstimate(None, active_days, observed.calendar_rate, rate, anchors)
    return replace(row, estimate=estimate)


def _interpolate_gaps(rows, policy):
    roles = [_interpolation_role(row, policy) for row in rows]
    for role, run in groupby(enumerate(roles), key=lambda item: item[1]):
        if role != "gap":
            continue
        start, _ = next(run)
        stop = start + 1 + sum(1 for _ in run)
        if start == 0 or stop == len(rows) or roles[start - 1] != "anchor" or roles[stop] != "anchor":
            for index in range(start, stop):
                rows[index] = replace(rows[index], interpolation_exclusion="unbracketed")
        elif stop - start > policy.max_gap_months:
            for index in range(start, stop):
                rows[index] = replace(rows[index], interpolation_exclusion="gap_too_long")
        else:
            left, right = rows[start - 1], rows[stop]
            for index in range(start, stop):
                rows[index] = _interpolate(rows[index], left, right)


def interpolate_monthly_history(
    rows: Iterable[MonthlyHistoryRow], *, interpolation: HistoryInterpolation,
) -> tuple[InterpolatedHistoryRow, ...]:
    """Estimate short gaps between measured months. Measured rows are never altered."""
    if not isinstance(interpolation, HistoryInterpolation):
        raise WellkitError("expected HistoryInterpolation", code="invalid_history",
                           field="interpolation")
    observed = tuple(_iterable(rows, "rows", code="invalid_history"))
    if (not all(isinstance(row, MonthlyHistoryRow) for row in observed)
            or any(right.month != _next(left.month) for left, right in pairwise(observed))):
        raise WellkitError("rows must be consecutive months from prepare_monthly_history",
                           code="invalid_history", field="rows")
    filled = [InterpolatedHistoryRow(row) for row in observed]
    _interpolate_gaps(filled, interpolation)
    return tuple(filled)


_public(__name__)
