"""Research-only fit of recency-weighted calendar-month oil volumes."""

from calendar import monthrange
from math import exp, expm1, fsum, inf, isfinite, log, sqrt

from wellkit import WellkitError
from wellkit.decline import Arps, MonthlyVolume


class _WeightedFitError(WellkitError):
    """Keep the research fit usable with older wheels that lack a code keyword."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def weighted_model(past: list[MonthlyVolume], half_life: float = 12.0) -> Arps:
    """Fit exponential Arps to a prevalidated, contiguous list of complete months.

    Weights halve every ``half_life`` months. Residuals use integrated surface
    volumes in bbl, with nominal decline in 1/day (specs/arps-monthly.md).
    The bounded profile gives no uncertainty interval or uniqueness guarantee.
    """
    if type(half_life) not in (int, float) or not 0 < half_life < inf:
        raise _WeightedFitError(
            "invalid_model", "half_life must be finite and positive"
        )
    volumes = [row.volume_bbl for row in past]
    if any(type(v) not in (int, float) or not 0 <= v < inf for v in volumes):
        raise _WeightedFitError("invalid_volume", "expected finite nonnegative volumes")
    if 0 in volumes:
        raise _WeightedFitError("measured_zero", "measured zero inside fit window")
    if len(volumes) < 3:
        raise _WeightedFitError(
            "insufficient_data", "at least three positive months required"
        )

    anchor = past[0].month
    scale = max(volumes)
    last = len(past) - 1
    log_weights = [(log(2) / 2) * ((i - last) / half_life) for i in range(len(past))]
    y = [(v / scale) * exp(w) for v, w in zip(volumes, log_weights, strict=True)]
    intervals = [
        ((row.month - anchor).days, monthrange(row.month.year, row.month.month)[1])
        for row in past
    ]

    def profile(d: float) -> tuple[float, float, float]:
        # Apply sqrt(weight) to both sides. Shift the basis exponents together
        # so even near the upper bound its squared norm stays representable.
        exponents = [
            w - d * t for w, (t, _) in zip(log_weights, intervals, strict=True)
        ]
        pivot = max(range(len(exponents)), key=exponents.__getitem__)
        shift = exponents[pivot]
        basis = [
            exp(x - shift) * (days if d == 0 else -expm1(-d * days) / d)
            for x, (_, days) in zip(exponents, intervals, strict=True)
        ]
        # Center at the pivot observation to resolve the loss when a steep
        # decline is fitted almost exactly to one dominant month.
        unit = basis[pivot]
        basis = [a / unit for a in basis]
        residuals = [v - y[pivot] * a for a, v in zip(basis, y, strict=True)]
        delta = fsum(a * r for a, r in zip(basis, residuals, strict=True)) / fsum(
            a * a for a in basis
        )
        loss = fsum((delta * a - r) ** 2 for a, r in zip(basis, residuals, strict=True))
        return loss, (y[pivot] + delta) / unit, shift

    grid = sorted({*(i / 256 for i in range(257)), *(2.0**-i for i in range(1, 53))})
    losses = [profile(d)[0] for d in grid]
    energy = fsum(v * v for v in y)
    if max(losses) - min(losses) <= 1e-14 * energy:
        raise _WeightedFitError(
            "unidentifiable",
            "decline is numerically unidentifiable within search limits",
        )

    best = min(zip(losses, grid, strict=True))
    ratio = (sqrt(5) - 1) / 2
    for i, loss in enumerate(losses):
        before, after = max(0, i - 1), min(len(grid) - 1, i + 1)
        if (
            loss > min(losses[before], losses[after])
            or losses[before] == loss == losses[after]
        ):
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
        d = (lo + hi) / 2
        best = min(best, (profile(d)[0], d))

    d = 0.0 if losses[0] <= 1e-28 * energy else best[1]
    if d >= 1 - 1e-8:
        raise _WeightedFitError(
            "upper_boundary", "decline reaches the upper search limit"
        )
    _, q, shift = profile(d)
    if q <= 0:
        raise _WeightedFitError(
            "unidentifiable", "initial rate is numerically unidentifiable"
        )
    try:
        q0 = (
            q * scale / exp(shift)
            if shift >= -700
            else exp(log(q) + log(scale) - shift)
        )
    except OverflowError as exc:
        raise _WeightedFitError(
            "numeric_range", "initial rate is outside floating-point range"
        ) from exc
    if not isfinite(q0) or q0 <= 0:
        raise _WeightedFitError(
            "numeric_range", "initial rate is outside floating-point range"
        )
    return Arps(anchor=anchor, q0_bbl_day=q0, decline_per_day=d, b=0)
