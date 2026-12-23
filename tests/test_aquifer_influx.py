"""Water influx of an infinite aquifer through the installed public API."""
import json
from dataclasses import replace
from math import isclose, sqrt
from pathlib import Path

import pytest

from wellkit import WellkitError, reservoir

DATA = json.loads((Path(__file__).resolve().parents[1] / "specs" / "cases"
                   / "pvt-aquifer-influx.json").read_text(encoding="utf-8"))
UNITS, MOSUL = DATA["units"], DATA["mosul_8a"]
# One second is one unit of t_D, and the influx constant is pi*1e-9 m3/Pa.
UNIT = reservoir.InfiniteRadialAquifer(
    permeability_m2=5e-10, porosity=0.5, viscosity_pa_s=1, total_compressibility_per_pa=1e-9,
    thickness_m=1, inner_radius_m=1, circle_fraction=1)
UNIT_CONSTANT = 3.141592653589793e-9
INITIAL = 2e7


def influx(times, pressures, aquifer=UNIT, initial=INITIAL):
    result = reservoir.aquifer_influx(times, pressures, initial_pressure_pa=initial,
                                      aquifer=aquifer)
    return [sample.cumulative_influx_m3 for sample in result.samples]


def mosul():
    aquifer = reservoir.InfiniteRadialAquifer(
        permeability_m2=MOSUL["permeability_md"] * UNITS["md_m2"], porosity=MOSUL["porosity"],
        viscosity_pa_s=MOSUL["viscosity_cp"] * UNITS["cp_pa_s"],
        total_compressibility_per_pa=MOSUL["total_compressibility_per_psi"] / UNITS["psi_pa"],
        thickness_m=MOSUL["thickness_ft"] * UNITS["ft_m"],
        inner_radius_m=MOSUL["radius_ft"] * UNITS["ft_m"],
        circle_fraction=MOSUL["circle_fraction"])
    pressures = [p * UNITS["psi_pa"] for p in MOSUL["boundary_pressures_psi"]]
    return reservoir.aquifer_influx([t * UNITS["day_s"] for t in MOSUL["times_days"]], pressures,
                                    initial_pressure_pa=pressures[0], aquifer=aquifer)


def test_mosul_tutorial_8a():
    result = mosul()
    constant = result.influx_constant_m3_per_pa * UNITS["psi_pa"] / UNITS["bbl_m3"]
    # 1.119 in the tutorial is 2*pi over 5.6146 ft3/bbl; it rounds the constant to 22.4.
    assert isclose(constant, 1.119 * 0.2 * 1e-6 * 2000 ** 2 * 25, rel_tol=1e-4)
    assert round(constant, 1) == MOSUL["printed_influx_constant_bbl_per_psi"]
    assert isclose(result.samples[-1].time_d, MOSUL["printed_time_d_per_day"] * 730, rel_tol=1e-5)
    volumes = [s.cumulative_influx_m3 / UNITS["bbl_m3"] for s in result.samples]
    assert volumes[0] == 0
    for volume, inverted, printed in zip(volumes[1:], MOSUL["inversion_influx_bbl"],
                                         MOSUL["printed_influx_bbl"], strict=True):
        assert isclose(volume, inverted, rel_tol=4e-5)
        assert -0.0037 < volume / printed - 1 < -0.0030


def test_mosul_difference_is_its_table_and_its_rounded_constant():
    # The printed drops and W_eD readings give the printed totals.
    drops, readings = MOSUL["printed_pressure_drops_psi"], MOSUL["printed_response_d"]
    for n, printed in enumerate(MOSUL["printed_influx_bbl"], start=1):
        total = 22.4 * sum(drops[j] * readings[n - 1 - j] for j in range(n))
        assert isclose(total, printed, rel_tol=1.2e-4)
    # The readings, and the table rows between which it interpolates, are high.
    for reading, inverted in zip(readings, MOSUL["inversion_response_d"], strict=True):
        assert 0.0024 < reading / inverted - 1 < 0.0031
    for (time, printed), (_, inverted) in zip(MOSUL["printed_table_rows"],
                                              MOSUL["inversion_table_rows"], strict=True):
        assert isclose(printed / inverted - 1, 0.0027, abs_tol=5e-5), time


