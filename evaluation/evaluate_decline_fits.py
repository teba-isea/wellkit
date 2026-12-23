"""Independent checks of the stable rate-time and cumulative fits of an installed wheel.

The optima here are computed with NumPy and SciPy only, from the equations, and
never through Wellkit. Run outside the checkout with the case file as argument:
python -I evaluate_decline_fits.py nist-strd-decline.json
"""

import json
import sys
import warnings
from datetime import date, timedelta
from math import sin
from pathlib import Path

import numpy as np
from scipy.optimize import brentq, least_squares, minimize, minimize_scalar
from scipy.stats import f as f_distribution

import wellkit
from wellkit import decline


ORIGIN = date(2024, 1, 1)


def arps(t, q0, D, b):
    return q0 * np.exp(-D * t) if b == 0 else q0 * (1 + b * D * t)**(-1 / b)


def independent_optimum(t, y, *, scale, b, weights):
    """Smallest objective over several Nelder-Mead starts, each restarted until it settles."""
    def objective(p):
        q0, D = 100 * p[0], p[1] / 100
        r = arps(t, q0, D, b if b is not None else p[2]) - y
        if scale is None:
            return float(np.sum(weights * r * r))
        return float(np.sum(weights * 2 * scale**2 * (np.sqrt(1 + (r / scale)**2) - 1)))

    bounds = [(.01, 100), (0, 20)] + ([] if b is not None else [(0, 1)])
    found = []
    for start in ((4, 1.5, .5), (1, .2, .1), (8, 5, .9), (3, 3, .3), (6, .8, .7)):
        x = np.array(start[:len(bounds)], dtype=float)
        for _ in range(6):
            result = minimize(objective, x, method="Nelder-Mead", bounds=bounds,
                              options={"xatol": 1e-12, "fatol": 1e-14, "maxfev": 40000})
            x = result.x
        found.append((result.fun, tuple(x)))
    best_value, best = min(found)
    agreeing = sum(value <= best_value * (1 + 1e-6) for value, _ in found)
    q0, D = 100 * best[0], best[1] / 100
    return (q0, D, b if b is not None else best[2]), best_value, agreeing


def check_soft_l1():
    t = np.arange(0, 181, 12.0)
    clean = arps(t, 400, .015, .6) * np.array([1 + .03 * sin(2.3 * i) for i in range(len(t))])
    spoiled = clean.copy()
    spoiled[[3, 9]] *= 2.5
    spoiled[12] *= .4
    recency = np.linspace(.25, 1, len(t))
    worst = [0.0, 0.0]
    for name, y in (("clean", clean), ("outliers", spoiled)):
        points = [decline.RatePoint(ORIGIN + timedelta(days=int(d)), float(q))
                  for d, q in zip(t, y)]
        for b in (.6, None):
            for label, weights, scale in (("soft_l1", None, 5.0), ("soft_l1 weighted", recency, 5.0),
                                          ("ordinary weighted", recency, None)):
                options = decline.RateTimeOptions(
                    rate_bounds_bbl_day=(1, 10000), decline_bounds_per_day=(0, .2),
                    method="ordinary" if scale is None else "soft_l1", loss_scale_bbl_day=scale)
                with warnings.catch_warnings():
                    if b is None and scale is not None:  # soft_l1 with free b is experimental
                        warnings.simplefilter("ignore", wellkit.ExperimentalWarning)
                    fit = decline.fit_rate_time(
                        points, options, origin=ORIGIN,
                        **({"b": b} if b is not None else {"b_bounds": (0, 1)}),
                        weights=None if weights is None else
                        [(point.at, float(w)) for point, w in zip(points, weights)])
                parameters, value, agreeing = independent_optimum(
                    t, y, scale=scale, b=b, weights=np.ones(len(t)) if weights is None else weights)
                assert agreeing >= 3, f"only {agreeing} independent starts agree"
                if fit.model is None:
                    # No model is returned, so the independent optimum must show why.
                    at_bound = min(parameters[2], 1 - parameters[2]) < 1e-6
                    assert fit.status == ("bound_limited" if at_bound else "b_unidentified")
                    error = 0.0
                else:
                    assert fit.status == ("solved" if b is not None else "converged")
                    got = (fit.model.q0_bbl_day, fit.model.decline_per_day, fit.model.b)
                    error = max(abs(g / p - 1) for g, p in zip(got, parameters))
                excess = fit.loss / value - 1
                print(f"{name:8} b={'free' if b is None else b} {label:17} {fit.status:14} "
                      f"parameters {error:.1e}, objective {excess:+.1e}, starts agreeing {agreeing}")
                # Below zero, the library found a lower objective than every independent start.
                # An interior-point solver stops just inside a bound, so that case is held looser.
                assert fit.model is not None or excess < 1e-5, excess
                worst = [max(worst[0], error), max(worst[1], excess if fit.model else 0.0)]
    assert worst[0] < 2e-6 and worst[1] < 1e-9, worst
    print(f"soft_l1 and weighted fits: largest relative error {worst[0]:.1e} in a parameter; "
          f"objective at most {worst[1]:.1e} above the independent optimum")


