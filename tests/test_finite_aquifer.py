"""wellkit.finite_aquifer against published examples, closed forms and independent solutions."""
import json
from math import exp, log, pi
from pathlib import Path

import pytest

from wellkit import WellkitError, reservoir
from wellkit import finite_aquifer as fa

CASES = json.loads((Path(__file__).parents[1] / "specs/cases/finite-aquifer.json").read_text())

FT, PSI, BBL, MD, CP, DAY = 0.3048, 6894.757293168, 0.158987294928, 9.869232667160e-16, 1e-3, 86400.0

# A synthetic aquifer whose dimensionless time equals the time in seconds.
UNIT = dict(permeability_m2=1e-6, porosity=0.2, viscosity_pa_s=5e-3,
            total_compressibility_per_pa=1e-9, thickness_m=10.0, inner_radius_m=1000.0,
            outer_radius_m=5000.0, circle_fraction=1.0)
B = 2 * pi * 0.2 * 1e-9 * 10.0 * 1000.0 ** 2
CAPACITY = B * (5 ** 2 - 1) / 2
BOTH = (fa.fetkovich_influx, fa.carter_tracy_influx)


def unit(**changes) -> fa.FiniteRadialAquifer:
    return fa.FiniteRadialAquifer(**{**UNIT, **changes})


def field(case: dict, *, outer_ft: float, fraction: float) -> fa.FiniteRadialAquifer:
    return fa.FiniteRadialAquifer(
        permeability_m2=case["permeability_md"] * MD, porosity=case["porosity"],
        viscosity_pa_s=case["viscosity_cp"] * CP,
        total_compressibility_per_pa=case["total_compressibility_per_psi"] / PSI,
        thickness_m=case["thickness_ft"] * FT, inner_radius_m=case["inner_radius_ft"] * FT,
        outer_radius_m=outer_ft * FT, circle_fraction=fraction)


def run(method, case, days, pressures, aquifer):
    result = method(tuple(d * DAY for d in days), tuple(p * PSI for p in pressures),
                    initial_pressure_pa=case["initial_pressure_psi"] * PSI, aquifer=aquifer)
    return [s.cumulative_influx_m3 / BBL for s in result.samples]


def test_fetkovich_published_example():
    case = CASES["fetkovich_example"]
    aquifer = field(case, outer_ft=case["outer_radius_ft"], fraction=case["angle_deg"] / 360)
    got = run(fa.fetkovich_influx, case, case["times_day"], case["boundary_pressures_psi"], aquifer)
    # The book rounds J to 116.5 and the exponential to 0.4229.
    assert got == pytest.approx([1e6 * v for v in case["printed_cumulative_mmbbl"]], rel=1e-3)


def carter_tracy_book(case):
    # The book's B = 20.4 is not what its own data give (22.4); the open fraction reproduces it.
    full = 1.119 * case["porosity"] * case["total_compressibility_per_psi"] \
        * case["inner_radius_ft"] ** 2 * case["thickness_ft"]
    # Its p_D is that of an infinite aquifer: r_o/r_i = 100 is not felt by t_D = 722.
    return field(case, outer_ft=100 * case["inner_radius_ft"],
                 fraction=case["printed_b_bbl_psi"] / full)


def test_carter_tracy_published_six_month_steps():
    case = CASES["carter_tracy_example"]
    got = run(fa.carter_tracy_influx, case, case["times_day"], case["boundary_pressures_psi"],
              carter_tracy_book(case))
    printed = case["printed_cumulative_bbl"]
    assert got[1] == pytest.approx(printed[1], rel=5e-3)
    # From the second step the book carries a slip of 2,000 bbl; redo its recursion without it.
    t_d, drops = (180.5, 361.0, 541.5, 722.0), (10, 28, 56, 92)
    total, previous, expected = 0.0, 0.0, [0.0]
    for t, drop in zip(t_d, drops):
        p, slope = 0.5 * (log(t) + 0.80907), 0.5 / t
        total += (t - previous) * (20.4 * drop - total * slope) / (p - previous * slope)
        previous = t
        expected.append(total)
    assert expected[2] == pytest.approx(44546, abs=20)
    assert got == pytest.approx(expected, rel=5e-3)


def test_carter_tracy_published_monthly_steps():
    case = CASES["carter_tracy_example"]
    got = run(fa.carter_tracy_influx, case, case["monthly_times_day"],
              case["monthly_boundary_pressures_psi"], carter_tracy_book(case))
    for month, printed in case["monthly_printed_bbl"].items():
        assert got[int(month)] == pytest.approx(printed, rel=5e-3), month


