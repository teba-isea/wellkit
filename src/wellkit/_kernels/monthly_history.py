"""Release-isolated history windows with optional bounded interpolation."""

from calendar import monthrange
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date
from itertools import groupby
from math import isfinite
from typing import Literal

from .._errors import WellkitError
from .._validation import _iterable
from .production_clock import (
    HistoryRow, MonthlyReport, _divide, _history_at_release, prepare_monthly_history,
)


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
class PreparedHistoryRow:
    """Original 5U observations, window-local ages, and estimate diagnostics."""

    observed: HistoryRow
    calendar_age_days: float
    productive_age_days: float | None
    exclusion: Literal[
        "missing_report", "closed", "measured_zero", "incomplete_coverage",
        "missing_volume", "missing_exposure",
    ] | None
    restart: bool
    estimate: HistoryEstimate | None = None
    interpolation_exclusion: Literal[
        "unbracketed", "gap_too_long", "exposure_out_of_bounds",
    ] | None = None


@dataclass(frozen=True)
class HistoryWindow:
    """One date window and its inclusive release date."""

    start: date
    stop: date
    as_of: date
    rows: tuple[PreparedHistoryRow, ...]


@dataclass(frozen=True)
class PreparedHistory:
    """Issue-time training history and optional later measured targets."""

    training: HistoryWindow
    validation: HistoryWindow | None


def _exclusion(row):
    if row.reported_through is None:
        return "missing_report"
    if row.closed:
        return "closed"
    if row.measured_zero:
        return "measured_zero"
    if row.incomplete_coverage:
        return "incomplete_coverage"
    if row.missing_volume:
        return "missing_volume"
    if row.missing_exposure:
        return "missing_exposure"
    return None


def _prepare_rows(history):
    rows = []
    seen_eligible = gap = False
    for observed in history:
        exclusion = _exclusion(observed)
        cumulative = observed.cumulative_active_days
        rows.append(PreparedHistoryRow(
            observed=observed,
            calendar_age_days=observed.elapsed_days - observed.calendar_days / 2,
            productive_age_days=None if cumulative is None else cumulative - observed.active_days / 2,
            exclusion=exclusion,
            restart=exclusion is None and gap and seen_eligible,
        ))
        gap = exclusion is not None
        seen_eligible |= not gap
    return rows


def _interpolation_role(row, policy):
    observed = row.observed
    month = observed.month
    if observed.calendar_days != monthrange(month.year, month.month)[1]:
        return "barrier"
    if row.exclusion is None:
        return "anchor"
    if ((row.exclusion == "missing_volume" and not observed.missing_exposure)
            or (row.exclusion == "missing_exposure" and policy.estimate_exposure)):
        return "gap"
    return "barrier"


def _interpolate(row, left, right):
    weight = ((row.calendar_age_days - left.calendar_age_days)
              / (right.calendar_age_days - left.calendar_age_days))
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


def prepare_monthly_windows(
    reports: Iterable[MonthlyReport], *, start: date, cutoff: date,
    validation_end: date | None = None, validation_as_of: date | None = None,
    interpolation: HistoryInterpolation | None = None,
) -> PreparedHistory:
    """Prepare issue-time history and optional measured validation on distinct releases."""
    if interpolation is not None and not isinstance(interpolation, HistoryInterpolation):
        raise WellkitError("expected HistoryInterpolation", code="invalid_history", field="interpolation")
    split = validation_end is not None or validation_as_of is not None
    if split:
        if (type(cutoff) is not date or cutoff.day != 1
                or type(validation_end) is not date or validation_end.day != 1
                or type(validation_as_of) is not date
                or not cutoff < validation_end <= validation_as_of):
            raise WellkitError("validation needs ordered month boundaries and a release date",
                               code="invalid_history")
        reports = tuple(_iterable(reports, "reports", code="invalid_history"))

    training_rows = _prepare_rows(prepare_monthly_history(reports, start=start, cutoff=cutoff))
    validation = None
    if split:
        validation_rows = _prepare_rows(_history_at_release(reports, cutoff, validation_end, validation_as_of))
        validation = HistoryWindow(cutoff, validation_end, validation_as_of, tuple(validation_rows))
    if interpolation is not None:
        _interpolate_gaps(training_rows, interpolation)
    return PreparedHistory(HistoryWindow(start, cutoff, cutoff, tuple(training_rows)), validation)
