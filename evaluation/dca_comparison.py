"""Compare three monthly forecasts at explicit historical issuance dates."""

import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from io import StringIO
from math import fsum, isclose
from pathlib import Path
from runpy import run_path

from wellkit import WellkitError, decline, production

base = run_path(str(Path(__file__).with_name("dca.py")))
_end = base["_end"]
_volume = base["_volume"]
_error_code = base["_error_code"]
_MODEL = decline.Exponential()
_FORECAST_ERRORS = (WellkitError, ArithmeticError)


@dataclass(frozen=True)
class Observation:
    month: date
    volume_bbl: float | None
    available_on: date | None = None


@dataclass(frozen=True)
class Projection:
    volumes: list[float] | None = None
    fit: dict | None = None
    error_code: str | None = None


def _iso_date(label: str) -> date:
    day = date.fromisoformat(label)
    if day.isoformat() != label:
        raise ValueError("expected YYYY-MM-DD")
    return day


def read_csv(raw: bytes) -> dict[str, list[Observation]]:
    """Read one snapshot or a history of explicitly dated publications."""
    reader = csv.reader(StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    series: dict[str, list[Observation]] = {}
    seen = set()
    try:
        header = next(reader, None)
        columns = ["well", "month", "volume_bbl"]
        if header not in (columns, [*columns, "available_on"]):
            raise ValueError("expected CSV header well,month,volume_bbl[,available_on]")
        dated = len(header) == 4
        for row in reader:
            try:
                if len(row) != len(header):
                    raise ValueError
                well, label, value = row[:3]
                month = _iso_date(label)
                volume = float(value) if value else None
                available = _iso_date(row[3]) if dated else None
                if (
                    not well
                    or well.strip() != well
                    or month.day != 1
                    or (volume is not None and not _volume(volume))
                    or (volume == 0 and not Decimal(value).is_zero())
                    or (available is not None and available < _end(month))
                ):
                    raise ValueError
            except (InvalidOperation, ValueError) as exc:
                raise ValueError(
                    f"invalid DCA input on line {reader.line_num}"
                ) from exc
            key = well, month, available
            if key in seen:
                raise ValueError(f"duplicate DCA publication on line {reader.line_num}")
            seen.add(key)
            series.setdefault(well, []).append(Observation(month, volume, available))
    except csv.Error as exc:
        raise ValueError(f"invalid CSV on line {reader.line_num}") from exc
    if not series:
        raise ValueError("empty DCA dataset")
    return series


def pilot() -> dict[str, list[Observation]]:
    """Use the window study controls and add an incomplete constant-rate series."""
    series = {
        name: [Observation(row.month, row.volume_bbl) for row in rows]
        for name, rows in base["window_pilot"]().items()
    }
    series["incomplete"] = [
        Observation(row.month, None if i == 31 else row.volume_bbl)
        for i, row in enumerate(series["constant"][:33])
        if i != 30
    ]
    return series


def _month(day: date, offset: int) -> date:
    year, month = divmod((day.year - 1) * 12 + day.month - 1 + offset, 12)
    if not 0 <= year < date.max.year:
        raise ValueError("month is outside the calendar domain")
    return date(year + 1, month + 1, 1)


def _diagnostic(fit: decline.MonthlyFit | decline.FreeBMonthlyFit) -> dict:
    if not isinstance(fit, decline.MonthlyFit) or fit.model.b != 0:
        raise ValueError("expected an exponential monthly fit")
    return {
        "identification": fit.identification,
        "decline_per_day": fit.model.decline_per_day,
        "q0_bbl_day": fit.model.q0_bbl_day,
        "b": fit.model.b,
    }


def _curve(volumes: list[float], fit: dict) -> Projection:
    if not all(_volume(v) and v > 0 for v in volumes):
        return Projection(fit=fit, error_code="numeric_range")
    return Projection(volumes, fit)


def _persist(past, ends) -> Projection:
    if not past:
        return Projection(error_code="insufficient_data")
    last = past[-1]
    days = _end(last.month).day
    volumes = [last.volume_bbl * (end.day / days) for end in ends]
    if not all(map(_volume, volumes)):
        return Projection(error_code="numeric_range")
    return Projection(volumes)


def _projections(past, issued, ends) -> dict[str, Projection]:
    """Keep persistence and a usable original forecast if normalization fails."""
    reference = _persist(past, ends)
    try:
        result = production.compare_monthly(
            past, _MODEL, as_of=issued, months=len(ends)
        )
    except _FORECAST_ERRORS as exc:
        scaled = Projection(error_code=_error_code(exc))
        try:
            original = production.forecast_monthly(
                past, _MODEL, as_of=issued, months=len(ends)
            )
        except _FORECAST_ERRORS as original_error:
            raw = Projection(error_code=_error_code(original_error))
            return {"exp": raw, "rescaled": scaled, "naive": reference}
    else:
        original = result.fitted
        if (
            [row.month_end for row in result.rows] != ends
            or [row.fitted_bbl for row in result.rows]
            != [row.volume_bbl for row in original.forecast[1:]]
            or result.last_observed != past[-1]
            or reference.volumes is None
            or any(
                not isclose(row.persistence_bbl, expected, rel_tol=1e-12)
                for row, expected in zip(result.rows, reference.volumes, strict=True)
            )
        ):
            raise ValueError(
                "comparison disagrees with the fitted forecast, calendar or persistence"
            )
        scaled = _curve(
            [row.rescaled_bbl for row in result.rows],
            {
                **_diagnostic(original.fit),
                "last_fitted_bbl": result.last_fitted_bbl,
                "last_residual_bbl": result.last_residual_bbl,
                "scale_factor": result.scale_factor,
            },
        )
    if (
        [row.month_end for row in original.forecast] != [issued, *ends]
        or original.used_months != tuple(row.month for row in past)
        or original.volume_unit != "bbl"
        or original.volume_basis != "surface"
    ):
        raise ValueError(
            "forecast disagrees with the eligible history, calendar or units"
        )
    raw = _curve(
        [row.volume_bbl for row in original.forecast[1:]], _diagnostic(original.fit)
    )
    return {"exp": raw, "rescaled": scaled, "naive": reference}


def _total(values: list[float], divisor: int = 1) -> float:
    try:
        return fsum(values) / divisor
    except OverflowError:
        # An intermediate sum may overflow before cancellation or averaging.
        return float(sum(map(Fraction, values)) / divisor)


def _mae_delta(pred, reference, actual):
    """Bounds on MAE(model) minus MAE(reference), in bbl per month."""
    lower, upper = [], []
    for p, n, y in zip(pred, reference, actual, strict=True):
        if y is None:
            # An unknown total can attain either endpoint independently.
            lower.append(-abs(p - n))
            upper.append(abs(p - n))
            continue
        # Outside the interval, cancel y before subtracting the two losses.
        if y <= min(p, n):
            delta = p - n
        elif y >= max(p, n):
            delta = n - p
        else:
            delta = abs(p - y) - abs(n - y)
        lower.append(delta)
        upper.append(delta)
    return [_total(lower, len(actual)), _total(upper, len(actual))]


def _report(common, policy, runs: dict[str, Projection]) -> dict:
    projection = runs[policy]
    pred = projection.volumes
    actual = common["actual_bbl"]
    report: dict = dict(
        common,
        policy=policy,
        fit=projection.fit,
        predicted_bbl=pred,
        mae_bbl=None,
        bias_bbl=None,
        mae_delta_vs_naive_bbl=None,
        mae_delta_vs_exp_bbl=None,
    )
    if pred is None:
        return dict(report, status="fit_failed", error_code=projection.error_code)
    try:
        naive = runs["naive"].volumes
        fitted = runs["exp"].volumes
        if policy != "naive" and naive is not None:
            report["mae_delta_vs_naive_bbl"] = _mae_delta(pred, naive, actual)
        if policy == "rescaled" and fitted is not None:
            report["mae_delta_vs_exp_bbl"] = _mae_delta(pred, fitted, actual)
        if None in actual:
            return dict(report, status="incomplete_target")
        errors = [p - v for p, v in zip(pred, actual, strict=True)]
        mae = _total([abs(error) for error in errors], len(errors))
        bias = _total(errors)
    except OverflowError:
        return dict(
            report,
            status="invalid_score",
            mae_delta_vs_naive_bbl=None,
            mae_delta_vs_exp_bbl=None,
        )
    return dict(report, status="ok", mae_bbl=mae, bias_bbl=bias)


def backtest(
    history: list[Observation], *, issued_on: list[str], lag_months: int, horizon: int
) -> list[dict]:
    """Train at each cutoff and score against the final snapshot on exact dates."""
    if not hasattr(production, "compare_monthly"):
        raise ValueError("install a Wellkit build with production.compare_monthly")
    if type(lag_months) is not int or lag_months < 0:
        raise ValueError("lag_months must be a nonnegative integer")
    if type(horizon) is not int or horizon <= 0:
        raise ValueError("horizon must be a positive integer")
    issues = sorted(_iso_date(label) for label in issued_on)
    if (
        not issues
        or len(set(issues)) != len(issues)
        or any(d != _end(d) for d in issues)
    ):
        raise ValueError("issued_on requires unique ISO month ends")

    dated = any(row.available_on is not None for row in history)
    rows = sorted(history, key=lambda row: (row.month, row.available_on or date.min))
    # In chronological release order a later blank also replaces an earlier total.
    snapshot = {row.month: row.volume_bbl for row in rows}
    reports = []
    for issued in issues:
        as_of = _end(_month(issued, -lag_months))
        _month(issued, horizon + 1)  # Exclusive end required by the public API.
        ends = [_end(_month(issued, lead)) for lead in range(1, horizon + 1)]
        eligible = {
            row.month: row
            for row in rows
            if row.month <= as_of
            and (row.available_on is None or row.available_on <= issued)
        }
        past = [
            decline.MonthlyVolume(row.month, row.volume_bbl)
            for row in eligible.values()
            if row.volume_bbl is not None
        ]
        runs = _projections(past, issued, ends)
        last = past[-1] if past else None
        available = eligible[last.month].available_on if last else None
        common = {
            "issued_on": issued.isoformat(),
            "as_of": as_of.isoformat(),
            "input_format": "availability_dated" if dated else "snapshot",
            "last_observed_month": last.month.isoformat() if last else None,
            "last_available_on": available.isoformat() if available else None,
            "last_observed_bbl": last.volume_bbl if last else None,
            "train_months": len(past),
            "target_months": [end.isoformat() for end in ends],
            "actual_bbl": [snapshot.get(end.replace(day=1)) for end in ends],
        }
        reports.extend(_report(common, policy, runs) for policy in runs)
    return reports
