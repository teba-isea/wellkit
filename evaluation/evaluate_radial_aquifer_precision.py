"""Measured error of the radial and aquifer functions against an independent inversion.

The references invert the Laplace solutions of van Everdingen and Hurst (1949) on a
fixed Talbot contour (Abate and Valko, 2004) with SciPy's Bessel functions. Neither
is used by the library. Run against the installed package, with the research-only
dependency::

    uv run --with scipy python evaluation/evaluate_radial_aquifer_precision.py

It prints the largest error of each function over its accepted range and the size of
every step where a numerical method changes. The default run takes some minutes.
"""
import numpy as np
from scipy.special import ive, kve

from wellkit import reservoir


def invert(transform, t, terms=26):
    """f(t) from F(s) on the fixed Talbot contour, about 1e-11 relative here."""
    r = 2 * terms / (5 * t)
    theta = np.arange(1, terms) * np.pi / terms
    cot = 1 / np.tan(theta)
    s = r * theta * (cot + 1j)
    sigma = theta + (theta * cot - 1) * cot
    total = 0.5 * np.exp(r * t) * transform(complex(r, 0)).real
    total += np.sum((np.exp(t * s) * transform(s) * (1 + 1j * sigma)).real)
    return float(r / terms * total)


def _ratio(top, bottom, z):
    return kve(top, z) / kve(bottom, z)


def rate(t):
    return invert(lambda s: _ratio(1, 0, np.sqrt(s)) / np.sqrt(s), t)


def influx(t):
    return invert(lambda s: _ratio(1, 0, np.sqrt(s)) / (s * np.sqrt(s)), t)


def pressure(t):
    return invert(lambda s: _ratio(0, 1, np.sqrt(s)) / (s * np.sqrt(s)), t)


def _sealed(z, radius):
    """N and D of the sealed annulus, both without the factor exp(R Re z - z)."""
    a = z.real
    small = np.exp(-radius * z - radius * a + z + a)
    n = kve(1, radius * z) * ive(0, z) * small + ive(1, radius * z) * kve(0, z)
    d = ive(1, radius * z) * kve(1, z) - kve(1, radius * z) * ive(1, z) * small
    return n, d


def sealed(t, radius, mode):
    def transform(s):
        z = np.sqrt(s + 0j)
        n, d = _sealed(z, radius)
        return d / (s * z * n) if mode == "pressure_step" else n / (s * z * d)
    return invert(transform, t)


def mean_rate(start, stop):
    if stop - start > 0.01 * start:
        return (influx(stop) - influx(start)) / (stop - start)
    # A short interval cancels in the difference of W_D, so integrate the rate.
    nodes, weights = np.polynomial.legendre.leggauss(8)
    half = (stop - start) / 2
    return sum(w * rate(start + half * (1 + x)) for x, w in zip(nodes, weights)) / 2


def worst(label, rows):
    """rows of (error, where); print the largest."""
    error, where = max(rows)
    print(f"{label}: max {error:.2e} at {where} over {len(rows)} points", flush=True)


def grid(low, high, count):
    values = [float(v) for v in np.geomspace(low, high, count)]
    values[0], values[-1] = low, high
    return values


