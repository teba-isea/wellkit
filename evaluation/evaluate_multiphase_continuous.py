"""Closed-form balances through the installed instantaneous forecast API."""

import sys
from datetime import date, timedelta
from math import inf, isclose, log

from wellkit import WellkitError, __version__, decline as d, dumps, loads, multiphase as mp

JAN, FEB, MAR, APR = (date(2024, month, 1) for month in range(1, 5))
BASIS = mp.GasStandard(14.73, 60)


def close(actual, expected):
    assert isclose(actual, expected, rel_tol=3e-10, abs_tol=0), (actual, expected)


def reject(code, call, *args, **kwargs):
    try:
        call(*args, **kwargs)
    except WellkitError as exc:
        assert exc.code == code, (exc.code, code, str(exc))
    else:
        raise AssertionError(f"expected {code}")


def oil(curve, *, start=FEB, horizon=MAR, gor=None, wor=None, **options):
    return mp.forecast_oil_continuous(
        mp.PrimaryCurve(curve, "STB/day"), start=start, horizon=horizon, gas_basis=BASIS,
        gor=mp.InstantaneousConstant("GOR", 600) if gor is None else gor,
        wor=mp.InstantaneousConstant("WOR", 0.25) if wor is None else wor, **options,
    )


def phase(value, volume, days, cumulative, unit):
    close(value.volume, volume)
    close(value.average_rate, volume / days)
    close(value.cumulative, cumulative)
    assert value.volume_unit == unit


def constant_and_variable_oil():
    curve = d.Arps(FEB, 100, 0.1, 1)
    running = 0
    projected = oil(curve, horizon=APR, availability=0.4)
    assert projected.gas_basis == BASIS
    assert projected.elapsed_days == 60 and projected.causes == ("horizon",)
    for row, a, b in zip(projected.rows, [0, 29], [29, 60], strict=True):
        days = b - a
        volume = 400 * log((10 + b) / (10 + a))
        running += volume
        assert row.days == days and row.month == FEB + timedelta(days=a)
        assert row.condensate is None
        phase(row.oil, volume, days, running, "STB")
        phase(row.gas, volume * 600, days, running * 600, "scf")
        phase(row.water, volume / 4, days, running / 4, "bbl")

    effective = mp.forecast_oil(
        [d.MonthlyVolume(r.month, r.oil.volume) for r in projected.rows],
        gor=mp.ConstantRatio("GOR", 600), wor=mp.ConstantRatio("WOR", 0.25),
        gas_basis=BASIS,
    )
    for continuous, monthly in zip(projected.rows, effective.rows, strict=True):
        close(continuous.gas.volume, monthly.gas.volume)
        close(continuous.water.cumulative, monthly.water.cumulative)

    # q=1000/(10+t), GOR=2(10+t). Their product is 2000 scf/day.
    gor = mp.PowerRatio("GOR", FEB - timedelta(days=10), 10, 20, 0, 1)
    row, = oil(curve, gor=gor, availability=0.4).rows
    close(row.gas.volume, 2000 * 29 * 0.4)
    assert abs(row.gas.volume - row.oil.volume * 49) > 2000


def bounded_gas():
    # In age u, CGR is 20, 50/u, 2u, 20 on the four adjacent pieces.
    curve = mp.PrimaryCurve(d.Arps(FEB, 2_000_000, 0, 0), "scf/day")
    cgr = mp.PowerRatio("CGR", FEB - timedelta(days=1), 5, 10, -1, 1, 5, 20)
    result = mp.forecast_gas_continuous(
        curve, start=FEB, horizon=MAR, cgr=cgr, wgr=mp.InstantaneousConstant("WGR", 0.25),
        gas_basis=BASIS, availability=0.5,
    )
    row, = result.rows
    expected = 20 * 1.5 + 50 * log(2) + (100 - 25) + 20 * 20
    assert row.oil is None and row.days == 29
    phase(row.gas, 29e6, 29, 29e6, "scf")
    phase(row.condensate, expected, 29, expected, "bbl")
    phase(row.water, 7.25, 29, 7.25, "bbl")
    # Lower bound active before the late slope leaves the anchor.
    low = mp.PowerRatio("CGR", FEB - timedelta(days=1), 5, 10, 1, 0, 5, 20)
    result = mp.forecast_gas_continuous(
        curve, start=FEB, horizon=MAR, cgr=low, wgr=mp.InstantaneousConstant("WGR", 0),
        gas_basis=BASIS,
    )
    row, = result.rows
    close(row.condensate.volume, 2 * (5 * 1.5 + (25 - 2.5**2) + 25 * 10))
    phase(row.water, 0, 29, 0, "bbl")


