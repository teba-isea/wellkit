"""Frozen synthetic expectations against the installed Wellkit Python API."""

from datetime import date
from json import dumps, loads
from math import isclose
from pathlib import Path

from wellkit import WellkitError, decline


JAN, FEB, MAR = (date(2024, month, 1) for month in (1, 2, 3))


def oil():
    from wellkit import multiphase as mp

    result = mp.forecast_oil(
        [decline.MonthlyVolume(MAR, 0), decline.MonthlyVolume(JAN, 310),
         decline.MonthlyVolume(FEB, 290)],
        gor=mp.MonthlyRatios("GOR", [mp.MonthlyRatio(FEB, 900),
                                    mp.MonthlyRatio(MAR, 1200),
                                    mp.MonthlyRatio(JAN, 600)]),
        wor=mp.ConstantRatio("WOR", 0.5),
        gas_basis=mp.GasStandard(14.73, 60),
    )
    return [[row.month.isoformat(), row.days, metrics(row.oil), metrics(row.gas),
             metrics(row.water), row.condensate] for row in result.rows]


def gas():
    from wellkit import multiphase as mp

    result = mp.forecast_gas(
        [mp.GasMonthlyVolume(JAN, 31_000_000), mp.GasMonthlyVolume(FEB, 58_000_000)],
        cgr=mp.ConstantRatio("CGR", 4),
        wgr=mp.MonthlyRatios("WGR", [mp.MonthlyRatio(JAN, 1.5), mp.MonthlyRatio(FEB, 0)]),
        gas_basis=mp.GasStandard(14.73, 60),
    )
    return [[row.month.isoformat(), row.days, metrics(row.gas), metrics(row.condensate),
             metrics(row.water), row.oil] for row in result.rows]


def wrong_phase():
    from wellkit import multiphase as mp

    try:
        mp.forecast_gas(
            [decline.MonthlyVolume(FEB, 58_000_000)],
            cgr=mp.ConstantRatio("CGR", 4), wgr=mp.ConstantRatio("WGR", 1),
            gas_basis=mp.GasStandard(14.73, 60),
        )
    except WellkitError as exc:
        return exc.code


def metrics(phase):
    return [phase.volume, phase.average_rate, phase.cumulative, phase.volume_unit]


def matches(observed, expected):
    if isinstance(expected, list):
        return (
            isinstance(observed, list) and len(observed) == len(expected)
            and all(matches(a, b) for a, b in zip(observed, expected, strict=True))
        )
    if isinstance(expected, (int, float)) and expected != 0:
        return isclose(observed, expected, rel_tol=1e-12)
    return observed == expected


def check(name, expected, measure):
    try:
        observed = measure()
        passed = matches(observed, expected)
        dumps(observed, allow_nan=False)
    except Exception as exc:  # Report a failed case even if a candidate raises.
        return dict(id=name, expected=expected, error=type(exc).__name__, passed=False)
    return dict(id=name, expected=expected, observed=observed, passed=passed)


def water_cut_case(case):
    from wellkit import multiphase as mp

    try:
        return mp.water_cut(oil_bbl=case["oil_bbl"], water_bbl=case["water_bbl"])
    except WellkitError as exc:
        return exc.code


def checks():
    # Oil is 10 STB/day for 31 and 29 days. Gas increases from 6,000 to
    # 9,000 scf/day as GOR changes. March is shut in and adds no volume.
    yield check("oil_primary", [
        ["2024-01-01", 31, [310, 10, 310, "STB"], [186_000, 6000, 186_000, "scf"],
         [155, 5, 155, "bbl"], None],
        ["2024-02-01", 29, [290, 10, 600, "STB"], [261_000, 9000, 447_000, "scf"],
         [145, 5, 300, "bbl"], None],
        ["2024-03-01", 31, [0, 0, 600, "STB"], [0, 0, 447_000, "scf"],
         [0, 0, 300, "bbl"], None],
    ], oil)
    # 31 and 58 MMscf produce 124 and 232 bbl of condensate at 4 bbl/MMscf.
    yield check("gas_primary", [
        ["2024-01-01", 31, [31_000_000, 1_000_000, 31_000_000, "scf"],
         [124, 4, 124, "bbl"], [46.5, 1.5, 46.5, "bbl"], None],
        ["2024-02-01", 29, [58_000_000, 2_000_000, 89_000_000, "scf"],
         [232, 8, 356, "bbl"], [0, 0, 46.5, "bbl"], None],
    ], gas)
    yield check("liquid_record_rejected_as_gas", "invalid_primary", wrong_phase)

    cases = loads(
        (Path(__file__).resolve().parents[1] / "specs/cases/monthly-ratio-window.json").read_text()
    )
    for index, case in enumerate(cases["water_cut"]):
        yield check(f"water_cut_{index}", case["fraction"], lambda: water_cut_case(case))
    for index, case in enumerate(cases["water_cut_rejections"]):
        yield check(f"water_cut_rejection_{index}", case["code"], lambda: water_cut_case(case))


if __name__ == "__main__":
    results = list(checks())
    passed = all(result["passed"] for result in results)
    print(dumps(dict(protocol="wellkit-multiphase-monthly-v1", passed=passed, checks=results),
                allow_nan=False))
    raise SystemExit(0 if passed else 1)
