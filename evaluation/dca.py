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
        return [rate * end.day for end in ends], None

    cutoff = _end(past[-1].month)
    result = production.forecast_monthly(
        past, MODELS[model], as_of=cutoff, months=len(ends)
    )
    if (
        not isinstance(result.fit, decline.MonthlyFit)
        or result.used_months != tuple(row.month for row in past)
        or result.volume_unit != "bbl"
        or result.volume_basis != "surface"
        or [row.month_end for row in result.forecast] != [cutoff, *ends]
        or result.forecast[0].volume_bbl != 0
    ):
        return None
    return [row.volume_bbl for row in result.forecast[1:]], {
        "identification": result.fit.identification,
        "decline_per_day": result.fit.model.decline_per_day,
        "q0_bbl_day": result.fit.model.q0_bbl_day,
        "b": result.fit.model.b,
    }


def _error_code(exc: Exception) -> str | None:
    if isinstance(exc, WellkitError) and exc.code is not None:
        return exc.code
    if isinstance(exc, ArithmeticError):
        return "numeric_range"
    return None


def _failed_codes(runs) -> dict[str, str | None]:
    return {
        name: row.get("error_code")
        for name, row in runs.items()
        if row["status"] != "ok"
    }


def _evaluate(model, past, target) -> dict:
    ends = [_end(row.month) for row in target]
    actual = [row.volume_bbl for row in target]
    report = {
        "as_of": _end(past[-1].month).isoformat(),
        "policy": model,
        "model": model,
        "fit": None,
        "actual_bbl": actual,
        "predicted_bbl": None,
        "mae_bbl": None,
        "bias_bbl": None,
        "validation_mae_bbl": None,
    }
    try:
        forecast = _predict(model, past, ends)
    except (WellkitError, ArithmeticError) as exc:
        return dict(report, status="fit_failed", error_code=_error_code(exc))
    if forecast is None:
        return dict(report, status="invalid_forecast")
    pred, fit = forecast
    if not all(map(_volume, pred)):
        return dict(report, status="invalid_forecast")
    errors = [p - v for p, v in zip(pred, actual, strict=True)]
    try:
        mae = fsum(map(abs, errors)) / len(errors)
        bias = fsum(errors)
    except OverflowError:
        return dict(report, status="invalid_score")
    return dict(
        report, status="ok", fit=fit, predicted_bbl=pred, mae_bbl=mae, bias_bbl=bias
    )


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
        inner = {name: _evaluate(name, train, validation) for name in MODELS}
        losses = {name: row["mae_bbl"] for name, row in inner.items()}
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
                fit=None,
                predicted_bbl=None,
                mae_bbl=None,
                bias_bbl=None,
                validation_error_codes=_failed_codes(inner),
            )
            selection.pop("error_code", None)
        else:
            selection = runs[winner]
        reports.append(dict(selection, policy="select", validation_mae_bbl=losses))
    return reports


