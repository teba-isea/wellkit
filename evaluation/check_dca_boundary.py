"""DCA-007 independent finite-volume checks. Run explicitly with pytest and SciPy."""

from math import log
from pathlib import Path
from runpy import run_path
from typing import NamedTuple

import numpy as np
import pytest
from scipy.integrate import solve_ivp
from scipy.sparse import bmat, csc_matrix, diags

RADII = (10, 30, 100, 300)
CELL_COUNTS = (64, 128, 256)
X_VALUES = (0.01, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10)
BASE_TOLERANCES = (1e-10, 1e-12)
TIGHT_TOLERANCES = (1e-12, 1e-14)


class Sample(NamedTuple):
    q: float
    cumulative: float
    storage: float

    @property
    def balance_error(self):
        return abs(self.cumulative - self.storage)


def solve(radius, cells, rtol, atol):
    log_width = log(radius) / cells
    log_faces = np.linspace(0.0, log(radius), cells + 1)
    volumes = 0.5 * np.diff(np.exp(2.0 * log_faces))

    conductance = np.full(cells + 1, 1.0 / log_width)
    conductance[0] *= 2.0
    conductance[-1] = 0.0
    interior = conductance[1:-1]
    cell_jacobian = diags(
        (
            interior / volumes[1:],
            -(conductance[:-1] + conductance[1:]) / volumes,
            interior / volumes[:-1],
        ),
        # SciPy also accepts a sequence despite the inferred integer default.
        offsets=(-1, 0, 1),  # pyright: ignore[reportArgumentType]
        format="csc",
    )
    inner_flux_row = csc_matrix(([conductance[0]], ([0], [0])), shape=(1, cells))
    jacobian = bmat(
        [[cell_jacobian, None], [inner_flux_row, csc_matrix((1, 1))]],
        format="csc",
    )

    def rhs(_time, state):
        flux = np.zeros(cells + 1)
        flux[0] = conductance[0] * state[0]
        flux[1:-1] = interior * np.diff(state[:-1])
        return np.append(np.diff(flux) / volumes, flux[0])

    # The last state is cumulative inner flux. The cell states begin at one.
    initial = np.ones(cells + 1)
    initial[-1] = 0.0
    times = (radius - 1) ** 2 * np.asarray(X_VALUES)
    solution = solve_ivp(
        rhs,
        (0.0, times[-1]),
        initial,
        method="Radau",
        t_eval=times,
        jac=jacobian,
        rtol=rtol,
        atol=atol,
    )
    if not solution.success:
        raise RuntimeError(f"R={radius}, cells={cells}: {solution.message}")

    q = conductance[0] * solution.y[0]
    cumulative = solution.y[-1]
    storage = np.sum(volumes[:, None] * (1.0 - solution.y[:-1]), axis=0)
    return [Sample(*values) for values in zip(q, cumulative, storage, strict=True)]


engine = run_path(str(Path(__file__).with_name("dca_boundary.py")))


def test_public_sealed_step():
    assert len(list(engine["sealed_checks"]())) == 9


@pytest.mark.parametrize("radius", RADII)
def test_against_radial_conservation_law(radius):
    study = engine["study"](radius)
    reference = study["samples"]
    assert tuple(row["x"] for row in reference) == X_VALUES
    errors = []
    for cells in CELL_COUNTS:
        base = solve(radius, cells, *BASE_TOLERANCES)
        tight = solve(radius, cells, *TIGHT_TOLERANCES)
        for a, b in zip(base, tight, strict=True):
            assert max(a.balance_error, b.balance_error) / ((radius**2 - 1) / 2) < 1e-8
            assert abs(a.q / b.q - 1) < 1e-5
            assert abs(a.cumulative / b.cumulative - 1) < 1e-5
        errors.append(
            (
                max(
                    abs(a.q / b["rate"] - 1)
                    for a, b in zip(base, reference, strict=True)
                ),
                max(
                    abs(a.cumulative / b["cumulative"] - 1)
                    for a, b in zip(base, reference, strict=True)
                ),
            )
        )
    for coarse, medium, fine in zip(*errors, strict=True):
        assert coarse > medium > fine and fine < 5e-4
    crossings = {c["epsilon"]: c for c in study["crossings"]}
    assert crossings[0.01]["effect_x"] < crossings[0.01]["late_x"]
    assert crossings[0.05]["effect_x"] > crossings[0.05]["late_x"]
    # Check both roots as equations, including the resolution-dependent ordering.
    modes = engine["spectrum"](radius)
    for eps, pair in crossings.items():
        t = pair["effect_x"] * (radius - 1) ** 2
        sealed = engine["state"](modes, (radius**2 - 1) / 2, t)
        infinite = engine["reservoir"].radial_rate(t).q_d
        assert 1 - sealed.rate / infinite == pytest.approx(eps, abs=1e-7)
        t = pair["late_x"] * (radius - 1) ** 2
        late = engine["state"](modes, (radius**2 - 1) / 2, t)
        assert max(late.rate_residual, late.slope_residual) == pytest.approx(
            eps, abs=1e-7
        )
