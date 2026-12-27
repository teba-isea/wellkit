"""Independent values of the closed-circle Fetkovich curves, and the installed error against them.

mpmath only, with its own transform (unscaled Bessel functions of van Everdingen and Hurst's
Eqs. VI-17 form) and its own Laplace inversion. Run:

    uv run --with mpmath python evaluation/evaluate_fetkovich_type_curves.py [--write]

``--write`` rewrites specs/cases/fetkovich-type-curves.json, which the tests read.
"""
import json
import sys
import time
from pathlib import Path

import mpmath as mp

from wellkit.decline import FetkovichStem

CASES = Path(__file__).resolve().parent.parent / "specs" / "cases" / "fetkovich-type-curves.json"
RATIOS = (2, 10, 100, 1000, 100000)
TIMES = ("0.001", "0.01", "0.1", "0.5", "2")


def rate_transform(s, ratio):
    z = mp.sqrt(s)
    far = ratio * z
    above = mp.besseli(1, far) * mp.besselk(1, z) - mp.besselk(1, far) * mp.besseli(1, z)
    below = mp.besseli(1, far) * mp.besselk(0, z) + mp.besselk(1, far) * mp.besseli(0, z)
    return above / (z * below)


def values(ratio, t_dd, digits, degree):
    with mp.workdps(digits):
        area = mp.mpf(ratio**2 - 1) / 2
        size = mp.log(ratio) - mp.mpf(1) / 2
        t_d = mp.mpf(t_dd) * area * size
        rate = mp.invertlaplace(lambda s: rate_transform(s, ratio), t_d, method="talbot",
                                degree=degree)
        total = mp.invertlaplace(lambda s: rate_transform(s, ratio) / s, t_d, method="talbot",
                                 degree=degree)
        return float(rate * size), float(total / area)


def main(write):
    rows, refinement, installed = [], 0.0, 0.0
    for ratio in RATIOS:
        for t_dd in TIMES:
            digits, degree = 40, 32
            start = time.time()
            rate, total = values(ratio, t_dd, digits, degree)
            finer = values(ratio, t_dd, digits + 10, degree + 10)
            refinement = max(refinement, abs(finer[0] / rate - 1), abs(finer[1] / total - 1))
            stem = FetkovichStem(ratio)
            installed = max(installed, abs(stem.rate_dd(float(t_dd)) / rate - 1),
                            abs(stem.cumulative_dd(float(t_dd)) / total - 1))
            print(ratio, t_dd, f"{time.time() - start:.1f} s", flush=True)
            rows.append({"re_over_rw": ratio, "t_dd": float(t_dd), "q_dd": rate, "cumulative_dd": total})
    print(f"{len(rows)} points; oracle refinement {refinement:.1e}; installed error {installed:.1e}")
    if write:
        CASES.write_text(json.dumps({"origin": "mpmath Talbot inversion, synthetic",
                                     "points": rows}, indent=1) + "\n")


if __name__ == "__main__":
    main("--write" in sys.argv[1:])
