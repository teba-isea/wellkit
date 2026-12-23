"""Independent checks through the installed experimental Python API."""

from datetime import date
from math import exp, fsum, isclose, isfinite, lgamma, log, pi, sqrt

RATES = (75, 105, 105, 89, 86, 78, 81, 73, 68, 63, 65, 59)


def close(actual, expected, *, rel=2e-10, abs_=1e-10):
    assert isclose(actual, expected, rel_tol=rel, abs_tol=abs_), (actual, expected)


def gradient(function, point, actual):
    for i, (component, value) in enumerate(zip(point, actual, strict=True)):
        step = 1e-5 * max(1, abs(component))
        lo, hi = list(point), list(point)
        lo[i] -= step
        hi[i] += step
        close(value, (function(hi) - function(lo)) / (2 * step), rel=3e-6, abs_=3e-6)


def reference_curve(theta, age):
    a, c, k = theta
    return exp(a - c) * (1 + age * exp(k - c)) ** (-1 - exp(-k))


def reference_variance(sigma, phi, shape):
    return exp(lgamma(3 / shape) - lgamma(1 / shape)) * sigma**2 / (1 - phi**2)


def reference_objective(params, data, *, half_life, previous=None, prior=True):
    theta, (sigma, phi, shape) = params[:3], params[3:]
    raw = [tau**2 * 2 ** ((age - data[-1][0]) / half_life) for age, _, tau, _ in data]
    weights = [v / fsum(raw) * fsum(row[2] for row in data) for v in raw]
    terms = []
    for (age, rate, tau, restart), weight in zip(data, weights, strict=True):
        r = log(rate / reference_curve(theta, age))
        if previous is None or restart:
            variance = reference_variance(sigma, phi, shape)
            cost = (r*r / variance + log(2*pi*variance)) / 2
        else:
            scale = sigma * sqrt(tau)
            cost = log(2 * scale / shape) + lgamma(1 / shape)
            cost += abs((r - phi * previous) / scale) ** shape
        terms.append(weight * cost)
        previous = r
    penalty = 0
    if prior:
        penalty = 0.00005 * (sum(v*v for v in theta) + 3*log(2*pi))
        penalty += sigma - .5*log(sigma) + lgamma(1.5)
        penalty -= log(10100 * phi * (1 - phi)**99)
        penalty += 2*lgamma(10) - lgamma(20) - 9*log((shape - 1)*(2 - shape))
    return fsum(terms), penalty, weights


def reference_integral(q0, decline, b, left, right, power):
    # Composite Simpson quadrature over the physical curve.
    count = 1024
    step = (right - left) / count

    def q(t):
        return q0 * (exp(-decline*t) if b == 0 else (1 + b*decline*t)**(-1/b))

    return step / 3 * fsum(
        (1 if i in (0, count) else 4 if i % 2 else 2) * q(left + step*i)**power
        for i in range(count + 1)
    )


def check_curve(sd):
    theta = (6., 2., -.5)
    curve = sd.Curve.from_theta(theta)
    for actual, expected in zip(curve.to_theta(), theta, strict=True):
        close(actual, expected)
    close(curve.rate(4), reference_curve(theta, 4))
    close(curve.log_rate(4), log(reference_curve(theta, 4)))
    physical = (curve.q0, curve.decline, curve.b)
    gradient(lambda args: sd.Curve(*args).log_rate(4), physical, curve.log_rate_gradient(4))
    gradient(lambda args: sd.Curve(*args).rate(4), physical, curve.rate_gradient(4))
    for power in (1, 2):
        close(curve.integral(2, 5, power=power), reference_integral(*physical, 2, 5, power))
        gradient(lambda args: reference_integral(*args, 2, 5, power), physical,
                 curve.integral_gradient(2, 5, power=power))
    close(curve.integral(0), exp(theta[0]))
    close(sd.Curve(10, .2, 0).integral(1, 4), 50*(exp(-.2) - exp(-.8)))
    close(sd.Curve(10, .2, 1).integral(1, 4), 50*log(1.8/1.2))
    close(sd.Curve(10, 0, .5).integral(1, 4), 30)
    close(sd.Curve(10, .2, 1e-10).log_rate_gradient(4)[2], .32)
    close(sd.Curve(10, .2, 1).integral(0, power=2), 500)


