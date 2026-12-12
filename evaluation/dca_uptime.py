"""DCA-004. Forecast calendar oil from known production hours, never future hours."""

import csv
from datetime import date
from io import StringIO
from math import fsum
from pathlib import Path
from runpy import run_path
from typing import NamedTuple

from wellkit import WellkitError, decline, production

base = run_path(str(Path(__file__).with_name("dca.py")))
end = base["_end"]
valid = base["_volume"]


class Observation(NamedTuple):
    month: date
    volume_bbl: float
    on_stream_hours: float | None

    @property
    def calendar_hours(self):
        return 24 * end(self.month).day


def read_csv(raw: bytes):
    reader = csv.reader(StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    series: dict[str, list[Observation]] = {}
    try:
        if next(reader, None) != ["well", *Observation._fields]:
            raise ValueError(
                "expected CSV header well,month,volume_bbl,on_stream_hours"
            )
        for row in reader:
            try:
                key, label, volume, hours = row
                month = date.fromisoformat(label)
                if not key or key.strip() != key or month.isoformat() != label:
                    raise ValueError
                obs = Observation(month, float(volume), float(hours) if hours else None)
            except ValueError as exc:
                raise ValueError(f"invalid input on line {reader.line_num}") from exc
            series.setdefault(key, []).append(obs)
    except csv.Error as exc:
        raise ValueError(f"invalid CSV on line {reader.line_num}") from exc
    if not series:
        raise ValueError("empty DCA dataset")
    return series


def pilot():
    """100 bbl per flowing day. Only availability changes."""
    series = {"steady": [], "recovery": [], "interruption": [], "unknown": []}
    for i in range(36):
        month = date(2022 + i // 12, i % 12 + 1, 1)
        days = end(month).day
        for name, rows in series.items():
            fraction = 0.5
            if name == "recovery" and i >= 24:
                fraction = 1.0
            if name == "interruption" and i == 23:
                fraction = 0.0
            hours = None if name == "unknown" else fraction * days * 24
            rows.append(Observation(month, 100 * days * fraction, hours))
    return series


def _paired(past, target, *, normalize):
    # Both arms see identical measurement dates, including any gaps in valid hours.
    eligible = [
        r for r in past if r.on_stream_hours is not None and r.on_stream_hours > 0
    ]
    recent = [r for r in past[-12:] if r.on_stream_hours is not None]
    cutoff = end(past[-1].month)
    report = {
        "as_of": cutoff.isoformat(),
        "policy": "uptime" if normalize else "matched",
        "model": "exp",
        "fit": None,
        "used_months": [r.month.isoformat() for r in eligible],
        "known_recent_months": len(recent),
        "availability": None,
        "full_uptime_bbl": None,
        "actual_bbl": [r.volume_bbl for r in target],
        "predicted_bbl": None,
        "mae_bbl": None,
        "bias_bbl": None,
    }
    if len(eligible) < 3:
        return dict(report, status="insufficient_exposure")
    factor = 1.0
    if normalize:
        if len(recent) < 6:
            return dict(report, status="insufficient_recent_hours")
        factor = fsum(
            r.on_stream_hours for r in recent if r.on_stream_hours is not None
        ) / sum(r.calendar_hours for r in recent)
        report["availability"] = factor
    try:
        history = []
        for row in eligible:
            volume = row.volume_bbl
            if normalize and row.on_stream_hours is not None:
                volume /= row.on_stream_hours / row.calendar_hours
                if not valid(volume):
                    return dict(report, status="fit_failed", error_code="numeric_range")
            history.append(decline.MonthlyVolume(row.month, volume))
        result = production.forecast_monthly(
            history, decline.Exponential(), as_of=cutoff, months=len(target)
        )
    except (ArithmeticError, WellkitError) as exc:
        return dict(report, status="fit_failed", error_code=base["_error_code"](exc))
    forecast = result.forecast
    if (
        not isinstance(result.fit, decline.MonthlyFit)
        or result.used_months != tuple(r.month for r in eligible)
        or result.volume_basis != "surface"
        or result.volume_unit != "bbl"
        or [r.month_end for r in forecast] != [cutoff, *(end(r.month) for r in target)]
        or forecast[0].volume_bbl != 0
        or not all(valid(r.volume_bbl) for r in forecast)
    ):
        return dict(report, status="invalid_forecast")
    scenario = [r.volume_bbl for r in forecast[1:]]
    predicted = [v * factor for v in scenario]
    errors = [v - r.volume_bbl for v, r in zip(predicted, target, strict=True)]
    try:
        mae = fsum(map(abs, errors)) / len(errors)
        bias = fsum(errors)
    except OverflowError:
        return dict(report, status="invalid_score")
    model = result.fit.model
    return dict(
        report,
        status="ok",
        predicted_bbl=predicted,
        mae_bbl=mae,
        bias_bbl=bias,
        full_uptime_bbl=scenario if normalize else None,
        fit={
            "anchor": model.anchor.isoformat(),
            "q0_bbl_day": model.q0_bbl_day,
            "decline_per_day": model.decline_per_day,
            "identification": result.fit.identification,
        },
    )


def backtest(history, *, first=18, horizon=6, step=6):
    if any(type(v) is not int or v <= 0 for v in (first, horizon, step)) or first < 12:
        raise ValueError("positive integer splits and twelve training months required")
    rows = list(history)
    if not all(isinstance(r, Observation) for r in rows):
        raise ValueError("expected monthly observations with production hours")
    volumes = base["_series"](
        decline.MonthlyVolume(r.month, r.volume_bbl) for r in rows
    )
    rows.sort(key=lambda r: r.month)
    for row in rows:
        hours = row.on_stream_hours
        if hours is not None and (
            not valid(hours)
            or hours > row.calendar_hours
            or (hours == 0 and row.volume_bbl > 0)
        ):
            raise ValueError("invalid production hours or positive oil at zero hours")
    if len(rows) < first + horizon:
        raise ValueError("insufficient history for a complete test horizon")
    records = []
    for n in range(first, len(rows) - horizon + 1, step):
        target = volumes[n : n + horizon]
        for policy in ("naive", "exp"):
            records.append(base["_evaluate"](policy, volumes[:n], target))
        for normalize in (False, True):
            records.append(_paired(rows[:n], target, normalize=normalize))
    return records
