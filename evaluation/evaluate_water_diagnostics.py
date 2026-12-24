"""Check the Chan and Hall diagnostics against closed forms and measure their derivatives.

Every expectation here is written from the closed form of the synthetic case, not
taken from the library. ``python evaluation/evaluate_water_diagnostics.py`` also
prints how much noise each smoothing length withstands.
"""
import math
import random
import warnings
from datetime import date, timedelta

from wellkit import ExperimentalWarning

with warnings.catch_warnings():
    warnings.simplefilter("ignore", ExperimentalWarning)
    from wellkit.diagnostics import chan_diagnostic, hall_plot, hall_slope
    from wellkit.production_clock import IntervalReport, prepare_interval_history
    from wellkit.series import Period

START = date(2020, 1, 1)
INJECTIVITY = 2.5          # bbl/d/psi
RESERVOIR_PRESSURE = 1500  # psi


def history(volumes, days, active=None):
    """Prepared rows for equal periods of ``days``; a None volume is a missing report."""
    periods = [Period(START + timedelta(k * days), START + timedelta((k + 1) * days))
               for k in range(len(volumes))]
    active = [days] * len(volumes) if active is None else active
    reports = [IntervalReport(p.start, p.stop, p.stop, v, a)
               for p, v, a in zip(periods, volumes, active) if v is not None]
    return prepare_interval_history(reports, periods=periods, start=START, cutoff=periods[-1].stop)


def power_law_case(exponent, *, days, total_days=3650, noise=0.0, smoothing=0.0, seed=0):
    """Relative errors of dWOR/dt for WOR = (t / 1000 d) ** exponent from noisy volumes."""
    rng = random.Random(seed)
    ages = [(k + 0.5) * days for k in range(total_days // days)]
    oil = [100.0 * days * math.exp(rng.gauss(0, noise)) for _ in ages]
    water = [100.0 * days * (t / 1000) ** exponent * math.exp(rng.gauss(0, noise)) for t in ages]
    result = chan_diagnostic(history(oil, days), history(water, days), clock="calendar",
                             gaps="split", smoothing_decades=smoothing)
    errors = []
    for point in result.points:
        if point.window_complete and point.age_days > 100:
            exact = exponent * (point.age_days / 1000) ** (exponent - 1) / 1000
            errors.append(point.water_oil_ratio_derivative_per_day / exact - 1)
    return errors


def measure(errors):
    """Median absolute relative error and fraction of derivatives with the wrong sign."""
    ordered = sorted(abs(e) for e in errors)
    return ordered[len(ordered) // 2], sum(e < -1 for e in errors) / len(errors)


def hall_case(rates, *, pressure_noise=0.0, smoothing=0.0, reference=RESERVOIR_PRESSURE,
              days=10, seed=0):
    """Hall plot of a well with constant injectivity; rate 0 is a shut-in period."""
    rng = random.Random(seed)
    rows = history([q * days for q in rates], days, [days if q else 0 for q in rates])
    pressures = [RESERVOIR_PRESSURE + q / INJECTIVITY + rng.gauss(0, pressure_noise) if q else None
                 for q in rates]
    return hall_plot(rows, pressures, reservoir_pressure_psi=reference, prior_volume=0,
                     smoothing_decades=smoothing)


def check_closed_forms():
    # WOR = (t/1000)^2 with 10-day periods: the three-point rule is within 1 %.
    assert max(map(abs, power_law_case(2.0, days=10))) < 0.01
    # Choke changes and shut-ins with constant injectivity: the integral is W / J exactly.
    rates = [400] * 30 + [0] * 3 + [900] * 30 + [150] * 30
    plot = hall_case(rates)
    for point in plot.points:
        assert math.isclose(point.pressure_integral_psi_days,
                            point.cumulative_volume / INJECTIVITY, rel_tol=1e-12)
    slope = hall_slope(plot, start_volume=0, stop_volume=plot.points[-1].cumulative_volume)
    assert math.isclose(slope.slope_psi_days_per_volume, 1 / INJECTIVITY, rel_tol=1e-9)
    # Without the reservoir pressure the slope is 1/J + p_e/q and follows the choke.
    omitted = hall_case(rates, reference="omitted")
    for first, rate in ((0, 400), (33, 900), (63, 150)):
        chosen = [p for p in omitted.points if first * 10 < p.elapsed_days <= (first + 30) * 10]
        piece = hall_slope(omitted, start_volume=chosen[0].cumulative_volume,
                           stop_volume=chosen[-1].cumulative_volume)
        assert math.isclose(piece.slope_psi_days_per_volume,
                            1 / INJECTIVITY + RESERVOIR_PRESSURE / rate, rel_tol=1e-9)
    # At constant injectivity d(integral)/dlnW is W / J, so it meets the integral.
    steady = hall_case([500] * 200, smoothing=0.05)
    for point in steady.points:
        if point.window_complete and point.elapsed_days > 200:
            assert math.isclose(point.derivative_psi_days, point.pressure_integral_psi_days,
                                rel_tol=0.01)


def sweep(seeds=20):
    """Rows of (exponent, period days, noise, smoothing, median error, wrong-sign fraction)."""
    for exponent in (0.5, 2.0):
        for days in (1, 30):
            for noise in (0.01, 0.05, 0.2):
                for smoothing in (0.0, 0.1, 0.2, 0.4):
                    errors = [e for seed in range(seeds) for e in power_law_case(
                        exponent, days=days, noise=noise, smoothing=smoothing, seed=seed)]
                    yield (exponent, days, noise, smoothing, *measure(errors))


def hall_sweep(seeds=20):
    """Rows of (pressure noise in psi, smoothing, median errors of derivative and window slope)."""
    for noise in (10, 50, 200):
        for smoothing in (0.0, 0.1, 0.2):
            derivative, slope = [], []
            for seed in range(seeds):
                plot = hall_case([500] * 200, pressure_noise=noise, smoothing=smoothing, seed=seed)
                derivative += [p.derivative_psi_days * INJECTIVITY / p.cumulative_volume - 1
                               for p in plot.points if p.window_complete and p.elapsed_days > 200]
                fitted = hall_slope(plot, start_volume=500_000, stop_volume=1_000_000)
                slope.append(fitted.slope_psi_days_per_volume * INJECTIVITY - 1)
            yield noise, smoothing, measure(derivative)[0], measure(slope)[0]


if __name__ == "__main__":
    check_closed_forms()
    print("Chan: exponent, period d, noise, smoothing decades, median |error|, wrong sign")
    for row in sweep():
        print("{:>4} {:>3} {:>5.0%} {:>4} {:>8.1%} {:>7.1%}".format(*row))
    print("Hall: pressure noise psi, smoothing decades, derivative error, slope error")
    for row in hall_sweep():
        print("{:>4} {:>4} {:>8.1%} {:>8.2%}".format(*row))
