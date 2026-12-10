"""Audited active constraints for a convex fixed-b rate/cumulative core."""

from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext
from fractions import Fraction
import math

from .classic_rate_cumulative import RateCumulativeError, _number
from .classic_rate_cumulative_bounds import _decimal, _exp_float, _float


def _interval(bounds, positive=False, upper_optional=False):
    if type(bounds) is not list or len(bounds) != 2:
        raise RateCumulativeError('INVALID_CONSTRAINTS')
    lo = _number(bounds[0])
    hi = None if upper_optional and bounds[1] is None else _number(bounds[1])
    if lo < 0 or (positive and lo == 0) or (hi is not None and hi < lo):
        raise RateCumulativeError('INVALID_CONSTRAINTS')
    return lo, hi


def _quadratic_minimum(xs, ys, inequalities):
    """Global convex quadratic minimum on a closed intersection of halfplanes.

    Enumerate the unconstrained minimum and each boundary's one-dimensional
    quadratic minimum on its exact feasible interval, including endpoints.
    """
    n = len(xs)
    sx, sxx, sy, sxy = sum(xs), sum(x*x for x in xs), sum(ys), sum(x*y for x,y in zip(xs,ys))
    determinant = n*sxx-sx*sx
    free = ((sxx*sy-sx*sxy)/determinant, (sx*sy-n*sxy)/determinant)
    candidates = []

    def add(a, c):
        if all(u*a+v*c <= w for _,u,v,w in inequalities):
            candidates.append((sum((y-a+c*x)**2 for x,y in zip(xs,ys)),a,c))

    add(*free)
    for _,u,v,w in inequalities:
        a0, c0 = (w/u, Fraction(0)) if u else (Fraction(0), w/v)
        da, dc = -v, u
        lower = upper = None
        feasible = True
        for _,hu,hv,hw in inequalities:
            coefficient = hu*da+hv*dc
            remaining = hw-hu*a0-hv*c0
            if coefficient == 0:
                if remaining < 0:
                    feasible = False
                    break
            elif coefficient > 0:
                bound = remaining/coefficient
                upper = bound if upper is None else min(upper,bound)
            else:
                bound = remaining/coefficient
                lower = bound if lower is None else max(lower,bound)
        if not feasible or (lower is not None and upper is not None and lower > upper):
            continue
        directions = [da-dc*x for x in xs]
        t = sum((y-a0+c0*x)*d for x,y,d in zip(xs,ys,directions))/sum(d*d for d in directions)
        # This is the analytic minimum on the feasible boundary interval, not
        # clipping parameters of the unconstrained two-dimensional solution.
        if lower is not None:
            t = max(t,lower)
        if upper is not None:
            t = min(t,upper)
        add(a0+t*da,c0+t*dc)
    if not candidates:
        raise RateCumulativeError('INFEASIBLE_CONSTRAINTS')
    _, a, c = min(candidates)
    active = [name for name,u,v,w in inequalities if u*a+v*c == w]
    return a, c, active


