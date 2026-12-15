"""DCA-008. Signed daily volumes under known sandface pressure steps."""

import json
from hashlib import sha256
from importlib.metadata import version
from itertools import pairwise
from math import fsum, isfinite
from pathlib import Path
from platform import python_version
from runpy import run_path

from wellkit import reservoir

DAYS = 91
DT = 100
MONTHS = ((0, 31), (31, 60), (60, DAYS))  # January through March 2024
SCHEDULES = {
    "constant": [(0, 1.0)],
    "pulse": [(0, 1.0), (12, 0.5), (19, 1.0)],
    "shifted": [(0, 1.0), (22, 0.5), (29, 1.0)],
    "restored": [(0, 1.0), (12, 0.0), (19, 1.0)],
    "shut": [(0, 1.0), (12, None), (19, 1.0)],
}


def unit_volumes():
    """Integrate the singular first interval via storage, never sample q(0)."""
    boundary = run_path(str(Path(__file__).with_name("dca_boundary.py")))
    modes = boundary["spectrum"](100)
    cumulative = [0.0] + [
        boundary["state"](modes, 4999.5, day * DT).cumulative
        for day in range(1, DAYS + 1)
    ]
    first = (
        reservoir.aquifer_response(
            [DT],
            inner_boundary="pressure_step",
            exterior=reservoir.InfiniteAquifer(relative_tolerance=2e-5),
        )
        .samples[0]
        .response_d
    )
    infinite = [first] + [
        DT * reservoir.radial_mean_rate(i * DT, (i + 1) * DT).mean_q_d
        for i in range(1, DAYS)
    ]
    return {"infinite": infinite, "sealed": [b - a for a, b in pairwise(cumulative)]}


def pressures(schedule):
    return [
        value
        for (start, value), (stop, _) in pairwise([*schedule, (DAYS, None)])
        for _ in range(start, stop)
    ]


def transform(values, drawdowns, *, inverse=False):
    """Discrete Duhamel sum or its causal triangular inverse on equal intervals.

    Unknown pressure (including a flux-controlled shut-in) ends the usable prefix.
    """
    if len(values) != len(drawdowns):
        raise ValueError("pressure and volume histories must align")
    result = []
    changes = []
    previous = 0.0
    for i, (v, d) in enumerate(zip(values, drawdowns, strict=True)):
        if d is None or v is None or (inverse and drawdowns[0] == 0):
            result.extend([None] * (len(values) - i))
            break
        if not isfinite(v) or not isfinite(d):
            raise ValueError("nonfinite pressure or volume")
        if i and d != previous:
            changes.append((i, d - previous))
        history = result if inverse else values
        memory = fsum(delta * history[i - j] for j, delta in changes)
        result.append(
            (v - memory) / drawdowns[0] if inverse else v * drawdowns[0] + memory
        )
        previous = d
    return result


def monthly(values):
    if len(values) != DAYS:
        raise ValueError("three complete months required")
    return [fsum(values[a:b]) for a, b in MONTHS]


def crossing(values, infinite):
    """One-based day of first 1% deficit, using the unit infinite response."""
    return next(
        (
            i
            for i, (v, k) in enumerate(zip(values, infinite, strict=True), 1)
            if v is not None and 1 - v / k >= 0.01
        ),
        None,
    )


def max_error(a, b, scale):
    return max(abs(x - y) / s for x, y, s in zip(a, b, scale, strict=True))


def evaluate(unit, infinite, name, daily):
    d = pressures(SCHEDULES[name])
    recovered = transform(daily, d, inverse=True)
    result = {
        "daily": daily,
        "monthly": monthly(daily),
        "recovered": recovered,
        "usable_days": sum(v is not None for v in recovered),
        "raw_day": crossing(daily, infinite),
        "recovered_day": crossing(recovered, infinite),
    }
    if name == "shut":
        return result
    predicted = transform(unit, d)
    averaged = []
    for a, b in MONTHS:
        block = [v for v in d[a:b] if v is not None]
        if len(block) != b - a:
            raise ValueError("incomplete monthly pressure")
        averaged.extend([fsum(block) / len(block)] * len(block))
    coarse = monthly(transform(unit, averaged))
    exact = monthly(predicted)
    result.update(
        exact_monthly=exact,
        direct_error=max_error(daily, predicted, infinite),
        inverse_error=max_error(recovered, unit, infinite),
        monthly_mean_prediction=coarse,
        monthly_aggregation_error=[c - e for c, e in zip(coarse, exact, strict=True)],
    )
    if name == "pulse":
        noisy = [v * (1.005 if i % 2 == 0 else 0.995) for i, v in enumerate(daily)]
        stress = transform(noisy, d, inverse=True)
        masked = d.copy()
        masked[12] = None
        result.update(
            stress_recovered=stress,
            stress_error=max_error(stress, unit, infinite),
            stress_day=crossing(stress, infinite),
            masked_usable_days=sum(
                v is not None for v in transform(daily, masked, inverse=True)
            ),
        )
    return result


def study():
    directory = Path(__file__).parent
    solve = run_path(str(directory / "check_dca_superposition.py"))["solve"]
    units = unit_volumes()
    infinite = units["infinite"]
    runs = {}
    for geometry, radius in (("infinite", 3000), ("sealed", 100)):
        unit = units[geometry]
        cases = {}
        for name, schedule in SCHEDULES.items():
            mesh = {}
            for cells in (128, 256, 512):
                daily = solve(radius, cells, schedule).tolist()
                case = evaluate(unit, infinite, name, daily)
                mesh[str(cells)] = case.get("direct_error")
            cases[name] = dict(case, mesh_errors=mesh)
            if name == "shut":
                if any(case["daily"][12:19]) or case["usable_days"] != 12:
                    raise ArithmeticError(
                        "invalid shut-in or inversion across a missing pressure"
                    )
            elif max(case["direct_error"], case["inverse_error"]) >= 1e-3:
                raise ArithmeticError(f"{geometry} {name}: unresolved daily volume")
        errors = [c["mesh_errors"] for n, c in cases.items() if n != "shut"]
        if max(e["512"] for e in errors) >= max(e["128"] for e in errors):
            raise ArithmeticError("spatial refinement failed")
        runs[geometry] = {
            "fv_radius": radius,
            "reference_day": crossing(unit, infinite),
            "unit": unit,
            "cases": cases,
        }
    files = ("dca_boundary.py", "dca_superposition.py", "check_dca_superposition.py")
    return {
        "protocol": "wellkit-dca-superposition-v1",
        "python": python_version(),
        "versions": {p: version(p) for p in ("wellkit", "numpy", "scipy")},
        "sha256": {p: sha256((directory / p).read_bytes()).hexdigest() for p in files},
        "schedules": SCHEDULES,
        "runs": runs,
    }


if __name__ == "__main__":
    print(json.dumps(study(), indent=2, allow_nan=False))
