"""Heavy oil and measured dead-oil viscosity: published measurements, limits and refusals.

Expected numbers are copied from the sources named in specs/cases/pvt-heavy-oil.json or
in the comment beside them. None comes from the code under test.
"""
import json
import runpy
import statistics
import subprocess
import sys
import warnings
from math import exp, inf, isclose, log, nan
from pathlib import Path

import pytest

from wellkit import ExperimentalWarning, WellkitError, call, dumps, fluids, loads
from wellkit._kernels.pvt.heavy_oil import (
    _SETS, _SHARED, _bubblepoint, _dead, _saturated_viscosity, _solution_gor, _undersaturated,
    _volume_factor,
)

with warnings.catch_warnings():
    warnings.simplefilter("ignore", ExperimentalWarning)
    from wellkit.fluids import heavy_oil, oil_dead_viscosity

pytestmark = pytest.mark.filterwarnings("ignore::wellkit.ExperimentalWarning")

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "specs/cases/pvt-heavy-oil.json").read_text(encoding="utf-8"))
SAVED = json.loads((ROOT / "tests/fixtures/oil_0_7_0.json").read_text(encoding="utf-8"))
EVALUATION = runpy.run_path(str(ROOT / "evaluation/evaluate_heavy_oil.py"))
EXTRA, HEAVY = "de_ghetto_1995_extra_heavy", "de_ghetto_1995_heavy"
KGF_CM2 = 14.2233  # psi


def black_oil(temperature_f, stock_tank_api, gas_specific_gravity, solution_gor):
    return fluids.BlackOil(
        temperature_f=temperature_f, stock_tank_api=stock_tank_api,
        gas_specific_gravity=gas_specific_gravity,
        solution_gor_at_bubblepoint_scf_stb=solution_gor)


SAMPLE = black_oil(200, 12, 0.9, 150)
BITUMEN = black_oil(180, 8, 0.8, 100)


def rejected(function, *args, **kwargs):
    with pytest.raises(WellkitError) as caught:
        function(*args, **kwargs)
    return caught.value


# Printed values.

def printed_statistics(calculated, measured):
    errors = [100 * (value / true - 1) for value, true in zip(calculated, measured, strict=True)]
    return (statistics.mean(errors), statistics.mean(map(abs, errors)), statistics.stdev(errors))


def test_errors_printed_for_the_mexican_samples():
    # The thesis applies the equations to all 42 samples, also outside their data.
    rows = DATA["mexico"]["rows"]
    printed = DATA["mexico"]["printed_errors"]
    gor = [_solution_gor(EXTRA if api <= 10 else HEAVY, pb, t, api, gravity)
           for _, api, t, pb, _, gravity, *_ in rows]
    # Its inputs are printed with three to five digits: 0.1 percentage points.
    assert printed_statistics(gor, [row[4] for row in rows]) == pytest.approx(
        printed["solution_gor"], abs=0.1)
    volume = [_volume_factor(rs, t, 141.5 / (131.5 + api), gravity)
              for _, api, t, _, rs, gravity, *_ in rows]
    assert printed_statistics(volume, [row[6] for row in rows]) == pytest.approx(
        printed["volume_factor"], abs=0.1)


def test_measured_viscosity_of_mexican_sample_3():
    # 2 degF above the data of the set, so only the equations are checked.
    report = DATA["mexico_sample_3"]
    # The guide states these two misses.
    assert _dead(HEAVY, 253.04, 11.1) / report["dead_oil_viscosity_cp"] - 1 == pytest.approx(
        -0.79, abs=0.005)
    gor = [_solution_gor(HEAVY, pressure * KGF_CM2, 253.04, 11.1, 1.17247) / (5.614583 * rs) - 1
           for pressure, rs in ((55.05, 21.70), (40.62, 17.14), (27.61, 12.97), (13.69, 8.17))]
    assert gor == pytest.approx([-0.22, -0.32, -0.43, -0.61], abs=0.006)
    pb, dead = report["bubblepoint_pressure_kgf_cm2"] * KGF_CM2, report["dead_oil_viscosity_cp"]
    at_bubblepoint = report["saturated"][0][1]
    for pressure, measured in report["undersaturated"]:
        value = _undersaturated(HEAVY, at_bubblepoint, dead, pressure * KGF_CM2, pb, 11.1)
        assert isclose(value, measured, rel_tol=0.065)


