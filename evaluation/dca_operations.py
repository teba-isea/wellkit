"""DCA-003. Compare calendar oil forecasts using only data known at each origin."""

from dataclasses import replace
from math import fsum, isfinite, log
from pathlib import Path
from runpy import run_path

from wellkit import decline

base = run_path(str(Path(__file__).with_name("dca.py")))
weighted_model = run_path(str(Path(__file__).with_name("dca_weighted.py")))[
    "weighted_model"
]
read_csv = base["read_csv"]


def pilot():
    """Known smooth, level-shift and interruption histories, all in surface bbl."""
    samples = base["window_pilot"]()
    interrupted = samples["constant"].copy()
    interrupted[16:18] = [replace(r, volume_bbl=0) for r in interrupted[16:18]]
    samples["interruption"] = interrupted
    return samples


def _interruptions(past):
    events = []
    for row in past:
        if row.volume_bbl == 0:
            if not events or events[-1]["positive_again"] is not None:
                events.append(
                    {"zero_from": row.month.isoformat(), "positive_again": None}
                )
        elif events and events[-1]["positive_again"] is None:
            events[-1]["positive_again"] = row.month.isoformat()
    return events


def _break_index(past):
    """Compare one exponential to two with a common residual variance."""
    n = len(past)
    if n < 12:
        return 0

    def loss(rows):
        fit = decline.fit_monthly(rows, decline.Exponential())
        return fit.sse_bbl2

    whole = loss(past)
    floor = 1e-20 * fsum(r.volume_bbl**2 for r in past)
    if whole <= floor:
        return 0
    split, index = min((loss(past[:i]) + loss(past[i:]), i) for i in range(6, n - 5))
    # The split adds a rate, decline and date. Exact ties retain the full suffix.
    gain = n * (log(whole) - log(max(split, floor)))
    return index if gain > 3 * log(n) else 0


def _derived(template, policy, prediction, fit=None):
    """Score a derived forecast without inheriting baseline scores or parameters."""
    record = dict(
        template,
        policy=policy,
        model=policy,
        fit=fit,
        predicted_bbl=None,
        mae_bbl=None,
        bias_bbl=None,
    )
    record.pop("error_code", None)
    if prediction is None:
        return dict(record, status="component_failed")
    if not all(base["_volume"](v) for v in prediction):
        return dict(record, status="invalid_forecast")
    errors = [p - y for p, y in zip(prediction, template["actual_bbl"], strict=True)]
    try:
        mae = fsum(map(abs, errors)) / len(errors)
        bias = fsum(errors)
    except OverflowError:
        return dict(record, status="invalid_score")
    if not isfinite(mae) or not isfinite(bias):
        return dict(record, status="invalid_score")
    return dict(
        record, predicted_bbl=prediction, status="ok", mae_bbl=mae, bias_bbl=bias
    )


def _weighted(past, target, template):
    try:
        model = weighted_model(past, half_life=12.0)
        cutoff = base["_end"](past[-1].month)
        rows = decline.forecast(model, as_of=cutoff, months=len(target))
    except (ValueError, ArithmeticError) as exc:
        return dict(
            _derived(template, "weighted", None),
            status="fit_failed",
            error_code=base["_error_code"](exc),
        )
    ends = [cutoff, *(base["_end"](r.month) for r in target)]
    if [r.month_end for r in rows] != ends or rows[0].volume_bbl != 0:
        return dict(_derived(template, "weighted", None), status="invalid_forecast")
    fit = {
        "half_life_months": 12,
        "decline_per_day": model.decline_per_day,
        "q0_bbl_day": model.q0_bbl_day,
        "b": model.b,
    }
    return _derived(template, "weighted", [r.volume_bbl for r in rows[1:]], fit)


def _origin(past, target):
    evaluate = base["_evaluate"]
    yield evaluate("naive", past, target)
    runs = base["_window_runs"](past, target)
    full = runs["exp"]
    yield full

    events = _interruptions(past)
    start = max((i + 1 for i, r in enumerate(past) if r.volume_bbl == 0), default=0)
    suffix = past[start:]
    if len(suffix) < 3:
        restart = dict(
            _derived(full, "restart", None),
            model=None,
            status="insufficient_positive_history",
        )
    else:
        restart = evaluate("exp", suffix, target) if start else full
    restart = dict(
        restart,
        policy="restart",
        interruptions=events,
        train_months=len(suffix),
        fit_start=suffix[0].month.isoformat() if suffix else None,
    )
    yield restart

    segment = dict(restart, policy="segment", break_month=None)
    if restart["status"] == "ok":
        try:
            index = _break_index(suffix)
        except (ValueError, ArithmeticError) as exc:
            segment.update(
                status="screen_failed",
                error_code=base["_error_code"](exc),
                predicted_bbl=None,
                mae_bbl=None,
                bias_bbl=None,
                fit=None,
            )
        else:
            if index:
                recent = suffix[index:]
                month = recent[0].month.isoformat()
                segment = dict(
                    evaluate("exp", recent, target),
                    policy="segment",
                    interruptions=events,
                    break_month=month,
                    fit_start=month,
                    train_months=len(recent),
                )
    yield segment
    yield _weighted(past, target, full)

    predictions = [r["predicted_bbl"] for r in runs.values()]
    blend = None
    if None not in predictions:
        blend = [
            fsum(v / 3 for v in triple) for triple in zip(*predictions, strict=True)
        ]
    combined = dict(
        _derived(full, "blend", blend),
        fit_start=None,
        train_months=None,
        component_statuses={k: r["status"] for k, r in runs.items()},
    )
    if blend is None:
        combined["component_error_codes"] = base["_failed_codes"](runs)
    yield combined


def backtest(history, *, first=18, horizon=6, step=6):
    """One row per policy and complete origin. Never pass targets to fitters."""
    if any(type(v) is not int or v <= 0 for v in (first, horizon, step)) or first < 12:
        raise ValueError(
            "positive integer splits and at least twelve training months required"
        )
    rows = base["_series"](history)
    if len(rows) < first + horizon:
        raise ValueError("insufficient history for a complete test horizon")
    return [
        record
        for n in range(first, len(rows) - horizon + 1, step)
        for record in _origin(rows[:n], rows[n : n + horizon])
    ]
