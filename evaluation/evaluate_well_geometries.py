"""Independent numerical check of the disk, rectangle and two-slab well geometries.

Finite volumes or differences on the flow domain, in units with k = mu = h = 1
(disk, rectangle) or k = mu = A = L = 1 (one slab). Nothing here uses the library formulas. It
measures two errors through the installed public API:

* J against the numerical pseudo-steady solution it is defined by, and for a
  negative skin against a well of radius rw*exp(-s);
* the constant-J tank against the numerical transient solution at constant
  bottomhole pressure, from a uniform initial pressure.

Run with the library installed: python evaluation/evaluate_well_geometries.py
"""
from math import exp, log, pi, sqrt

import numpy as np
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import eigsh, spsolve

from wellkit import reservoir


# The numbers in specs/pvt-vertical-pss.md: decline ratio and recovery gap by rw/re,
NO_SKIN = {1e-6: (1.0009, 0.0008), 1e-4: (1.0021, 0.0018), 1e-3: (1.0039, 0.0034),
           0.01: (1.0099, 0.0081), 0.1: (1.0421, 0.0310), 0.5: (1.1408, 0.0844),
           0.9: (1.2038, 0.1091), 0.999: (1.2157, 0.1131)}
# and J ratio, decline ratio and recovery gap by r_eff/re for negative skin.
NEGATIVE_SKIN = {0.001: (1.0, 1.0039, 0.0034), 0.01: (1.0002, 1.0100, 0.0081),
                 0.1: (1.0269, 1.0594, 0.0297)}
# specs/pvt-vertical-rectangle.md: J ratio and decline ratio by aspect, at the skin limit.
RECTANGLE_LIMIT = {1: (1.0268, 1.0724), 2: (1.0261, 1.1034), 4: (1.0243, 1.1754)}


def annulus(rw: float, cells: int):
    """Cell volumes and face conductances from r = rw to r = 1, on a log grid."""
    step = -log(rw) / cells
    faces = [rw * exp(step * i) for i in range(cells)] + [1.0]
    nodes = [rw * exp(step * (i + 0.5)) for i in range(cells)]
    volumes = [pi * (faces[i + 1] ** 2 - faces[i] ** 2) for i in range(cells)]
    between = [2 * pi / step] * (cells - 1)
    return volumes, between, 2 * pi / log(nodes[0] / rw)


def slab(cells: int):
    """One slab from the fracture (x = 0) to its sealed boundary (x = 1)."""
    dx = 1 / cells
    return [dx] * cells, [1 / dx] * (cells - 1), 2 / dx


def solve(volumes, between, well, shift, rhs):
    """Solve (K + shift*V) x = rhs, K the tridiagonal flow matrix with x = 0 at the well."""
    n = len(volumes)
    diagonal = [shift * volumes[i] + (between[i] if i < n - 1 else 0.0)
                + (between[i - 1] if i else well) for i in range(n)]
    upper, value = [0.0] * n, [0.0] * n
    pivot = diagonal[0]
    value[0] = rhs[0] / pivot
    for i in range(1, n):
        upper[i - 1] = -between[i - 1] / pivot
        pivot = diagonal[i] + between[i - 1] * upper[i - 1]
        value[i] = (rhs[i] + between[i - 1] * value[i - 1]) / pivot
    for i in range(n - 2, -1, -1):
        value[i] -= upper[i] * value[i + 1]
    return value


def pss_resistance(grid):
    """(mean pressure - well pressure) / rate for uniform depletion."""
    volumes, between, well = grid
    total = sum(volumes)
    p = solve(volumes, between, well, 0.0, [v / total for v in volumes])
    return sum(v * x for v, x in zip(volumes, p)) / total


def late_decay(grid):
    """Smallest eigenvalue of K x = lambda V x: the true late-time decline rate."""
    volumes, between, well = grid
    x = [1.0] * len(volumes)
    value = 0.0
    for _ in range(100):
        y = solve(volumes, between, well, 0.0, [v * a for v, a in zip(volumes, x)])
        scale = max(y)
        value, previous = 1 / scale, value
        x = [a / scale for a in y]
        if abs(value - previous) <= 1e-12 * value:
            break
    return value