def radial():
    times = grid(0.01, 1e6, 241) + [float(np.nextafter(1, 0)), float(np.nextafter(1, 2))]
    worst("radial_rate, relative", [
        (abs(reservoir.radial_rate(t).rate_d / rate(t) - 1), t) for t in times])
    at = {t: reservoir.radial_rate(t, relative_tolerance=1e-10).rate_d
          for t in (float(np.nextafter(1, 0)), 1.0)}
    below, one = at.values()
    print(f"radial_rate step at t_D = 1, absolute: {abs(below - one):.2e}")

    intervals = [(a, b) for a, b in zip(grid(1, 1e6, 25), grid(1, 1e6, 25)[1:])]
    intervals += [(a, a * (1 + w)) for a in (1.0, 37.0, 9e5) for w in (1e-9, 1e-4)]
    intervals += [(1.0, 20.0), (1.0, 1e6), (999999.0, 1e6)]
    worst("radial_mean_rate, relative", [
        (abs(reservoir.radial_mean_rate(a, b).mean_rate_d / mean_rate(a, b) - 1), (a, b))
        for a, b in intervals])

    scales = reservoir.RadialScales(
        permeability_m2=1e-13, thickness_m=10, viscosity_pa_s=0.001, porosity=0.2,
        total_compressibility_per_pa=1e-9, well_radius_m=0.1, initial_pressure_pa=2e7,
        bottomhole_pressure_pa=1e7, formation_volume_factor_m3_m3=1.2)
    rate_scale = 2 * np.pi * 1e-13 * 10 * 1e7 / (0.001 * 1.2)
    def surface(t):
        elapsed = t * scales.time_scale_s
        try:
            return reservoir.radial_surface_rate(elapsed, scales=scales).surface_rate_m3_s
        except ValueError:  # a rounded end of the range falls one float outside it
            inward = float(np.nextafter(elapsed, np.inf if t < 1 else 0))
            return reservoir.radial_surface_rate(inward, scales=scales).surface_rate_m3_s

    worst("radial_surface_rate, relative", [
        (abs(surface(t) / (rate_scale * rate(t)) - 1), t) for t in grid(0.01, 1e6, 43)])


def _response(times, boundary, exterior):
    result = reservoir.aquifer_response(times, inner_boundary=boundary, exterior=exterior)
    return [sample.response_d for sample in result.samples]


def infinite_rate():
    times = grid(1e-4, 1e3, 141)
    values = _response(times, "constant_rate", reservoir.InfiniteAquifer())
    worst("p_D infinite, relative", [
        (abs(v / pressure(t) - 1), t) for t, v in zip(times, values)])


def infinite_step():
    def solve(t, tolerance=1e-4):
        # The public route with the cell count the kernel accepted, found from the
        # smallest budget that gives the same value.
        value = _response([t], "pressure_step",
                          reservoir.InfiniteAquifer(relative_tolerance=tolerance))[0]
        for cells in (128, 256, 512, 1024, 2048):
            try:
                _response([t], "pressure_step", reservoir.InfiniteAquifer(
                    relative_tolerance=tolerance, max_cells=cells))
            except ValueError:
                continue
            return value, cells

    for tolerance, count in ((1e-4, 57), (2e-5, 15)):
        rows = [(t, *solve(t, tolerance)) for t in grid(1e-8, 1e6, count)]
        worst(f"W_D infinite, relative_tolerance={tolerance}, relative", [
            (abs(v / influx(t) - 1), t) for t, v, _ in rows])
        if tolerance != 1e-4:
            continue
        steps = []
        for (a, _, low), (b, _, high) in zip(rows, rows[1:]):
            if low == high:
                continue
            for _ in range(14):
                middle = float(np.sqrt(a * b))
                if solve(middle)[1] == low:
                    a = middle
                else:
                    b = middle
            left, right = solve(a)[0], solve(b)[0]
            steps.append((abs((right / left) / (influx(b) / influx(a)) - 1), (a, b)))
        worst("W_D infinite, relative step where the cell count changes", steps)


def sealed_annulus():
    radii = (1.5, 1.7, 2.0, 2.5, 2.7, 3.0)
    times = grid(0.001, 100, 21)
    for boundary in ("pressure_step", "constant_rate"):
        alone, together, moves = [], [], []
        for radius in radii:
            exterior = reservoir.SealedAquifer(radius_ratio=radius)
            batch = _response(times, boundary, exterior)
            for t, in_batch in zip(times, batch):
                single = _response([t], boundary, exterior)[0]
                exact = sealed(t, radius, boundary)
                alone.append((abs(single - exact), (radius, t)))
                together.append((abs(in_batch - exact), (radius, t)))
                moves.append((abs(in_batch - single), (radius, t)))
        worst(f"sealed {boundary}, absolute, one time per call", alone)
        worst(f"sealed {boundary}, absolute, one batch from t_D = 0.001", together)
        worst(f"sealed {boundary}, same time alone and in that batch", moves)


if __name__ == "__main__":
    radial()
    infinite_rate()
    infinite_step()
    sealed_annulus()