@pytest.mark.parametrize(("time_d", "expected"), DATA["unit_step"])
def test_constant_pressure_is_one_step_response(time_d, expected):
    drop = 1e6
    volume = influx([0, time_d], [INITIAL - drop] * 2)[1]
    assert isclose(volume, UNIT_CONSTANT * drop * expected, rel_tol=4e-5)


def test_constant_pressure_matches_aquifer_response():
    times = [0, 0.03, 0.2, 4, 50, 3000]
    response = reservoir.aquifer_response(times, inner_boundary="pressure_step",
                                          exterior=reservoir.InfiniteAquifer())
    for volume, sample in zip(influx(times, [INITIAL - 1e6] * 6), response.samples, strict=True):
        assert isclose(volume, UNIT_CONSTANT * 1e6 * sample.response_d, rel_tol=4e-5)


def test_splitting_a_constant_pressure_changes_nothing():
    whole = influx([0, 7, 100], [1.9e7] * 3)
    times = sorted({0.0, 7.0, 100.0, *(0.37 * i for i in range(1, 200))})
    split = dict(zip(times, influx(times, [1.9e7] * len(times)), strict=True))
    assert [split[t] for t in (0, 7, 100)] == whole


def test_later_times_do_not_change_earlier_influx():
    times, pressures = [0, 0.01, 1, 30, 900], [2e7, 1.99e7, 1.95e7, 1.97e7, 1.9e7]
    assert influx(times[:4], pressures[:4]) == influx(times, pressures)[:4]


@pytest.mark.parametrize(("time_d", "expected"), DATA["steady_decline"]["rows"])
def test_steady_decline_approaches_the_exact_integral(time_d, expected):
    # The drawdown grows to 1e6 Pa, so the exact influx is U*1e6/t_D times the integral of W_D.
    exact, errors = UNIT_CONSTANT * 1e6 / time_d * expected, []
    for count in (1, 4, 16, 64):
        times = [time_d * i / count for i in range(count + 1)]
        volume = influx(times, [INITIAL - 1e6 * i / count for i in range(count + 1)])[-1]
        errors.append(volume / exact - 1)
    assert -0.25 < errors[0] < -0.05
    assert errors[0] < errors[1] < errors[2] < errors[3] < 0
    assert errors[3] > -0.0006


def test_recovery_returns_water_and_superposes():
    # A 1e6 Pa drop held from 0, then the initial pressure restored from t_D = 10 to 20.
    # Interval means: 1.9e7 to t_D = 10, 1.95e7 to 11, 2e7 after it.
    times = [0, 10, 11, 200]
    volumes = influx(times, [1.9e7, 1.9e7, 2e7, 2e7])
    w = {s.time_d: s.response_d for s in reservoir.aquifer_response(
        [189, 190, 200], inner_boundary="pressure_step",
        exterior=reservoir.InfiniteAquifer()).samples}
    parts = (1e6 * w[200], -5e5 * w[190], -5e5 * w[189])
    assert abs(volumes[3] - UNIT_CONSTANT * sum(parts)) < 8e-5 * UNIT_CONSTANT * sum(map(abs, parts))
    assert 0 < volumes[3] < volumes[2]
    # A boundary above the initial pressure pushes water into the aquifer.
    assert influx([0, 5], [2.1e7] * 2)[1] == -influx([0, 5], [1.9e7] * 2)[1]


