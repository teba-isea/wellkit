"""Corey and LET shapes on normalized saturation, and their least-squares fit.

Both take the normalized water saturation ``s`` and return the relative permeability of one
phase divided by its end point. Water rises from 0 at s = 0 to 1 at s = 1; oil is the reverse.
"""
from math import exp, log

# Starting points of the logarithms' search: exponents for Corey, (L, E, T) for LET.
_STARTS = {
    "corey": ((2.0,), (4.0,)),
    "let": ((2.0, 1.0, 2.0), (1.5, 5.0, 1.0), (3.0, 0.5, 1.5), (4.0, 2.0, 1.0),
            (1.5, 20.0, 3.0), (2.0, 0.1, 1.0)),
}


def _corey(s: float, exponent: float, phase: str) -> float:
    return (s if phase == "water" else 1.0 - s) ** exponent


def _let(s: float, l: float, e: float, t: float, phase: str) -> float:
    """Lomeland, Ebeltoft and Thomas (2005), Eqs. 1 and 2, written as a logistic function."""
    own = s if phase == "water" else 1.0 - s
    if own <= 0.0:
        return 0.0
    if own >= 1.0:
        return 1.0
    return logistic(l * log(own) - t * log(1.0 - own) - log(e))


def logistic(x: float) -> float:
    if x >= 0.0:
        return 1.0 / (1.0 + exp(-x))
    return exp(x) / (1.0 + exp(x))


def shape(model: str, s: float, parameters: tuple[float, ...], phase: str) -> float:
    function = _corey if model == "corey" else _let
    return function(s, *parameters, phase)


def gradient(model: str, s: float, parameters: tuple[float, ...], phase: str) -> list[float]:
    """Derivative of the shape with respect to the logarithm of each parameter."""
    own = s if phase == "water" else 1.0 - s
    if own <= 0.0 or own >= 1.0:
        return [0.0] * len(parameters)
    value = shape(model, s, parameters, phase)
    if model == "corey":
        return [value * parameters[0] * log(own)]
    l, _, t = parameters
    slope = value * (1.0 - value)
    return [slope * l * log(own), -slope, -slope * t * log(1.0 - own)]


def fit(model: str, s: list[float], values: list[float], phase: str, end_point: float,
        lower: tuple[float, ...], upper: tuple[float, ...]):
    """Least squares on relative permeability over the logarithms of the parameters.

    Returns (parameters, residuals, jacobian, converged) of the best of the starts.
    """
    # Imported here: importing the public module must not load NumPy or SciPy.
    import numpy as np
    from scipy.optimize import least_squares

    measured = np.array(values)

    def residuals(logs):
        p = tuple(np.exp(logs))
        return np.array([end_point * shape(model, x, p, phase) for x in s]) - measured

    def jacobian(logs):
        p = tuple(np.exp(logs))
        return end_point * np.array([gradient(model, x, p, phase) for x in s])

    low, high = np.log(lower), np.log(upper)
    best = None
    for start in _STARTS[model]:
        found = least_squares(residuals, np.clip(np.log(start), low, high), jac=jacobian,
                              bounds=(low, high), xtol=1e-12, ftol=1e-12, gtol=1e-12,
                              max_nfev=400)
        if best is None or found.cost < best.cost:
            best = found
    return (tuple(exp(x) for x in best.x), [float(r) for r in best.fun], best.jac,
            best.status > 0)


def covariance(jacobian, residuals: list[float]):
    """s^2 (J'J)^-1 of the logarithms, or None when the data do not determine them."""
    import numpy as np

    jacobian = np.asarray(jacobian)
    _, singular, right = np.linalg.svd(jacobian, full_matrices=False)
    if singular[0] == 0 or singular[-1] <= 1e-7 * singular[0]:
        return None
    variance = float(np.dot(residuals, residuals)) / (len(residuals) - jacobian.shape[1])
    return variance * (right.T / singular**2) @ right
