"""THM fit of monthly average rates from the first peak, for the forecast with fallback."""

from dataclasses import dataclass
from datetime import date
from math import expm1, log1p
from typing import Literal

from ..._errors import WellkitError
from ._least_squares import dependencies, solve
from .arps_monthly import (
    ForecastRow, _finite_number, _forecast_start, _next, _reject_missing_months,
    forecast as _forecast, prepare as _prepare,
)
from .segmented_thm import SegmentedTHM

_PARAMETERS = ("q0_bbl_day", "annual_secant", "final_b", "telf_days")
_SHAPE_BOUNDS = ((1e-6, 0.8), (0.5, 1.5), (5.0, 50.0))
_LOG_OFFSET_BBL_DAY = 1e-6
_LOSS_SCALE = 0.35
_MAX_NFEV = 400
_RECIPE_P_Q0_BOUNDS_BBL_DAY = (10.0, 10000.0)
_RECIPE_P_SEED = 20261220
_RECIPE_P_STDDEV = 1e-6


@dataclass(frozen=True)
class MonthlyTHMFit:
    """Forecast months, and the fitted parameters with those that rest on a bound."""

    forecast: tuple[ForecastRow, ...]
    parameters: tuple[tuple[str, float], ...]
    active_bounds: tuple[tuple[str, Literal["lower", "upper"]], ...]


@dataclass(frozen=True)
class _CalendarCurve:
    origin: date
    offset_days: float
    curve: SegmentedTHM

    def rate(self, at: date) -> float:
        return self.curve.rate((at - self.origin).days - self.offset_days)

    def volume(self, start: date, stop: date) -> float:
        days = (start - self.origin).days - self.offset_days
        return self.curve.volume(days, days + (stop - start).days)


def _curve(params: tuple[float, ...]) -> SegmentedTHM:
    q0, annual, b, telf = params
    decline = expm1(-2 * log1p(-annual)) / (2 * 365.25)
    if decline == 0:
        raise WellkitError("annual secant decline rounds to zero per day", code="numeric_range")
    return SegmentedTHM(q0_bbl_day=q0, decline_per_day=decline, final_b=b, telf_days=telf)


def _solve(ages, rates, q0_bounds, *, recipe_p):
    if len(rates) < len(_PARAMETERS) or max(rates) <= 0:
        raise WellkitError("fit requires at least as many months as parameters and a positive rate",
                           code="insufficient_data")
    np, _, least_squares = dependencies("monthly fitting")

    observed = np.asarray(rates, dtype=np.float64)
    lower, upper = np.asarray((q0_bounds, *_SHAPE_BOUNDS), dtype=np.float64).T
    # Each fit keeps the rounding of its own midpoint, so that its volumes do not move.
    midpoint = np.mean((lower, upper), axis=0) if recipe_p else lower + (upper - lower) / 2

    def residuals(params):
        curve = _curve(tuple(map(float, params)))
        return target - np.log(np.asarray([curve.rate(age) for age in ages]) + _LOG_OFFSET_BBL_DAY)

    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            if recipe_p:
                rng = np.random.Generator(np.random.PCG64(_RECIPE_P_SEED))
                observed = observed * rng.normal(1, _RECIPE_P_STDDEV, len(observed))
            target = np.log(observed + _LOG_OFFSET_BBL_DAY)
            opt = solve(np, least_squares, residuals, midpoint, (lower, upper), label="monthly fit",
                        max_nfev=_MAX_NFEV, loss="soft_l1", scale=_LOSS_SCALE)
    except WellkitError:
        raise
    except (ValueError, ArithmeticError, np.linalg.LinAlgError) as exc:
        raise WellkitError(f"monthly fit failed: {exc}", code="fit_failed") from exc
    values = tuple(map(float, opt.x))
    return _curve(values), tuple(zip(_PARAMETERS, values, strict=True)), tuple(
        (name, "lower" if flag < 0 else "upper")
        for name, flag in zip(_PARAMETERS, opt.active_mask, strict=True) if flag)


def fit_first_peak(history, *, as_of, months, q0_bounds_bbl_day=None) -> MonthlyTHMFit:
    """Fit from the first highest rate and forecast the months after as_of.

    Without ``q0_bounds_bbl_day`` this is Recipe P: fixed bounds and a seeded perturbation of the
    rates. Reported zeros stay in the fit and a missing month refuses it.
    """
    cutoff = _forecast_start(as_of, months)
    recipe_p = q0_bounds_bbl_day is None
    low, high = _RECIPE_P_Q0_BOUNDS_BBL_DAY if recipe_p else q0_bounds_bbl_day
    if not (_finite_number(low) and _finite_number(high) and 0 < low < high):
        raise WellkitError("q0_bounds_bbl_day must be finite, positive and increasing",
                           code="invalid_bounds", field="q0_bounds_bbl_day")
    rows = _prepare(history, stop=cutoff).observations
    lengths = tuple((_next(row.month) - row.month).days for row in rows)
    rates = tuple(float(row.volume_bbl) / length for row, length in zip(rows, lengths, strict=True))

    first = max(range(len(rates)), key=rates.__getitem__)
    selected, rates, lengths = rows[first:], rates[first:], lengths[first:]
    origin, offset = selected[0].month, lengths[0] / 2
    _reject_missing_months([row.month for row in selected], origin, selected[-1].month, "the fitted period")
    if any(rate == 0 and row.volume_bbl > 0 for row, rate in zip(selected, rates, strict=True)):
        raise WellkitError("monthly average rate rounds to zero", code="numeric_range")
    ages = tuple((row.month - origin).days + length / 2 - offset
                 for row, length in zip(selected, lengths, strict=True))
    curve, parameters, active = _solve(ages, rates, (low, high), recipe_p=recipe_p)
    forecast = _forecast(_CalendarCurve(origin, offset, curve), as_of=as_of, months=months)[1:]
    return MonthlyTHMFit(forecast, parameters, active)
