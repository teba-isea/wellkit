"""Independent DCA-008 finite-volume reference for daily withdrawal.

Use the dimensionless radial diffusion equation and storage convention from
Van Everdingen and Hurst (1949), section VII, DOI 10.2118/949305-G:
u_t = (r u_r)_r / r, q = -u_r(1), and W = integral of r u over [1, R].
The synthetic annulus starts at zero drawdown and has a sealed outer face.
"""

import itertools
from collections.abc import Sequence
from math import isfinite, log

import numpy as np
from scipy.integrate import solve_ivp
from scipy.sparse import bmat, csc_matrix, diags

DAYS = 91
TIME_D_PER_DAY = 100
RTOL = 1e-10
ATOL = 1e-12


def solve(
    radius: float, cells: int, schedule: Sequence[tuple[int, float | None]]
) -> np.ndarray:
    """Return dimensionless signed withdrawals for days 1 through 91.

    Each schedule entry starts at an integer elapsed day. A numeric value
    prescribes dimensionless inner drawdown. None prescribes zero inner flux.
    The state holds cell drawdowns followed by cumulative inner withdrawal.
    """
    if not isfinite(radius) or radius <= 1 or cells < 1:
        raise ValueError("Expected a finite radius above one and a positive cell count")
    starts = [day for day, _ in schedule]
    if (
        not starts
        or starts[0] != 0
        or starts[-1] >= DAYS
        or any(a >= b for a, b in itertools.pairwise(starts))
    ):
        raise ValueError("Expected increasing schedule days starting at 0 and below 91")

    log_radius = log(radius)
    log_faces = np.linspace(0.0, log_radius, cells + 1)
    volumes = 0.5 * np.diff(np.exp(2.0 * log_faces))
    conductance = np.full(cells + 1, cells / log_radius)
    conductance[-1] = 0.0
    interior = conductance[1:-1]

    state = np.zeros(cells + 1)
    cumulative = np.zeros(DAYS + 1)
    storage = np.zeros(DAYS + 1)
    for (start, drawdown), stop in zip(schedule, starts[1:] + [DAYS], strict=True):
        # The pressure-controlled face is half a log cell from the first center.
        conductance[0] = 0.0 if drawdown is None else 2.0 * cells / log_radius
        well_drawdown = 0.0 if drawdown is None else drawdown
        cell_jacobian = diags(
            (
                interior / volumes[1:],
                -(conductance[:-1] + conductance[1:]) / volumes,
                interior / volumes[:-1],
            ),
            offsets=(-1, 0, 1),  # pyright: ignore[reportArgumentType]
            format="csc",
        )
        withdrawal_row = csc_matrix(([-conductance[0]], ([0], [0])), shape=(1, cells))
        jacobian = bmat(
            [[cell_jacobian, None], [withdrawal_row, csc_matrix((1, 1))]],
            format="csc",
        )

        def rhs(_time, state, well_drawdown=well_drawdown):
            flux = np.zeros(cells + 1)
            flux[0] = conductance[0] * (well_drawdown - state[0])
            flux[1:-1] = -interior * np.diff(state[:-1])
            return np.append(-np.diff(flux) / volumes, flux[0])

        end_days = range(start + 1, stop + 1)
        solution = solve_ivp(
            rhs,
            (start * TIME_D_PER_DAY, stop * TIME_D_PER_DAY),
            state,
            method="Radau",
            t_eval=[day * TIME_D_PER_DAY for day in end_days],
            jac=jacobian,
            rtol=RTOL,
            atol=ATOL,
        )
        if not solution.success:
            raise RuntimeError(
                f"R={radius}, cells={cells}, day={start}: {solution.message}"
            )
        if not np.isfinite(solution.y).all():
            raise ArithmeticError("nonfinite diffusion state")
        state = solution.y[:, -1]
        cumulative[start + 1 : stop + 1] = solution.y[-1]
        storage[start + 1 : stop + 1] = np.sum(
            volumes[:, None] * solution.y[:-1], axis=0
        )

    scale = np.max(np.abs(cumulative))
    residual = np.max(np.abs(storage - cumulative))
    if not (residual / scale if scale else residual) < 1e-7:
        raise ArithmeticError("radial storage imbalance")
    daily = np.diff(cumulative)
    if not np.isfinite(daily).all():
        raise ArithmeticError("nonfinite withdrawal")
    return daily