def test_influx_scales_with_the_open_area():
    whole = influx([0, 40], [2e7, 1.9e7])[1]
    half = influx([0, 40], [2e7, 1.9e7], replace(UNIT, circle_fraction=0.5))[1]
    thick = influx([0, 40], [2e7, 1.9e7], replace(UNIT, thickness_m=3))[1]
    assert isclose(half, whole / 2, rel_tol=1e-12) and isclose(thick, 3 * whole, rel_tol=1e-12)


def test_early_influx_is_linear_flow():
    volume = influx([0, 1e-8], [1.9e7] * 2)[1]
    assert isclose(volume, UNIT_CONSTANT * 1e6 * 2 * sqrt(1e-8 / 3.141592653589793), rel_tol=1e-4)


def test_only_the_start():
    assert influx([0], [1.9e7]) == [0]


@pytest.mark.parametrize(("changes", "code", "field", "details"), [
    ({"aquifer": reservoir.SealedAquifer(radius_ratio=2)}, "unsupported_aquifer", "aquifer",
     ("SealedAquifer", "reservoir.forecast")),
    ({"aquifer": reservoir.InfiniteAquifer()}, "unsupported_aquifer", "aquifer",
     ("InfiniteRadialAquifer", "InfiniteAquifer")),
    ({"times_s": []}, "invalid_time", "times_s", ("start at 0 s", "no times")),
    ({"times_s": 5}, "invalid_time", "times_s", ("sequence",)),
    ({"times_s": [1, 2, 3]}, "invalid_time", "times_s", ("start at 0 s", "1.0 s")),
    ({"times_s": [0, 2, 2]}, "invalid_time", "times_s[2]", ("above times_s[1] = 2.0 s",)),
    ({"times_s": [0, True, 2]}, "invalid_time", "times_s[1]", ("a bool",)),
    ({"boundary_pressures_pa": [2e7, 1.9e7]}, "invalid_pressure", "boundary_pressures_pa",
     ("2 pressures for 3 times",)),
    ({"boundary_pressures_pa": [2e7, -1, 1e7]}, "invalid_pressure", "boundary_pressures_pa[1]",
     (">= 0 in Pa", "-1.0")),
    ({"boundary_pressures_pa": [2e7, float("nan"), 1e7]}, "invalid_pressure",
     "boundary_pressures_pa[1]", ("finite",)),
    ({"initial_pressure_pa": None}, "invalid_pressure", "initial_pressure_pa", ("NoneType",)),
    ({"times_s": [0, 1, 1 + 1e-9]}, "invalid_domain", "times_s[2]", ("at least 1e-8",)),
    ({"times_s": [0, 1, 1.1e6]}, "invalid_domain", "times_s[2]", ("1.1e+06", "at most 1e6")),
    ({"initial_pressure_pa": 2e8}, "invalid_domain", "boundary_pressures_pa[0]", ("at most 0.1",)),
    ({"aquifer": replace(UNIT, permeability_m2=1e-300, inner_radius_m=1e10)}, "model_range",
     "aquifer", ("time_scale_s",)),
])
def test_rejections_name_the_input(changes, code, field, details):
    arguments = {"times_s": [0, 1, 2], "boundary_pressures_pa": [2e7, 1.9e7, 1.8e7],
                 "initial_pressure_pa": INITIAL, "aquifer": UNIT} | changes
    with pytest.raises(WellkitError) as caught:
        reservoir.aquifer_influx(**arguments)
    assert (caught.value.code, caught.value.field) == (code, field)
    assert all(detail in str(caught.value) for detail in details), str(caught.value)


@pytest.mark.parametrize(("name", "value"), [
    ("permeability_m2", 0), ("porosity", 1.01), ("viscosity_pa_s", -1), ("thickness_m", None),
    ("total_compressibility_per_pa", float("inf")), ("inner_radius_m", "5"),
    ("circle_fraction", 360)])
def test_aquifer_rejects_a_property_out_of_range(name, value):
    with pytest.raises(WellkitError) as caught:
        replace(UNIT, **{name: value})
    assert (caught.value.code, caught.value.field) == ("invalid_aquifer", name)
