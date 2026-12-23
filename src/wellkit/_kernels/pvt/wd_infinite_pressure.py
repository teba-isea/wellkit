"""Accumulated influx for a unit pressure-drop step, finite inner radius.

One radial, homogeneous, linear-diffusivity contract; exterior is infinite.
Wd = integral_0^t q_D(s) ds, with the initial singular flux handled by mass
conservation, never by evaluating q_D(0) or dropping an initial interval.
"""
from ..._errors import _ValueRejection, _number_text
from dataclasses import dataclass
from math import exp, expm1, fsum, isfinite, log1p, sqrt

__all__ = ["WdError", "WdResponse", "wd_infinite_pressure"]


class WdError(_ValueRejection):
    """A rejected infinite-aquifer pressure-step response."""


def _number(value, field):
    if type(value) not in (int, float):
        raise WdError("invalid_number", field, value, "a finite real number", unit="dimensionless")
    try:
        value = float(value)
    except OverflowError:
        raise WdError(
            "invalid_number", field, value,
            "a finite real number",
            unit="dimensionless",
        ) from None
    if not isfinite(value):
        raise WdError("invalid_number", field, value, "a finite real number", unit="dimensionless")
    return value


def _mass_solution(t_d, cells):
    """Own conservative FV in x=log(r), with storage integral exp(2x) dx.

    The distant zero-drawdown boundary is a numerical truncation only.
    Time nodes t_j=T*(j/N)^4 resolve the pressure step; two initial backward
    Euler half-steps regularize startup, followed by Crank-Nicolson.
    """
    dx = log1p(16*sqrt(t_d))/cells
    weights = [exp(2*i*dx)*expm1(2*dx)/2 for i in range(cells)]
    coefficients = [1/(dx*w) for w in weights]
    state = [0.0]*cells

    def step(dt, theta):
        nonlocal state
        upper, solved = [0.0]*cells, [0.0]*cells
        for i in range(cells):
            a = coefficients[i]
            diagonal = 3 if i in (0, cells-1) else 2
            neighbors = ((state[i-1] if i else 0) +
                         (state[i+1] if i+1 < cells else 0))
            rhs = state[i]+(1-theta)*dt*a*(neighbors-diagonal*state[i])
            if i == 0:
                rhs += 2*dt*a
            lower = -theta*dt*a if i else 0
            higher = -theta*dt*a if i+1 < cells else 0
            pivot = 1+theta*dt*diagonal*a-(lower*upper[i-1] if i else 0)
            if not isfinite(pivot) or pivot <= 0:
                raise WdError("numerical_failure", 'pivot', pivot, 'finite and greater than 0')
            upper[i] = higher/pivot
            solved[i] = (rhs-(lower*solved[i-1] if i else 0))/pivot
        for i in range(cells-1, -1, -1):
            if i+1 < cells:
                solved[i] -= upper[i]*solved[i+1]
        state = solved

    previous = 0.0
    for j in range(1, cells+1):
        time = t_d*(j/cells)**4
        dt = time-previous
        if j == 1:
            step(dt/2, 1)
            step(dt/2, 1)
        else:
            step(dt, .5)
        previous = time
    # Conservation: accumulated boundary flux equals stored normalized drawdown
    # when the distant boundary has not been reached. No singular rate sample.
    result = fsum(u*w for u, w in zip(state, weights))
    if not isfinite(result) or result <= 0:
        raise WdError("numerical_failure", 'wd', result, 'finite and greater than 0', unit='dimensionless')
    return result


@dataclass(frozen=True)
class WdResponse:
    t_d: float
    wd: float
    absolute_mesh_change: float
    cells: int
    time_steps: int
    outer_radius_ratio: float

    @property
    def relative_mesh_change(self):
        return self.absolute_mesh_change/self.wd if self.wd else 0.0


def _pressure_step_tolerance(relative_tolerance, max_cells):
    tolerance = _number(relative_tolerance, "relative_tolerance")
    if not 2e-5 <= tolerance <= 1e-3:
        raise WdError(
            "invalid_tolerance", 'relative_tolerance', tolerance,
            'from 2e-5 to 1e-3, inclusive',
            unit='dimensionless',
        )
    if type(max_cells) is not int or max_cells not in (128, 256, 512, 1024, 2048):
        raise WdError("invalid_budget", 'max_cells', max_cells, 'one of 128, 256, 512, 1024, 2048')
    return tolerance


def wd_infinite_pressure(t_d, *, relative_tolerance=1e-4, max_cells=2048):
    """Return cumulative Wd for t_D=0 or 1e-8<=t_D<=1e6.

    Wd=Q(t) of VEH IV-3/VI-27; physical reservoir influx is
    2*pi*porosity*compressibility*thickness*inner_radius**2*pressure_drop*Wd.
    The mesh-change control is not a rigorous bound on total numerical error.
    The production implementation uses no special-function or transient module.
    """
    time = _number(t_d, "times_d")
    if time != 0 and not 1e-8 <= time <= 1e6:
        raise WdError(
            "invalid_domain", 'times_d', time,
            '0 or from 1e-8 to 1e6, inclusive',
            unit='dimensionless',
        )
    tolerance = _pressure_step_tolerance(relative_tolerance, max_cells)
    if time == 0:
        return WdResponse(0.0, 0.0, 0.0, 0, 0, 1.0)
    previous = _mass_solution(time, 64)
    cells = 128
    while cells <= max_cells:
        value = _mass_solution(time, cells)
        difference = abs(value-previous)
        if difference <= tolerance*value:
            return WdResponse(time, value, difference, cells, cells+1, 1+16*sqrt(time))
        previous = value
        cells *= 2
    raise WdError(
        "mesh_not_converged", 'mesh_change', difference,
        f'at most {_number_text(tolerance * value)} at max_cells={max_cells}',
        unit='dimensionless',
    )
