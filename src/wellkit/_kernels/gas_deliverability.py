"""Back-pressure and laminar-inertial-turbulent (LIT) deliverability equations.

ERCB Directive 034 (1975), chapter 3: Eq. (3-1) q = C (pr^2 - pwf^2)^n and the quadratic
drawdown = a q + b q^2. Inputs are trusted: ``wellkit.gas_deliverability`` validates them.
"""
from math import exp, fsum, log, sqrt


def _least_squares(x: list[float], y: list[float]) -> tuple[float, float]:
    """Intercept and slope of y on x."""
    x_mean, y_mean = fsum(x) / len(x), fsum(y) / len(y)
    slope = (fsum((u - x_mean) * (v - y_mean) for u, v in zip(x, y))
             / fsum((u - x_mean) ** 2 for u in x))
    return y_mean - slope * x_mean, slope


def back_pressure_line(rates: list[float], drawdowns: list[float]) -> tuple[float, float]:
    """ln C and n of the least squares line of ln q on ln drawdown."""
    return _least_squares([log(d) for d in drawdowns], [log(q) for q in rates])


def intercept_at(rates: list[float], drawdowns: list[float], exponent: float) -> float:
    """C of the line of slope ``exponent`` through the centroid of the logarithms."""
    return exp(fsum(log(q) - exponent * log(d) for q, d in zip(rates, drawdowns)) / len(rates))


def back_pressure_rate(coefficient: float, exponent: float, drawdown: float) -> float:
    return coefficient * drawdown ** exponent


def coefficient_through(rate: float, drawdown: float, exponent: float) -> float:
    return exp(log(rate) - exponent * log(drawdown))


def lit_line(rates: list[float], drawdowns: list[float]) -> tuple[float, float]:
    """a and b by least squares of drawdown / q on q, as in Examples 3-1 to 3-3."""
    return _least_squares(rates, [d / q for q, d in zip(rates, drawdowns)])


def lit_rate(a: float, b: float, drawdown: float) -> float:
    """Positive root of b q^2 + a q - drawdown = 0, written so that b may be zero."""
    if drawdown == 0.0:
        return 0.0
    return 2.0 * drawdown / (a + sqrt(a * a + 4.0 * b * drawdown))
