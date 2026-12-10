"""Bounded single-phase conservation with explicit linear S(p)/J(p) tables."""
from ..._validation import _iterable
from ..._errors import PetroMethodsError
from bisect import bisect_right
from dataclasses import dataclass
from decimal import Decimal, localcontext
from math import isfinite

from .pss_material_balance import pss_material_balance

__all__ = ["ConstitutivePoint", "VariablePSSState", "VariablePSSResult", "variable_pss"]


def _number(value):
    if type(value) not in (int, float):
        raise PetroMethodsError("invalid_number")
    try:
        value = float(value)
    except OverflowError as exc:
        raise PetroMethodsError("invalid_number") from exc
    if not isfinite(value):
        raise PetroMethodsError("invalid_number")
    return value


def _d(value):
    return Decimal.from_float(value)


def _out(value):
    result = float(value)
    if not isfinite(result) or (value != 0 and result == 0):
        raise PetroMethodsError("result_out_of_range")
    return result


@dataclass(frozen=True)
class ConstitutivePoint:
    pressure_pa: float
    storage_m3_per_pa: float
    productivity_m3_per_pa_s: float

    def __post_init__(self):
        p, s, j = map(_number, (self.pressure_pa, self.storage_m3_per_pa,
                                self.productivity_m3_per_pa_s))
        if p < 0 or min(s, j) <= 0:
            raise PetroMethodsError("invalid_constitutive_point")


@dataclass(frozen=True)
class VariablePSSState:
    time_s: float
    pressure_pa: float
    rate_m3_per_s: float
    cumulative_m3: float
    inventory_m3: float
    estimated_time_error_s: float


@dataclass(frozen=True)
class VariablePSSResult:
    status: str
    states: tuple[VariablePSSState, ...] | None
    method: str
    evaluations: int
    iterations: int
    inventory_reference_pressure_pa: float

    @property
    def converged(self):
        return self.states is not None


class _Stop(Exception):
    pass


