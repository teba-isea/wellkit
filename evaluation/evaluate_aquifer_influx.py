"""Measured error, step sensitivity and cost of ``reservoir.aquifer_influx``.

The references invert the Laplace solution of van Everdingen and Hurst (1949) with the
Talbot contour of ``evaluate_radial_aquifer_precision``. For a pressure that falls
linearly the exact influx is the integral of W_D (their Eq. IV-14), whose transform is
that of W_D divided by s. The library uses neither. Run against the installed package::

    uv run python evaluation/evaluate_aquifer_influx.py
"""
from datetime import date
from math import fsum, sqrt
from time import perf_counter, process_time

import numpy as np

from evaluate_radial_aquifer_precision import _ratio, influx, invert, sealed
from wellkit import reservoir
from wellkit._kernels.pvt.aquifer_influx import _log_node

DAY = 86400.0
# University of Mosul tutorial 8A in SI: 100 md, 0.2, 0.8 cP, 1e-6 1/psi, 25 ft, 2000 ft.
TUTORIAL = dict(permeability_m2=9.869233e-14, porosity=0.2, viscosity_pa_s=8e-4,
                total_compressibility_per_pa=1e-6 / 6894.757293168, thickness_m=7.62,
                inner_radius_m=609.6, circle_fraction=1)
# One second is one unit of t_D.
UNIT = dict(permeability_m2=5e-10, porosity=0.5, viscosity_pa_s=1,
            total_compressibility_per_pa=1e-9, thickness_m=1, inner_radius_m=1, circle_fraction=1)


def run(times, pressures, initial, properties):
    result = reservoir.aquifer_influx(times, pressures, initial_pressure_pa=initial,
                                      aquifer=reservoir.InfiniteRadialAquifer(**properties))
    return result, [s.cumulative_influx_m3 / result.influx_constant_m3_per_pa
                    for s in result.samples]


def ramp(time_d):
    """Integral of W_D from 0 to ``time_d``."""
    return invert(lambda s: _ratio(1, 0, np.sqrt(s)) / (s * s * np.sqrt(s)), time_d)


def one_step(time_d):
    return run([0, time_d], [1e7 - 1e6] * 2, 1e7, UNIT)[1][1] / 1e6


def step_error():
    rng = np.random.default_rng(20261223)
    edge = 10 ** (-4 / 3)  # the series ends and the interpolation starts
    above = edge * (1 + 1e-12)  # an adjacent float still rounds to the series side
    times = [1e-8, 1e6, edge, above, *map(float, 10 ** rng.uniform(-8, 6, 3000))]
    error, where = max((abs(one_step(t) / influx(t) - 1), t) for t in times)
    print(f"constant step, relative: max {error:.2e} at t_D = {where:.4g} over {len(times)} times")
    print(f"jump where the series ends, relative: {abs(one_step(above) / one_step(edge) - 1):.1e}")

    times = [1e-5, 3e-3, 0.03, *map(float, np.geomspace(0.05, 1e6, 60))]
    direct = reservoir.aquifer_response(times, inner_boundary="pressure_step",
                                        exterior=reservoir.InfiniteAquifer()).samples
    error, where = max((abs(one_step(s.time_d) / s.response_d - 1), s.time_d) for s in direct)
    print(f"constant step against aquifer_response, relative: max {error:.2e} "
          f"at t_D = {where:.4g} over {len(times)} times")


def history_error():
    """Monthly histories against the same plateau sum with inverted W_D."""
    rng = np.random.default_rng(8)
    worst = 0.0
    for month_d in (1e-5, 1e-3, 0.02, 0.3, 30.0, 8000.0):
        times = [month_d * i for i in range(121)]
        for noise in (0.0, 2e5):
            pressures = [2e7 - 5e4 * i + noise * rng.normal() for i in range(121)]
            _, values = run(times, pressures, 2e7, UNIT)
            held = [2e7] + [(a + b) / 2 for a, b in zip(pressures, pressures[1:])]
            drops = [a - b for a, b in zip(held, held[1:])]
            for n in (1, 12, 60, 120):
                parts = [drops[j] * influx(times[n] - times[j]) for j in range(n)]
                worst = max(worst, abs(values[n] - fsum(parts)) / fsum(map(abs, parts)))
    print(f"histories, relative to the sum of absolute contributions: max {worst:.2e}")


def time_step():
    print("steady decline, influx against the exact ramp")
    for label, month_d in (("t_D 30 a month (tutorial)", 30.0), ("t_D 0.01 a month", 0.01)):
        for months in (12, 6, 3, 1, 0.25):
            times = [month_d * months * i for i in range(round(120 / months) + 1)]
            _, values = run(times, [2e7 - 1e3 * t / month_d for t in times], 2e7, UNIT)
            at = {"first interval": 1, "2 years": round(24 / months), "10 years": len(times) - 1}
            print(f"  {label}, {months} months: " + ", ".join(
                f"{name} {100 * (values[n] / (1e3 / month_d * ramp(times[n])) - 1):+.3f} %"
                for name, n in at.items()))


def outer_limit():
    """t_D / R**2 where a sealed aquifer of radius ratio R has taken in 1 % less water."""
    for radius in (5, 10, 20):
        low, high = 0.01 * radius ** 2, 3.0 * radius ** 2
        for _ in range(40):
            middle = sqrt(low * high)
            if sealed(middle, radius, "pressure_step") > 0.99 * influx(middle):
                low = middle
            else:
                high = middle
        print(f"sealed at R = {radius}: 1 % less influx from t_D = {low / radius ** 2:.3f} R^2")


def cost():
    first = date(2015, 1, 1).toordinal()
    times = [DAY * (date(2015 + i // 12, i % 12 + 1, 1).toordinal() - first) for i in range(121)]
    pressures = [2e7 - 4e4 * i for i in range(121)]
    print("ten years of calendar months")
    for factor in (1, 1e-3, 1e-6):
        properties = TUTORIAL | {"permeability_m2": TUTORIAL["permeability_m2"] * factor}
        for state in ("first call", "repeat"):
            if state == "first call":
                _log_node.cache_clear()
            wall, cpu = perf_counter(), process_time()
            result, _ = run(times, pressures, 2e7, properties)
            print(f"  t_D {result.samples[1].time_d:.3g} to {result.samples[-1].time_d:.3g}, "
                  f"{state}: {perf_counter() - wall:.2f} s, CPU {process_time() - cpu:.2f} s, "
                  f"{_log_node.cache_info().currsize} values of W_D solved")


if __name__ == "__main__":
    step_error()
    history_error()
    time_step()
    outer_limit()
    cost()
