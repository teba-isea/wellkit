"""Independent acceptance for the classic production contract via the installed API."""

import warnings
from datetime import date, timedelta
from math import exp, expm1, fsum, isclose, log, log1p
from pathlib import Path

import wellkit
from wellkit import WellkitError, decline

ORIGIN = date(2024, 2, 1)


def close(actual, expected, *, rel=2e-9, absolute=1e-10):
    assert isclose(actual, expected, rel_tol=rel, abs_tol=absolute), (actual, expected)


def reject(code, function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except WellkitError as error:
        assert error.code == code, (error.code, code)
    else:
        raise AssertionError(f"expected {code}")


def fit_cumulative(points, **options):
    """A free b is experimental: accept its warning there, and only there."""
    with warnings.catch_warnings():
        if options["b"] is None:
            warnings.simplefilter("ignore", wellkit.ExperimentalWarning)
        return decline.fit_cumulative_time(points, **options)


def quadrature(rate, start, stop, knots=()):
    # Composite Simpson on smooth pieces, independent of the integral under test.
    edges = (start, *(knot for knot in knots if start < knot < stop), stop)
    pieces = []
    for left, right in zip(edges, edges[1:]):
        panels = 4096
        step = (right - left) / panels
        pieces.append((rate(left) + rate(right) + fsum(
            (4 if j % 2 else 2) * rate(left + j * step)
            for j in range(1, panels))) * step / 3)
    return fsum(pieces)


def check_projection():
    curve = decline.ProductionCurve(
        ORIGIN, 120, 0.02, 0.5, ramp=decline.Ramp(0, 7.25),
        plateau=decline.Plateau(4), terminal_decline_per_day=0.018)
    # Solve the nominal decline equation independently before quadrature.
    switch = 11.25 + 2 * (1 / .018 - 1 / .02)
    knots = (7.25, 11.25, switch)

    def rate(t):
        if t <= 7.25:
            return 120 * (t / 7.25)
        if t <= 11.25:
            return 120
        if t <= switch:
            return 120 / (1 + .01 * (t - 11.25)) ** 2
        return 120 * (.018 / .02) ** 2 * exp(-.018 * (t - switch))

    close(curve.decline_start_days, 11.25)
    close(curve.terminal_start_days, switch)
    for t in (0, *knots, 29, 60):
        close(curve.rate_at_days(t), rate(t))
        close(curve.cumulative_at_days(t), quadrature(rate, 0, t, knots))
    for t in knots:
        for dt in (-1e-6, 1e-6):
            close(curve.rate_at_days(t + dt), rate(t + dt))
            close(curve.cumulative_at_days(t + dt), quadrature(rate, 0, t + dt, knots))
    h = 1e-4
    q = curve.rate_at_days(switch)
    for slope in ((q - curve.rate_at_days(switch - h))/h,
                  (curve.rate_at_days(switch + h) - q)/h):
        close(slope, -.018 * q, rel=3e-6)
    rows = decline.forecast(curve, as_of=date(2024, 1, 31), months=2)
    assert [r.month_end for r in rows] == [date(2024, 1, 31), date(2024, 2, 29), date(2024, 3, 31)]
    assert rows[0].volume_bbl == rows[0].cumulative_bbl == rows[0].rate_bbl_day == 0
    for row, start, stop in zip(rows[1:], (0, 29), (29, 60)):
        close(row.volume_bbl, quadrature(rate, start, stop, knots))
        close(row.cumulative_bbl, quadrature(rate, 0, stop, knots))
        close(row.rate_bbl_day, rate(stop))
    start, stop = 2000.0, 2000.0 + .001
    close(curve.volume_between_days(start, stop),
          quadrature(rate, start, stop), absolute=0)
    assert curve.volume_between_days(20, 20) == 0
    for b in (0, 1e-11, 0.99999999999, 1):
        curve = decline.ProductionCurve(ORIGIN, 120, .02, b)
        expected = {
            0: -6000 * expm1(-.02 * 57),
            1: 6000 * log1p(.02 * 57),
        }[round(b)]
        close(curve.cumulative_at_days(57), expected, rel=2e-11)
        close(curve.volume(ORIGIN, ORIGIN + timedelta(days=57)), expected, rel=2e-11)
    constant = decline.ProductionCurve(ORIGIN, 12, 0, .7, plateau=decline.Plateau(3))
    close(constant.cumulative_at_days(60), 720)
    reject("invalid_time", constant.rate_at_days, -1)
    reject("before_anchor", constant.rate, date(ORIGIN.year - 1, 1, 1))
    reject("invalid_interval", constant.volume_between_days, 5, 4)
    reject("invalid_number", decline.Ramp, False, 1)
    reject("invalid_terminal_decline", decline.ProductionCurve, ORIGIN, 12, .02, 0,
           terminal_decline_per_day=.01)


def check_fit():
    days = (0, 20, 45, 90, 150, 240, 360)
    datum = 987
    # Harmonic Arps for the endpoint, and a hand-derived half-b primitive for free b.
    for fixed_b, actual_b, cumulative in (
        (1, 1, lambda t: 8000 * log1p(.01 * t)),
        (None, .5, lambda t: 80 * t / (1 + .005 * t)),
        (0, 0, lambda t: -8000 * expm1(-.01 * t)),
    ):
        points = [decline.CumulativeTimePoint(ORIGIN + timedelta(days=t), datum + cumulative(t))
                  for t in days]
        fit = fit_cumulative(points, origin=ORIGIN, cumulative_origin_bbl=datum,
                             basis="surface", b=fixed_b, decline_bounds_per_day=(0, .05))
        assert fit.status == "converged" and fit.identification == "identified"
        close(fit.model.q0_bbl_day, 80, rel=2e-6)
        close(fit.model.decline_per_day, .01, rel=2e-6)
        close(fit.model.b, actual_b, rel=2e-6)
        for actual, residual, day in zip(fit.fitted_incremental_bbl, fit.residuals_bbl, days):
            close(actual, cumulative(day), rel=2e-6)
            close(residual, cumulative(day) - actual)
        assert fit.evaluations > 0 and fit.rmse_bbl < .002
    points = [decline.CumulativeTimePoint(ORIGIN + timedelta(days=t), 80 * t) for t in days]
    options = dict(origin=ORIGIN, cumulative_origin_bbl=0, basis="surface",
                   b=None, decline_bounds_per_day=(0, .05))
    flat = fit_cumulative(points, **options)
    # A line has zero decline, so b cannot be identified: no model is returned.
    assert flat.model is None and flat.status == "bound_limited" and flat.identification == "weak"
    assert "decline_lower" in flat.active_constraints
    reject("invalid_basis", fit_cumulative, points, **(options | {"basis": "reservoir"}))
    reject("fit_not_converged", fit_cumulative, points, **options, max_iterations=1)


def check_eur():
    options = dict(anchor=ORIGIN, historical_bbl=1000, q0_bbl_day=80, b=.5,
                   minimum_rate_bbl_day=20, decline_bounds_per_day=(.001, .03))
    solved = decline.solve_target_eur(target_total_bbl=9000, **options)
    # q = 80/(1+.005*t)^2 crosses 20 at day 200. Its independent
    # half-b primitive is 80*t/(1+.005*t), hence remaining 8000.
    close(solved.model.decline_per_day, .01)
    close(solved.elapsed_days, 200)
    close(solved.end_rate_bbl_day, 20)
    close(solved.historical_bbl, 1000)
    close(solved.remaining_bbl, quadrature(lambda t: 80 / (1+.005*t)**2, 0, 200))
    close(solved.total_bbl, 9000)
    close(solved.residual_bbl, 0)
    other = decline.solve_target_eur(target_total_bbl=5000, **options)
    close(other.model.decline_per_day, .02)
    close(other.elapsed_days, 100)
    for code, changed in (
        ("infeasible_target", {"target_total_bbl": 1000}),
        ("infeasible_target", {"target_total_bbl": 1001}),
        ("ambiguous_target", {"minimum_rate_bbl_day": 80}),
        ("asymptotic_target", {"minimum_rate_bbl_day": 0}),
    ):
        reject(code, decline.solve_target_eur, **(options | {"target_total_bbl": 9000} | changed))
    for b, expected in ((0, 6000), (1, 8000 * log(4))):
        result = decline.solve_target_eur(target_total_bbl=1000 + expected, **(options | {"b": b}))
        close(result.model.decline_per_day, .01)


if __name__ == "__main__":
    check_projection()
    check_fit()
    check_eur()
    print(f"Classic production acceptance passed using {Path(wellkit.__file__).resolve()}")