def test_pressure_response_against_mpmath():
    for case in CASES["responses"]:
        aquifer = unit(outer_radius_m=1000.0 * case["radius_ratio"])
        time = float(case["time_d"])
        sample = fa.carter_tracy_influx((0.0, time), (1e7, 9e6), initial_pressure_pa=1e7,
                                        aquifer=aquifer).samples[1]
        assert sample.time_d == pytest.approx(time, rel=1e-12)
        assert sample.pressure_response_d == pytest.approx(float(case["pressure_d"]), rel=1e-8)
        assert sample.pressure_slope_d == pytest.approx(float(case["slope_d"]), rel=1e-7)
        # One step from rest is W = B drop t_D / p_D.
        assert sample.cumulative_influx_m3 == pytest.approx(
            B * 1e6 * time / float(case["pressure_d"]), rel=1e-8)


def test_pressure_response_against_the_finite_volume_solution():
    times = (0.02, 0.5, 4.0, 60.0)
    other = reservoir.aquifer_response(times, inner_boundary="constant_rate",
                                       exterior=reservoir.SealedAquifer(radius_ratio=3.0))
    ours = fa.carter_tracy_influx((0.0, *times), (1e7,) * 5, initial_pressure_pa=1e7,
                                  aquifer=unit(outer_radius_m=3000.0))
    assert [s.pressure_response_d for s in ours.samples[1:]] == pytest.approx(
        [s.response_d for s in other.samples], rel=1e-4, abs=1e-4)


def test_pressure_response_late_closed_form():
    ratio, time = 4.0, 400.0
    late = (2 * time / (ratio ** 2 - 1) + ratio ** 4 * log(ratio) / (ratio ** 2 - 1) ** 2
            - (3 * ratio ** 2 - 1) / (4 * (ratio ** 2 - 1)))
    sample = fa.carter_tracy_influx((0.0, time), (1e7, 9e6), initial_pressure_pa=1e7,
                                    aquifer=unit(outer_radius_m=4000.0)).samples[1]
    assert sample.pressure_response_d == pytest.approx(late, rel=1e-9)


def test_fetkovich_constant_drop_closed_form():
    result = fa.fetkovich_influx((0.0, 3.0, 40.0, 500.0), (9e6,) * 4, initial_pressure_pa=1e7,
                                 aquifer=unit())
    index = B / (log(5.0) - 0.75)  # m3/s/Pa, since t_D is the time in seconds
    assert result.capacity_m3_per_pa == pytest.approx(CAPACITY, rel=1e-12)
    assert result.productivity_index_m3_s_pa == pytest.approx(index, rel=1e-12)
    assert result.time_constant_s == pytest.approx(CAPACITY / index, rel=1e-12)
    for sample in result.samples:
        expected = CAPACITY * 1e6 * (1 - exp(-index * sample.time_s / CAPACITY))
        assert sample.cumulative_influx_m3 == pytest.approx(expected, rel=1e-12)
        assert sample.average_aquifer_pressure_pa == pytest.approx(
            1e7 - expected / CAPACITY, rel=1e-12)
        assert sample.time_over_outer_time == pytest.approx(sample.time_s / 25, rel=1e-12)


@pytest.mark.parametrize("method", BOTH)
def test_a_held_drop_fills_to_the_expansion_and_never_beyond(method):
    times = tuple(float(25 * n) for n in range(41))
    values = [s.cumulative_influx_m3 for s in method(
        times, (9e6,) * 41, initial_pressure_pa=1e7, aquifer=unit()).samples]
    # Carter-Tracy reaches the expansion to the accuracy of its inversion.
    assert all(a <= b * (1 + 1e-9) and b <= CAPACITY * 1e6 * (1 + 1e-9)
               for a, b in zip(values, values[1:]))
    assert values[-1] == pytest.approx(CAPACITY * 1e6, rel=1e-6)


# The errors of each method after 1, 2, 4, 6, 8 and 10 intervals of 25 s, percent, rounded up.
# The first interval of a changing pressure is poor in both, as the spec says.
@pytest.mark.parametrize("method, allowed", [
    (fa.fetkovich_influx, (24, 9, 4, 3, 2, 2)), (fa.carter_tracy_influx, (15, 3, 0.2, 0.1, 0.1, 0.1)),
])
def test_a_steady_decline_against_the_exact_influx(method, allowed):
    end = CASES["ramp"]["end_time_d"]
    times = tuple(float(25 * n) for n in range(11))
    result = method(times, tuple(1e7 - 1e6 * t / end for t in times), initial_pressure_pa=1e7,
                    aquifer=unit())
    by_time = {s.time_s: s.cumulative_influx_m3 for s in result.samples}
    for row, percent in zip(CASES["ramp"]["samples"], allowed, strict=True):
        exact = B * 1e6 * float(row["influx_over_b_drop"])
        assert by_time[row["time_d"]] == pytest.approx(exact, rel=percent / 100), row["time_d"]


