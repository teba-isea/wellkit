"""Explicit fixed-b rate/cumulative Arps fits with a continuous log limit."""

from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext
from fractions import Fraction
import math

from ..._errors import PetroMethodsError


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


def _decimal(value):
    return Decimal(value.numerator) / Decimal(value.denominator)


def _float(value, *, positive=False):
    try:
        result = float(value)
    except OverflowError:
        raise RateCumulativeError('NON_FINITE_RESULT') from None
    if not math.isfinite(result):
        raise RateCumulativeError('NON_FINITE_RESULT')
    if positive and result <= 0:
        raise RateCumulativeError('UNREPRESENTABLE_RESULT')
    return result


def _exp_float(log_value):
    # Gates prevent enormous Decimal exponents; final conversion decides the
    # exact binary64 representability near its upper and subnormal limits.
    if log_value > 710:
        raise RateCumulativeError('NON_FINITE_RESULT')
    if log_value < -746:
        raise RateCumulativeError('UNREPRESENTABLE_RESULT')
    return _float(log_value.exp(), positive=True)


def fit_rate_cumulative(pairs: list, *, cumulative_origin_bbl,
                        rate_unit: str, cumulative_unit: str, fixed_b: float) -> dict:
    """Fit one declared b in [0,1], including harmonic b=1, without selection.

    OLS in z=((q/q_ref)**(1-b)-1)/(1-b), or log(q/q_ref) at b=1;
    q_ref=max observed rate. Uses adaptive Decimal transforms and exact centered
    rational regression. Returns dimensionless transformed SSE and rate SSE.
    Unphysical free optima are rejected; active q0/D bounds live in
    classic_rate_cumulative_active. See the spec.
    """
    if rate_unit != 'bbl/d' or cumulative_unit != 'bbl':
        raise RateCumulativeError('UNIT_MISMATCH')
    origin, b = _number(cumulative_origin_bbl), _number(fixed_b)
    if origin < 0:
        raise RateCumulativeError('INVALID_ORIGIN')
    if not 0 <= b <= 1:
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
    reference = max(q for _, q in numbers)
    spread = math.log(reference) - math.log(min(q for _, q in numbers))
    precision = 100 + math.ceil((1-b)*spread/math.log(10))
    with localcontext(Context(prec=precision, rounding=ROUND_HALF_EVEN,
                             Emin=-999999, Emax=999999)):
        # Subtraction from one must retain the tiny tail of a power transform;
        # dynamic precision covers the full finite binary64 rate ratio.
        db = Decimal.from_float(b)
        power = 1-db
        ref = Decimal.from_float(reference)
        log_ref = ref.ln()
        ys = []
        for _, q in numbers:
            log_ratio = (Decimal.from_float(q)/ref).ln()
            z = log_ratio if power == 0 else ((power*log_ratio).exp()-1)/power
            ys.append(Fraction(z))
        xs = [Fraction.from_float(n)-Fraction.from_float(origin) for n, _ in numbers]
        mx, my = sum(xs)/len(xs), sum(ys)/len(ys)
        decay = -sum((x-mx)*(y-my) for x,y in zip(xs,ys)) / sum((x-mx)**2 for x in xs)
        intercept = my + decay*mx
        if decay < 0:
            raise RateCumulativeError('NON_DECLINING_FIT')
        fitted_z = [intercept-decay*x for x in xs]

        def log_relative(z):
            value = _decimal(z)
            if power == 0:
                return value
            base = 1+power*value
            if base <= 0:
                raise RateCumulativeError('NON_POSITIVE_FIT')
            return base.ln()/power

        log_q0_relative = log_relative(intercept)
        q0 = _exp_float(log_ref+log_q0_relative)
        decline = (0.0 if decay == 0 else _exp_float(
            _decimal(decay).ln()+log_ref+db*log_q0_relative))
        rates = [_exp_float(log_ref+log_relative(z)) for z in fitted_z]
        # Rate diagnostics refer to the delivered binary64 predictions.
        residuals = [Fraction.from_float(q)-Fraction.from_float(pred)
                     for (_,q),pred in zip(numbers,rates)]
        rate_sse = sum(r*r for r in residuals)
        loss = sum((y-z)**2 for y,z in zip(ys,fitted_z))
        objective_value, rate_sse_value = _float(loss), _float(rate_sse)
    return dict(cumulative_origin_bbl=origin, q0_bbl_day=q0, decline_per_day=decline,
                b=b, transform_reference_rate_bbl_day=reference,
                objective='normalized_fixed_b_transform_sse', objective_unit='1',
                objective_value=objective_value, rate_sse=rate_sse_value,
                rate_sse_unit='(bbl/d)^2',
                diagnostic_underflow=dict(objective=bool(loss and objective_value == 0),
                                          rate_sse=bool(rate_sse and rate_sse_value == 0)),
                fitted_rates_bbl_day=rates,
                residuals_bbl_day=[_float(r) for r in residuals],
                n_observations=len(numbers), rate_unit=rate_unit, cumulative_unit=cumulative_unit)