def test_blasingame_a9_with_its_printed_dead_viscosity():
    # Blasingame (1988), example A-9 at 220 degF: 1.1520 cP dead gives 0.4082 cP at
    # 2100 psia, 0.3603 at Pb and 0.4165 at 4000 psia. Its Pb is 2620 psia and the
    # Standing Pb here is 2613.4, which moves the first by 0.3 % and the last by 0.1 %.
    fluid = black_oil(220, 40.7, 0.786, 743.37)
    below = fluids.oil(fluid, pressure_psia=2100, dead_oil_viscosity_cp=1.1520)
    above = fluids.oil(fluid, pressure_psia=4000, dead_oil_viscosity_cp=1.1520)
    assert below.viscosity_cp == pytest.approx(0.4082, rel=3.5e-3)
    assert above.bubblepoint_viscosity_cp == pytest.approx(0.3603, abs=6e-5)
    assert above.viscosity_cp == pytest.approx(0.4165, rel=1.5e-3)
    assert below.dead_oil_viscosity_cp == above.dead_oil_viscosity_cp == 1.1520
    assert below.viscosity_unavailable_reason is above.viscosity_unavailable_reason is None


# Measured errors, as the documentation states them.

def close(result, n, mean, mean_absolute, deviation, lowest, highest):
    assert result["n"] == n
    assert [result[key] for key in ("mean", "mean_absolute", "standard_deviation", "lowest",
                                    "highest")] == pytest.approx(
        [mean, mean_absolute, deviation, lowest, highest], abs=0.06)


def test_documented_independent_errors():
    assert EVALUATION["mexico"](0, 10.001) == {"refused": 1}
    heavy = EVALUATION["mexico"](10.001, 16.5)
    assert heavy["refused"] == 5
    close(heavy["bubblepoint_pressure"], 21, 14.7, 18.9, 17.4, -36.7, 35.6)
    close(heavy["volume_factor"], 8, 1.2, 1.2, 0.3, 0.7, 1.5)
    close(heavy["density"], 21, -0.5, 1.5, 1.9, -3.2, 6.1)
    close(heavy["solution_gor"], 21, -11.9, 19.8, 22.7, -30.7, 73.6)
    lighter = EVALUATION["mexico"](16.5, 22.3)
    close(lighter["bubblepoint_pressure"], 10, 18.3, 20.7, 23.3, -11.9, 62.5)
    close(lighter["solution_gor"], 10, -14.9, 18.2, 18.0, -44.3, 16.4)
    assert {name: round(100 * value) for name, (value,) in
            EVALUATION["independent_default"]().items()} == {
        "M1": -55, "M3": -78, "M4": -35, "M5": -37, "M6": -44, "M7": -50}
    cold = {name: [round(100 * value) for celsius, value in points if celsius <= 55]
            for name, points in EVALUATION["independent_dead"]("ng_egbogah_1983").items()}
    assert cold.pop("WC-HO-S1") == [-42, -42]
    cold = [value for values in cold.values() for value in values]
    assert (min(cold), max(cold)) == (-96, -37)
    extra = [100 * value for points in EVALUATION["independent_dead"](EXTRA).values()
             for _, value in points]
    assert (len(extra), round(min(extra)), round(max(extra))) == (15, -64, 134)
    assert [round(100 * value) for _, value in
            EVALUATION["independent_dead"](HEAVY)["WC-HO-S1"]] == [-36, -8]
    live = EVALUATION["independent_live"]()
    mexico = [round(100 * value) for value in live.pop("Mexico, sample 3")]
    assert mexico == [85, 83, 86, 85, 57]
    bitumen = [100 * value for points in live.values() for value in points]
    assert (len(bitumen), round(min(bitumen)), round(max(bitumen))) == (9, -19, 13)
    close(EVALUATION["hot_dead"]("beggs_robinson_1975", 16.5, 45), 78, -22.4, 33.5, 33.4,
          -76.6, 70.4)
    close(EVALUATION["hot_dead"]("beggs_robinson_1975", 16.5, 22.3), 17, -57.1, 57.1, 14.1,
          -76.6, -29.1)


