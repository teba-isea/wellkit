"""Independent synthetic checks for the public API of an installed wheel."""

from datetime import date, timedelta
from math import exp, isclose, sqrt
from pathlib import Path

import wellkit
from wellkit import WellkitError, decline
from wellkit.serialize import dumps, loads


START = date(2024, 1, 23)
OFFSETS = (0, 2, 8, 19, 32, 46, 63, 85, 113, 151, 186, 244)
STOP = START + timedelta(days=245)
AS_OF = START + timedelta(days=271)
Q0, D, B = 180.0, .014, .55


def rate(t, b, q0=Q0, decline_rate=D):
    if b == 0:
        return q0 * exp(-decline_rate * t)
    return q0 / (1 + b * decline_rate * t)**(1 / b)


def history(b=B, spikes=False):
    return [decline.RatePoint(START + timedelta(days=t),
                             rate(t, b) + (400 if spikes and i in (2, 7) else 0))
            for i, t in enumerate(OFFSETS)]


def options(**kwargs):
    return decline.RateTimeOptions(rate_bounds_bbl_day=(2, 900),
                                   decline_bounds_per_day=(0, .25), **kwargs)


def fit(rows, **kwargs):
    return decline.fit_rate_time(rows, kwargs.pop("options"), origin=START, start=START, stop=STOP,
                                 **kwargs)


def close(value, expected, rel=2e-5, abs_tol=2e-6):
    assert isclose(value, expected, rel_tol=rel, abs_tol=abs_tol), (value, expected)


def reject(code, run):
    try:
        run()
    except WellkitError as error:
        assert error.code == code, (error.code, code)
    else:
        raise AssertionError(f"expected {code}")


def check_fits():
    for b in (0, B, 1):
        result = fit(history(b), b=b, options=options())
        assert result.model.b == b
        close(result.model.q0_bbl_day, Q0)
        close(result.model.decline_per_day, D)
        close(result.rmse_bbl_day, 0)
        close(result.r_squared, 1)
    clean = fit(history(), b_bounds=(.1, .9), options=options())
    close(clean.model.b, B)
    close(clean.model.q0_bbl_day, Q0)
    close(clean.model.decline_per_day, D)
    rows = history(spikes=True)
    ordinary = fit(rows, b=B, options=options())
    robust = fit(rows, b=B, options=options(method="soft_l1", loss_scale_bbl_day=1))
    ransac = options(method="ransac", ransac=decline.RansacControls(
        seed=31, threshold_bbl_day=.1, trials=96))
    selected = fit(rows, b_bounds=(0, 1), options=ransac)
    assert abs(robust.model.q0_bbl_day - Q0) < 0.1 * abs(ordinary.model.q0_bbl_day - Q0)
    close(selected.model.q0_bbl_day, Q0)
    close(selected.model.decline_per_day, D)
    close(selected.model.b, B)
    expected = tuple(i for i in range(len(rows)) if i not in (2, 7))
    assert selected.consensus_indices == selected.fit_indices == expected
    assert selected.trials_attempted == 96
    assert 0 < selected.hypotheses_solved <= 96
    assert selected == fit(rows, b_bounds=(0, 1), options=ransac)
    assert selected == fit(rows + [decline.RatePoint(STOP, float("nan")),
                                   decline.RatePoint(AS_OF, -45)],
                           b_bounds=(0, 1), options=ransac)
    residuals = [rate(t, B) - row.rate_bbl_day for t, row in zip(OFFSETS, rows)]
    for actual, expected_residual in zip(selected.residuals_bbl_day, residuals, strict=True):
        close(actual, expected_residual)
    close(selected.rmse_bbl_day, sqrt(sum(r*r for r in residuals) / len(rows)))
    assert loads(dumps(selected)) == selected

    zero = history()
    zero[5] = decline.RatePoint(zero[5].at, 0)
    result = fit(zero, b=B, options=options())
    assert result.residuals_bbl_day[5] > 0 and result.fit_indices == tuple(range(len(zero)))
    reject("insufficient_data", lambda: fit(zero[:2], b=B, options=options()))
    reject("insufficient_data", lambda: fit(zero[:3], b_bounds=(0, 1), options=options()))
    for direction in (0, 1):
        rows = [decline.RatePoint(row.at, 10 + i * direction) for i, row in enumerate(zero)]
        reject("non_declining_fit", lambda: fit(rows, b=B, options=options()))
    reject("fit_failed", lambda: fit(history(), b=B, options=options(max_nfev=1)))
    reject("invalid_b", lambda: fit(history(), b=1.01, options=options()))


def integrate_and_find_limit(model, limit):
    # Find the rate crossing by bisection, then integrate with composite Simpson.
    age = (AS_OF - model.anchor).days

    def curve(t):
        return rate(age + t, model.b, model.q0_bbl_day, model.decline_per_day)

    left, right = 0.0, 1.0
    while curve(right) > limit:
        right *= 2
    for _ in range(60):
        midpoint = (left + right) / 2
        if curve(midpoint) > limit:
            left = midpoint
        else:
            right = midpoint
    panels = 4096
    step = right / panels
    total = curve(0) + curve(right)
    total += sum((4 if i % 2 else 2) * curve(i * step) for i in range(1, panels))
    return right, total * step / 3


def check_sensitivity():
    def sensitivity(limit, exponents=(1, 0, B, 1.01)):
        return decline.eur_sensitivity(history(), start=START, stop=STOP,
                                       b_scenarios=exponents, as_of=AS_OF,
                                       historical_bbl=12800, minimum_rate_bbl_day=limit,
                                       options=options())

    result = sensitivity(6)
    assert result.as_of == AS_OF and result.historical_bbl == 12800
    assert tuple(row.b for row in result.scenarios) == (1, 0, B, 1.01)
    totals = []
    for row in result.scenarios[:3]:
        assert row.error_code is None
        duration, volume = integrate_and_find_limit(row.fit.model, 6)
        close(row.remaining_days, duration, rel=1e-10)
        close(row.remaining_bbl, volume, rel=1e-9)
        close(row.eur_bbl, 12800 + volume, rel=1e-9)
        totals.append(row.eur_bbl)
    assert result.scenarios[-1].error_code == "invalid_b"
    assert result.scenarios[-1].eur_bbl is None
    assert (result.eur_min_bbl, result.eur_max_bbl) == (min(totals), max(totals))
    assert loads(dumps(result)) == result
    stopped = sensitivity(100, (0, B, 1))
    assert all(row.remaining_days == row.remaining_bbl == 0 and row.eur_bbl == 12800
               for row in stopped.scenarios)
    failed = sensitivity(6, (1.01, 2))
    assert failed.eur_min_bbl is failed.eur_max_bbl is None
    reject("invalid_eur", lambda: sensitivity(0))


if __name__ == "__main__":
    location = Path(wellkit.__file__).resolve()
    assert "site-packages" in location.parts, f"expected an installed wheel, got {location}"
    missing = [name for name in ("RateTimeOptions", "RansacControls", "fit_rate_time",
                                "eur_sensitivity") if not hasattr(decline, name)]
    assert not missing, f"installed wheel lacks 5S public API: {', '.join(missing)}"
    check_fits()
    check_sensitivity()
    print("PASS: independent rate-time fits, window isolation, and EUR quadrature")
