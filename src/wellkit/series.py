"""Calendar periods, average rates, reductions, comparisons, interpolation, fits, discounting."""
from dataclasses import dataclass
from fractions import Fraction
from datetime import date
from typing import Iterable, Literal, Mapping

from ._fractions import _fraction_text
from ._kernels.series._error import SeriesError
from ._kernels.series import comparison as _comparison
from ._kernels.series import interpolation as _interpolation
from ._kernels.series import reductions as _reductions
from ._kernels.series.calendar import (
    AverageDailyRate, CalendarDifference, ElapsedTime, Period, PeriodGroup,
    average_daily_rate, difference_dates, elapsed_time, group_observations, shift_date,
)
from ._kernels.series.comparison import Change, PearsonResult, observation_change, pearson
from ._kernels.series.discount import CashFlow, DiscountedFlow, DiscountedSeries, discount_flows
from ._kernels.series import fit as _fit
from ._kernels.series.interpolation import AreaResult
from ._kernels.series.log_time import bourdet_derivative, log_time_grid
from ._warnings import _warn_on_experimental_exports
from ._kernels.series.numerics import R2Result, r_squared
from ._kernels.series.reductions import PeriodReduction
from ._kernels.series.scaling import ScaledSeries, UnitConversion, convert_series, scale_series
from ._kernels.series.selection import select_dates, select_positions

__stability__ = "stable"

__all__ = [
    "Period", "PeriodGroup", "group_observations", "shift_date", "CalendarDifference",
    "difference_dates", "ElapsedTime", "elapsed_time", "AverageDailyRate",
    "average_daily_rate",
    "ScaledSeries", "scale_series", "UnitConversion", "convert_series",
    "Sum", "Mean", "Min", "Max", "First", "Last", "Variance", "StandardDeviation",
    "AbsoluteDeviation", "reduce_values", "moving_reduce", "PeriodReduction",
    "reduce_periods", "cumulative_reduce",
    "PearsonResult", "pearson", "combine_columns", "Change", "observation_change",
    "select_positions", "select_dates",
    "Linear", "Hold", "interpolate", "AreaResult", "integrate",
    "PolynomialFit", "fit_polynomial", "R2Result", "r_squared",
    "log_time_grid", "bourdet_derivative",
    "CashFlow", "DiscountedFlow", "DiscountedSeries", "discount_flows",
]

UnitConversion.__module__ = __name__

NullPolicy = Literal["omit", "propagate"]


@dataclass(frozen=True, kw_only=True)
class Sum:
    """Sum of the valid values."""


@dataclass(frozen=True, kw_only=True)
class Mean:
    """Arithmetic mean of the valid values."""


@dataclass(frozen=True, kw_only=True)
class Min:
    """Smallest valid value."""


@dataclass(frozen=True, kw_only=True)
class Max:
    """Largest valid value."""


@dataclass(frozen=True, kw_only=True)
class First:
    """First valid value in input order."""


@dataclass(frozen=True, kw_only=True)
class Last:
    """Last valid value in input order."""


@dataclass(frozen=True, kw_only=True)
class Variance:
    """Squared deviations from the mean, divided by n (population) or n - 1 (sample)."""
    normalization: Literal["population", "sample"]


@dataclass(frozen=True, kw_only=True)
class StandardDeviation:
    """Square root of the variance with the same normalization."""
    normalization: Literal["population", "sample"]


@dataclass(frozen=True, kw_only=True)
class AbsoluteDeviation:
    """Mean absolute distance to the mean or the median, divided by n."""
    center: Literal["mean", "median"]


Reduction = (Sum | Mean | Min | Max | First | Last | Variance | StandardDeviation
             | AbsoluteDeviation)

_OPERATIONS = {Sum: "sum", Mean: "mean", Min: "min", Max: "max", First: "first",
               Last: "last", Variance: "variance", StandardDeviation: "stddev",
               AbsoluteDeviation: "absolute_deviation"}


def _operation(reduction):
    operation = _OPERATIONS.get(type(reduction))
    if operation is None:
        raise SeriesError("invalid_operation")
    return operation


def _conventions(reduction):
    if isinstance(reduction, (Variance, StandardDeviation)):
        return {"normalization": reduction.normalization, "center": "mean"}
    if isinstance(reduction, AbsoluteDeviation):
        return {"normalization": "population", "center": reduction.center}
    return {}


def reduce_values(values: Iterable[float | None], reduction: Reduction, *,
                  min_points: int, null_policy: NullPolicy) -> float | None:
    """Reduce one ordered sample; None when it has fewer than ``min_points`` valid values."""
    return _reductions.reduce_values(values, operation=_operation(reduction),
                                     min_points=min_points, null_policy=null_policy,
                                     **_conventions(reduction))


def moving_reduce(values: Iterable[float | None], reduction: Sum | Mean, *,
                  windows: Iterable[tuple[int, int]], min_points: int,
                  null_policy: NullPolicy) -> tuple[float | None, ...]:
    """Sum or mean over each supplied half-open index window [start, stop)."""
    return _reductions.moving_reduce(values, windows=windows, operation=_operation(reduction),
                                     min_points=min_points, null_policy=null_policy)