def test_documented_errors_on_the_data_of_the_fit():
    extra, heavy = EVALUATION["fitting_data"](0, 10), EVALUATION["fitting_data"](10, 16.5)
    close(extra["bubblepoint_pressure"], 12, -0.5, 7.7, 11.5, -31.0, 14.0)
    close(extra["dead_viscosity"], 16, 14.6, 34.5, 76.1, -34.1, 290.8)
    close(extra["reservoir_viscosity"], 12, -11.7, 13.8, 12.8, -35.1, 5.2)
    close(heavy["bubblepoint_pressure"], 12, -7.9, 15.4, 24.2, -73.2, 13.9)
    close(heavy["dead_viscosity"], 19, -31.6, 44.6, 42.6, -82.4, 42.5)
    close(heavy["reservoir_viscosity"], 11, 5.8, 16.0, 20.9, -14.6, 46.2)


# The state.

@pytest.mark.parametrize("fluid, name", [(SAMPLE, HEAVY), (BITUMEN, EXTRA)])
def test_state_is_consistent(fluid, name):
    def at(pressure, **options):
        return heavy_oil(fluid, pressure_psia=pressure, correlation_set=name, **options)

    pb = at(1000).bubblepoint_pressure_psia
    rsb = fluid.solution_gor_at_bubblepoint_scf_stb
    bubble, below = at(pb), at(pb * (1 - 1e-9))
    assert bubble.phase == "bubblepoint" and bubble.solution_gor_scf_stb == rsb
    # The bubble point inverts the solution gas of the same set.
    assert below.phase == "saturated_oil_with_free_gas"
    assert below.solution_gor_scf_stb == pytest.approx(rsb, rel=1e-8)
    for field in ("formation_volume_factor_rb_stb", "density_lbm_ft3", "viscosity_cp"):
        assert getattr(below, field) == pytest.approx(getattr(bubble, field), rel=1e-7)
    assert bubble.viscosity_cp == bubble.bubblepoint_viscosity_cp < bubble.dead_oil_viscosity_cp

    high = at(pb + 1000)
    step = 1.0
    slope = -log(at(pb + 1000 + step).formation_volume_factor_rb_stb
                 / at(pb + 1000 - step).formation_volume_factor_rb_stb) / (2 * step)
    assert high.compressibility_per_psi == pytest.approx(slope, rel=1e-5)
    assert high.viscosity_cp > bubble.viscosity_cp
    # The mass of a stock-tank barrel and its gas does not change above Pb.
    assert (high.density_lbm_ft3 * high.formation_volume_factor_rb_stb == pytest.approx(
        bubble.density_lbm_ft3 * bubble.formation_volume_factor_rb_stb, rel=1e-12))
    assert not high.unavailable_reasons
    constant = at(pb + 1000, above_bubblepoint_compressibility_per_psi=5e-6)
    assert constant.formation_volume_factor_rb_stb == pytest.approx(
        bubble.formation_volume_factor_rb_stb * exp(-5e-3), rel=1e-12)
    assert constant.correlations["compressibility_per_psi"] == "caller_supplied"