def recovery_gap(grid, tank_decay: float, *, steps: int = 1500):
    """Largest |numerical - tank| fraction of the final recovery, over all times.

    Crank-Nicolson after four backward-Euler steps, on a geometric time grid.
    """
    volumes, between, well = grid
    total = sum(volumes)
    start, stop = 1e-6 / tank_decay, 12 / tank_decay
    growth = (stop / start) ** (1 / (steps - 1))
    p = [1.0] * len(volumes)
    time, worst = 0.0, 0.0
    for index in range(steps):
        target = start * growth ** index
        dt = target - time
        theta = 1.0 if index < 4 else 0.5
        rhs = [v * a / (theta * dt) for v, a in zip(volumes, p)]
        if theta < 1:
            last = len(p) - 1
            for i, a in enumerate(p):
                flow = (between[i] * (a - p[i + 1]) if i < last else 0.0) + (
                    between[i - 1] * (a - p[i - 1]) if i else well * a)
                rhs[i] -= (1 - theta) / theta * flow
        p = solve(volumes, between, well, 1 / (theta * dt), rhs)
        time = target
        remaining = sum(v * a for v, a in zip(volumes, p)) / total
        worst = max(worst, abs(remaining - exp(-tank_decay * time)))
    return worst


def disk_case(rw: float, skin: float = 0.0):
    """Library J for re = 1 m, and the numerical grid with skin as a series resistance."""
    j = reservoir.productivity(reservoir.VerticalDisk(
        permeability_m2=1.0, thickness_m=1.0, viscosity_pa_s=1.0, well_radius_m=rw,
        drainage_radius_m=1.0, skin=skin)).productivity_m3_per_pa_s

    def grid(cells):
        volumes, between, well = annulus(rw, cells)
        return volumes, between, 1 / (1 / well + skin / (2 * pi))

    return j, grid


def rectangle(aspect: float, radius: float, cells: int = 200):
    """Flow matrix of a quarter of a 1 by ``aspect`` rectangle around a circular well.

    Finite differences with the well at the corner, ``cells`` across half the
    short side; a link cut by the well is shortened to the circle.
    """
    h = 0.5 / cells
    x = (np.arange(int(round(aspect * cells))) + 0.5) * h
    y = (np.arange(cells) + 0.5) * h
    X, Y = np.meshgrid(x, y, indexing="ij")
    inside = X ** 2 + Y ** 2 > radius ** 2
    index = -np.ones(X.shape, int)
    index[inside] = np.arange(inside.sum())
    diagonal = np.zeros(inside.sum())
    rows, columns = [], []
    for axis, (along, across) in enumerate(((X, Y), (Y, X))):
        low = index.take(range(index.shape[axis] - 1), axis)
        high = index.take(range(1, index.shape[axis]), axis)
        both = (low >= 0) & (high >= 0)
        i, j = low[both], high[both]
        np.add.at(diagonal, i, 1.0)
        np.add.at(diagonal, j, 1.0)
        rows += [i, j]
        columns += [j, i]
        cut = (low < 0) & (high >= 0)
        nodes = [value.take(range(1, index.shape[axis]), axis)[cut] for value in (along, across)]
        theta = (nodes[0] - np.sqrt(radius ** 2 - nodes[1] ** 2)) / h
        np.add.at(diagonal, high[cut], 1 / np.maximum(theta, 1e-6))
    rows, columns = np.concatenate(rows), np.concatenate(columns)
    flow = coo_matrix((-np.ones(rows.size), (rows, columns)), shape=(diagonal.size,) * 2)
    return (flow + diags(diagonal)).tocsc(), h * h


def rectangle_case(aspect: float):
    """Library J over the finite-well J, and tank decline over true late decline."""
    radius = 0.1 * sqrt(aspect / pi)  # 0.1 of the equal-area radius
    rw = 1e-4
    j = reservoir.productivity(reservoir.VerticalRectangle(
        permeability_m2=1.0, thickness_m=1.0, viscosity_pa_s=1.0, well_radius_m=rw,
        side_x_m=1.0, side_y_m=aspect, skin=log(rw) - log(radius) + 1e-12,
    )).productivity_m3_per_pa_s
    flow, cell = rectangle(aspect, radius)
    area = aspect - pi * radius ** 2
    size = flow.shape[0]
    pressure = spsolve(flow, np.full(size, cell / area))  # total rate 1
    decay = eigsh(flow, k=1, M=diags(np.full(size, cell)).tocsc(), sigma=0)[0][0]
    return j * pressure.mean(), j / area / decay


