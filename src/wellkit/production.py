"""Fit and forecast surface oil volumes with one explicit calendar cutoff."""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date

from . import decline
from ._errors import WellkitError
from ._kernels.decline.arps_monthly import _forecast_start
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
    stop = _forecast_start(as_of, months)
    observations = tuple(_iterable(history, "history", code="invalid_observation"))
    try:
        fit = decline.fit_monthly(observations, model, start=start, stop=stop)
        forecast = decline.forecast(fit.model, as_of=as_of, months=months)
    except WellkitError:
        raise
    except OverflowError as exc:
        raise WellkitError("unrepresentable fit or projection", code="numeric_range") from exc
    except (TypeError, ValueError) as exc:
        raise WellkitError("invalid fit or projection", code="invalid_input") from exc

    used = []
    excluded = []
    for observation in observations:
        if fit.model.anchor <= observation.month < stop:
            used.append(observation.month)
        else:
            excluded.append(observation.month)
    return MonthlyForecast(fit, tuple(sorted(used)), tuple(sorted(excluded)), forecast)