def test_result_names_each_source_and_reason():
    values = {"solution_gor_scf_stb", "formation_volume_factor_rb_stb", "density_lbm_ft3",
              "compressibility_per_psi", "dead_oil_viscosity_cp", "bubblepoint_viscosity_cp",
              "viscosity_cp", "bubblepoint_pressure_psia"}
    for pressure in (230, 300, 600, 3000, 7000):
        state = heavy_oil(black_oil(135, 11, 0.8, 30), pressure_psia=pressure,
                          correlation_set=HEAVY)
        missing = {name for name in values if getattr(state, name) is None}
        assert set(state.unavailable_reasons) == missing
        assert set(state.correlations) == values - missing
        assert set(state.data_ranges) == {HEAVY, "al_shammasi_1999", "bergman_sutton_2007"}
    state = heavy_oil(SAMPLE, pressure_psia=3000, correlation_set=HEAVY)
    assert state.correlations == {
        "bubblepoint_pressure_psia": HEAVY, "solution_gor_scf_stb": "caller_supplied",
        "compressibility_per_psi": HEAVY, "formation_volume_factor_rb_stb": "al_shammasi_1999",
        "density_lbm_ft3": "mccain_1991_mass_balance", "dead_oil_viscosity_cp": HEAVY,
        "bubblepoint_viscosity_cp": "bergman_sutton_2007", "viscosity_cp": HEAVY}


def test_little_gas_has_no_basis():
    state = heavy_oil(black_oil(250, 10.5, 0.72, 60), pressure_psia=215, correlation_set=HEAVY)
    assert state.solution_gor_scf_stb is None
    for field in ("solution_gor_scf_stb", "formation_volume_factor_rb_stb", "density_lbm_ft3",
                  "viscosity_cp"):
        assert getattr(state, field) is None
        assert "below its lower data limit of 17.31 scf/STB" in state.unavailable_reasons[field]
    assert state.dead_oil_viscosity_cp > 0 and state.bubblepoint_viscosity_cp > 0


def test_volume_factor_needs_the_compressibility_from_the_bubble_point_up():
    # K/p is largest at Pb. Here it is above the data at Pb and inside them at 1000 psia.
    fluid = black_oil(250, 11, 0.8, 30)
    k = (-2841.8 + 2.9646 * 30 + 25.5439 * 250 - 1230.5 * 0.8 + 41.91 * 11) / 1e5
    state = heavy_oil(fluid, pressure_psia=1000, correlation_set=HEAVY)
    limit = _SETS[HEAVY]["compressibility_per_psi"][1]
    assert k / 1000 < limit < k / state.bubblepoint_pressure_psia
    assert state.compressibility_per_psi == pytest.approx(k / 1000, rel=1e-12)
    for field in ("formation_volume_factor_rb_stb", "density_lbm_ft3"):
        assert getattr(state, field) is None
        assert "at the bubble point of" in state.unavailable_reasons[field]
    given = heavy_oil(fluid, pressure_psia=1000, correlation_set=HEAVY,
                      above_bubblepoint_compressibility_per_psi=8e-6)
    assert given.formation_volume_factor_rb_stb > 1 and given.density_lbm_ft3 > 0


def test_measured_dead_viscosity_is_used_inside_the_live_data():
    state = heavy_oil(SAMPLE, pressure_psia=500, correlation_set=HEAVY, dead_oil_viscosity_cp=400)
    assert state.dead_oil_viscosity_cp == 400
    assert state.correlations["dead_oil_viscosity_cp"] == "caller_supplied"
    assert state.viscosity_cp == _saturated_viscosity(400, state.solution_gor_scf_stb)
    thick = heavy_oil(SAMPLE, pressure_psia=500, correlation_set=HEAVY, dead_oil_viscosity_cp=9000)
    assert thick.viscosity_cp is thick.bubblepoint_viscosity_cp is None
    assert thick.dead_oil_viscosity_cp == 9000 and thick.formation_volume_factor_rb_stb
    assert thick.unavailable_reasons["viscosity_cp"] == (
        "bergman_sutton_2007: dead_oil_viscosity_cp = 9000 cP is above its upper data limit "
        "of 4277 cP")
    # Above Pb the set has its own, narrower data.
    above = heavy_oil(SAMPLE, pressure_psia=3000, correlation_set=HEAVY, dead_oil_viscosity_cp=2000)
    assert above.viscosity_cp is None and above.bubblepoint_viscosity_cp > 87.7
    assert "87.7" in above.unavailable_reasons["viscosity_cp"]


