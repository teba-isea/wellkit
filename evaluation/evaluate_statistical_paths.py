"""Independent synthetic 5W checks through the installed public API."""

from dataclasses import replace
from datetime import date
from math import exp, gamma, isclose, log, sqrt
from statistics import NormalDist

from wellkit import WellkitError
from wellkit.production_clock import Interruption, MonthlyAvailability, MonthlyReport
from wellkit.statistical_decline import FitOptions, fit_monthly, forecast_paths


def near(actual, expected, *, rel=1e-10, abs_=1e-10):
    assert isclose(actual, expected, rel_tol=rel, abs_tol=abs_), (actual, expected)


def reject(code, action):
    try:
        action()
    except WellkitError as exc:
        assert exc.code == code, (code, exc.code, str(exc))
    else:
        raise AssertionError(f"expected {code}")


def fixed_fit(*, clock="calendar", unit="day", sigma=.3, phi=.65, p=2., cutoff=None,
              late=False, unknown=False):
    edges = [date(2023, 11, 1), date(2023, 12, 1), date(2024, 1, 1)]
    issue = edges[-1] if cutoff is None else cutoff
    intervals = list(zip(edges[:-1], edges[1:]))
    if issue > edges[-1] and not unknown:
        intervals.append((edges[-1], issue))
    reports = [MonthlyReport(a, b, b, (b-a).days * 80, (b-a).days) for a, b in intervals]
    if late:
        reports.append(MonthlyReport(edges[1], edges[2], date(2024, 2, 1), 1e8, 1.))
        reports.append(MonthlyReport(date(2024, 2, 1), date(2024, 3, 1),
                                     date(2024, 3, 1), 1e9, 29.))
    duration = log(200.) if unit == "day" else log(8.)
    parameters = (log(100.) + duration, duration, 0., sigma, phi, p)
    options = FitOptions(prior=None, bounds=tuple((v, v) for v in parameters))
    return fit_monthly(reports, start=edges[0], cutoff=issue, clock=clock, time_unit=unit,
                       options=options)


def volume(left, right, scaling=1., *, unit="day"):
    # q = 100 / (1 + age/k)^2. Integrate independently of Curve.integral.
    k = 200. if unit == "day" else 8.
    return scaling * 100 * (right-left) / ((1 + left/k) * (1 + right/k))


def calendar_and_boundaries():
    for clock in ("calendar", "productive"):
        for unit in ("day", "month"):
            fit = fixed_fit(clock=clock, unit=unit, sigma=1e-9, phi=.5,
                            cutoff=date(2024, 1, 10))
            jan, feb, mar, apr = (date(2024, m, 1) for m in range(1, 5))
            end = date(2024, 4, 11)
            result = forecast_paths(
                fit, horizon=end, seed=42, simulations=9, previous_residual=log(4.),
                restart_months=(jan,),
                interruptions=(Interruption(date(2024, 1, 20), date(2024, 1, 25)),
                               Interruption(mar, apr)),
            )
            assert [(r.start, r.stop, r.active_days) for r in result.months] == [
                (fit.cutoff, feb, 17.), (feb, mar, 29.), (mar, apr, 0.), (apr, end, 10.),
            ]
            age = 70. if unit == "day" else 2. + 9/31
            expected = []
            for segments, length, multiplier, row in zip(
                (((10, 1), (5, 0), (7, 1)), ((29, 1),), ((31, 0),), ((10, 1),)),
                (31, 29, 31, 30), (2., sqrt(2.), 1., 1.), result.months, strict=True,
            ):
                d = 1 if unit == "day" else length
                base = 0.
                near(row.start_age, age)
                for days, u in segments:
                    stop_age = age + days * (u if clock == "productive" else 1) / d
                    base += volume(age, stop_age, d * (u if clock == "calendar" else 1), unit=unit)
                    age = stop_age
                near(row.end_age, age)
                near(row.central_volume, base)
                expected.append(base * multiplier)
            for path, running in zip(result.monthly_paths, result.cumulative_paths, strict=True):
                assert path[2] == 0 and running[2] == running[1]
                for i, actual in enumerate(path):
                    near(actual, expected[i], rel=2e-8)
                    near(running[i], sum(expected[:i+1]), rel=2e-8)

    fit = fixed_fit(clock="productive")
    result = forecast_paths(fit, horizon=date(2024, 3, 1), seed=4, availability=.25)
    near(result.months[0].central_volume, volume(61, 68.75))
    near(result.months[1].central_volume, volume(68.75, 76))


def empirical(values, q):
    ordered = sorted(values)
    index = (len(values)-1)*q
    lo = int(index)
    return ordered[lo] + (index-lo) * (ordered[min(lo+1, len(values)-1)] - ordered[lo])