def check_losses(sd):
    data = ((.5, 75, 1, False), (1.25, 105, .5, False), (2, 105, .75, True))
    observations = tuple(sd.Observation(*row) for row in data)
    params = (6., 2., -.5, .12, .3, 1.6)
    for previous in (None, .4):
        expected, penalty, weights = reference_objective(params, data, half_life=2, previous=previous)
        result = sd.objective(params[:3], observations, loss=sd.Noise(*params[3:]),
                              weights=sd.Weights(2, 2), prior=sd.Prior(), previous_residual=previous)
        close(result.data, expected)
        close(result.penalty, penalty)
        close(result.total, expected + penalty)
        for actual, wanted in zip(result.weights, weights, strict=True):
            close(actual, wanted)
        gradient(lambda x: sum(reference_objective(x, data, half_life=2, previous=previous)[:2]),
                 params, result.gradient)

    theta, sigma = params[:3], .12
    gaussian = tuple(sd.Observation(age, rate, tau) for age, rate, tau, _ in data)
    result = sd.objective(theta, gaussian, loss=sd.Noise(sigma, 0, 2),
                          weights=sd.Weights(None, 0), previous_residual=0)
    densities = []
    for age, rate, tau, _ in data:
        variance = sigma*sigma*tau/2
        densities.append(.5*(log(2*pi*variance) + log(rate/reference_curve(theta, age))**2/variance))
    close(result.total, sum(densities) * 2.25/3)
    for scale in ("rate", "log"):
        def squared(params):
            transform = log if scale == "log" else float
            return fsum((transform(rate) - transform(reference_curve(params, age)))**2
                        for age, rate, _, _ in data) * 2.25/3

        loss = sd.objective(theta, observations, loss=sd.PowerLoss(2, scale),
                            weights=sd.Weights(None, 0))
        close(loss.total, squared(theta))
        gradient(squared, theta, loss.gradient)


def fixture(report):
    edges = [date(2024, i, 1) for i in range(1, 13)] + [date(2025, 1, 1)]
    rows = [report(a, b, b, rate*(b - a).days, (b - a).days)
            for a, b, rate in zip(edges[:-1], edges[1:], RATES, strict=True)]
    return edges, rows


def rejects(code, f):
    from wellkit import WellkitError

    try:
        f()
    except WellkitError as error:
        assert error.code == code, (error.code, code)
    else:
        raise AssertionError(f"expected {code}")


def check_fit(sd, report):
    edges, reports = fixture(report)
    kwargs = dict(start=edges[0], cutoff=edges[-1], clock="calendar", time_unit="month")
    fit = sd.fit_monthly(reports, **kwargs)
    assert fit.success, fit.message
    assert fit.cutoff_age == 12
    assert [row.age for row in fit.observations] == [i + .5 for i in range(12)]
    params = (*fit.theta, fit.noise.sigma, fit.noise.phi, fit.noise.p)
    data = [(i + .5, rate, 1, False) for i, rate in enumerate(RATES)]
    close(fit.objective.total, sum(reference_objective(params, data, half_life=float("inf"))[:2]))
    close(fit.objective.total, -14.95163, abs_=2e-5)
    adjustment = exp(reference_variance(*params[3:]) / 2)
    for age, days, lab_volume in zip((12.5, 13.5, 14.5), (31, 28, 31),
                                     (1796.24, 1548.52, 1636.36), strict=True):
        median = fit.median_rate(age)
        close(median, reference_curve(fit.theta, age))
        close(median * adjustment * days, lab_volume, rel=2e-4)

    future = date(2025, 2, 1)
    later = report(edges[-1], future, future, 99999, 31)
    revision = report(edges[3], edges[4], future, 98765, 30)
    assert sd.fit_monthly(reports + [later, revision], **kwargs) == fit
    short = sd.fit_monthly(reports, **kwargs, options=sd.FitOptions(max_iterations=1))
    assert not short.success and isfinite(short.objective.total)
    rejects("fit_not_converged", lambda: short.median_rate(13))
    rejects("insufficient_history", lambda: sd.fit_monthly(reports[:6], **kwargs))

    # The same active-rate normalization drives both clocks. Absent exposure
    # cannot become zero productive age, and a closed row resets calendar lag.
    modified = reports.copy()
    a, b = edges[7:9]
    modified[7] = report(a, b, b, RATES[7]*(b-a).days/2, (b-a).days/2)
    a, b = edges[8:10]
    modified[8] = report(a, b, b, 0, 0)
    a, b = edges[9:11]
    modified[9] = report(a, b, b, 0, (b-a).days)
    del modified[10]
    cal = sd.fit_monthly(modified, **kwargs)
    prod = sd.fit_monthly(modified, **(kwargs | {"clock": "productive"}))
    assert [(o.age, o.rate, o.availability) for o in cal.observations][7] == (7.5, 73, .5)
    assert (prod.observations[7].age, prod.observations[7].rate) == (7.25, 73)
    assert prod.cutoff_age is None
    assert cal.observations[-1].restart and cal.observations[-1].age == 11.5
    assert prod.exclusions[-1] == (edges[11], "unknown_productive_age")
    assert [reason for _, reason in cal.exclusions] == ["closed", "measured_zero", "incomplete_coverage"]


def run():
    from wellkit import statistical_decline as sd
    from wellkit.production_clock import MonthlyReport

    check_curve(sd)
    check_losses(sd)
    check_fit(sd, MonthlyReport)


if __name__ == "__main__":
    run()
    print("Statistical decline analytic and synthetic checks passed.")
