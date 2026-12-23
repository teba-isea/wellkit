"""Bounded single-phase conservation with explicit linear S(p)/J(p) tables."""
from ..._validation import shown
from ..._errors import WellkitError
from bisect import bisect_right
from dataclasses import dataclass
from decimal import Decimal, localcontext
from math import isfinite

from .pss_material_balance import pss_material_balance

__all__ = ["ConstitutivePoint", "VariablePSSState", "VariablePSSResult", "variable_pss"]


def _rejection(code, message, field, **context):
    return WellkitError(f"{code}: {message}", code=code, field=field, context=context or None)


def _items(value, code, field, expected, **context):
    try:
        return iter(value)
    except TypeError:
        raise _rejection(code, f"{field} must be {expected}, got {shown(value)}", field,
                         **context) from None


def _number(value, field, unit):
    if type(value) in (int, float):
        try:
            result = float(value)
        except OverflowError:
            pass
        else:
            if isfinite(result):
                return result
    shown = repr(value) if type(value) is not int else "an integer outside floating-point range"
    raise _rejection("invalid_number", f"{field} must be a finite number in {unit}, got {shown}",
                     field, unit=unit)


def _d(value):
    return Decimal.from_float(value)


def _out(value):
    result = float(value)
    if not isfinite(result) or (value != 0 and result == 0):
        raise _rejection("result_out_of_range", "a result is outside floating-point range; "
                         "rescale the table", "table")
    return result


@dataclass(frozen=True)
class ConstitutivePoint:
    pressure_pa: float
    storage_m3_per_pa: float
    productivity_m3_per_pa_s: float

    def __post_init__(self):
        for name, unit, positive in (("pressure_pa", "Pa", False),
                                     ("storage_m3_per_pa", "m3/Pa", True),
                                     ("productivity_m3_per_pa_s", "m3/(Pa*s)", True)):
            value = _number(getattr(self, name), name, unit)
            if value < 0 or (positive and value == 0):
                requirement = "> 0" if positive else ">= 0"
                raise _rejection("invalid_constitutive_point",
                                 f"{name} must be {requirement} {unit}, got {value}", name,
                                 value=value, unit=unit, limit=0.0)


@dataclass(frozen=True)
class VariablePSSState:
    time_s: float
    average_pressure_pa: float
    rate_m3_per_s: float
    cumulative_m3: float
    inventory_m3: float
    estimated_time_error_s: float


@dataclass(frozen=True)
class VariablePSSResult:
    states: tuple[VariablePSSState, ...]
    method: str
    evaluations: int
    iterations: int
    inventory_reference_pressure_pa: float


class _Stop(Exception):
    pass


