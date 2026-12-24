"""Independent numerical check of ``reservoir.HorizontalWell``.

The reference is the exact pseudo-steady solution of a line of uniform inflow in a sealed
box: products of one-dimensional heat kernels, summed over images for short times and over
cosines for long ones, integrated in time. It shares no formula with the library. The
pressure of the well is the mean of the four points of its wall that are farthest along x
and z, at the midpoint of the well. The script measures, through the installed public API:

* J against that solution, on boxes drawn over the whole accepted range, and on the two
  wells that PetroWiki prints;
* the steps of J where Babu and Odeh's Case 1 meets their Case 2, and inside Case 1;
* J and the late decline of the constant-J tank against a well at one pressure along its
  length, cut into segments with free inflow.

Run with the library installed: python evaluation/evaluate_horizontal_well.py
"""
from collections import Counter
from dataclasses import astuple
from math import log, pi, sqrt

import numpy as np
from scipy.optimize import brentq
from scipy.special import erf

from wellkit import WellkitError, reservoir

BOXES = 3000
DRAINED = 800
# The numbers in specs/pvt-horizontal-well.md, with room for the last digits of another machine.
ERROR = (-0.10, 0.10)
CENTRAL_99 = 0.05
STEP = 0.10
JUMP = 0.04
# Beside the worst boxes that a hill climb from random ones found, one per case, and their error.
WORST = {1: ((135., 161., 1., 107., 67.5, 107.5, 0.5, 0.025, 1., 1., 1.), 0.08),
         2: ((200., 267., 1., 100., 100., 133.5, 0.5, 0.03, 1., 1., 1.), -0.09)}
ONE_PRESSURE = (0.60, 1.002)
DECLINE = (0.80, 1.62)  # Of the boxes drawn.
SLOWEST = (0.78, 0.80)  # Of the worst box of case 2, with 20 segments.


def well(a, b, h, length, x, y, z, rw, kx, ky, kz):
    return reservoir.HorizontalWell(
        permeability_x_m2=kx, permeability_y_m2=ky, permeability_z_m2=kz, viscosity_pa_s=1.0,
        box_x_m=a, box_y_m=b, thickness_m=h, well_length_m=length, well_radius_m=rw,
        well_x_m=x, well_y_m=y, well_z_m=z)


def resistance(box):
    """Dimensionless 2 pi sqrt(kx kz) b (mean pressure - well pressure) / (q mu)."""
    j = reservoir.productivity(well(*box)).productivity_m3_per_pa_s
    return 2 * pi * sqrt(box[8] * box[10]) * box[1] / j


def point(source, x, side, k, times):
    """Heat kernel of a point between two sealed ends."""
    out, early = np.empty_like(times), k * times / side ** 2 < 0.08
    image = 2 * side * np.arange(-4, 5)[:, None]
    width = 4 * k * times[early]
    out[early] = (np.exp(-(x - source + image) ** 2 / width)
                  + np.exp(-(x + source + image) ** 2 / width)).sum(0) / np.sqrt(pi * width)
    wave = pi * np.arange(1, 14)[:, None] / side
    out[~early] = (1 + 2 * (np.cos(wave * source) * np.cos(wave * x)
                            * np.exp(-wave ** 2 * k * times[~early])).sum(0)) / side
    return out


def segment(start, stop, y, side, k, times):
    """Mean of that kernel over sources from ``start`` to ``stop``."""
    out, early = np.empty_like(times), k * times / side ** 2 < 0.08
    image = 2 * side * np.arange(-4, 5)[:, None]
    width = np.sqrt(4 * k * times[early])
    out[early] = sum(erf((centre + stop) / width) - erf((centre + start) / width)
                     for centre in (image - y, image + y)).sum(0) / (2 * (stop - start))
    wave = pi * np.arange(1, 14)[:, None] / side
    share = (np.sin(wave * stop) - np.sin(wave * start)) / (wave * (stop - start))
    out[~early] = (1 + 2 * (share * np.cos(wave * y)
                            * np.exp(-wave ** 2 * k * times[~early])).sum(0)) / side
    return out


