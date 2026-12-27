"""Measure wellkit.quality on synthetic data: false alarms, detection and the line estimators.

Run from the repository root: ``uv run python evaluation/evaluate_quality.py``.
Every series is drawn here, so the truth is known. Results are summarised in specs/quality.md.
"""

from datetime import date, timedelta

import numpy as np
from scipy.optimize import least_squares

from wellkit import quality

START = date(2020, 1, 1)


def series(rng, n, *, slope=0.0, noise="gaussian"):
    """An irregular calendar of n dates and a straight trend with unit noise."""
    ages = np.sort(rng.choice(20 * n, n, replace=False))
    draw = rng.standard_normal(n) if noise == "gaussian" else rng.standard_t(3, n)
    values = slope * ages + draw
    return ages, [(START + timedelta(int(a)), float(v)) for a, v in zip(ages, values)]


def outlier_rates():
    print("outlier false alarms per judged value, half window 150 days, 20 series of 60")
    for alpha in (0.01, 0.05):
        for trend in ("level", "line"):
            for slope, noise in ((0.0, "gaussian"), (0.02, "gaussian"), (0.0, "student-3")):
                rng = np.random.default_rng(11)
                flagged = judged = found = planted = 0
                for _ in range(20):
                    _, rows = series(rng, 60, slope=slope, noise=noise)
                    options = {"half_window_days": 150, "trend": trend, "scale": "linear",
                                   "false_alarm_rate": alpha}
                    report = quality.find_outliers(rows, **options)
                    flagged += len(report.flags)
                    judged += report.rows - len(report.unjudged)
                    wrong = int(rng.integers(60))
                    rows[wrong] = (rows[wrong][0], rows[wrong][1] + 8.0)
                    report = quality.find_outliers(rows, **options)
                    planted += wrong not in report.unjudged
                    found += wrong in {f.index for f in report.flags}
                print(f"  alpha={alpha} trend={trend:5s} slope={slope} {noise:9s}: "
                      f"false alarms {flagged / judged:.4f}, 8-sigma error found {found / planted:.2f}")


def shift_rates():
    print("level shifts, 100 series of 40, false_alarm_rate=0.05 for the first split")
    for trend in ("level", "line"):
        for slope, noise, step in ((0.0, "gaussian", 0), (0.02, "gaussian", 0), (0.0, "student-3", 0),
                                   (0.0, "gaussian", 2), (0.0, "gaussian", 4), (0.02, "gaussian", 4)):
            rng = np.random.default_rng(12)
            hit = near = 0
            for _ in range(100):
                _, rows = series(rng, 40, slope=slope, noise=noise)
                rows = [(d, v + (step if i >= 20 else 0)) for i, (d, v) in enumerate(rows)]
                events = quality.find_level_shifts(rows, trend=trend, scale="linear",
                                                   false_alarm_rate=0.05).events
                hit += bool(events)
                near += any(abs([d for d, _ in rows].index(e.date) - 20) <= 2 for e in events)
            what = f"step {step} sigma" if step else "no step"
            located = f", within 2 rows {near / 100:.2f}" if step else ""
            print(f"  trend={trend:5s} slope={slope} {noise:9s} {what:12s}: any shift {hit / 100:.3f}{located}")


def _start(x, y):
    fit = quality.fit_line(x, y, method="theil_sen")
    residual = y - fit.intercept - fit.slope * x
    return np.array([fit.slope, fit.intercept]), np.median(np.abs(residual - np.median(residual)))


def huber(x, y):
    """Iteratively reweighted least squares, c = 1.345, MAD scale (Huber 1964)."""
    design = np.c_[x, np.ones_like(x)]
    p, _ = _start(x, y)
    for _ in range(50):
        residual = y - design @ p
        scale = 1.4826 * np.median(np.abs(residual - np.median(residual)))
        weight = np.sqrt(np.minimum(1, 1.345 * scale / np.maximum(np.abs(residual), 1e-12)))
        new = np.linalg.lstsq(design * weight[:, None], y * weight, rcond=None)[0]
        if np.allclose(new, p, rtol=1e-10, atol=1e-12):
            break
        p = new
    return p[0]


def soft_l1(x, y):
    p, mad = _start(x, y)
    return least_squares(lambda q: y - q[0] * x - q[1], p, loss="soft_l1", f_scale=1.4826 * mad).x[0]


ESTIMATORS = {
    "least_squares": lambda x, y: np.polyfit(x, y, 1)[0],
    "theil_sen": lambda x, y: quality.fit_line(x, y, method="theil_sen").slope,
    "huber": huber,
    "soft_l1": soft_l1,
    "ransac": lambda x, y: quality.fit_line(x, y, method="ransac", trials=200).slope,
}


def line_errors(trials=150):
    print("median absolute error of the slope (true 2, noise 0.1, x in 0..1)")
    for n in (8, 20, 60):
        for kind, share in (("clean", 0), ("student-2", 0), ("both signs", .2), ("both signs", .4),
                            ("one side", .3), ("leverage", .2), ("leverage", .4)):
            rng = np.random.default_rng(13)
            errors = {name: [] for name in ESTIMATORS}
            for _ in range(trials):
                x = np.sort(rng.uniform(0, 1, n))
                y = 1 + 2 * x + 0.1 * (rng.standard_t(2, n) if kind == "student-2" else rng.standard_normal(n))
                k = round(share * n)
                if kind == "both signs":
                    i = rng.choice(n, k, replace=False)
                    y[i] += rng.choice([-1, 1], k) * rng.uniform(1, 5, k)
                elif kind == "one side":
                    y[rng.choice(n, k, replace=False)] += rng.uniform(1, 5, k)
                elif kind == "leverage" and k:
                    x[-k:] = rng.uniform(1.5, 2, k)
                    y[-k:] = rng.normal(0, 0.3, k)
                for name, fit in ESTIMATORS.items():
                    errors[name].append(abs(fit(x, y) - 2))
            print(f"  n={n:2d} {kind:10s} {share:.1f} " +
                  " ".join(f"{name}={np.median(e):.3f}" for name, e in errors.items()))


if __name__ == "__main__":
    outlier_rates()
    shift_rates()
    line_errors()
