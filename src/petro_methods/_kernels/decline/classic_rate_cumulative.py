"""Independent linearized Arps fits to instantaneous rate/cumulative pairs."""
from ..._errors import PetroMethodsError

from fractions import Fraction
import math


class RateCumulativeError(PetroMethodsError):
    """Rejected fit with a stable ``code``; never an undefined result."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _number(value):
    if type(value) not in (int, float):
        raise RateCumulativeError('INVALID_INPUT')
    try:
        value = float(value)
    except OverflowError:
        raise RateCumulativeError('NON_FINITE_INPUT') from None
    if not math.isfinite(value):
        raise RateCumulativeError('NON_FINITE_INPUT')
    return value


def _output(value):
    try:
        result = float(value)
    except OverflowError:
        raise RateCumulativeError('NON_FINITE_RESULT') from None
    if not math.isfinite(result):
        raise RateCumulativeError('NON_FINITE_RESULT')
    if value != 0 and result == 0:
        raise RateCumulativeError('UNREPRESENTABLE_RESULT')
    return result


def fit_rate_cumulative(pairs: list, *, cumulative_origin_bbl,
                        rate_unit: str, cumulative_unit: str, fixed_b=0.0) -> dict:
    """Fit explicit instantaneous bbl/d versus cumulative bbl observations.

    Supported fixed b: 0 (OLS in rate) and 1/2 (OLS in sqrt(rate)). The
    cumulative origin is supplied, not fitted, and must precede all observations.
    Fits with increasing slope or nonpositive fitted rates are rejected; no
    clipping, automatic selection, time fitting or monthly-volume conversion.
    See specs/decline-classic-rate-cumulative.md for objective and partial scope.
    """
    if rate_unit != 'bbl/d' or cumulative_unit != 'bbl':
        raise RateCumulativeError('UNIT_MISMATCH')
    origin = _number(cumulative_origin_bbl)
    b = _number(fixed_b)
    if origin < 0:
        raise RateCumulativeError('INVALID_ORIGIN')
    if b not in (0.0, 0.5):
        raise RateCumulativeError('UNSUPPORTED_B')
    if type(pairs) is not list or not 2 <= len(pairs) <= 1024:
        raise RateCumulativeError('INVALID_PAIRS')
    numbers = []
    for pair in pairs:
        if not isinstance(pair, dict) or set(pair) != {'cumulative_bbl', 'rate_bbl_day'}:
            raise RateCumulativeError('INVALID_PAIRS')
        numbers.append((_number(pair['cumulative_bbl']), _number(pair['rate_bbl_day'])))
    if any(n < origin or q <= 0 for n, q in numbers):
        raise RateCumulativeError('INVALID_DOMAIN')
    if all(n == numbers[0][0] for n, _ in numbers):
        raise RateCumulativeError('DEGENERATE_FIT')
    if any(right[0] <= left[0] for left, right in zip(numbers, numbers[1:])):
        raise RateCumulativeError('INVALID_CUMULATIVE_ORDER')
    origin_exact = Fraction.from_float(origin)
    xs = [Fraction.from_float(n)-origin_exact for n, _ in numbers]
    observed = [Fraction.from_float(q) for _, q in numbers]
    ys = observed if b == 0 else [Fraction.from_float(math.sqrt(q)) for _, q in numbers]
    count = len(xs)
    mx, my = sum(xs)/count, sum(ys)/count
    sxx = sum((x-mx)**2 for x in xs)
    decay = -sum((x-mx)*(y-my) for x, y in zip(xs, ys)) / sxx
    intercept = my + decay*mx
    if decay < 0:
        raise RateCumulativeError('NON_DECLINING_FIT')
    transformed = [intercept-decay*x for x in xs]
    if intercept <= 0 or any(y <= 0 for y in transformed):
        raise RateCumulativeError('NON_POSITIVE_FIT')
    if b == 0:
        q0, decline, rates = intercept, decay, transformed
        objective = 'unweighted_rate_sse'
        objective_unit = '(bbl/d)^2'
    else:
        q0, decline = intercept**2, 2*intercept*decay
        rates = [y*y for y in transformed]
        objective = 'unweighted_sqrt_rate_sse'
        objective_unit = 'bbl/d'
    residuals = [q-fit for q, fit in zip(observed, rates)]
    loss = sum((y-fit)**2 for y, fit in zip(ys, transformed))
    rate_sse = sum(residual*residual for residual in residuals)
    return dict(cumulative_origin_bbl=origin, q0_bbl_day=_output(q0),
                decline_per_day=_output(decline), b=b, objective=objective,
                objective_value=_output(loss), objective_unit=objective_unit,
                rate_sse=_output(rate_sse), rate_sse_unit='(bbl/d)^2',
                fitted_rates_bbl_day=[_output(value) for value in rates],
                residuals_bbl_day=[_output(value) for value in residuals],
                n_observations=count, rate_unit=rate_unit, cumulative_unit=cumulative_unit)