def independent_minimum(sse):
    """The b in [0, 1] of least sse, by a scan and a bounded search around its lowest node."""
    grid = np.linspace(0, 1, 101)
    values = [sse(b) for b in grid]
    k = int(np.argmin(values))
    found = minimize_scalar(sse, method="bounded", options={"xatol": 1e-10},
                            bounds=(grid[max(k - 1, 0)], grid[min(k + 1, 100)]))
    return min([(float(found.fun), float(found.x)), (values[k], float(grid[k]))])[1]


def independent_interval(sse, best, observations, parameters=3):
    """The b in [0, 1] with sse(b) <= sse(best)*(1 + F(.95; 1, n-p)/(n-p)), by scan and Brent."""
    target = sse(best) * (1 + f_distribution.ppf(.95, 1, observations - parameters)
                          / (observations - parameters))
    ends = []
    for bound in (0.0, 1.0):
        grid = np.linspace(best, bound, 101)
        inside = [sse(b) <= target for b in grid]
        if inside[-1]:
            ends.append(bound)
            continue
        last = max(i for i, ok in enumerate(inside) if ok)
        ends.append(brentq(lambda b: sse(b) - target, grid[last], grid[last + 1], xtol=1e-12))
    return tuple(ends)


def rate_profile(t, y, q0, D):
    def sse(b):
        fit = least_squares(lambda p: arps(t, p[0] * q0, p[1] * D, b) - y, [1, 1],
                            bounds=([1e-3, 1e-3], [1e3, 1e3]), xtol=1e-15, ftol=1e-15, gtol=1e-15)
        return 2 * fit.cost
    return sse


def cumulative_profile(t, y):
    """For each b and D the best q0/D is a projection, which leaves one unknown."""
    def sse(b):
        def residuals(u):
            x = np.exp(u[0]) * t
            if b == 0:
                g = -np.expm1(-x)
            elif b == 1:
                g = np.log1p(x)
            else:
                g = (1 - (1 + b * x)**(-(1 - b) / b)) / (1 - b)
            return (g @ y) / (g @ g) * g - y
        return 2 * min(least_squares(residuals, [u], xtol=1e-15, ftol=1e-15, gtol=1e-15).cost
                       for u in np.log([1e-5, 1e-4, 1e-3, 1e-2]))
    return sse


def check_intervals(path):
    cases = json.loads(Path(path).read_text())["cases"]
    rows = cases["Misra1b"]["data"]
    t = np.array([10 * x for _, x in rows])
    y = np.array([value for value, _ in rows])
    sse = cumulative_profile(t, y)
    # Misra1a to 1d fit the same data with b = 0, 1/3, 2/3 and 1/2: four certified profile points.
    for name, b in (("Misra1a", 0), ("Misra1b", 1 / 3), ("Misra1d", .5), ("Misra1c", 2 / 3)):
        error = sse(b) / float(cases[name]["residual_sum_of_squares"]) - 1
        assert abs(error) < 1e-9, (name, error)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", wellkit.ExperimentalWarning)  # free b, cumulative
        misra = decline.fit_cumulative_time(
            [decline.CumulativeTimePoint(ORIGIN + timedelta(days=round(10 * x)), value)
             for value, x in rows],
            origin=ORIGIN, cumulative_origin_bbl=0, basis="surface", b=None,
            decline_bounds_per_day=(0, 1))
    found = [("Misra1b cumulative", misra, sse, len(rows))]

    case = cases["Bennett5"]
    t = np.array([round(1e5 * x) for _, x in case["data"]], float)
    y = -np.array([value for value, _ in case["data"]])
    points = [decline.RatePoint(ORIGIN + timedelta(days=int(a)), float(q)) for a, q in zip(t, y)]
    bennett = decline.fit_rate_time(points, decline.RateTimeFreeB(
        reference_rate_bbl_day=10, rate_bounds_bbl_day=(1, 1000),
        decline_bounds_per_day=(1e-8, 1e-6), b_bounds=(0, 1)), origin=ORIGIN)
    found.append(("Bennett5", bennett, rate_profile(t, y, 40.8, 2.295e-7), len(t)))

    t = np.arange(0, 400, 16.0)
    noise = np.random.default_rng(7).standard_normal(len(t))
    y = arps(t, 500, .02, .5) * (1 + .03 * noise)
    points = [decline.RatePoint(ORIGIN + timedelta(days=int(a)), float(q)) for a, q in zip(t, y)]
    noisy = decline.fit_rate_time(points, decline.RateTimeOptions(
        rate_bounds_bbl_day=(1, 5000), decline_bounds_per_day=(0, 1)),
        origin=ORIGIN, b_bounds=(0, 1))
    found.append(("noisy rates", noisy, rate_profile(t, y, 500, .02), len(t)))

    for label, fit, sse, observations in found:
        # The minimum is found here too, so a wrong library optimum cannot move both intervals.
        best = independent_minimum(sse)
        assert abs(fit.free_b.candidate_b - best) < 1e-5, (label, fit.free_b.candidate_b, best)
        interval = independent_interval(sse, best, observations)
        difference = np.subtract(fit.free_b.b_interval, interval)
        print(f"{label}: {fit.status}, b {best:.6f}, interval {interval}, library minus "
              f"independent {difference}")
        assert np.max(np.abs(difference)) < 1e-6, (label, fit.free_b.b_interval, interval)


