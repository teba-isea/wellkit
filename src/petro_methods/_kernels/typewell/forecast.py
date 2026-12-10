"""Explicit-calendar forecast of monthly P50 volumes using public Arps APIs."""
from ..._errors import PetroMethodsError
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta
from math import isfinite
from typing import Iterable

from petro_methods._kernels.decline.arps_monthly import (
    ForecastRow, MonthlyVolume, Prepared, fit, forecast, prepare,
)
from petro_methods._kernels.decline.arps_general_fit import MonthlyFit, from_exponential
from petro_methods._kernels.typewell.statistics import OffsetValue, monthly_percentiles


class ForecastError(PetroMethodsError):
    """Invalid adapter input, with stable machine-readable code."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(f"{code}: {message}")


def _fail(code, message):
    raise ForecastError(code, message)


def _month(value):
    if type(value) is not date or value.day != 1:
        _fail("invalid_month", "expected datetime.date at calendar month start")
    return value


def _calendar_month(base, offset):
    index = (base.year - 1) * 12 + base.month - 1 + offset
    # December 9999 cannot be integrated over its complete calendar month.
    if not 0 <= index < 9999 * 12 - 1:
        _fail("calendar_domain", "full month lies outside supported date domain")
    year, month = divmod(index, 12)
    return date(year + 1, month + 1, 1)


@dataclass(frozen=True)
class P50History:
    month: date
    offset_months: int
    count: int
    volume_bbl: float | None


@dataclass(frozen=True)
class P50Forecast:
    history: tuple[P50History, ...]
    fit_data: Prepared
    fit_result: MonthlyFit
    projection: tuple[ForecastRow, ...]


def forecast_p50(observations: Iterable[OffsetValue], *, value_unit: str,
                 base_month: date, min_count: int, fit_start: date, fit_stop: date,
                 as_of: date, months: int,
                 max_decline_per_day: float = 1.0) -> P50Forecast:
    """Fit covered P50 full-month volumes in bbl over [fit_start, fit_stop).

    Month offset zero maps to the supplied base_month. Retain all available
    monthly P50 rows/counts in history; missing or uncovered P50s never become
    zero. Measured zeros inside the fit window reach Arps and fail its fit.
    Forecast reference must follow the fit window and all historical months.
    """
    if type(value_unit) is not str or value_unit != "bbl":
        _fail("unsupported_unit", "only full-month volumes in bbl are supported")
    _month(base_month)
    _month(fit_start)
    _month(fit_stop)
    if fit_start >= fit_stop:
        _fail("invalid_window", "fit_start must precede exclusive fit_stop")
    if type(as_of) is not date or as_of.day != monthrange(as_of.year, as_of.month)[1]:
        _fail("invalid_as_of", "expected datetime.date at calendar month end")
    if type(months) is not int or months < 0:
        _fail("invalid_months", "expected nonnegative integer horizon")
    if type(max_decline_per_day) not in (int, float):
        _fail("invalid_decline_limit", "expected positive finite number, excluding bool")
    try:
        valid_limit = isfinite(max_decline_per_day) and max_decline_per_day > 0
    except OverflowError:
        valid_limit = False
    if not valid_limit:
        _fail("invalid_decline_limit", "expected positive finite number")
    # Validate the final integral boundary, also for the initial rate-only row.
    boundary = (as_of.year - 1) * 12 + as_of.month + months
    if boundary >= 9999 * 12:
        _fail("calendar_domain", "projection boundary exceeds datetime.date domain")
    if as_of < fit_stop - timedelta(days=1):
        _fail("projection_overlap", "as_of must close the complete fit window")
    percentiles = monthly_percentiles(observations, min_count=min_count)
    history = tuple(P50History(_calendar_month(base_month, row.offset_months), row.offset_months,
                               row.count, row.p50) for row in percentiles)
    if as_of < history[-1].month:
        _fail("projection_overlap", "as_of precedes a historical month")
    selected = prepare(
        [MonthlyVolume(row.month, row.volume_bbl) for row in history
         if row.volume_bbl is not None], start=fit_start, stop=fit_stop,
    )
    fitted = from_exponential(fit(selected, max_decline_per_day=max_decline_per_day))
    projected = forecast(fitted.model, as_of=as_of, months=months)
    return P50Forecast(history, selected, fitted, projected)