def test_live_viscosity_stays_positive_and_between_gas_and_dead_oil():
    for dead in (0.21, 1, 10, 100, 438.1, 4277):
        assert _saturated_viscosity(dead, 0) == pytest.approx(dead, rel=1e-12)
        values = [_saturated_viscosity(dead, rs) for rs in range(0, 700, 10)]
        assert all(value > 0 for value in values)
        if dead >= 1:
            assert values == sorted(values, reverse=True)


# Limits and refusals.

def test_the_two_sets_never_change_by_themselves():
    ten = black_oil(200, 10, 0.8, 100)
    extra = heavy_oil(ten, pressure_psia=1000, correlation_set=EXTRA)
    error = rejected(heavy_oil, ten, pressure_psia=1000, correlation_set=HEAVY)
    assert (error.code, error.field) == ("invalid_domain", "stock_tank_api")
    assert EXTRA in str(error)
    over = black_oil(200, 10.001, 0.8, 100)
    heavy = heavy_oil(over, pressure_psia=1000, correlation_set=HEAVY)
    error = rejected(heavy_oil, over, pressure_psia=1000, correlation_set=EXTRA)
    assert (error.code, error.field) == ("invalid_domain", "stock_tank_api")
    assert HEAVY in str(error)
    # The size of the step the documentation states.
    assert heavy.dead_oil_viscosity_cp / extra.dead_oil_viscosity_cp == pytest.approx(0.38, abs=0.03)
    with pytest.raises(TypeError):
        heavy_oil(ten, pressure_psia=1000)
    error = rejected(heavy_oil, ten, pressure_psia=1000, correlation_set="auto")
    assert (error.code, error.field) == ("invalid_option", "correlation_set")


@pytest.mark.parametrize("name", [EXTRA, HEAVY])
def test_every_input_stays_inside_the_data(name):
    ranges = _SETS[name]
    middle = {EXTRA: (180, 8, 0.8, 100), HEAVY: (200, 12, 0.9, 150)}[name]
    public = {"temperature_f": 0, "stock_tank_api": 1, "gas_specific_gravity": 2,
              "solution_gor_scf_stb": 3}
    for field, position in public.items():
        for limit, outward in zip(ranges[field], (-1, 1), strict=True):
            values = list(middle)
            values[position] = limit * (1 + outward * 1e-6)
            error = rejected(heavy_oil, black_oil(*values), pressure_psia=1000,
                             correlation_set=name)
            assert error.code == "invalid_domain"
            assert error.field == field.replace("gor_scf", "gor_at_bubblepoint_scf")
            assert str(limit).removesuffix(".0") in str(error)
    for pressure in (ranges["pressure_psia"][0] - 1, ranges["pressure_psia"][1] + 1):
        error = rejected(heavy_oil, black_oil(*middle), pressure_psia=pressure, correlation_set=name)
        assert (error.code, error.field) == ("invalid_domain", "pressure_psia")
    shared = _SHARED["al_shammasi_1999"]
    for field in ("temperature_f", "stock_tank_api", "gas_specific_gravity", "solution_gor_scf_stb"):
        assert shared[field][0] <= ranges[field][0] and ranges[field][1] <= shared[field][1]


@pytest.mark.parametrize("name", [EXTRA, HEAVY])
def test_correlated_dead_viscosity_stays_inside_its_data(name):
    ranges = _SETS[name]
    low, high = ranges["dead_oil_viscosity_cp"]
    # At the corners of temperature and gravity it does not leave the measured span by more than 5 %.
    for t in ranges["temperature_f"]:
        for api in ranges["stock_tank_api"]:
            assert 0.95 * low <= _dead(name, t, api) <= 1.05 * high


def test_bubblepoint_outside_the_data_is_refused():
    error = rejected(heavy_oil, black_oil(250, 6 + 5, 0.72, 640), pressure_psia=1000,
                     correlation_set=HEAVY)
    assert (error.code, error.field) == ("invalid_domain", "bubblepoint_pressure_psia")
    assert error.value > 3769.59 and _bubblepoint(HEAVY, 640, 250, 11, 0.72) == error.value