def influence(box, count, steps):
    """Drawdown at the middle of each of ``count`` well segments per unit inflow of each."""
    a, b, h, length, x, y, z, rw, kx, ky, kz = box
    volume = a * b * h
    logs, step = np.linspace(log(rw ** 2 / (240 * max(kx, kz))),
                             log(4.5 * max(a * a / kx, b * b / ky, h * h / kz)), steps, retstep=True)
    times = np.exp(logs)
    weights = times * step
    weights[[0, -1]] /= 2
    wall = sum(point(x, x + dx, a, kx, times) * point(z, z + dz, h, kz, times)
               for dx, dz in ((rw, 0), (-rw, 0), (0, rw), (0, -rw))) / 4
    edges = np.linspace(y - length / 2, y + length / 2, count + 1)
    middles = (edges[1:] + edges[:-1]) / 2
    # Before the first time nothing has reached the wall: only the -1 is left there.
    return np.array([[((volume * wall * segment(edges[i], edges[i + 1], at, b, ky, times) - 1)
                       * weights).sum() - times[0] for i in range(count)]
                     for at in middles]) / volume, middles


def exact(box, steps=500):
    """Resistance of the line of uniform inflow."""
    drawdown = influence(box, 1, steps)[0][0, 0]
    return 2 * pi * sqrt(box[8] * box[10]) * box[1] * drawdown


def one_pressure(box, count=10):
    """J of a well at one pressure, and its true late decline rate at a fixed pressure."""
    a, b, h, length, x, y, z, _, kx, ky, kz = box
    volume = a * b * h
    matrix, middles = influence(box, count, 260)
    matrix = (matrix + matrix.T) / 2
    i, j, k = np.arange(40)[:, None], np.arange(60), np.arange(4)[None, :]
    across = ((2 - (i == 0)) * np.cos(i * pi * x / a) ** 2
              * (2 - (k == 0)) * np.cos(k * pi * z / h) ** 2)
    rates = (pi ** 2 * (kx * (i / a) ** 2 + kz * (k / h) ** 2))[..., None] + pi ** 2 * ky * (j / b) ** 2
    shape = np.cos(j * pi * middles[:, None] / b)
    mean = shape * np.sinc(j * length / count / (2 * b))
    weight = across[..., None] * (2 - (j == 0))
    ones = np.ones(count)

    def balance(s):
        with np.errstate(all="ignore"):
            extra = weight * s / (rates * (rates - s))
        extra[0, 0, 0] = 0
        full = matrix + (shape * extra.sum((0, 1))) @ mean.T / volume
        return np.linalg.solve(full, ones).sum() - volume * s

    productivity = np.linalg.solve(matrix, ones).sum()
    trial = np.linspace(0, 1.02 * productivity / volume, 240)[1:]
    values = np.array([balance(s) for s in trial])
    for q in np.flatnonzero((values[:-1] > 0) & (values[1:] <= 0)):
        root = brentq(balance, trial[q], trial[q + 1])
        if abs(balance(root)) < 1e-3 * productivity:
            return productivity, root
    raise AssertionError("no decline rate found")


def boxes(seed, count):
    """Boxes the library accepts, drawn evenly in the logarithms of the scaled sizes."""
    draw = np.random.default_rng(seed)
    refused = Counter()

    def spread(low, high):
        return float(np.exp(draw.uniform(log(low), log(high))))

    while count:
        width, along = spread(1.5, 250), spread(1, 500)
        ratio, other = spread(0.01, 1000), spread(0.001, 1000)
        a, kx, ky = width * sqrt(ratio), ratio, ratio * other
        b = along * sqrt(ky)
        length = b * (1.0 if draw.random() < 0.07 else float(draw.uniform(0.2, 1)))
        x = a * float(draw.uniform(0.003, 0.997))
        y = float(draw.uniform(length / 2, b - length / 2))
        z = float(draw.uniform(0, 1)) if draw.random() < 0.8 else spread(1e-3, 0.5)
        box = (a, b, 1.0, length, x, y, z, spread(1e-7, 0.03) * ratio ** 0.25, kx, ky, 1.0)
        try:
            resistance(box)
        except WellkitError as error:
            refused[error.code] += 1
            continue
        count -= 1
        yield box
    print("  refused draws:", dict(refused))


def shown(values):
    return " ".join(f"{v:.3f}" for v in np.percentile(values, (0, 0.5, 5, 50, 95, 99.5, 100)))


