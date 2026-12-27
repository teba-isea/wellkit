"""Independent synthetic acceptance through the installed public API.

Optional --petbox uses the already installed petbox-dca reference kernels.
"""

import argparse
from dataclasses import replace
from datetime import date, timedelta

import numpy as np
from scipy.optimize import differential_evolution, least_squares

from wellkit import decline as d
from wellkit.production_clock import MonthlyReport


ORIGIN = date(2019, 1, 1)
ANCHOR_AGE = 75
ANCHOR = ORIGIN + timedelta(days=ANCHOR_AGE)
RATE = (2, 5000)
DUONG = d.DuongFitOptions(anchor=ANCHOR, rate_bounds_bbl_day=RATE,
                          a_bounds=(.2, 8), m_bounds=(1.015, 2.6))
SEPD = d.SEPDFitOptions(rate_bounds_bbl_day=RATE, tau_bounds_days=(5, 8000), n_bounds=(.08, 1))
PLE = d.PLEFitOptions(rate_bounds_bbl_day=RATE, d_hat_bounds_per_day_n=(0, .65),
                       d_infinity_bounds_per_day=(0, .035), n_bounds=(.08, 1))


def duong(t, values):
    q, a, m = values
    return q * np.exp(-m * np.log(t / ANCHOR_AGE) + a / (1 - m) * (t**(1-m) - ANCHOR_AGE**(1-m)))


def sepd(t, values):
    q, tau, n = values
    return q * np.exp(-(t / tau)**n)


def ple(t, values):
    q, power, terminal, n = values
    return q * np.exp(-power * t**n - terminal * t)


def rival(petbox, label, t, values):
    if label == "duong":
        _, a, m = values
        q1 = duong(np.asarray(1.0), values)
        return petbox.Duong(float(q1), a, m, validate_params=(False,)*3).rate(t)
    if label == "sepd":
        return petbox.SE(*values, validate_params=(False,)*3).rate(t)
    return petbox.PLE(*values, validate_params=(False,)*4).rate(t)


CASES = (
    ("duong", DUONG, duong, (RATE, DUONG.a_bounds, DUONG.m_bounds), ("q_anchor_bbl_day", "a", "m"),
     ((325, 1.2, 1.065), (620, 3.5, 1.45), (60, 6.5, 2.15), (1200, 2.3, 1.25))),
    ("sepd", SEPD, sepd, (RATE, SEPD.tau_bounds_days, SEPD.n_bounds), ("q0_bbl_day", "tau_days", "n"),
     ((160, 50, .16), (400, 380, .87), (835, 1500, .42), (375, 18, .62))),
    ("ple", PLE, ple, (RATE, PLE.d_hat_bounds_per_day_n, PLE.d_infinity_bounds_per_day, PLE.n_bounds),
     ("q0_bbl_day", "d_hat_per_day_n", "d_infinity_per_day", "n"),
     ((300, .057, .0007, .38), (500, .16, .0016, .26), (220, .028, .0009, .68),
      (850, .33, .00019, .17))),
)


