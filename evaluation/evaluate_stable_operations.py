"""Independent hand-worked cases through the installed public API and JSON."""

import json
import warnings
from datetime import date
from math import isclose

from wellkit import ExperimentalWarning

warnings.filterwarnings("error", category=ExperimentalWarning)

from wellkit import (
    call, decline, dumps, from_dict, loads, multiphase, production_clock, ratio_fit, reservoir,
    series, to_dict,
)


def check_route(operation, result, request):
    reply = json.loads(json.dumps(call(operation, request), allow_nan=False))
    assert reply["ok"], reply
    assert reply["operation"] == {"id": operation, "contract": 1}
    assert from_dict(reply["result"]) == loads(dumps(result)) == result


def check_phases():
    month = date(2024, 2, 1)
    basis = multiphase.GasStandard(14.73, 60)
    oil = decline.MonthlyVolume(month, 290)
    gor, wor = multiphase.ConstantRatio("GOR", 600), multiphase.ConstantRatio("WOR", 0.5)

    # 145 bbl water / (290 STB oil + 145 bbl water) = 1/3.
    cut = multiphase.water_cut(oil_bbl=290, water_bbl=145)
    assert cut == 1 / 3
    assert multiphase.water_cut(oil_bbl=0, water_bbl=0) is None
    check_route("multiphase.water_cut", cut, {"oil_bbl": 290, "water_bbl": 145})

    # 290 STB × 600 scf/STB = 174,000 scf. Over 29 days that is 6,000 scf/day.
    # 290 STB × 0.5 bbl/STB = 145 bbl or 5 bbl/day.
    forecast = multiphase.forecast_oil([oil], gor=gor, wor=wor, gas_basis=basis)
    row, = forecast.rows
    assert (row.gas.volume, row.gas.average_rate, row.gas.cumulative) == (174_000, 6_000, 174_000)
    assert (row.water.volume, row.water.average_rate) == (145, 5)
    check_route("multiphase.forecast_oil", forecast, {
        "primary": [to_dict(oil)], "gor": to_dict(gor), "wor": to_dict(wor), "gas_basis": to_dict(basis),
    })

    # 58,000,000 scf = 58 MMscf. Multiply by 4 and 1 bbl/MMscf for 232 and
    # 58 bbl, respectively. Over 29 days those are 8 and 2 bbl/day.
    gas = multiphase.GasMonthlyVolume(month, 58_000_000)
    cgr, wgr = multiphase.ConstantRatio("CGR", 4), multiphase.ConstantRatio("WGR", 1)
    forecast = multiphase.forecast_gas([gas], cgr=cgr, wgr=wgr, gas_basis=basis)
    row, = forecast.rows
    assert (row.condensate.volume, row.condensate.average_rate) == (232, 8)
    assert (row.water.volume, row.water.average_rate) == (58, 2)
    check_route("multiphase.forecast_gas", forecast, {
        "primary": [to_dict(gas)], "cgr": to_dict(cgr), "wgr": to_dict(wgr), "gas_basis": to_dict(basis),
    })

    # 232 bbl / 58 MMscf = 4 bbl/MMscf. February is 29 days, so the calendar
    # midpoint is 14.5 days and the cumulative midpoint is 10 + 58/2 = 39 MMscf.
    condensate = decline.MonthlyVolume(month, 232)
    history = ratio_fit.derive_monthly_ratios(
        "CGR", [gas], [condensate], gas_basis=basis, prior_primary_volume=10_000_000,
    )
    observation, = history.observations
    assert (observation.value, observation.time_days, observation.cumulative_primary) == (4, 14.5, 39_000_000)
    assert history.closing_primary_volume == 68_000_000
    check_route("ratio_fit.derive_monthly_ratios", history, {
        "kind": "CGR", "primary": [to_dict(gas)], "associated": [to_dict(condensate)],
        "gas_basis": to_dict(basis), "prior_primary_volume": 10_000_000,
    })


def check_times():
    # January 21 to February 1 is 11 days. 220 bbl / 11 days = 20 bbl/day.
    # 220 bbl / 5.5 active days = 40 bbl/day, 5.5/11 = 0.5 availability.
    start, cutoff = date(2024, 1, 21), date(2024, 2, 1)
    period = series.Period(start, cutoff)
    report = production_clock.IntervalReport(start, cutoff, cutoff, 220, 5.5)
    history = production_clock.prepare_interval_history([report], periods=[period], start=start, cutoff=cutoff)
    row, = history
    assert (row.calendar_rate, row.active_rate, row.availability) == (20, 40, 0.5)
    assert (row.calendar_age_days, row.productive_age_days) == (5.5, 2.75)
    check_route("production_clock.prepare_interval_history", history, {
        "reports": [to_dict(report)], "periods": [to_dict(period)],
        "start": start.isoformat(), "cutoff": cutoff.isoformat(),
    })

    # Three points from 1 to 16 days have two log intervals with ratio √(16/1) = 4.
    grid = series.log_time_grid(1, 16, count=3)
    assert grid == (1, 4, 16)
    check_route("series.log_time_grid", grid, {"start": 1, "stop": 16, "count": 3})


def check_rectangle():
    # Ahmed and McKinney, Table 1.4, p. 1/34. These are shape factors, not J.
    for aspect, shape_factor in ((1, 30.8828), (2, 21.8369), (4, 5.3790)):
        well = reservoir.VerticalRectangle(
            permeability_m2=1e-12, thickness_m=10, viscosity_pa_s=0.001, well_radius_m=0.1,
            side_x_m=1000, side_y_m=1000 * aspect, skin=1,
        )
        result = reservoir.productivity(well)
        assert isclose(result.terms["dietz_shape_factor"], shape_factor, rel_tol=0.00017)
        if aspect == 1:
            # F = ½ ln[4 × 10⁶ m²/(1.781072418 × 30.8828 × 0.01 m²)] = 7.899780.
            # J = 2π × 10⁻¹² m² × 10 m / [0.001 Pa·s × (7.899780 + 1)]
            #   = 7.05993327 × 10⁻⁹ m³/(Pa·s). Tolerance allows the tabulated C_A difference.
            assert isclose(result.productivity_m3_per_pa_s, 7.05993327e-9, rel_tol=1e-5)
        check_route("reservoir.productivity", result, {"well": to_dict(well)})


if __name__ == "__main__":
    check_phases()
    check_times()
    check_rectangle()