def main():
    print("Wells printed by PetroWiki: library, exact resistance, J over a well at one pressure")
    for name, box in (("example 1", (4000., 2000., 100., 1000., 1000., 750., 50., .25, 200., 200., 50.)),
                      ("example 2", (2000., 4000., 200., 1000., 1000., 1500., 50., .25, 100., 100., 20.))):
        ours, reference = resistance(box), exact(box, 1000)
        assert abs(exact(box) / reference - 1) < 1e-5
        level, decline = one_pressure(box)
        j = astuple(reservoir.productivity(well(*box)))[1]
        print(f"  {name}: {ours:.3f} {reference:.3f} ({100 * (ours / reference - 1):+.2f} %), "
              f"{j / level:.3f}, decline ratio {j / (box[0] * box[1] * box[2]) / decline:.3f}")

    print(f"J over the exact J minus 1, {BOXES} boxes: least, 0.5, 5, 50, 95, 99.5 %, most")
    error, whole = [], []
    for box in boxes(1, BOXES):
        value = exact(box) / resistance(box) - 1
        (whole if box[3] == box[1] else error).append(value)
    print("  shorter than the box:", shown(error))
    print("  as long as the box:  ", shown(whole))
    assert ERROR[0] < min(error) and max(error) < ERROR[1], (min(error), max(error))
    assert np.percentile(np.abs(error), 99) < CENTRAL_99
    assert max(map(abs, whole)) < 0.005

    for case, (box, expected) in WORST.items():
        value = exact(box) / resistance(box) - 1
        print(f"  worst box found for case {case}: {value:+.3f}")
        assert ERROR[0] < value < ERROR[1] and value / expected > 1, case

    print("Step of J from Case 1 to Case 2 where a / sqrt(kx) = 0.75 b / sqrt(ky)")
    steps = []
    draw = np.random.default_rng(2)
    while len(steps) < 500:
        width, share = float(np.exp(draw.uniform(log(1.5), log(250)))), float(draw.uniform(0.2, 1))
        x, y = float(draw.uniform(0, 1)), float(draw.uniform(share / 2, 1 - share / 2))
        long = width / 0.75
        sides = [(width, b, 1.0, share * b, x * width, y * b, 0.5, 1e-3, 1.0, 1.0, 1.0)
                 for b in (long * (1 - 1e-9), long * (1 + 1e-9))]
        try:
            one, two = map(resistance, sides)
        except WellkitError:
            continue
        steps.append(one / two - 1)
    print("  ", shown(steps))
    assert max(map(abs, steps)) < STEP

    print("Step of J in Case 1 where 4 y + L = 2 b, a jump of the published F")
    jumps = []
    while len(jumps) < 1000:
        width, share = float(np.exp(draw.uniform(log(1.5), log(250)))), float(draw.uniform(0.2, 1))
        long = width / 0.75 * float(np.exp(draw.uniform(-4, 0)))
        x, y = float(draw.uniform(0, 1)), (2 - share) / 4
        sides = [(width, long, 1.0, share * long, x * width, y * long * (1 + shift), 0.5, 1e-3,
                  1.0, 1.0, 1.0) for shift in (-1e-9, 1e-9)]
        try:
            one, two = map(resistance, sides)
        except WellkitError:
            continue
        jumps.append(one / two - 1)
    print("  ", shown(jumps))
    assert max(map(abs, jumps)) < JUMP

    print(f"Against a well at one pressure, {DRAINED} boxes")
    productivity, decline = {"short": [], "whole": []}, []
    for box in boxes(3, DRAINED):
        j = reservoir.productivity(well(*box)).productivity_m3_per_pa_s
        level, rate = one_pressure(box)
        productivity["whole" if box[3] == box[1] else "short"].append(j / level)
        decline.append(j / (box[0] * box[1] * box[2]) / rate)
    for name, values in productivity.items():
        print(f"  J ratio, {name} well:", shown(values))
        assert ONE_PRESSURE[0] < min(values) and max(values) < ONE_PRESSURE[1], name
    print("  tank decline / true late decline:", shown(decline))
    assert DECLINE[0] < min(decline) and max(decline) < DECLINE[1]
    box, _ = WORST[2]
    j = reservoir.productivity(well(*box)).productivity_m3_per_pa_s
    slowest = j / (box[0] * box[1] * box[2]) / one_pressure(box, 20)[1]
    print(f"  the same, worst box of case 2: {slowest:.3f}")
    assert SLOWEST[0] < slowest < SLOWEST[1]


if __name__ == "__main__":
    main()