def pilot():
    """Independent integrals for the first synthetic DCA study, in surface bbl."""
    from math import exp

    dates = [date(2022 + i // 12, i % 12 + 1, 1) for i in range(31)]
    days = [(month - dates[0]).days for month in dates]
    totals = {
        "exp": [50000 * (1 - exp(-t / 500)) for t in days],
        "hyp": [100000 * t / (1000 + t) for t in days],
    }
    series = {}
    for name, cumulative in totals.items():
        series[name] = [
            decline.MonthlyVolume(dates[i], b - a)
            for i, (a, b) in enumerate(pairwise(cumulative))
        ]
    series["step"] = [
        decline.MonthlyVolume(r.month, r.volume_bbl * (0.6 if i >= 24 else 1))
        for i, r in enumerate(series["hyp"])
    ]
    return series


def read_csv(raw: bytes):
    """One complete oil volume per identifier and calendar month."""
    import csv
    from io import StringIO

    reader = csv.reader(StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    series: dict[str, list[decline.MonthlyVolume]] = {}
    try:
        if next(reader, None) != ["well", "month", "volume_bbl"]:
            raise ValueError("expected CSV header well,month,volume_bbl")
        for row in reader:
            try:
                key, label, value = row
                month = date.fromisoformat(label)
                if not key or key.strip() != key or month.isoformat() != label:
                    raise ValueError
                measurement = decline.MonthlyVolume(month, float(value))
            except ValueError as exc:
                raise ValueError(
                    f"invalid DCA input on line {reader.line_num}"
                ) from exc
            series.setdefault(key, []).append(measurement)
    except csv.Error as exc:
        raise ValueError(f"invalid CSV on line {reader.line_num}") from exc
    if not series:
        raise ValueError("empty DCA dataset")
    return series


def _window_runs(past, target):
    """Exponential fits in tie-break order, all ending at the same cutoff."""
    runs = {}
    for policy, history in (("exp", past), ("exp12", past[-12:]), ("exp6", past[-6:])):
        runs[policy] = dict(
            _evaluate("exp", history, target),
            policy=policy,
            fit_start=history[0].month.isoformat(),
            train_months=len(history),
        )
    return runs


def backtest_windows(
    history: Iterable[decline.MonthlyVolume],
    *,
    first: int = 18,
    horizon: int = 6,
    step: int = 6,
) -> list[dict]:
    """Vary only the history used for exponential decline at each origin.

    Choose on the final known horizon. An exact tie favors full history,
    then twelve months, then six. A failed inner forecast blocks selection.
    """
    if any(type(k) is not int or k <= 0 for k in (first, horizon, step)):
        raise ValueError(
            "first, horizon and step must be positive integer month counts"
        )
    if first < horizon + 12:
        raise ValueError(
            "inner window comparison requires twelve months before validation"
        )
    rows = _series(history)
    if len(rows) < first + horizon:
        raise ValueError("insufficient history for a complete test horizon")

    reports = []
    for n in range(first, len(rows) - horizon + 1, step):
        past = rows[:n]
        inner = _window_runs(past[:-horizon], past[-horizon:])
        losses = {name: row["mae_bbl"] for name, row in inner.items()}
        winner = (
            None if None in losses.values() else min(losses, key=losses.__getitem__)
        )

        target = rows[n : n + horizon]
        naive = dict(
            _evaluate("naive", past[-1:], target),
            fit_start=past[-1].month.isoformat(),
            train_months=1,
        )
        runs = _window_runs(past, target)
        reports.extend((naive, runs["exp"], runs["exp6"], runs["exp12"]))
        if winner is None:
            selection = dict(
                runs["exp"],
                status="selection_failed",
                model=None,
                fit=None,
                fit_start=None,
                train_months=None,
                predicted_bbl=None,
                mae_bbl=None,
                bias_bbl=None,
                validation_error_codes=_failed_codes(inner),
            )
            selection.pop("error_code", None)
        else:
            selection = runs[winner]
        reports.append(
            dict(selection, policy="select_window", validation_mae_bbl=losses)
        )
    return reports


def window_pilot():
    """Three complete 2022–2024 surface-oil histories, derived independently."""
    from math import exp

    dates = [date(2022 + i // 12, i % 12 + 1, 1) for i in range(37)]
    series = {"constant": [], "step": [], "exp": []}
    for i, (start, stop) in enumerate(pairwise(dates)):
        days = (stop - start).days
        series["constant"].append(decline.MonthlyVolume(start, 100 * days))
        rate = 100 if i < 18 else 60
        series["step"].append(decline.MonthlyVolume(start, rate * days))
        # Integral of 100 exp(-t/500) over this calendar month.
        a, b = (start - dates[0]).days, (stop - dates[0]).days
        volume = 50000 * (exp(-a / 500) - exp(-b / 500))
        series["exp"].append(decline.MonthlyVolume(start, volume))
    return series