@pytest.mark.parametrize("value, code", [
    (0, "invalid_domain"), (-3.0, "invalid_domain"), (inf, "invalid_number"),
    (nan, "invalid_number"), ("5", "invalid_number"), (True, "invalid_number")])
def test_bad_dead_viscosity(value, code):
    light = black_oil(200, 30, 0.75, 350)
    for function in (lambda: fluids.oil(light, pressure_psia=1000, dead_oil_viscosity_cp=value),
                     lambda: heavy_oil(SAMPLE, pressure_psia=1000, correlation_set=HEAVY,
                                       dead_oil_viscosity_cp=value)):
        error = rejected(function)
        assert (error.code, error.field) == (code, "dead_oil_viscosity_cp")
        if code == "invalid_domain":
            assert error.unit == "cP" and "greater than 0" in str(error)


def test_other_refusals():
    error = rejected(heavy_oil, {"stock_tank_api": 12}, pressure_psia=1000, correlation_set=HEAVY)
    assert error.code == "invalid_fluid"
    error = rejected(heavy_oil, SAMPLE, pressure_psia=500, correlation_set=HEAVY,
                     above_bubblepoint_compressibility_per_psi=1e-5)
    assert error.code == "unused_compressibility"
    error = rejected(heavy_oil, SAMPLE, pressure_psia=3000, correlation_set=HEAVY,
                     above_bubblepoint_compressibility_per_psi=0.01)
    assert (error.code, error.field) == (
        "invalid_domain", "above_bubblepoint_compressibility_per_psi")


def test_oil_still_refuses_heavy_oil():
    for api in (16.499, 12, 8):
        fluid = black_oil(150, api, 0.8, 100)
        for function in (lambda: fluids.oil(fluid, pressure_psia=1000),
                         lambda: fluids.oil(fluid, pressure_psia=1000, dead_oil_viscosity_cp=500),
                         lambda: fluids.oil_bubblepoint(fluid)):
            error = rejected(function)
            assert (error.code, error.field) == ("invalid_domain", "stock_tank_api")


# Dead oil by explicit choice.

@pytest.mark.parametrize("correlation, temperatures, gravities", [
    ("ng_egbogah_1983", (59, 176), (5, 58)), ("beggs_robinson_1975", (70, 295), (16, 58)),
    (HEAVY, (131.4, 250.7), (10.001, 22.3)), (EXTRA, (147.9, 221.7), (6, 10))])
def test_dead_viscosity_limits(correlation, temperatures, gravities):
    for t in temperatures:
        for api in gravities:
            assert oil_dead_viscosity(stock_tank_api=api, temperature_f=t,
                                      correlation=correlation) > 0
    for field, limits in (("temperature_f", temperatures), ("stock_tank_api", gravities)):
        for outside in (limits[0] - 0.01, limits[1] + 0.01):
            values = {"temperature_f": temperatures[1], "stock_tank_api": gravities[1],
                      field: outside}
            error = rejected(oil_dead_viscosity, correlation=correlation, **values)
            assert (error.code, error.field) == ("invalid_domain", field)


def test_dead_viscosity_matches_the_states():
    assert oil_dead_viscosity(stock_tank_api=30, temperature_f=150, correlation="ng_egbogah_1983") \
        == fluids.oil(black_oil(150, 30, 0.75, 350), pressure_psia=1000).dead_oil_viscosity_cp
    assert oil_dead_viscosity(stock_tank_api=12, temperature_f=200, correlation=HEAVY) \
        == heavy_oil(SAMPLE, pressure_psia=1000, correlation_set=HEAVY).dead_oil_viscosity_cp
    error = rejected(oil_dead_viscosity, stock_tank_api=30, temperature_f=150, correlation="best")
    assert (error.code, error.field) == ("invalid_option", "correlation")


# The measured dead oil of ``oil``.