def _exhausted(code, t, solved, total, max_evaluations, max_depth, max_iter):
    progress = f"at {t} s, after solving {solved} of {total} distinct times"

    def counted(number, noun):
        return f"{number} {noun}{'' if number == 1 else 's'}"

    if code == "evaluation_limit":
        return _rejection("evaluation_limit", f"used all {counted(max_evaluations, 'evaluation')} {progress}; raise "
                          "options.max_evaluations or request fewer times",
                          "options.max_evaluations", time_s=t, limit=max_evaluations)
    if code == "quadrature_limit":
        return _rejection("quadrature_limit", f"quadrature reached depth {max_depth} {progress}; raise "
                          "options.max_depth (at most 40) or loosen options.time_rtol",
                          "options.max_depth", time_s=t, limit=max_depth)
    if code == "root_limit":
        return _rejection("root_limit", f"the time inversion used {counted(max_iter, 'iteration')} {progress}; raise "
                          "options.max_iter or loosen the tolerances", "options.max_iter",
                          time_s=t, limit=max_iter)
    if code == "unattainable_tolerance":
        return _rejection("unattainable_tolerance", f"the tolerances ask for more than 30 digits {progress}; loosen "
                          "options.time_rtol or options.pressure_rtol", "options", time_s=t)
    if code == "domain_boundary_ambiguous":
        return _rejection("domain_boundary_ambiguous", f"{t} s is within the quadrature error of the solver or table "
                          "boundary; request an earlier time or tighten options.time_rtol",
                          "times_s", time_s=t)
    return _rejection("precision_limit", f"the state {progress} cannot be resolved in binary64; request an "
                      "earlier time or loosen the tolerances", "times_s", time_s=t)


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
        raise WellkitError("unsupported_units_or_basis",
                           code="unsupported_units_or_basis")
    p0 = _number(initial_pressure_pa, "initial_pressure_pa", "Pa")
    pwf = _number(bottomhole_pressure_pa, "bottomhole_pressure_pa", "Pa")
    reference = _number(inventory_reference_pressure_pa, "inventory_reference_pressure_pa", "Pa")
    if not 0 <= pwf <= p0:
        raise _rejection("invalid_pressure",
                         f"bottomhole_pressure_pa must be from 0 to initial_pressure_pa = {p0} Pa, "
                         f"got {pwf} Pa", "bottomhole_pressure_pa", value=pwf, unit="Pa", limit=p0)
    ta = _number(time_atol_s, "options.time_atol_s", "s")
    tr = _number(time_rtol, "options.time_rtol", "dimensionless units")
    pa = _number(pressure_atol_pa, "options.pressure_atol_pa", "Pa")
    pr = _number(pressure_rtol, "options.pressure_rtol", "dimensionless units")
    for name, value, positive, unit in (("time_atol_s", ta, True, "s"),
                                        ("time_rtol", tr, False, "1"),
                                        ("pressure_atol_pa", pa, True, "Pa"),
                                        ("pressure_rtol", pr, False, "1")):
        if value < 0 or (positive and value == 0):
            requirement = "> 0" if positive else ">= 0"
            raise _rejection("invalid_tolerance",
                             f"options.{name} must be {requirement} (unit {unit}), got {value}",
                             f"options.{name}", value=value, unit=unit, limit=0.0)
    for name, value, maximum in (("max_evaluations", max_evaluations, None),
                                 ("max_depth", max_depth, 40), ("max_iter", max_iter, None)):
        if type(value) is not int or value < 1 or (maximum and value > maximum):
            bound = f"from 1 to {maximum}" if maximum else "at least 1"
            raise _rejection("invalid_budget", f"options.{name} must be an integer {bound}, "
                             f"got {shown(value)}", f"options.{name}", limit=maximum or 1)
    rows = []
    for index, point in enumerate(_items(table, "constitutive_point_required", "table",
                                         "a sequence of ConstitutivePoint")):
        if type(point) is not ConstitutivePoint:
            raise _rejection("constitutive_point_required",
                             f"table[{index}] must be a ConstitutivePoint, got {type(point).__name__}",
                             f"table[{index}]")
        row = (float(point.pressure_pa), float(point.storage_m3_per_pa),
               float(point.productivity_m3_per_pa_s))
        if rows and row[0] <= rows[-1][0]:
            raise _rejection("unordered_or_duplicate_pressure",
                             f"table[{index}].pressure_pa must be above {rows[-1][0]} Pa, "
                             f"got {row[0]} Pa", f"table[{index}].pressure_pa",
                             value=row[0], unit="Pa", limit=rows[-1][0])
        rows.append(row)
    if len(rows) < 2:
        raise _rejection("insufficient_table", f"table needs at least 2 rows, got {len(rows)}",
                         "table", value=len(rows), limit=2)
    for field, value in (("initial_pressure_pa", p0), ("inventory_reference_pressure_pa", reference)):
        if not rows[0][0] <= value <= rows[-1][0]:
            raise _rejection("pressure_outside_table",
                             f"{field} must be inside the table, {rows[0][0]} to {rows[-1][0]} Pa, "
                             f"got {value} Pa; extend the table", field, value=value, unit="Pa",
                             limit=[rows[0][0], rows[-1][0]])
    times = []
    for index, value in enumerate(_items(times_s, "invalid_time", "times_s",
                                         "a sequence of times in s", unit="s")):
        value = _number(value, f"times_s[{index}]", "s")
        if value < 0:
            raise _rejection("invalid_time", f"times_s[{index}] must be >= 0 s, got {value} s",
                             f"times_s[{index}]", value=value, unit="s", limit=0.0)
        times.append(value)
    times = tuple(times)
    evaluations = iterations = 0
    constant = all((s, j) == rows[0][1:] for _, s, j in rows)
    method = "constant_public_api" if constant else "log_head_quadrature"

    def result(states):
        return VariablePSSResult(states, method, evaluations, iterations, reference)

    def outside_table(t):
        return _rejection(
            "outside_table", f"at {t} s the pressure would be below the first table row, "
            f"{rows[0][0]} Pa; extend the table to lower pressure or request earlier times",
            "table", time_s=t, unit="Pa", limit=rows[0][0])

    def beyond_domain(t):
        return _rejection(
            "time_domain_limit", f"at {t} s the pressure drawdown would be below exp(-60) of "
            "its initial value, the solver limit; request earlier times", "times_s",
            time_s=t, limit=60)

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
            return result(())
        if p0 == pwf:
            state_inventory = _out(initial_inventory)
            return result(tuple(VariablePSSState(t, p0, 0.0, 0.0,
                                                               state_inventory, 0.0) for t in times))
        if constant:
            s, j = rows[0][1:]
            states = []
            for t in times:
                exponent = _d(j)*_d(t)/_d(s)
                if exponent > 60:
                    raise beyond_domain(t)
                if pressures[0] > w and exponent > ((pi-w)/(pressures[0]-w)).ln():
                    raise outside_table(t)
                state, = pss_material_balance([t], initial_pressure_pa=p0,
                    bottomhole_pressure_pa=pwf, storage_m3_per_pa=s,
                    productivity_m3_per_pa_s=j, pressure_unit="Pa", volume_unit="m3", time_unit="s")
                if not rows[0][0] <= state.average_pressure_pa <= rows[-1][0]:
                    raise outside_table(t)
                if state.rate_m3_per_s == 0:
                    raise _rejection("precision_limit",
                                     f"the rate at {t} s underflows to zero; request earlier times",
                                     "times_s", time_s=t)
                states.append(VariablePSSState(t, state.average_pressure_pa, state.rate_m3_per_s,
                    state.cumulative_m3, _out(initial_inventory-_d(state.cumulative_m3)), 0.0))
            return result(tuple(states))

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

        # Accepted points (y, t(y), accumulated error estimate), sorted by y. Each
        # new point integrates only the gap from the nearest point below it.
        known_y = [Decimal(0)]
        known = [(Decimal(0), Decimal(0))]
        knots = []
        for p in reversed(pressures):
            if w < p < pi:
                knots.append((head/(p-w)).ln())

        def elapsed(y, density):
            index = bisect_right(known_y, y)-1
            base = known_y[index]
            value, error = known[index]
            if base == y:
                return value, error
            cuts = [base]+[k for k in knots if base < k < y]+[y]
            for a, b in zip(cuts, cuts[1:]):
                fa, fm, fb = integrand(a), integrand((a+b)/2), integrand(b)
                v, e = quad(a,b,fa,fm,fb,simpson(a,b,fa,fm,fb),density*(b-a),max_depth)
                value += v
                error += e
            known_y.insert(index+1, y)
            known.insert(index+1, (value, error))
            return value, error

        def solve(t):
            nonlocal iterations
            target = _d(t)
            time_tol = _d(ta)+_d(tr)*target
            pressure_tol = _d(pa)+_d(pr)*abs(pi)
            if time_tol < target*Decimal("1e-30") or pressure_tol < abs(pi)*Decimal("1e-30"):
                raise _Stop("unattainable_tolerance")
            top = min(ymax,target/rmin)
            density = time_tol/8/top
            low = known_y[0]
            for y, (value, error) in zip(known_y, known):
                if y <= top and value+error < target:
                    low = y
                else:
                    break
            high = top
            trial = min(high, low+(target-known[known_y.index(low)][0])/integrand(low))
            for _ in range(max_iter):
                iterations += 1
                value, error = elapsed(trial,density)
                discrepancy = abs(value-target)+error
                radius = discrepancy/rmin
                new_low, new_high = max(low,trial-radius), min(high,trial+radius)
                if value+error < target:
                    new_low = max(new_low,trial)
                    if trial == ymax:
                        raise _Stop("outside_table" if table_edge else "time_domain_limit")
                elif value-error > target:
                    new_high = min(new_high,trial)
                if new_low > new_high:
                    raise _Stop("precision_limit")
                p = pressure(trial)
                if discrepancy <= time_tol and pressure(new_low)-pressure(new_high) <= pressure_tol:
                    if trial == ymax and ymax < target/rmin and abs(value-target) <= error:
                        raise _Stop("domain_boundary_ambiguous")
                    if p == pi or p == w:
                        raise _Stop("precision_limit")
                    s, j = coefficients(p)
                    return VariablePSSState(t,_out(p),_out(j*head*(-trial).exp()),
                        _out(inventory(p,pi)),_out(inventory(pref,p)),float(discrepancy))
                if error > time_tol/2 or (new_low,new_high) == (low,high) and abs(value-target) <= error:
                    # The quadrature error hides the sign of the residual: tighten and restart.
                    density /= 4
                    del known_y[1:], known[1:]
                low, high = new_low, new_high
                # Newton step, dt/dy = S/J; bisect when it leaves the bracket.
                step = trial+(target-value)/integrand(trial)
                if not low < step < high:
                    step = high if step >= high and high == ymax and trial != ymax else (low+high)/2
                if step == trial:
                    raise _Stop("precision_limit")
                trial = step
            raise _Stop("root_limit")

        solved = {}
        for t in sorted(set(times)):
            try:
                if t == 0:
                    _, j = coefficients(pi)
                    solved[t] = VariablePSSState(t,p0,_out(j*head),0.0,_out(initial_inventory),0.0)
                else:
                    solved[t] = solve(t)
            except _Stop as exc:
                reason = str(exc)
                if reason == "outside_table":
                    raise outside_table(t) from None
                if reason == "time_domain_limit":
                    raise beyond_domain(t) from None
                raise _exhausted(reason, t, len(solved), len(set(times)), max_evaluations,
                                 max_depth, max_iter) from None
        return result(tuple(solved[t] for t in times))
