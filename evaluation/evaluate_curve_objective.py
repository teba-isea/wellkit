"""Independent checks of statistical_decline.objective through the installed Python API."""

from math import exp, fsum, isclose, lgamma, log, pi, sqrt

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


def reference_objective(params, data, *, half_life, previous=None):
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
    return fsum(terms), weights


def check_losses(sd):
    data = ((.5, 75, 1, False), (1.25, 105, .5, False), (2, 105, .75, True))
    observations = tuple(sd.Observation(*row) for row in data)
    params = (6., 2., -.5, .12, .3, 1.6)
    for previous in (None, .4):
        expected, weights = reference_objective(params, data, half_life=2, previous=previous)
        result = sd.objective(params[:3], observations, loss=sd.Noise(*params[3:]),
                              weights=sd.Weights(2, 2), previous_residual=previous)
        close(result.data, expected)
        assert result.penalty == 0 and result.total == result.data
        for actual, wanted in zip(result.weights, weights, strict=True):
            close(actual, wanted)
        gradient(lambda x: reference_objective(x, data, half_life=2, previous=previous)[0],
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


if __name__ == "__main__":
    from wellkit import statistical_decline

    check_losses(statistical_decline)
    print("Curve objective analytic checks passed.")