def reduce_periods(observations: Iterable[tuple[date, float | None]], reduction: Reduction, *,
                   periods: Iterable[Period], min_points: int,
                   null_policy: NullPolicy) -> tuple[PeriodReduction, ...]:
    """Reduce dated observations inside each explicit period; every observation must be covered.

    ``null_policy`` acts on rows whose value is None. A day with no row is not a null day: nothing
    says that it is absent. With one row per day, compare ``count`` with the days of the period,
    ``(row.period.stop - row.period.start).days``, before using a total.
    """
    return _reductions.reduce_periods(observations, periods=periods,
                                      operation=_operation(reduction), min_points=min_points,
                                      null_policy=null_policy, **_conventions(reduction))


def cumulative_reduce(values: Iterable[float | None], reduction: Reduction, *,
                      reset_before: Iterable[int], min_points: int,
                      null_policy: NullPolicy) -> tuple[float | None, ...]:
    """Reduce each prefix since the latest reset index; a reset starts at its own row."""
    return _reductions.cumulative_reduce(values, reset_before=reset_before,
                                         operation=_operation(reduction),
                                         min_points=min_points, null_policy=null_policy,
                                         **_conventions(reduction))


def combine_columns(rows: Iterable[Mapping[str, float | None]], reduction: Sum | Mean, *,
                    columns: Iterable[str], min_points: int,
                    null_policy: NullPolicy) -> tuple[float | None, ...]:
    """Sum or mean of the named columns within each row."""
    return _comparison.combine_columns(rows, columns=columns, operation=_operation(reduction),
                                       null_policy=null_policy, min_points=min_points)


@dataclass(frozen=True, kw_only=True)
class Linear:
    """Straight line between neighbouring knots; trapezoids when integrated."""


@dataclass(frozen=True, kw_only=True)
class Hold:
    """Step function holding the previous (left) or next (right) knot value on each open segment."""
    side: Literal["previous", "next"]


def _method(method):
    if isinstance(method, Linear):
        return "linear"
    if isinstance(method, Hold) and method.side in ("previous", "next"):
        return method.side
    raise SeriesError("invalid_method")


def interpolate(points: Iterable[tuple[float, float | None]], method: Linear | Hold, *,
                queries: Iterable[float], outside: Literal["raise", "null"],
                missing: Literal["raise", "null"]) -> tuple[float | None, ...]:
    """Evaluate a piecewise curve at each query, in query order, without extrapolation."""
    return _interpolation.evaluate(points, queries=queries, method=_method(method),
                                   outside=outside, missing=missing)


def integrate(points: Iterable[tuple[float, float | None]], method: Linear | Hold, *,
              start: float, stop: float,
              missing: Literal["raise", "propagate", "omit"]) -> AreaResult:
    """Signed area under the piecewise curve over [start, stop] inside the knot domain."""
    return _interpolation.integrate(points, start=start, stop=stop, method=_method(method),
                                    missing=missing)


@dataclass(frozen=True)
class PolynomialFit:
    """y = sum(coefficients[k] * z**k) with z = (x - center) / scale, in ascending powers."""
    center: float
    scale: float
    coefficients: tuple[float, ...]
    count: int
    excluded: int
    omitted: int
    residual_sum_squares: float
    exact_center: str
    exact_scale: str
    exact_coefficients: tuple[str, ...]
    exact_residual_sum_squares: str

    @property
    def degree(self) -> int:
        return len(self.coefficients) - 1

    def predict(self, queries: Iterable[float]) -> tuple[float, ...]:
        """Evaluate the fitted polynomial at each x, including outside the fitted range."""
        exact = _fit.PolynomialFit(Fraction(self.exact_center), Fraction(self.exact_scale),
                                   tuple(map(Fraction, self.exact_coefficients)), self.count,
                                   self.excluded, self.omitted,
                                   Fraction(self.exact_residual_sum_squares))
        return exact.predict(queries)


def fit_polynomial(points: Iterable[tuple[float, float | None]], *, degree: int,
                   missing: Literal["raise", "omit"],
                   selected: Iterable[bool] | None = None) -> PolynomialFit:
    """Exact least-squares line or parabola, reported as floats on a centered, scaled axis."""
    exact = _fit.fit_polynomial(points, degree=degree, missing=missing, selected=selected)
    return PolynomialFit(
        center=float(exact.center), scale=float(exact.scale),
        coefficients=tuple(map(float, exact.coefficients)), count=exact.count,
        excluded=exact.excluded, omitted=exact.omitted,
        residual_sum_squares=float(exact.residual_sum_squares),
        exact_center=_fraction_text(exact.center), exact_scale=_fraction_text(exact.scale),
        exact_coefficients=tuple(map(_fraction_text, exact.coefficients)),
        exact_residual_sum_squares=_fraction_text(exact.residual_sum_squares))


_warn_on_experimental_exports(__name__)