def fit_rate_cumulative(pairs: list, *, cumulative_origin_bbl, rate_unit: str,
                        cumulative_unit: str, fixed_b: float,
                        q0_bounds_bbl_day: list, minimum_fitted_rate_bbl_day,
                        decline_bounds_per_day=None) -> dict:
    """Constrained OLS in the normalized fixed-b transform, without selection.

    Full q0/D boxes for b=0; q0 intervals with D>=0 for all b in [0,1];
    D intervals for any b when q0 is fixed. Other joint nonlinear boxes are
    rejected. A supplied positive fitted-rate floor closes the feasible set.
    See specs/decline-rate-cum-active.md for proof, objectives and limits.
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
        if not isinstance(pair,dict) or set(pair) != {'cumulative_bbl','rate_bbl_day'}:
            raise RateCumulativeError('INVALID_PAIRS')
        numbers.append((_number(pair['cumulative_bbl']),_number(pair['rate_bbl_day'])))
    if any(n < origin or q <= 0 for n,q in numbers):
        raise RateCumulativeError('INVALID_DOMAIN')
    if all(n == numbers[0][0] for n,_ in numbers):
        raise RateCumulativeError('DEGENERATE_FIT')
    if any(right[0] <= left[0] for left,right in zip(numbers,numbers[1:])):
        raise RateCumulativeError('INVALID_CUMULATIVE_ORDER')
    qlo,qhi = _interval(q0_bounds_bbl_day,positive=True)
    dlo,dhi = _interval([0,None] if decline_bounds_per_day is None else decline_bounds_per_day,
                        upper_optional=True)
    floor = _number(minimum_fitted_rate_bbl_day)
    if floor <= 0:
        raise RateCumulativeError('INVALID_CONSTRAINTS')
    if b != 0 and qlo != qhi and (dlo != 0 or dhi is not None):
        raise RateCumulativeError('UNSUPPORTED_CONSTRAINTS')
    reference = max(q for _,q in numbers)
    all_rates = [q for _,q in numbers]+[qlo,qhi,floor]
    spread = math.log(max(all_rates))-math.log(min(all_rates))
    precision = 100+math.ceil((1-b)*spread/math.log(10))
    with localcontext(Context(prec=precision,rounding=ROUND_HALF_EVEN,Emin=-999999,Emax=999999)):
        db, ref = Decimal.from_float(b), Decimal.from_float(reference)
        power, log_ref = 1-db, ref.ln()

        def transform(q):
            log_ratio = (Decimal.from_float(q)/ref).ln()
            return Fraction(log_ratio if power == 0 else ((power*log_ratio).exp()-1)/power)

        ys = [transform(q) for _,q in numbers]
        xs = [Fraction.from_float(n)-Fraction.from_float(origin) for n,_ in numbers]
        alo,ahi,zfloor = transform(qlo),transform(qhi),transform(floor)
        constraints = [('q0_lower',Fraction(-1),Fraction(0),-alo),
                       ('q0_upper',Fraction(1),Fraction(0),ahi),
                       ('decline_lower',Fraction(0),Fraction(-1),Fraction(0)),
                       ('minimum_fitted_rate',Fraction(-1),xs[-1],-zfloor)]
        if b == 0 or qlo == qhi:
            scale = (Fraction.from_float(reference) if b == 0 else
                     Fraction((log_ref+db*(Decimal.from_float(qlo)/ref).ln()).exp()))
            constraints[2] = ('decline_lower',Fraction(0),Fraction(-1),-Fraction.from_float(dlo)/scale)
            if dhi is not None:
                constraints.append(('decline_upper',Fraction(0),Fraction(1),Fraction.from_float(dhi)/scale))
        a,c,active = _quadratic_minimum(xs,ys,constraints)

        def relative_log(z):
            value = _decimal(z)
            if power == 0:
                return value
            base = 1+power*value
            if base <= 0:
                raise RateCumulativeError('UNRELIABLE_CONSTRAINT_SOLUTION')
            return base.ln()/power

        log_relative_q0 = relative_log(a)
        q0 = _exp_float(log_ref+log_relative_q0)
        decline = 0.0 if c == 0 else _exp_float(_decimal(c).ln()+log_ref+db*log_relative_q0)
        fitted_z = [a-c*x for x in xs]
        rates = [_exp_float(log_ref+relative_log(z)) for z in fitted_z]
        if (not qlo <= q0 <= qhi or decline < dlo or (dhi is not None and decline > dhi)
                or any(q < floor for q in rates)):
            raise RateCumulativeError('UNRELIABLE_CONSTRAINT_SOLUTION')
        loss = sum((y-z)**2 for y,z in zip(ys,fitted_z))
        residuals = [Fraction.from_float(q)-Fraction.from_float(pred) for (_,q),pred in zip(numbers,rates)]
        rate_sse = sum(r*r for r in residuals)
        objective_value, sse_value = _float(loss),_float(rate_sse)
    return dict(cumulative_origin_bbl=origin,q0_bbl_day=q0,decline_per_day=decline,b=b,
                transform_reference_rate_bbl_day=reference,
                objective='normalized_fixed_b_transform_sse',objective_unit='1',
                objective_value=objective_value,rate_sse=sse_value,rate_sse_unit='(bbl/d)^2',
                diagnostic_underflow=dict(objective=bool(loss and objective_value==0),
                                          rate_sse=bool(rate_sse and sse_value==0)),
                fitted_rates_bbl_day=rates,residuals_bbl_day=[_float(r) for r in residuals],
                n_observations=len(numbers),rate_unit=rate_unit,cumulative_unit=cumulative_unit,
                constraints=dict(q0_bounds_bbl_day=[qlo,qhi],decline_bounds_per_day=[dlo,dhi],
                                 minimum_fitted_rate_bbl_day=floor),
                active_constraints=active,solver='exact_convex_active_set')
