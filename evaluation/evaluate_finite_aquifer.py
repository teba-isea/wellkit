"""Errors of Fetkovich and Carter-Tracy against the exact sealed aquifer, by the public API.

The exact influx superposes the constant-pressure solution of a sealed annulus
(van Everdingen and Hurst, 1949). Its Laplace transform is inverted here with the
Gaver-Stehfest formula (Stehfest, 1970), not with the inversion of the library.
Two rivals are printed with the methods: a tank that equalizes at once (capacity times
the drop) and the infinite aquifer of ``reservoir.aquifer_influx``.
"""
from math import factorial, log, pi, sqrt

import numpy as np
from scipy.special import i0e, i1e, k0e, k1e

from wellkit import finite_aquifer as fa
from wellkit import reservoir

_N = 14
_V = np.array([(-1) ** (k + _N // 2) * sum(
    j ** (_N // 2) * factorial(2 * j)
    / (factorial(_N // 2 - j) * factorial(j) * factorial(j - 1) * factorial(k - j)
       * factorial(2 * j - k))
    for j in range((k + 1) // 2, min(k, _N // 2) + 1)) for k in range(1, _N + 1)], dtype=float)


def exact_influx(t_d: float, ratio: float, ramp: bool) -> float:
    """W_D after a unit step, or the influx after a drop that grows as t_D (ramp)."""
    s = np.arange(1, _N + 1) * log(2) / t_d
    z = np.sqrt(s)
    q = k1e(ratio * z) / i1e(ratio * z) * np.exp(-2 * (ratio - 1) * z)
    transform = (k1e(z) - q * i1e(z)) / (s * z * (k0e(z) + q * i0e(z)))
    if ramp:
        transform = transform / s
    return float(log(2) / t_d * (_V @ transform))


# Unit properties, so that t_s is t_D and the influx constant is 2 pi m3/Pa.
_COMPRESSIBILITY = 1e-9


def aquifer(ratio: float) -> fa.FiniteRadialAquifer:
    return fa.FiniteRadialAquifer(
        permeability_m2=1e-12, porosity=0.2, viscosity_pa_s=5e-3,
        total_compressibility_per_pa=_COMPRESSIBILITY, thickness_m=10.0, inner_radius_m=1000.0,
        outer_radius_m=1000.0 * ratio, circle_fraction=1.0)


_SCALE_S = 0.2 * _COMPRESSIBILITY * 1000.0 ** 2 * 5e-3 / 1e-12
_B = 2 * pi * 0.2 * _COMPRESSIBILITY * 10.0 * 1000.0 ** 2
_DROP = 1e6
_METHODS = {"fetkovich": fa.fetkovich_influx, "carter_tracy": fa.carter_tracy_influx}


def errors(ratio: float, step: float, ramp: bool, count: int = 20) -> dict:
    """Percent errors after each of ``count`` intervals of ``step`` outer times (t_D / r_D^2)."""
    t_d = [step * ratio ** 2 * n for n in range(1, count + 1)]
    times = (0.0, *(t * _SCALE_S for t in t_d))
    if ramp:
        drops = [0.0, *(_DROP * t / t_d[-1] for t in t_d)]
        exact = [_B * _DROP / t_d[-1] * exact_influx(t, ratio, True) for t in t_d]
    else:
        drops = [_DROP] * (count + 1)
        exact = [_B * _DROP * exact_influx(t, ratio, False) for t in t_d]
    pressures = tuple(20e6 - drop for drop in drops)
    result = {}
    for name, method in _METHODS.items():
        if name == "fetkovich" and ratio > 20:
            continue
        samples = method(times, pressures, initial_pressure_pa=20e6,
                         aquifer=aquifer(ratio)).samples[1:]
        result[name] = [100 * (s.cumulative_influx_m3 / e - 1) for s, e in zip(samples, exact)]
    capacity = _B * (ratio ** 2 - 1) / 2
    result["instant_tank"] = [100 * (capacity * d / e - 1) for d, e in zip(drops[1:], exact)]
    if step * ratio ** 2 * count <= 1e6:
        infinite = reservoir.InfiniteRadialAquifer(
            permeability_m2=1e-12, porosity=0.2, viscosity_pa_s=5e-3,
            total_compressibility_per_pa=_COMPRESSIBILITY, thickness_m=10.0,
            inner_radius_m=1000.0, circle_fraction=1.0)
        rows = reservoir.aquifer_influx(times, pressures, initial_pressure_pa=20e6,
                                        aquifer=infinite).samples[1:]
        result["infinite"] = [100 * (s.cumulative_influx_m3 / e - 1) for s, e in zip(rows, exact)]
    return result


def response_difference() -> float:
    """Largest relative difference of the library's p_D from a Stehfest inversion of its own."""
    worst = 0.0
    for ratio in (2.5, 3, 5, 10, 20, 50, 100):
        for t_d in 10.0 ** np.arange(-1.75, 5.9, 0.25):
            s = np.arange(1, _N + 1) * log(2) / t_d
            z = np.sqrt(s)
            q = k1e(ratio * z) / i1e(ratio * z) * np.exp(-2 * (ratio - 1) * z)
            transform = (q * i0e(z) + k0e(z)) / (s * z * (k1e(z) - q * i1e(z)))
            expected = log(2) / t_d * (_V @ transform)
            sample = fa.carter_tracy_influx((0.0, float(t_d) * _SCALE_S), (20e6, 19e6),
                                            initial_pressure_pa=20e6,
                                            aquifer=aquifer(ratio)).samples[1]
            worst = max(worst, abs(sample.pressure_response_d / expected - 1))
    return worst


def long_intervals() -> None:
    """Percent errors after 1 and 4 intervals of 2, 5 and 20 outer times."""
    print("long intervals: lowest and highest error, percent")
    for shape in ("steady decline", "held drop", "decline then held"):
        found: dict = {}
        for ratio in (2.5, 5, 10, 20):
            for length in (2.0, 5.0, 20.0):
                first = length * ratio ** 2
                t_d = [first * n for n in range(1, 5)]
                if shape == "steady decline":
                    drops = [t / t_d[-1] for t in t_d]
                    exact = [exact_influx(t, ratio, True) / t_d[-1] for t in t_d]
                elif shape == "held drop":
                    drops = [1.0] * 4
                    exact = [exact_influx(t, ratio, False) for t in t_d]
                else:
                    drops = [1.0] * 4
                    exact = [(exact_influx(t, ratio, True)
                              - (exact_influx(t - first, ratio, True) if n else 0.0)) / first
                             for n, t in enumerate(t_d)]
                # A held drop falls at time 0; the others start from the initial pressure.
                start = 1.0 if shape == "held drop" else 0.0
                pressures = tuple(20e6 - _DROP * d for d in (start, *drops))
                times = (0.0, *(t * _SCALE_S for t in t_d))
                for name, method in _METHODS.items():
                    samples = method(times, pressures, initial_pressure_pa=20e6,
                                     aquifer=aquifer(ratio)).samples
                    for n in (1, 4):
                        error = 100 * (samples[n].cumulative_influx_m3
                                       / (_B * _DROP * exact[n - 1]) - 1)
                        found.setdefault((name, n), []).append(error)
        for (name, n), values in sorted(found.items()):
            print(f"| {shape} | {name} | {n} | {min(values):.1f} to {max(values):.1f} |")


def main() -> None:
    print(f"p_D, largest relative difference from Stehfest: {response_difference():.1e}")
    ratios = (2.5, 3, 4, 5, 7, 10, 14, 20)
    steps = (0.05, 0.1, 0.25, 0.5, 1.0)
    bins = ((0.0, 0.3), (0.3, 1.0), (1.0, 2.5), (2.5, float("inf")))
    worst: dict = {}
    for ramp in (False, True):
        for ratio in ratios:
            for step in steps:
                for name, row in errors(ratio, step, ramp).items():
                    for n, error in enumerate(row, 1):
                        elapsed = step * n
                        group = next(b for b in bins if b[0] <= elapsed < b[1])
                        worst.setdefault((name, ramp, group), []).append(abs(error))
    print("absolute error, percent: median / worst; r_o/r_i", ratios, "intervals", steps)
    print("| Method | History | t / outer time | median | worst |")
    for (name, ramp, group), values in sorted(worst.items()):
        print(f"| {name} | {'ramp' if ramp else 'step'} | {group[0]:g} to {group[1]:g} | "
              f"{np.median(values):.1f} | {max(values):.1f} |")
    long_intervals()
    print("Carter-Tracy, r_o/r_i = 100, step of 0.001 outer times:")
    for ramp in (False, True):
        row = errors(100, 0.001, ramp)["carter_tracy"]
        print(" ramp" if ramp else " step", [round(row[i], 1) for i in (0, 1, 4, 9, 19)])


if __name__ == "__main__":
    main()
