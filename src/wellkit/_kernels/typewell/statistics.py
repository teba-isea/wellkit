"""Monthly exceedance quantiles and sample CDFs; no filling or forecasting."""
from ..._validation import _iterable, point_out, shown
from ..._errors import WellkitError, _naming
from bisect import bisect_right
from dataclasses import dataclass
from math import floor, isfinite, isnan
from statistics import NormalDist, mean, pstdev
from typing import Iterable


class StatisticsError(WellkitError):
    """Invalid statistical input, with a stable machine-readable code."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(f"{code}: {message}")


def _fail(code, message):
    raise StatisticsError(code, message)


def _value(value):
    """Null and nonfinite numbers are missing; other invalid types fail."""
    if value is None:
        return None
    if type(value) not in (int, float):
        _fail("invalid_value", f"expected int, float or None, excluding bool, got {shown(value)}")
    try:
        return float(value) if isfinite(value) else None
    except OverflowError:
        _fail("invalid_value", "number outside float domain")


def _sample(values):
    sample = []
    for index, value in enumerate(_iterable(values, "values", code="invalid_iterable")):
        try:
            finite = _value(value)
        except StatisticsError as error:
            point_out(error, f"values[{index}]")
            raise
        if finite is not None:
            sample.append(finite)
    if not sample:
        _fail("empty_sample", "at least one finite value required")
    return tuple(sorted(sample))


def _query(value):
    if type(value) not in (int, float):
        _fail("invalid_query", f"expected int or float, excluding bool, got {shown(value)}")
    try:
        value = float(value)
    except OverflowError:
        _fail("invalid_query", "number outside float domain")
    if isnan(value):
        _fail("invalid_query", "NaN has no order")
    return value


@dataclass(frozen=True)
class OffsetValue:
    completion_id: str
    offset_months: int
    value: float | None


@dataclass(frozen=True)
class MonthlyPercentiles:
    offset_months: int
    count: int
    p10: float | None
    p50: float | None
    p90: float | None


def monthly_percentiles(observations: Iterable[OffsetValue], *,
                        min_count: int) -> tuple[MonthlyPercentiles, ...]:
    """Exceedance P10/P50/P90 by integer month offset, with minimum count.

    One row per completion/month. Null/nonfinite values do not count; zero does.
    Below min_count, return count and three None values. No missing months added.
    """
    if type(min_count) is not int or min_count < 1:
        _fail("invalid_min_count", "expected positive integer")
    grouped, seen = {}, set()
    for index, obs in enumerate(_iterable(observations, "observations", code="invalid_iterable")):
        if not isinstance(obs, OffsetValue):
            _fail("invalid_observation", f"expected OffsetValue, got {shown(obs)} in observations[{index}]")
        if type(obs.completion_id) is not str or not obs.completion_id.strip():
            _fail("invalid_completion", f"expected nonblank completion ID, got {shown(obs.completion_id)} "
                  f"in observations[{index}]")
        if type(obs.offset_months) is not int:
            _fail("invalid_month", f"expected integer month offset, excluding bool, got {shown(obs.offset_months)} "
                  f"in observations[{index}]")
        key = (obs.completion_id, obs.offset_months)
        if key in seen:
            _fail("duplicate_month", f"duplicate completion/month pair {shown(obs.completion_id)}, {obs.offset_months}")
        seen.add(key)
        with _naming(obs.offset_months, "month offset"):
            value = _value(obs.value)
            if value is not None and value < 0:
                _fail("invalid_value", f"monthly values must be nonnegative, got {shown(value)}")
        values = grouped.setdefault(obs.offset_months, [])
        if value is not None:
            values.append(value)
    if not grouped:
        _fail("empty_input", "at least one monthly row required")
    result = []
    for offset, values in sorted(grouped.items()):
        count = len(values)
        quantiles = (None, None, None)
        if count >= min_count:
            values.sort()
            def quantile(p):
                position = (count - 1) * p
                left = floor(position)
                weight = position - left
                if weight == 0:
                    return values[left]
                # Convex combination avoids overflow in (upper - lower).
                return (1 - weight) * values[left] + weight * values[left + 1]
            quantiles = tuple(quantile(p) for p in (0.9, 0.5, 0.1))
        result.append(MonthlyPercentiles(offset, count, *quantiles))
    return tuple(result)


@dataclass(frozen=True)
class EmpiricalCDF:
    """Sorted finite sample; cdf(x) = count(sample <= x) / n."""
    sample: tuple[float, ...]

    def cdf(self, x: float) -> float:
        return bisect_right(self.sample, _query(x)) / len(self.sample)


def empirical_cdf(values: Iterable[float | None]) -> EmpiricalCDF:
    """Fit a right-continuous empirical CDF, retaining tied observations."""
    return EmpiricalCDF(_sample(values))


@dataclass(frozen=True)
class NormalCDF:
    """Estimated normal CDF with positive MLE population standard deviation."""
    count: int
    mean: float
    sigma: float

    def cdf(self, x: float) -> float:
        x = _query(x)
        delta = x - self.mean
        z = delta / self.sigma if isfinite(delta) else x / self.sigma - self.mean / self.sigma
        return NormalDist().cdf(z)


def fit_normal_cdf(values: Iterable[float | None]) -> NormalCDF:
    """Estimate mean and sqrt(sum((x-mean)**2)/n); reject zero dispersion."""
    sample = _sample(values)
    try:
        center, sigma = mean(sample), pstdev(sample)
    except (OverflowError, ValueError):
        _fail("fit_domain", "estimated parameters outside finite float domain")
    if not isfinite(center) or not isfinite(sigma):
        _fail("fit_domain", "estimated parameters outside finite float domain")
    if sigma == 0:
        _fail("zero_variance", "no positive-dispersion normal fit exists")
    return NormalCDF(len(sample), center, sigma)
