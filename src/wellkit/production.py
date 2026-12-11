"""Fit and forecast surface oil volumes with one explicit calendar cutoff."""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta

from . import decline
from ._errors import WellkitError
from ._validation import _iterable

__all__ = ["MonthlyForecast", "forecast_monthly"]


@dataclass(frozen=True)
class MonthlyForecast:
    """The fitted history, excluded month labels, and projection from the cutoff."""

    fit: decline.MonthlyFit | decline.FreeBMonthlyFit
    used_months: tuple[date, ...]
    excluded_months: tuple[date, ...]
    forecast: tuple[decline.ForecastRow, ...]
    volume_unit: str = field(default="bbl", init=False)
    rate_unit: str = field(default="bbl/d", init=False)
    volume_basis: str = field(default="surface", init=False)


def forecast_monthly(
    history: Iterable[decline.MonthlyVolume],
    model: decline.Exponential | decline.Hyperbolic | decline.FreeB,
    *,
    as_of: date,
    months: int,
    start: date | None = None,
) -> MonthlyForecast:
    """Fit complete months through as_of and project months after that month end.

    start is an optional inclusive month start. The first forecast row marks
    as_of with zero incremental and cumulative production.
    """
    if type(as_of) is not date or as_of == date.max:
        raise WellkitError("as_of must be a date with a representable next day")
    stop = as_of + timedelta(days=1)
    if stop.day != 1:
        raise WellkitError("as_of must be a month end")
    if type(months) is not int or months < 0:
        raise WellkitError("months must be a nonnegative integer")
    if months > (date.max.year - stop.year) * 12 + 12 - stop.month:
        raise WellkitError("forecast end exceeds the calendar domain")

    observations = tuple(_iterable(history, "history"))
    try:
        fit = decline.fit_monthly(observations, model, start=start, stop=stop)
        forecast = decline.forecast(fit.model, as_of=as_of, months=months)
    except WellkitError:
        raise
    except (TypeError, ValueError, OverflowError) as exc:
        raise WellkitError("invalid or unrepresentable fit or projection") from exc

    used = []
    excluded = []
    for observation in observations:
        if fit.model.anchor <= observation.month < stop:
            used.append(observation.month)
        else:
            excluded.append(observation.month)
    return MonthlyForecast(fit, tuple(sorted(used)), tuple(sorted(excluded)), forecast)
