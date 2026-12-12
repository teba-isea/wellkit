"""Expanding-origin checks for one complete surface-oil series (calendar bbl)."""

from calendar import monthrange
from collections.abc import Iterable
from datetime import date
from itertools import pairwise
from math import fsum, isfinite

from wellkit import WellkitError, decline, production

MODELS = {"exp": decline.Exponential(), "hyp": decline.Hyperbolic(b=0.5)}


def _end(month: date) -> date:
    return month.replace(day=monthrange(month.year, month.month)[1])


def _volume(value) -> bool:
    try:
        return type(value) in (float, int) and isfinite(value) and value >= 0
    except OverflowError:
        return False


def _series(history):
    rows = list(history)
    for row in rows:
        if (
            not isinstance(row, decline.MonthlyVolume)
            or type(row.month) is not date
            or row.month.day != 1
            or row.complete is not True
            or not _volume(row.volume_bbl)
        ):
            raise ValueError(
                "expected complete month starts with finite nonnegative bbl"
            )
    rows.sort(key=lambda row: row.month)
    for a, b in pairwise(rows):
        if (b.month - _end(a.month)).days != 1:
            raise ValueError("expected one record for each consecutive calendar month")
    return rows


def _predict(model, past, ends):
    if model == "naive":
        last = past[-1]
        rate = last.volume_bbl / _end(last.month).day
        return [rate * end.day for end in ends]

    cutoff = _end(past[-1].month)
    result = production.forecast_monthly(
        past, MODELS[model], as_of=cutoff, months=len(ends)
    )
    if (
        result.used_months != tuple(row.month for row in past)
        or result.volume_unit != "bbl"
        or result.volume_basis != "surface"
        or [row.month_end for row in result.forecast] != [cutoff, *ends]
        or result.forecast[0].volume_bbl != 0
    ):
        return None
    return [row.volume_bbl for row in result.forecast[1:]]


def _evaluate(model, past, target) -> dict:
    ends = [_end(row.month) for row in target]
    actual = [row.volume_bbl for row in target]
    report = {
        "as_of": _end(past[-1].month).isoformat(),
        "policy": model,
        "model": model,
        "actual_bbl": actual,
        "predicted_bbl": None,
        "mae_bbl": None,
        "bias_bbl": None,
        "validation_mae_bbl": None,
    }
    try:
        pred = _predict(model, past, ends)
    except (WellkitError, ArithmeticError):
        return dict(report, status="fit_failed")
    if pred is None or not all(map(_volume, pred)):
        return dict(report, status="invalid_forecast")
    errors = [p - v for p, v in zip(pred, actual, strict=True)]
    try:
        mae = fsum(map(abs, errors)) / len(errors)
        bias = fsum(errors)
    except OverflowError:
        return dict(report, status="invalid_score")
    return dict(report, status="ok", predicted_bbl=pred, mae_bbl=mae, bias_bbl=bias)


def backtest(
    history: Iterable[decline.MonthlyVolume],
    *,
    first: int = 18,
    horizon: int = 6,
    step: int = 6,
) -> list[dict]:
    """Return four policy records per complete horizon, retaining failed fits.

    Each origin uses the first n months for refitting. The selector holds out
    the final horizon of that prefix to compare both models on identical dates.
    Positive bias means cumulative overprediction in surface barrels.
    """
    if any(type(k) is not int or k <= 0 for k in (first, horizon, step)):
        raise ValueError(
            "first, horizon and step must be positive integer month counts"
        )
    if first < horizon + 3:
        raise ValueError("inner fit requires at least three months before validation")
    rows = _series(history)
    if len(rows) < first + horizon:
        raise ValueError("insufficient history for a complete test horizon")

    reports = []
    for n in range(first, len(rows) - horizon + 1, step):
        past = rows[:n]
        train, validation = past[:-horizon], past[-horizon:]
        losses = {
            name: _evaluate(name, train, validation)["mae_bbl"] for name in MODELS
        }
        winner = None
        if None not in losses.values():
            winner = "exp" if losses["exp"] <= losses["hyp"] else "hyp"

        target = rows[n : n + horizon]
        # The selected model's full-prefix refit is also its fixed-policy run.
        runs = {name: _evaluate(name, past, target) for name in ("naive", *MODELS)}
        reports.extend(runs.values())
        if winner is None:
            selection = dict(
                runs["exp"],
                status="selection_failed",
                model=None,
                predicted_bbl=None,
                mae_bbl=None,
                bias_bbl=None,
            )
        else:
            selection = runs[winner]
        reports.append(dict(selection, policy="select", validation_mae_bbl=losses))
    return reports
