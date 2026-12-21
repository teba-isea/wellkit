"""Monthly surface-oil delivery and generalized-normal log-residual paths."""

from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import groupby
from math import exp, fsum, log, sqrt
from operator import itemgetter
from typing import TYPE_CHECKING, Literal, NamedTuple

from .._errors import WellkitError
from ..production import _availability_fraction
from .production_clock import ForecastClock, _availability_segments
from .statistical_curve import _exponential

if TYPE_CHECKING:
    from numpy import float64
    from numpy.typing import NDArray


@dataclass(frozen=True)
class VolumeSummary:
    """Empirical mean and petroleum exceedance quantiles in bbl."""

    mean: float
    p90: float
    p50: float
    p10: float


class _Delivery(NamedTuple):
    month: date
    start: date
    stop: date
    active_days: float
    start_age: float
    end_age: float
    central_volume: float


@dataclass(frozen=True)
class PathMonth:
    """Calendar coverage, delivery and volume distributions for one forecast row."""

    month: date
    start: date
    stop: date
    active_days: float
    start_age: float
    end_age: float
    central_volume: float
    monthly: VolumeSummary
    cumulative: VolumeSummary


@dataclass(frozen=True, eq=False)
class PathForecast:
    """One well's paired monthly and forecast-only cumulative paths in bbl."""

    cutoff: date
    horizon: date
    clock: Literal["calendar", "productive"]
    time_unit: Literal["day", "month"]
    seed: int
    months: tuple[PathMonth, ...]
    monthly_paths: "NDArray[float64]"
    cumulative_paths: "NDArray[float64]"


def _deliveries(fit, horizon, availability, monthly, interruptions):
    clock = ForecastClock(fit.clock, monthly=monthly, interruptions=interruptions)
    segments = _availability_segments(clock, fit.cutoff, horizon, _availability_fraction(availability))
    age = fit.cutoff_age
    for month, group in groupby(segments, key=itemgetter(0)):
        days_in_unit = monthrange(month.year, month.month)[1] if fit.time_unit == "month" else 1
        start_age = age
        first = max(fit.cutoff, month)
        active_days = []
        log_volumes = []
        for _, left, right, fraction in group:
            days = right - left
            active = days * fraction
            length = (active if fit.clock == "productive" else days) / days_in_unit
            if active:
                active_days.append(active)
                log_volumes.append(fit.curve._log_delivery(age, length, active))
            age += length
        central = 0.
        if log_volumes:
            largest = max(log_volumes)
            central = _exponential(largest + log(fsum(exp(v - largest) for v in log_volumes)))
            if central == 0:
                raise WellkitError("central delivery rounded to zero", code="numeric_range")
        yield _Delivery(month, first, fit.cutoff + timedelta(days=right), fsum(active_days),
                        start_age, age, central)


def _summary(values):
    import numpy as np

    largest = float(values.max())
    if largest == 0:
        return VolumeSummary(0., 0., 0., 0.)
    # Scaling first keeps the arithmetic mean finite for large representable volumes.
    mean = largest * float(np.mean(values / largest))
    return VolumeSummary(mean, *map(float, np.quantile(values, (.1, .5, .9), method="linear")))


def _simulate_paths(fit, horizon, seed, simulations, deliveries, previous_residual, restarts):
    import numpy as np

    rng = np.random.default_rng(seed)
    noise = fit.noise
    monthly = np.zeros((simulations, len(deliveries)), order="F")
    cumulative = np.empty_like(monthly)
    running = np.zeros(simulations)
    residual = previous_residual
    first = True
    rows = []
    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        for i, delivery in enumerate(deliveries):
            values = monthly[:, i]
            if delivery.active_days:
                boundary = residual is None or (not first and delivery.month in restarts)
                if boundary:
                    sd = _exponential(noise._log_boundary_sd())
                    residual = sd * rng.standard_normal(simulations)
                else:
                    tau = delivery.active_days / (delivery.stop - delivery.start).days
                    innovation = rng.gamma(1 / noise.p, size=simulations) ** (1 / noise.p)
                    innovation *= 2 * rng.integers(0, 2, size=simulations) - 1
                    residual = noise.phi * residual + (noise.sigma * sqrt(tau)) * innovation
                first = False
                np.exp(log(delivery.central_volume) + residual, out=values)
                if not np.isfinite(values).all() or (values == 0).any():
                    raise WellkitError("simulated delivery outside floating-point range", code="numeric_range")
                running += values
                if not np.isfinite(running).all():
                    raise WellkitError("cumulative delivery outside floating-point range", code="numeric_range")
            elif not first:
                residual = None
            cumulative[:, i] = running
            rows.append(PathMonth(*delivery, _summary(values), _summary(running)))

    monthly.setflags(write=False)
    cumulative.setflags(write=False)
    return PathForecast(fit.cutoff, horizon, fit.clock, fit.time_unit, seed,
                        tuple(rows), monthly, cumulative)