@pytest.mark.parametrize("method", BOTH)
def test_water_returns_when_the_pressure_recovers(method):
    result = method((0.0, 100.0, 1000.0), (1e7, 9e6, 1.1e7), initial_pressure_pa=1e7,
                    aquifer=unit())
    assert result.samples[0].cumulative_influx_m3 == 0.0
    assert result.samples[1].cumulative_influx_m3 > 0
    assert result.samples[2].cumulative_influx_m3 < result.samples[1].cumulative_influx_m3


def refusal(code, field_name, method=fa.fetkovich_influx, times=(0.0, 10.0),
            pressures=(1e7, 9e6), initial=1e7, aquifer=None):
    with pytest.raises(WellkitError) as caught:
        method(times, pressures, initial_pressure_pa=initial,
               aquifer=unit() if aquifer is None else aquifer)
    assert (caught.value.code, caught.value.field) == (code, field_name)


@pytest.mark.parametrize("method", BOTH)
def test_rejections(method):
    refusal("unsupported_aquifer", "aquifer", method, aquifer=object())
    refusal("invalid_pressure", "initial_pressure_pa", method, initial=-1.0)
    refusal("invalid_pressure", "boundary_pressures_pa[1]", method, pressures=(1e7, float("nan")))
    refusal("invalid_pressure", "boundary_pressures_pa", method, pressures=(1e7,))
    refusal("invalid_time", "times_s", method, times=(1.0, 10.0))
    refusal("invalid_time", "times_s", method, times=(), pressures=())
    refusal("invalid_time", "times_s[2]", method, times=(0.0, 10.0, 10.0),
            pressures=(1e7,) * 3)
    refusal("invalid_domain", "boundary_pressures_pa[1]", method, pressures=(1.2e8, 0.0),
            initial=1.2e8)
    refusal("invalid_domain", "aquifer", method, aquifer=unit(outer_radius_m=2000.0))
    refusal("invalid_domain", "aquifer", method, aquifer=unit(outer_radius_m=200000.0))


def test_range_of_each_method():
    refusal("invalid_domain", "aquifer", aquifer=unit(outer_radius_m=30000.0))
    assert fa.carter_tracy_influx((0.0, 10.0), (1e7, 9e6), initial_pressure_pa=1e7,
                                  aquifer=unit(outer_radius_m=30000.0))
    refusal("invalid_domain", "times_s[1]", fa.carter_tracy_influx, times=(0.0, 0.001))
    refusal("invalid_domain", "times_s[1]", fa.carter_tracy_influx, times=(0.0, 2e6))


@pytest.mark.parametrize("name, value", [
    ("permeability_m2", 0.0), ("porosity", 1.1), ("viscosity_pa_s", "1"),
    ("circle_fraction", 0.0), ("outer_radius_m", 1000.0),
])
def test_aquifer_rejections(name, value):
    with pytest.raises(WellkitError) as caught:
        unit(**{name: value})
    assert (caught.value.code, caught.value.field) == ("invalid_aquifer", name)


def test_fetkovich_says_when_an_interval_is_long_against_the_outer_time():
    """One outer time is (r_o / r_i)^2 = 25 s here.

    A steady decline at late time has W = C (dp - rate * lag), with lag the pseudo-steady
    term C p_D / B at t_D = 0: a closed form that does not use the module.
    """
    ratio, time, drop = 5.0, 500.0, 1e6
    lag = CAPACITY / B * (ratio ** 4 * log(ratio) / (ratio ** 2 - 1) ** 2
                          - (3 * ratio ** 2 - 1) / (4 * (ratio ** 2 - 1)))
    exact = CAPACITY * drop * (1 - lag / time)

    def both(times, pressures):
        return [method(times, pressures, initial_pressure_pa=1e7, aquifer=unit())
                for method in BOTH]

    fetkovich, carter_tracy = both((0.0, time), (1e7, 1e7 - drop))
    assert fetkovich.samples[1].cumulative_influx_m3 / exact - 1 == pytest.approx(-0.49, abs=0.01)
    assert carter_tracy.samples[1].cumulative_influx_m3 == pytest.approx(exact, rel=2e-3)
    assert fetkovich.diagnostics == ("long_interval",)
    # Any one long interval is named; intervals of up to one outer time are not.
    assert both((0.0, 10.0, 36.0), (1e7,) * 3)[0].diagnostics == ("long_interval",)
    assert both((0.0, 25.0, 50.0), (1e7,) * 3)[0].diagnostics == ()
    assert both((0.0,), (1e7,))[0].diagnostics == ()