def check_nist(path):
    cases = json.loads(Path(path).read_text())["cases"]
    for name, b, factor in (("Misra1a", 0, 1), ("Misra1b", 1 / 3, 1.5), ("Misra1c", 2 / 3, 3),
                            ("Misra1d", .5, 2), ("BoxBOD", 0, 1)):
        case = cases[name]
        b1, b2 = (float(case["certified"][key]) for key in ("b1", "b2"))
        # One unit of x is 10 days, so every x is a whole day and nothing is rounded.
        points = [decline.CumulativeTimePoint(ORIGIN + timedelta(days=round(10 * x)), y)
                  for y, x in case["data"]]
        fit = decline.fit_cumulative_time(points, origin=ORIGIN, cumulative_origin_bbl=0,
                                          basis="surface", b=b, decline_bounds_per_day=(0, 1))
        errors = (fit.model.q0_bbl_day / (b1 * b2 / 10) - 1,
                  fit.model.decline_per_day / (factor * b2 / 10) - 1)
        assert fit.status == "converged" and max(map(abs, errors)) < 1e-7, (name, errors)
        print(f"{name}: q0 {errors[0]:+.1e}, D {errors[1]:+.1e}")

    case = cases["Bennett5"]
    b1, b2, b3 = (float(case["certified"][key]) for key in ("b1", "b2", "b3"))
    certified = np.array([-b1 * b2**(-1 / b3), 1 / (b2 * b3), b3])
    x = np.array([row[1] for row in case["data"]])
    y = -np.array([row[0] for row in case["data"]])

    def optimum(times):
        result = least_squares(lambda p: arps(times, p[0] * 40, p[1] * .02, p[2]) - y,
                               certified / (40, .02, 1), xtol=1e-15, ftol=1e-15, gtol=1e-15,
                               max_nfev=20000)
        return result.x * (40, .02, 1)

    exact, rounded = optimum(x), optimum(np.round(x * 1e5) / 1e5)
    print("Bennett5 independent optimum on exact x, against certified:", exact / certified - 1)
    print("Bennett5 shift caused by rounding x to whole days:", rounded / exact - 1)
    points = [decline.RatePoint(ORIGIN + timedelta(days=round(1e5 * a)), float(q))
              for a, q in zip(x, y)]
    spec = dict(reference_rate_bbl_day=10, rate_bounds_bbl_day=(1, 1000),
                decline_bounds_per_day=(1e-8, 1e-6), b_bounds=(0, 1))
    fits = {
        "RateTimeOptions": decline.fit_rate_time(points, decline.RateTimeOptions(
            rate_bounds_bbl_day=(1, 1000), decline_bounds_per_day=(1e-9, 1e-4), max_nfev=5000),
            origin=ORIGIN, b_bounds=(0, 1)),
        "RateTimeFreeB": decline.fit_rate_time(points, decline.RateTimeFreeB(**spec),
                                               origin=ORIGIN),
        "LateFreeB": decline.fit_late(points, decline.LateFreeB(**spec), origin=ORIGIN,
                                      bdf_since=points[0].at, bdf_until=points[-1].at,
                                      basis="empirical_arps_bdf"),
    }
    for label, fit in fits.items():
        assert fit.status == "converged", (label, fit.status)
        model = fit.model
        got = (np.array([model.rate_scale_bbl_day, model.decline_scale_per_day, model.b])
               if label == "LateFreeB" else
               np.array([model.q0_bbl_day, model.decline_per_day, model.b]))
        got = got * (1, 1e5, 1)
        errors = got / rounded - 1
        print(f"{label}: against the rounded-data optimum", errors,
              "against certified", got / certified - 1)
        assert np.max(np.abs(errors)) < 2e-6, (label, errors)


if __name__ == "__main__":
    location = Path(wellkit.__file__).resolve()
    assert "site-packages" in location.parts, f"expected an installed wheel, got {location}"
    check_soft_l1()
    check_nist(sys.argv[1])
    check_intervals(sys.argv[1])
    print("PASS: stable decline fits against independent optima, profiles and NIST values")