def limits():
    curve = d.Arps(FEB, 100, 0.08, 1)
    result = oil(curve, horizon=APR, availability=0.2, minimum_primary_rate=50)
    assert result.causes == ("rate",)
    close(result.elapsed_days, 12.5)
    row, = result.rows
    volume = 250 * log(2)
    phase(row.oil, volume, 29, volume, "STB")
    phase(row.gas, volume * 600, 29, volume * 600, "scf")
    assert oil(curve, minimum_primary_rate=100).rows == ()
    assert oil(curve, minimum_primary_rate=0).causes == ("horizon",)
    shut = oil(curve, availability=0, minimum_primary_rate=50)
    assert shut.causes == ("rate",)
    close(shut.elapsed_days, 12.5)
    phase(shut.rows[0].oil, 0, 29, 0, "STB")
    boundary_curve = d.Arps(FEB, 100, 1 / 29, 1)
    assert oil(boundary_curve, minimum_primary_rate=50).causes == ("rate", "horizon")

    # Three segments include a downward reset and a later upward reset.
    middle = FEB + timedelta(days=10)
    jump = d.Schedule([d.Segment(FEB, middle, 0, 0, "reset", 100),
                       d.Segment(middle, MAR, 0, 0, "reset", 40),
                       d.Segment(MAR, APR, 0, 0, "reset", 120)])
    result = oil(jump, horizon=APR, minimum_primary_rate=50)
    assert result.causes == ("rate",) and result.elapsed_days == 10
    phase(result.rows[0].oil, 1000, 29, 1000, "STB")
    left = d.Schedule([d.Segment(FEB, MAR, 1 / 29, 1, "reset", 100),
                       d.Segment(MAR, APR, 0, 0, "reset", 120)])
    result = oil(left, horizon=APR, minimum_primary_rate=50)
    assert result.causes == ("rate",) and result.elapsed_days == 29
    assert len(result.rows) == 1


def bounds_and_errors():
    curve = d.Arps(FEB, 1e307, 0, 0)
    row, = oil(curve, availability=1e-306, gor=mp.InstantaneousConstant("GOR", 1e100)).rows
    close(row.oil.volume, 290)
    close(row.gas.volume, 2.9e102)
    reject("numeric_range", oil, curve)
    reject("invalid_availability", oil, curve, availability=True)
    reject("invalid_rate_limit", oil, curve, minimum_primary_rate=inf)
    reject("invalid_month", oil, curve, start=date(2024, 2, 2))
    reject("invalid_interval", oil, curve, horizon=FEB)
    reject("invalid_ratio", oil, curve, gor=mp.ConstantRatio("GOR", 600))
    reject("incompatible_ratio", oil, curve, gor=mp.InstantaneousConstant("CGR", 1))
    reject("ratio_domain", oil, curve, gor=mp.PowerRatio("GOR", FEB, 1, 1, 0, 1))
    reject("invalid_ratio", oil, curve, gor=mp.PowerRatio("GOR", JAN, 1, 2, 0, 1, 3))
    reject("invalid_rate_unit", mp.forecast_oil_continuous, mp.PrimaryCurve(curve, "scf/day"),
           start=FEB, horizon=MAR, gor=mp.InstantaneousConstant("GOR", 1),
           wor=mp.InstantaneousConstant("WOR", 1), gas_basis=BASIS)


def stable_json():
    curve = d.Arps(FEB, 100, 0.1, 1)
    wire = ('{"data":{"anchor":"2024-02-01","b":1,"decline_per_day":0.1,'
            '"q0_bbl_day":100},"type":"decline.Arps","wellkit":"VERSION"}')
    wire = wire.replace("VERSION", __version__)
    assert dumps(curve) == wire and loads(wire) == curve
    reject("unsupported_serialization", dumps, oil(curve))
    assert dumps(curve) == wire


if __name__ == "__main__":
    if not hasattr(mp, "forecast_oil_continuous"):
        sys.exit("5T rejected: installed wellkit.multiphase lacks forecast_oil_continuous")
    for check in (constant_and_variable_oil, bounded_gas, limits, bounds_and_errors, stable_json):
        check()
        print(f"PASS {check.__name__}")
