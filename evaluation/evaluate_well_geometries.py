"""Independent numerical check of the disk and two-slab well geometries.

Finite volumes on the flow domain, in units with k = mu = h = 1 (disk) or
k = mu = A = L = 1 (one slab). Nothing here uses the library formulas. It
measures two errors through the installed public API:

* J against the numerical pseudo-steady solution it is defined by;
* the constant-J tank against the numerical transient solution at constant
  bottomhole pressure, from a uniform initial pressure.

Run with the library installed: python evaluation/evaluate_well_geometries.py
"""
from math import exp, log, pi

from wellkit import reservoir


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


def main():
    print("VerticalDisk, J against the numerical pseudo-steady solution")
    worst = 0.0
    # Both sides of the series switch at 1 - (rw/re)^2 = 0.5, up to nearly equal radii.
    for rw in (1e-8, 1e-6, 1e-4, 1e-2, 0.1, 0.3, 0.6, 0.7, 0.71, 0.72, 0.9, 0.99, 0.999):
        for skin in (0.0, 5.0, 50.0):
            j, grid = disk_case(rw, skin)
            error = abs(j * pss_resistance(grid(2000)) - 1)
            worst = max(worst, error)
        print(f"  rw/re {rw:g}: largest relative difference so far {worst:.1e}")

    print("VerticalDisk, constant-J tank against the numerical transient, skin >= 0")
    for skin in (0.0, 5.0, 50.0):
        for rw in (1e-6, 1e-4, 1e-3, 1e-2, 0.1, 0.5, 0.9, 0.999):
            j, grid = disk_case(rw, skin)
            decay = j / (pi * (1 - rw * rw))  # storage = drained area
            coarse = grid(400)
            print(f"  skin {skin:g} rw/re {rw:g}: tank decline / true late decline "
                  f"{decay / late_decay(grid(4000)):.4f}, largest recovery gap "
                  f"{recovery_gap(coarse, decay):.4f}")

    print("FracturedSlabs (A = L = 1 per side, two sides in parallel)")
    j = reservoir.productivity(reservoir.FracturedSlabs(
        permeability_m2=1.0, area_per_side_m2=1.0, half_width_m=1.0,
        viscosity_pa_s=1.0)).productivity_m3_per_pa_s
    print(f"  J relative difference {abs(j * pss_resistance(slab(4000)) / 2 - 1):.1e}")
    decay = j / 2  # storage = the volume of both slabs
    print(f"  tank decline / true late decline {decay / late_decay(slab(4000)):.4f} "
          f"(limit 12/pi^2 = {12 / pi ** 2:.4f}), largest recovery gap "
          f"{recovery_gap(slab(400), decay):.4f}")


if __name__ == "__main__":
    main()