def variable_pss(times_s, *, table, initial_pressure_pa, bottomhole_pressure_pa,
                 inventory_reference_pressure_pa, volume_basis,
                 pressure_unit, volume_unit, time_unit, time_atol_s, time_rtol,
                 pressure_atol_pa, pressure_rtol, max_evaluations, max_depth, max_iter):
    """S(p)*p'=-J(p)*(p-pwf), constant pwf, positive linear table, SI only.

    Inventory I(p)=integral(reference,p) S(u)du; produced volume is integral(p,p0)
    S(u)du on the same fixed reservoir-volume basis as J. No correlations or stock
    tank conversion. All requested states or none on numerical/domain failure.
    """
    if (pressure_unit, volume_unit, time_unit, volume_basis) != ("Pa", "m3", "s", "reservoir"):
        raise PetroMethodsError("unsupported_units_or_basis")
    p0, pwf, reference = map(_number, (initial_pressure_pa, bottomhole_pressure_pa,
                                      inventory_reference_pressure_pa))
    if not 0 <= pwf <= p0:
        raise PetroMethodsError("invalid_pressure_regime")
    ta, tr, pa, pr = map(_number, (time_atol_s, time_rtol, pressure_atol_pa, pressure_rtol))
    if min(ta, pa) <= 0 or min(tr, pr) < 0:
        raise PetroMethodsError("invalid_tolerance")
    for value in (max_evaluations, max_depth, max_iter):
        if type(value) is not int or value < 1:
            raise PetroMethodsError("invalid_budget")
    if max_depth > 40:
        raise PetroMethodsError("invalid_budget")
    rows = []
    for point in _iterable(table, "table"):
        if type(point) is not ConstitutivePoint:
            raise PetroMethodsError("constitutive_point_required")
        row = tuple(map(_number, (point.pressure_pa, point.storage_m3_per_pa,
                                  point.productivity_m3_per_pa_s)))
        if rows and row[0] <= rows[-1][0]:
            raise PetroMethodsError("unordered_or_duplicate_pressure")
        rows.append(row)
    if len(rows) < 2:
        raise PetroMethodsError("insufficient_table")
    if not rows[0][0] <= p0 <= rows[-1][0] or not rows[0][0] <= reference <= rows[-1][0]:
        raise PetroMethodsError("pressure_outside_table")
    times = tuple(map(_number, _iterable(times_s, "times_s")))
    if any(t < 0 for t in times):
        raise PetroMethodsError("invalid_time")
    evaluations = iterations = 0
    constant = all((s, j) == rows[0][1:] for _, s, j in rows)
    method = "constant_public_api" if constant else "log_head_quadrature"

    def outcome(status, states=None):
        return VariablePSSResult(status, states, method, evaluations, iterations, reference)

    with localcontext() as context:
        context.prec = 80
        context.Emax = 999999
        context.Emin = -999999
        data = [tuple(map(_d, row)) for row in rows]
        pressures = [row[0] for row in data]
        pi, w, pref = map(_d, (p0, pwf, reference))

        def coefficients(p):
            if not pressures[0] <= p <= pressures[-1]:
                raise _Stop("outside_table")
            i = min(bisect_right(pressures, p)-1, len(data)-2)
            a, sa, ja = data[i]
            b, sb, jb = data[i+1]
            f = (p-a)/(b-a)
            return sa+(sb-sa)*f, ja+(jb-ja)*f

        def inventory(lo, hi):
            if lo > hi:
                return -inventory(hi, lo)
            cuts = [lo]+[p for p in pressures if lo < p < hi]+[hi]
            total = Decimal(0)
            for a, b in zip(cuts, cuts[1:]):
                sa, _ = coefficients(a)
                sb, _ = coefficients(b)
                total += (b-a)*(sa+sb)/2
            return total

        initial_inventory = inventory(pref, pi)
        if not times:
            return outcome("converged", ())
        if p0 == pwf:
            state_inventory = _out(initial_inventory)
            return outcome("converged", tuple(VariablePSSState(t, p0, 0.0, 0.0,
                                                               state_inventory, 0.0) for t in times))
        if constant:
            s, j = rows[0][1:]
            states = []
            for t in times:
                exponent = _d(j)*_d(t)/_d(s)
                if exponent > 60:
                    return outcome("time_domain_limit")
                if pressures[0] > w and exponent > ((pi-w)/(pressures[0]-w)).ln():
                    return outcome("outside_table")
                state, = pss_material_balance([t], initial_pressure_pa=p0,
                    bottomhole_pressure_pa=pwf, storage_m3_per_pa=s,
                    productivity_m3_per_pa_s=j, pressure_unit="Pa", volume_unit="m3", time_unit="s")
                if not rows[0][0] <= state.average_pressure_pa <= rows[-1][0]:
                    return outcome("outside_table")
                if state.rate_m3_per_s == 0:
                    return outcome("precision_limit")
                states.append(VariablePSSState(t, state.average_pressure_pa, state.rate_m3_per_s,
                    state.cumulative_m3, _out(initial_inventory-_d(state.cumulative_m3)), 0.0))
            return outcome("converged", tuple(states))

        head = pi-w
        ymax = Decimal(60)
        bounded_by_table = pressures[0] > w
        if bounded_by_table:
            ymax = min(ymax, (head/(pressures[0]-w)).ln())
        table_edge = bounded_by_table and ymax < 60
        ratios = [s/j for _, s, j in data]
        rmin = min(ratios)
        cache = {}

        def pressure(y):
            if y == 0:
                return pi
            if table_edge and y == ymax:
                return pressures[0]
            return w+head*(-y).exp()

        def integrand(y):
            nonlocal evaluations
            if y not in cache:
                if evaluations >= max_evaluations:
                    raise _Stop("evaluation_limit")
                evaluations += 1
                s, j = coefficients(pressure(y))
                cache[y] = s/j
            return cache[y]

        def simpson(a, b, fa, fm, fb):
            return (b-a)*(fa+4*fm+fb)/6

        def quad(a, b, fa, fm, fb, whole, tol, depth):
            middle = (a+b)/2
            if middle == a or middle == b:
                raise _Stop("precision_limit")
            fl, fr = integrand((a+middle)/2), integrand((middle+b)/2)
            left, right = simpson(a, middle, fa, fl, fm), simpson(middle, b, fm, fr, fb)
            correction = (left+right-whole)/15
            if abs(correction) <= tol:
                return left+right+correction, abs(correction)
            if depth == 0:
                raise _Stop("quadrature_limit")
            lv, le = quad(a, middle, fa, fl, fm, left, tol/2, depth-1)
            rv, re = quad(middle, b, fm, fr, fb, right, tol/2, depth-1)
            return lv+rv, le+re

        def elapsed(y, tol):
            if y == 0:
                return Decimal(0), Decimal(0)
            cuts = [Decimal(0)]
            for p in reversed(pressures):
                if w < p < pi:
                    knot = (head/(p-w)).ln()
                    if 0 < knot < y:
                        cuts.append(knot)
            cuts.append(y)
            value = error = Decimal(0)
            for a, b in zip(cuts, cuts[1:]):
                fa, fm, fb = integrand(a), integrand((a+b)/2), integrand(b)
                v, e = quad(a,b,fa,fm,fb,simpson(a,b,fa,fm,fb),tol*(b-a)/y,max_depth)
                value += v
                error += e
            return value, error

        states = []
        solved = {}
        try:
            for t in times:
                if t in solved:
                    states.append(solved[t])
                    continue
                target = _d(t)
                if t == 0:
                    _, j = coefficients(pi)
                    state = VariablePSSState(t,p0,_out(j*head),0.0,_out(initial_inventory),0.0)
                    solved[t] = state
                    states.append(state)
                    continue
                time_tol = _d(ta)+_d(tr)*target
                pressure_tol = _d(pa)+_d(pr)*abs(pi)
                if time_tol < target*Decimal("1e-30") or pressure_tol < abs(pi)*Decimal("1e-30"):
                    raise _Stop("unattainable_tolerance")
                qt = time_tol/8
                low, high = Decimal(0), min(ymax,target/rmin)
                end_time, end_error = elapsed(high,qt)
                if end_time+end_error < target:
                    raise _Stop("outside_table" if table_edge and high == ymax else "time_domain_limit")
                if high == ymax and abs(end_time-target) <= end_error:
                    raise _Stop("domain_boundary_ambiguous")
                for _ in range(max_iter):
                    iterations += 1
                    middle = (low+high)/2
                    value, error = elapsed(middle,qt)
                    discrepancy = abs(value-target)+error
                    radius = discrepancy/rmin
                    new_low, new_high = max(low,middle-radius), min(high,middle+radius)
                    if value+error < target:
                        new_low = max(new_low,middle)
                    elif value-error > target:
                        new_high = min(new_high,middle)
                    if new_low > new_high:
                        raise _Stop("precision_limit")
                    p = pressure(middle)
                    if discrepancy <= time_tol and pressure(new_low)-pressure(new_high) <= pressure_tol:
                        if p == pi or p == w:
                            raise _Stop("precision_limit")
                        s, j = coefficients(p)
                        state = VariablePSSState(t,_out(p),_out(j*head*(-middle).exp()),
                            _out(inventory(p,pi)),_out(inventory(pref,p)),float(discrepancy))
                        solved[t] = state
                        states.append(state)
                        break
                    if (new_low,new_high) == (low,high):
                        qt /= 4
                    low, high = new_low, new_high
                else:
                    raise _Stop("root_limit")
        except _Stop as exc:
            return outcome(str(exc))
        return outcome("converged",tuple(states))
