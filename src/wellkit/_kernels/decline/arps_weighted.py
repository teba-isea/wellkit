"""Bounded exponential Arps fit with calendar-month recency weights."""

from dataclasses import dataclass
from math import exp, expm1, fsum, log, sqrt

from ..._errors import WellkitError
from .arps_general import Arps
from .arps_monthly import FitError, Prepared, _finite_number, _next


@dataclass(frozen=True)
class WeightedMonthlyFit:
    model: Arps
    half_life_months: float
    weighted_sse_bbl2: float
    at_zero_boundary: bool
    identification: str


def _fit(data: Prepared, *, half_life_months: float) -> WeightedMonthlyFit:
    if not _finite_number(half_life_months) or half_life_months <= 0:
        raise WellkitError(
            "half_life_months must be finite and positive", code="invalid_model"
        )
    half_life = float(half_life_months)
    observations = data.observations
    if any(row.volume_bbl == 0 for row in observations):
        raise FitError("measured zero inside fit window", code="measured_zero")
    if len(observations) < 3:
        raise FitError(
            "at least three positive monthly observations required",
            code="insufficient_data",
        )

    last = observations[-1].month
    logs = [
        -(log(2) / 2)
        * (
            ((last.year - row.month.year) * 12 + last.month - row.month.month)
            / half_life
        )
        for row in observations
    ]
    if sum(exp(2 * exponent) > 0 for exponent in logs) < 3:
        raise FitError("fewer than three representable weights", code="unidentifiable")
    intervals = [
        ((row.month - data.anchor).days, (_next(row.month) - row.month).days)
        for row in observations
    ]
    scale = max(row.volume_bbl for row in observations)
    y = [
        (row.volume_bbl / scale) * exp(exponent)
        for row, exponent in zip(observations, logs, strict=True)
    ]

    def profile(decline: float) -> tuple[float, float, float]:
        # Factor out the largest exponent before taking a squared norm.
        exponents = [
            exponent - decline * offset
            for exponent, (offset, _) in zip(logs, intervals, strict=True)
        ]
        pivot = max(range(len(exponents)), key=exponents.__getitem__)
        shift = exponents[pivot]
        basis = [
            exp(exponent - shift)
            * (days if decline == 0 else -expm1(-decline * days) / decline)
            for exponent, (_, days) in zip(exponents, intervals, strict=True)
        ]
        # Center the residual around the pivot so steep declines remain identifiable.
        unit = basis[pivot]
        basis = [a / unit for a in basis]
        residuals = [v - y[pivot] * a for a, v in zip(basis, y, strict=True)]
        delta = fsum(a * r for a, r in zip(basis, residuals, strict=True)) / fsum(
            a * a for a in basis
        )
        loss = fsum((delta * a - r) ** 2 for a, r in zip(basis, residuals, strict=True))
        return loss, (y[pivot] + delta) / unit, shift

    grid = sorted({*(i / 256 for i in range(257)), *(2.0**-i for i in range(1, 53))})
    losses = [profile(decline)[0] for decline in grid]
    energy = fsum(v * v for v in y)
    if max(losses) - min(losses) <= 1e-14 * energy:
        raise FitError("decline is numerically unidentifiable", code="unidentifiable")

    best = min(zip(losses, grid, strict=True))
    ratio = (sqrt(5) - 1) / 2
    for i, loss in enumerate(losses):
        # A sampled endpoint can be the best grid point even when the true
        # minimum is just inside the range. Refine its one neighboring interval.
        before, after = max(0, i - 1), min(len(grid) - 1, i + 1)
        left_loss, right_loss = losses[before], losses[after]
        if loss > min(left_loss, right_loss) or left_loss == loss == right_loss:
            continue
        lo, hi = grid[before], grid[after]
        left, right = hi - ratio * (hi - lo), lo + ratio * (hi - lo)
        left_loss, right_loss = profile(left)[0], profile(right)[0]
        for _ in range(100):
            if left_loss < right_loss:
                hi, right, right_loss = right, left, left_loss
                left = hi - ratio * (hi - lo)
                left_loss = profile(left)[0]
            else:
                lo, left, left_loss = left, right, right_loss
                right = lo + ratio * (hi - lo)
                right_loss = profile(right)[0]
        decline = (lo + hi) / 2
        best = min(best, (profile(decline)[0], decline))

    decline = 0.0 if losses[0] <= 1e-28 * energy else best[1]
    if decline >= 1 - 1e-8:
        raise FitError("decline reaches the upper search limit", code="upper_boundary")
    loss, rate, shift = profile(decline)
    if rate <= 0:
        raise FitError(
            "initial rate is numerically unidentifiable", code="unidentifiable"
        )
    try:
        initial = (
            rate * scale / exp(shift)
            if shift >= -700
            else exp(log(rate) + log(scale) - shift)
        )
        weighted_sse = loss * scale * scale
        if not (
            _finite_number(initial) and initial > 0 and _finite_number(weighted_sse)
        ):
            raise OverflowError
    except OverflowError as exc:
        raise FitError(
            "initial rate or weighted SSE is outside floating-point range",
            code="numeric_range",
        ) from exc
    constant = decline == 0
    return WeightedMonthlyFit(
        Arps(data.anchor, initial, decline, 0.0),
        half_life,
        weighted_sse,
        constant,
        "zero_boundary" if constant else "interior_bounded_profile",
    )
