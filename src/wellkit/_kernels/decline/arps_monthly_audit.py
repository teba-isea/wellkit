"""Describe the measured monthly inputs and the fitter's existing decisions."""

from calendar import monthrange
from datetime import date

from ..._errors import WellkitError
from ..production_clock import _months
from .arps_monthly import (
    MonthlyVolume,
    _first,
    _in_window,
    _next,
    _validate_volume,
    _validate_window,
)


def _calendar(history, start, stop):
    _validate_window(start, stop)
    if type(history) not in (list, tuple):
        raise WellkitError("invalid monthly history", code="invalid_observation")

    by_month = {}
    for index, row in enumerate(history):
        if not isinstance(row, MonthlyVolume):
            raise WellkitError("invalid monthly observation", code="invalid_observation")
        by_month.setdefault(_first(row.month), []).append((index, row))
    selected = {month: items for month, items in by_month.items()
                if _in_window(month, start, stop)}
    anchor = start or min(selected, default=None)
    last = max(selected, default=None)
    end = stop
    if end is None and last is not None and last != date.max.replace(day=1):
        end = _next(last)

    intervals = {}
    if anchor is not None and (end is not None or last is not None):
        intervals = dict(_months(anchor, end or date.max))
        if end is None:
            intervals[date.max.replace(day=1)] = None
    return by_month, selected, intervals, anchor, end


def _value_status(row):
    try:
        _validate_volume(row)
    except WellkitError as error:
        return error.code
    return "positive" if row.volume_bbl > 0 else "unknown_zero"


def _decision(status, admitted):
    if status == "positive":
        if not admitted:
            return "withheld", "fit_not_attempted"
        return "fit_input", "complete_positive"
    if status == "unknown_zero":
        return "excluded", "unreviewed_zero"
    return "excluded", status


def _ledger(history, *, start=None, stop=None, fit_inputs, fitted=None, error=None):
    by_month, selected, intervals, anchor, end = _calendar(history, start, stop)
    first_statuses = {month: _value_status(items[0][1]) for month, items in selected.items()}
    positives = sorted(month for month, status in first_statuses.items()
                       if status == "positive" and len(selected[month]) == 1)
    rows = []
    for month in sorted(by_month.keys() | intervals.keys()):
        in_window = month in intervals
        items = by_month.get(month, [(None, None)])
        for position, (index, row) in enumerate(items):
            status = "outside_window"
            if in_window:
                if row is None:
                    status = "missing"
                elif position:
                    status = "duplicate_month"
                else:
                    status = first_statuses[month]
                    if len(items) > 1 and status in ("positive", "unknown_zero"):
                        status = "duplicate_month"
            offset = None
            stop_offset = None
            if in_window and anchor is not None:
                offset = (month - anchor).days
                following = intervals[month]
                stop_offset = ((following - anchor).days if following is not None
                               else offset + monthrange(month.year, month.month)[1])
            original = row.volume_bbl if row is not None else None
            root_weight = fit_inputs.get(month)
            action, reason = _decision(status, month in fit_inputs)
            zero_position = None
            if status == "unknown_zero":
                if not positives:
                    zero_position = "all_zero"
                elif month < positives[0]:
                    zero_position = "leading"
                elif month > positives[-1]:
                    zero_position = "trailing"
                else:
                    zero_position = "interior"
            rows.append({
                "month": month.isoformat(),
                "input_index": index,
                "original_volume_bbl": original,
                "original_complete": row.complete if row is not None else None,
                "status": status,
                "action": action,
                "reason": reason,
                "effective_volume_bbl": original if action == "fit_input" else None,
                "elapsed_start_days": offset,
                "elapsed_stop_days": stop_offset,
                "zero_position": zero_position,
                "weight": 1 if action == "fit_input" and root_weight is None else None,
                "root_weight": root_weight,
            })
    return {
        "schema_version": 1,
        "stage": "monthly_decisions",
        "target": "measured_production",
        "clock": "calendar_days",
        "status": "fitted" if error is None else "abstained" if fit_inputs else "rejected",
        "code": error.code if error is not None else None,
        "message": str(error) if error is not None else None,
        "fit": fitted,
        "requested_start": start.isoformat() if start is not None else None,
        "requested_stop": stop.isoformat() if stop is not None else None,
        "anchor": anchor.isoformat() if anchor is not None else None,
        "stop": end.isoformat() if end is not None else None,
        "rows": rows,
    }