def main():
    print("VerticalDisk, J against the numerical pseudo-steady solution")
    worst = 0.0
    # Both sides of the series switch at 1 - (rw/re)^2 = 0.5, up to nearly equal radii.
    for rw in (1e-8, 1e-6, 1e-4, 1e-2, 0.1, 0.3, 0.6, 0.7, 0.71, 0.72, 0.9, 0.99, 0.999):
        for skin in (0.0, 5.0, 50.0):
            j, grid = disk_case(rw, skin)
            error = abs(j * pss_resistance(grid(2000)) - 1)
            assert error <= (2e-5 if rw > 0.99 else 1e-6), (rw, skin, error)
            worst = max(worst, error)
        print(f"  rw/re {rw:g}: largest relative difference so far {worst:.1e}")

    print("VerticalDisk, constant-J tank against the numerical transient, skin >= 0")
    for skin in (0.0, 5.0, 50.0):
        for rw in (1e-6, 1e-4, 1e-3, 1e-2, 0.1, 0.5, 0.9, 0.999):
            j, grid = disk_case(rw, skin)
            decay = j / (pi * (1 - rw * rw))  # storage = drained area
            ratio, gap = decay / late_decay(grid(4000)), recovery_gap(grid(400), decay)
            print(f"  skin {skin:g} rw/re {rw:g}: tank decline / true late decline "
                  f"{ratio:.4f}, largest recovery gap {gap:.4f}")
            if skin == 0:
                expected = NO_SKIN[rw]
                assert abs(ratio - expected[0]) < 1e-4 and abs(gap - expected[1]) < 2e-4, rw
            else:
                assert 0.9999 < ratio <= 1.0025 and gap <= 0.0022, (rw, skin, ratio, gap)

    print("VerticalDisk, negative skin against a well of radius rw*exp(-s)")
    for rw in (1e-6, 1e-4):
        for effective, expected in NEGATIVE_SKIN.items():
            j, _ = disk_case(rw, -log(effective / rw) + 1e-12)
            decay = j / (pi * (1 - rw * rw))
            measured = (j * pss_resistance(annulus(effective, 4000)),
                        decay / late_decay(annulus(effective, 4000)),
                        recovery_gap(annulus(effective, 400), decay))
            print(f"  rw/re {rw:g} r_eff/re {effective:g}: J ratio {measured[0]:.4f}, "
                  f"decline ratio {measured[1]:.4f}, recovery gap {measured[2]:.4f}")
            assert all(abs(a - b) < 2e-4 for a, b in zip(measured, expected)), (rw, effective)

    print("VerticalRectangle at the skin limit, against a finite well of radius rw*exp(-s)")
    for aspect, expected in RECTANGLE_LIMIT.items():
        measured = rectangle_case(aspect)
        print(f"  aspect {aspect}: J ratio {measured[0]:.4f}, decline ratio {measured[1]:.4f}")
        assert all(abs(a - b) < 3e-4 for a, b in zip(measured, expected)), (aspect, measured)

    print("FracturedSlabs (A = L = 1 per side, two sides in parallel)")
    j = reservoir.productivity(reservoir.FracturedSlabs(
        permeability_m2=1.0, area_per_side_m2=1.0, half_width_m=1.0,
        viscosity_pa_s=1.0)).productivity_m3_per_pa_s
    error = abs(j * pss_resistance(slab(4000)) / 2 - 1)
    decay = j / 2  # storage = the volume of both slabs
    ratio, gap = decay / late_decay(slab(4000)), recovery_gap(slab(400), decay)
    print(f"  J relative difference {error:.1e}")
    print(f"  tank decline / true late decline {ratio:.4f} (limit 12/pi^2 = "
          f"{12 / pi ** 2:.4f}), largest recovery gap {gap:.4f}")
    assert error <= 1e-7 and abs(ratio - 12 / pi ** 2) < 1e-4 and abs(gap - 0.1131) < 2e-4


if __name__ == "__main__":
    main()