def check(petbox):
    rng = np.random.default_rng(20261227)
    ages = np.unique(np.rint(np.geomspace(2, 3350, 58)).astype(int))
    dates = [ORIGIN + timedelta(days=int(t)) for t in ages]
    largest_gap = largest_rival_gap = 0.
    for label, options, formula, bounds, names, cases in CASES:
        lo, hi = np.asarray(bounds).T
        for values in cases:
            truth = formula(ages, values)
            weights = rng.uniform(.6, 1.4, len(ages))
            given = [(at, float(w)) for at, w in zip(dates, weights, strict=True)]
            for noise in (0., .004):
                observed = truth * (1 + rng.normal(0, noise, len(ages)))
                scale = .01 * max(truth)
                opts = options if not noise else replace(options, method="soft_l1", loss_scale_bbl_day=float(scale))
                points = [d.RatePoint(at, float(q)) for at, q in zip(dates, observed, strict=True)]
                fitted = d.fit_rate_time(points, opts, origin=ORIGIN, weights=given)
                actual = np.array([getattr(fitted.model, name) for name in names])

                def objective(point, calc=formula):
                    error = calc(ages, point) - observed
                    cost = error**2
                    if noise:
                        cost = 2 * cost / (np.hypot(1, error/scale) + 1)
                    return weights @ cost

                de = differential_evolution(objective, bounds, rng=rng, popsize=14, maxiter=500,
                                            tol=1e-8, atol=1e-12, polish=True)
                gap = abs(fitted.loss - de.fun) / max(1.0, de.fun)
                largest_gap = max(largest_gap, gap)
                assert gap < 5e-5, (label, values, noise, actual, de.x, gap)
                individual = np.abs(actual / values - 1)
                curve_error = np.linalg.norm(formula(ages, actual)-truth) / np.linalg.norm(truth)
                if not noise:
                    assert max(individual) < 1e-3, (label, values, actual, individual)
                else:
                    assert curve_error < .009, (label, values, actual, curve_error)
                    if fitted.status == "converged":
                        assert max(individual) < .45, (label, values, actual, individual)

                rival_gap = None
                if petbox is not None:
                    def calc(t, params):
                        return rival(petbox, label, t, params)

                    def coefficients(point):
                        if label == "ple":
                            q, power, fraction, n = point
                            return q, power, fraction * min(power, hi[2]), n
                        return point

                    def residual(point):
                        e = calc(ages, coefficients(point)) - observed
                        factor = np.sqrt(weights if not noise else 2*weights/(np.hypot(1, e/scale) + 1))
                        return e * factor

                    # Petbox imposes Dinf <= Di, so its terminal parameter
                    # traverses the intersection via a fraction. Elsewhere
                    # fit in physical coordinates from random starts.
                    rival_hi = hi if label != "ple" else np.array([hi[0], hi[1], 1, hi[3]])
                    solves = [least_squares(residual, rng.uniform(lo, rival_hi), bounds=(lo, rival_hi),
                                            x_scale="jac", max_nfev=1200, gtol=1e-10,
                                            ftol=1e-10, xtol=1e-10)
                              for _ in range(12)]
                    best = min(solves, key=lambda fit: fit.cost)
                    rival_gap = abs(fitted.loss - objective(coefficients(best.x), calc)) / max(1.0, fitted.loss)
                    largest_rival_gap = max(largest_rival_gap, rival_gap)
                    assert rival_gap < 5e-5, (label, values, noise, best.x, rival_gap)
                print(label, values, f"noise={noise:g}", fitted.status,
                      f"max_param_error={max(individual):.4g} curve_L2={curve_error:.4g}",
                      f"objective_gap={gap:.3g} petbox_gap={rival_gap}", flush=True)
    print("largest gaps:", largest_gap, largest_rival_gap)


def check_monthly():
    calendar = [date(2019 + i // 12, i % 12 + 1, 1) for i in range(61)]
    for label, options, formula, _, names, cases in CASES:
        values = cases[1]
        rates = [float(formula((left - ORIGIN).days + (right-left).days / 2, values))
                 for left, right in zip(calendar, calendar[1:])]
        reports = [MonthlyReport(left, right, right, rate*(right-left).days, (right-left).days)
                   for left, right, rate in zip(calendar, calendar[1:], rates)]
        fit = d.fit_monthly_rate_window(reports, history_start=ORIGIN, cutoff=calendar[-1], options=options)
        assert np.allclose([getattr(fit.model, name) for name in names], values, rtol=.001)
        print("monthly", label, fit.status, f"RMSE={fit.rmse_bbl_day:.4g}")
    options = replace(SEPD, tau_bounds_days=(100, 1e12))
    points = [d.RatePoint(ORIGIN + timedelta(days=i), 100 + .08*(-1)**i) for i in range(35)]
    weak = d.fit_rate_time(points, options, origin=ORIGIN)
    assert weak.status == "parameters_unidentified" and abs(weak.model.rate(ORIGIN)-100) < .15
    print("flat SEPD", weak.status)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--petbox", action="store_true")
    args = parser.parse_args()
    petbox = None
    if args.petbox:
        from petbox import dca as petbox
    check(petbox)
    check_monthly()