def gaussian():
    from numpy import array_equal, cov, log as array_log

    fit = fixed_fit()
    m = log(2.)
    jan, feb, mar, apr = (date(2024, i, 1) for i in range(1, 5))
    kwargs = dict(horizon=apr, simulations=100_000, seed=7204, previous_residual=m,
                  monthly=(MonthlyAvailability(jan, .25), MonthlyAvailability(feb, 1.),
                           MonthlyAvailability(mar, .5)))
    result = forecast_paths(fit, **kwargs)
    assert not result.monthly_paths.flags.writeable
    assert not result.cumulative_paths.flags.writeable
    residuals = array_log(result.monthly_paths / [r.central_volume for r in result.months])
    covariances = cov(residuals.T)
    variance, mean = 0., m
    for i, (tau, row) in enumerate(zip((.25, 1., .5), result.months, strict=True)):
        previous = variance
        variance = .65**2 * variance + .3**2 * tau / 2
        mean *= .65
        near(residuals[:, i].mean(), mean, abs_=.004)
        near(covariances[i, i], variance, rel=.04)
        if i:
            near(covariances[i-1, i], .65 * previous, rel=.075)
        near(row.monthly.mean, row.central_volume * exp(mean + variance/2), rel=.008)
        dist = NormalDist(mean, sqrt(variance))
        for q, reported in zip((.1, .5, .9), (row.monthly.p90, row.monthly.p50, row.monthly.p10)):
            near(reported, row.central_volume * exp(dist.inv_cdf(q)), rel=.008)

    for i, row in enumerate(result.months):
        column = [sum(path[:i+1]) for path in result.monthly_paths]
        near(row.cumulative.mean, sum(column)/len(column))
        for q, reported in zip((.1, .5, .9),
                               (row.cumulative.p90, row.cumulative.p50, row.cumulative.p10)):
            near(reported, empirical(column, q))
    assert abs(result.months[-1].cumulative.p90 - sum(r.monthly.p90 for r in result.months)) > 10

    kwargs["simulations"] = 17
    original = forecast_paths(fit, **kwargs)
    assert array_equal(original.monthly_paths, forecast_paths(fit, **kwargs).monthly_paths)
    assert array_equal(original.monthly_paths, forecast_paths(fixed_fit(late=True), **kwargs).monthly_paths)
    kwargs["seed"] += 1
    assert not array_equal(original.monthly_paths, forecast_paths(fit, **kwargs).monthly_paths)


def non_gaussian():
    from numpy import cov, log as array_log

    shape, sigma, phi = 1.2, .3, .8
    fit = fixed_fit(sigma=sigma, phi=phi, p=shape)
    result = forecast_paths(fit, horizon=date(2024, 4, 1), availability=.25,
                            seed=855, simulations=100_000, restart_months=(date(2024, 3, 1),))
    a, b, c = array_log(result.monthly_paths / [row.central_volume for row in result.months]).T
    innovation = b - phi*a
    variance = sigma**2 * gamma(3/shape) / gamma(1/shape)
    stationary = variance/(1-phi**2)
    for boundary in (a, c):
        near((boundary**2).mean(), stationary, rel=.035)
        near((boundary**4).mean()/(boundary**2).mean()**2, 3., abs_=.13)
    near((innovation**2).mean(), variance*.25, rel=.035)
    near((innovation**4).mean()/(innovation**2).mean()**2,
         gamma(5/shape)*gamma(1/shape)/gamma(3/shape)**2, rel=.09)
    near(cov(b, c)[0, 1], 0., abs_=.006)


def guards():
    fit = fixed_fit()
    end = date(2024, 4, 1)

    def run(**kwargs):
        return forecast_paths(fit, **(dict(horizon=end, seed=1) | kwargs))

    reject("invalid_paths", lambda: run(horizon=fit.cutoff))
    reject("invalid_paths", lambda: run(seed=True))
    reject("invalid_paths", lambda: run(seed=2**64))
    reject("invalid_paths", lambda: run(simulations=0))
    reject("path_limit", lambda: run(simulations=100_001))
    reject("path_limit", lambda: run(simulations=100_000, horizon=date(2026, 1, 1)))
    reject("invalid_paths", lambda: run(restart_months=(date(2024, 4, 1),)))
    reject("invalid_paths", lambda: run(previous_residual=float("nan")))
    reject("numeric_range", lambda: run(previous_residual=1e6))
    reject("numeric_range", lambda: run(previous_residual=-1e6))
    reject("fit_not_converged", lambda: forecast_paths(replace(fit, success=False), horizon=end, seed=0))
    unknown = fixed_fit(clock="productive", cutoff=date(2024, 1, 10), unknown=True)
    reject("unknown_cutoff_age", lambda: forecast_paths(unknown, horizon=end, seed=0))
    closed = run(availability=0., simulations=1, seed=2**64-1)
    assert not closed.monthly_paths.any() and not closed.cumulative_paths.any()
    assert [r.cumulative.mean for r in closed.months] == [0., 0., 0.]


if __name__ == "__main__":
    calendar_and_boundaries()
    gaussian()
    non_gaussian()
    guards()
    print("5W checks passed: calendars, boundaries, Gaussian moments and quantiles, generalized noise, limits and as-of history")
