"""DCA-007. Synthetic radial pressure-step benchmark, separate from field DCA."""

import itertools
import json
from hashlib import sha256
from importlib.metadata import version
from math import exp, fsum, isfinite, pi
from pathlib import Path
from platform import python_version
from typing import NamedTuple

from wellkit import reservoir

RADII = (10, 30, 100, 300)
GRID = (0.01, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10)
RESOLUTIONS = (0.005, 0.01, 0.02, 0.05)


class Mode(NamedTuple):
    decay: float
    amplitude: float


class State(NamedTuple):
    rate: float
    cumulative: float
    rate_residual: float
    slope_residual: float


def spectrum(radius: float) -> tuple[Mode, ...]:
    """Eigenmodes normalized to unit inner derivative. See the DCA-007 derivation."""
    from scipy.optimize import brentq
    from scipy.special import j0, j1, y0, y1

    def boundary(z):
        k = z / (radius - 1)
        return y0(k) * j1(k * radius) - j0(k) * y1(k * radius)

    modes = []
    left = 1e-7
    # Scan in phase across the annulus, not in dimensional wavenumber.
    for i in range(1, 401):
        right = i * pi / 8
        if boundary(left) * boundary(right) < 0:
            root, info = brentq(boundary, left, right, xtol=1e-14, full_output=True)
            if not info.converged:
                raise ArithmeticError("radial root did not converge")
            k = root / (radius - 1)
            outer = (pi / 2) * (j0(k) * y0(k * radius) - y0(k) * j0(k * radius))
            amplitude = 2 / ((k * radius * outer) ** 2 - 1)
            if not isfinite(amplitude) or amplitude <= 0:
                raise ArithmeticError("invalid radial mode")
            modes.append(Mode(float(k**2), float(amplitude)))
            if len(modes) == 48:
                return tuple(modes)
        left = right
    raise ArithmeticError("incomplete radial spectrum")


def state(modes: tuple[Mode, ...], capacity: float, time: float) -> State:
    """Compute withdrawal by subtracting remaining storage, avoiding the t=0 flux."""
    terms = [a * exp(-lam * time) for lam, a in modes]
    q = fsum(terms)
    remaining = fsum(v / m.decay for v, m in zip(terms, modes, strict=True))
    if not (q > 0 and 0 < remaining < capacity):
        raise ArithmeticError("flux or storage outside the benchmark domain")
    slope_error = fsum(
        v * (m.decay / modes[0].decay - 1) for v, m in zip(terms, modes, strict=True)
    )
    return State(q, capacity - remaining, fsum(terms[1:]) / q, slope_error / q)


def study(radius: int) -> dict:
    from scipy.optimize import brentq

    if radius not in RADII:
        raise ValueError("outside the fixed study radii")
    modes = spectrum(radius)
    capacity = (radius**2 - 1) / 2
    scale = (radius - 1) ** 2

    def metric(x, index):
        t = float(x * scale)
        row = state(modes, capacity, t)
        if index == 0:
            return 1 - row.rate / reservoir.radial_rate(t).q_d
        return max(row.rate_residual, row.slope_residual)

    samples = []
    for x in GRID:
        t = x * scale
        row = state(modes, capacity, t)
        half = state(modes[:24], capacity, t)
        if (
            max(
                abs(half.rate / row.rate - 1), abs(half.cumulative / row.cumulative - 1)
            )
            >= 1e-8
        ):
            raise ArithmeticError("unresolved modal truncation")
        samples.append(
            dict(x=x, t_d=t, infinite=reservoir.radial_rate(t).q_d, **row._asdict())
        )

    # A first crossing is bracketed only after checking the sampled ordering.
    values = [
        (1 - p["rate"] / p["infinite"], max(p["rate_residual"], p["slope_residual"]))
        for p in samples
    ]
    if any(
        a > c + 1e-7 or b < d - 1e-12 for (a, b), (c, d) in itertools.pairwise(values)
    ):
        raise ArithmeticError("nonmonotone sampled diagnostics")

    def crossing(index, epsilon):
        lo, hi = GRID[0], GRID[-1]
        if (values[0][index] - epsilon) * (values[-1][index] - epsilon) > 0:
            return None
        return brentq(lambda x: metric(x, index) - epsilon, lo, hi, xtol=1e-9)

    crossings = [
        {"epsilon": e, "effect_x": crossing(0, e), "late_x": crossing(1, e)}
        for e in RESOLUTIONS
    ]
    return {
        "radius": radius,
        "first_decay": modes[0].decay,
        "samples": samples,
        "crossings": crossings,
    }


def sealed_checks():
    for radius, times in (
        (1.5, (0.05, 0.1, 0.2)),
        (2, (0.1, 0.5, 1)),
        (3, (0.5, 1, 3)),
    ):
        modes = spectrum(radius)
        result = reservoir.aquifer_response(
            times,
            inner_boundary="pressure_step",
            exterior=reservoir.SealedAquifer(radius_ratio=radius),
        )
        for t, sample in zip(times, result.samples, strict=True):
            expected = state(modes, (radius**2 - 1) / 2, t).cumulative
            if (
                sample.time_d != t
                or not abs(sample.response_d - expected) <= 3e-5 + 1e-5 * expected
            ):
                raise ArithmeticError("sealed cumulative mismatch")
            yield {
                "radius": radius,
                "t_d": t,
                "expected": expected,
                "observed": sample.response_d,
            }


if __name__ == "__main__":
    report = {
        "protocol": "wellkit-dca-boundary-v1",
        "python": python_version(),
        "packages": {name: version(name) for name in ("wellkit", "scipy", "numpy")},
        "evaluator_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "sealed": list(sealed_checks()),
        "studies": [study(r) for r in RADII],
    }
    print(json.dumps(report, allow_nan=False, indent=2))