def test_oil_without_the_option_is_what_0_7_0_returned():
    def same(new, old):
        if isinstance(old, dict):
            assert set(new) == set(old)
            for key in old:
                if key != "wellkit":
                    same(new[key], old[key])
        elif isinstance(old, list):
            assert len(new) == len(old)
            for pair in zip(new, old, strict=True):
                same(*pair)
        elif isinstance(old, float):
            # The last digits depend on the mathematical library of the platform.
            assert new == pytest.approx(old, rel=1e-12)
        else:
            assert new == old and type(new) is type(old)

    for case in SAVED:
        response = json.loads(json.dumps(call("fluids.oil", case["request"])))
        same(response, case["response"])
        explicit = call("fluids.oil", case["request"] | {"dead_oil_viscosity_cp": None})
        assert json.loads(json.dumps(explicit)) == response
        record = loads(json.dumps(case["response"]["result"]))
        assert isinstance(record, fluids.OilState)


def test_supplied_dead_viscosity_is_not_credited_to_a_correlation():
    hot = black_oil(250, 30, 0.75, 350)
    plain = fluids.oil(hot, pressure_psia=1000)
    assert plain.dead_oil_viscosity_cp is None and "ng_egbogah" in plain.viscosity_unavailable_reason
    for pressure in (1000, 4000):
        state = fluids.oil(hot, pressure_psia=pressure, dead_oil_viscosity_cp=2.5)
        assert state.dead_oil_viscosity_cp == 2.5 and state.viscosity_cp > 0
        assert state.viscosity_unavailable_reason is None
        assert "ng_egbogah" not in dumps(state)
        assert state.viscosity_model.startswith("caller_supplied_dead_beggs_robinson")
        assert loads(dumps(state)) == state
        # Nothing but viscosity changes.
        other = fluids.oil(hot, pressure_psia=pressure)
        for field in ("bubblepoint_pressure_psia", "solution_gor_scf_stb", "density_lbm_ft3",
                      "formation_volume_factor_rb_stb", "compressibility_per_psi",
                      "outside_data_reasons"):
            assert getattr(state, field) == getattr(other, field)


def test_the_other_viscosity_data_still_apply():
    state = fluids.oil(black_oil(300, 30, 0.75, 350), pressure_psia=1000, dead_oil_viscosity_cp=2)
    assert state.dead_oil_viscosity_cp == 2 and state.viscosity_cp is None
    assert "beggs_robinson_1975: temperature_f = 300" in state.viscosity_unavailable_reason
    thick = fluids.oil(black_oil(200, 17, 0.75, 100), pressure_psia=4000, dead_oil_viscosity_cp=3000)
    assert thick.bubblepoint_viscosity_cp > 148 and thick.viscosity_cp is None
    assert "vazquez_beggs_1980_viscosity" in thick.viscosity_unavailable_reason


def test_call_refuses_what_is_experimental():
    request = SAVED[0]["request"] | {"dead_oil_viscosity_cp": 50}
    error = call("fluids.oil", request)["error"]
    assert (error["code"], error["field"]) == ("experimental_operation", "dead_oil_viscosity_cp")
    for name in ("fluids.heavy_oil", "fluids.oil_dead_viscosity"):
        assert call(name, {})["ok"] is False


def test_warnings():
    code = '''
import warnings
from wellkit import ExperimentalWarning
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    from wellkit import fluids
    fluid = fluids.BlackOil(temperature_f=200, stock_tank_api=30, gas_specific_gravity=0.75,
                            solution_gor_at_bubblepoint_scf_stb=350)
    fluids.oil(fluid, pressure_psia=1000)
    assert not caught, [str(item.message) for item in caught]
    fluids.oil(fluid, pressure_psia=1000, dead_oil_viscosity_cp=2)
    fluids.oil(fluid, pressure_psia=1000, dead_oil_viscosity_cp=2)
    assert len(caught) == 1 and caught[0].category is ExperimentalWarning, caught
    assert caught[0].filename == "<string>", caught[0].filename
    fluids.heavy_oil
    assert len(caught) == 2
'''
    subprocess.run([sys.executable, "-c", code], check=True, cwd=ROOT / "tests")
