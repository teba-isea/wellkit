"""Dead-oil viscosity and the oil state that takes a measured one.

Expected numbers are copied from the sources named in specs/cases/pvt-dead-oil-viscosity.json
or in the comment beside them. None comes from the code under test.
"""
import json
import runpy
import statistics
import warnings
from pathlib import Path

import pytest

from wellkit import WellkitError, call, dumps, fluids, loads
from wellkit.fluids import oil, oil_dead_viscosity

ROOT = Path(__file__).resolve().parents[1]
SAVED = json.loads((ROOT / "tests/fixtures/oil_0_7_0.json").read_text(encoding="utf-8"))
EVALUATION = runpy.run_path(str(ROOT / "evaluation/evaluate_dead_oil.py"))
BEGGS = "beggs_robinson_1975"
CODE = "viscous_oil_may_read_low"


def black_oil(t, api, gas, gor):
    return fluids.BlackOil(temperature_f=t, stock_tank_api=api, gas_specific_gravity=gas,
                           solution_gor_at_bubblepoint_scf_stb=gor)


def rejected(function, *args, **kwargs):
    with pytest.raises(WellkitError) as caught:
        function(*args, **kwargs)
    return caught.value


# Printed values.

def test_worked_example():
    # 17.44 cP dead and 8.24 cP with 90 scf/STB, each printed to two decimals.
    pairs = EVALUATION["worked_example"]()
    assert [printed for _, printed in pairs] == [17.44, 8.24]
    for computed, printed in pairs:
        assert computed == pytest.approx(printed, abs=0.005)


def test_blasingame_a9_with_its_printed_dead_viscosity():
    # Blasingame (1988), example A-9 at 220 degF: 1.1520 cP dead gives 0.4082 cP at
    # 2100 psia, 0.3603 at Pb and 0.4165 at 4000 psia. Its Pb is 2620 psia and the
    # Standing Pb here is 2613.4, which moves the first by 0.3 % and the last by 0.1 %.
    fluid = black_oil(220, 40.7, 0.786, 743.37)
    below = oil(fluid, pressure_psia=2100, dead_oil_viscosity_cp=1.1520)
    above = oil(fluid, pressure_psia=4000, dead_oil_viscosity_cp=1.1520)
    assert below.viscosity_cp == pytest.approx(0.4082, rel=3.5e-3)
    assert above.bubblepoint_viscosity_cp == pytest.approx(0.3603, abs=6e-5)
    assert above.viscosity_cp == pytest.approx(0.4165, rel=1.5e-3)
    assert below.dead_oil_viscosity_cp == above.dead_oil_viscosity_cp == 1.1520
    assert below.viscosity_unavailable_reason is above.viscosity_unavailable_reason is None


# Measured errors, as the documentation states them.

def test_documented_errors_of_the_dead_oil():
    rows = EVALUATION["DATA"]["samples"]["rows"]
    errors = [(api, 100 * (oil_dead_viscosity(stock_tank_api=api, temperature_f=t, correlation=BEGGS)
                           / viscosity - 1)) for _, api, t, viscosity, _, _ in rows]
    for low, high, n, mean, size in ((16.5, 45, 138, -7.0, 45.6), (16.5, 22.3, 29, -60.0, 60.0),
                                     (22.3, 31.1, 33, 28.0, 69.8), (31.1, 45, 76, -2.1, 29.6)):
        chosen = [error for api, error in errors if low < api <= high or api == low == 16.5]
        assert len(chosen) == n
        assert (statistics.mean(chosen), statistics.mean(map(abs, chosen))) == pytest.approx(
            (mean, size), abs=0.051)


def test_documented_errors_with_gas_and_the_oils_marked():
    marked, others = [], []
    for _, _, _, viscosity, gor, measured in EVALUATION["DATA"]["samples"]["rows"]:
        state = EVALUATION["with_gas"](viscosity, gor)
        if state is not None and state.bubblepoint_viscosity_cp is not None:
            (marked if CODE in state.diagnostics else others).append(
                100 * (state.bubblepoint_viscosity_cp / measured - 1))
    assert (len(marked), len(others)) == (24, 105)
    assert statistics.mean(marked) == pytest.approx(-32.0, abs=0.051) and max(marked) < 0
    assert statistics.mean(others) == pytest.approx(-6.2, abs=0.051)


def test_documented_errors_of_the_oils_marked_from_a_correlation():
    # The name of the code holds for the dead oil that ``oil`` computes, and not always for
    # one from Beggs-Robinson.
    own = EVALUATION["marked_from_correlation"]("ng_egbogah_1983")
    assert len(own) == 9 and 100 * statistics.mean(own) == pytest.approx(-64.2, abs=0.051)
    assert 100 * max(own) == pytest.approx(-31.7, abs=0.051)
    beggs = sorted(EVALUATION["marked_from_correlation"](BEGGS))
    assert len(beggs) == 4 and beggs[2] < -0.7 and 100 * beggs[3] == pytest.approx(408.2, abs=0.051)


# Limits of the correlation.

def test_dead_viscosity_limits():
    limits = {"temperature_f": (70, 295), "stock_tank_api": (16, 58)}
    for t in limits["temperature_f"]:
        for api in limits["stock_tank_api"]:
            assert oil_dead_viscosity(stock_tank_api=api, temperature_f=t, correlation=BEGGS) > 0
    for field, (low, high) in limits.items():
        for outside in (low - 0.01, high + 0.01):
            values = {"temperature_f": 150, "stock_tank_api": 30, field: outside}
            error = rejected(oil_dead_viscosity, correlation=BEGGS, **values)
            assert (error.code, error.field) == ("invalid_domain", field)


@pytest.mark.parametrize("name", ["ng_egbogah_1983", "de_ghetto_1995_heavy",
                                  "de_ghetto_1995_extra_heavy", "best"])
def test_only_beggs_robinson_is_left(name):
    error = rejected(oil_dead_viscosity, stock_tank_api=20, temperature_f=150, correlation=name)
    assert (error.code, error.field) == ("invalid_option", "correlation")


# The code for viscous oil.

@pytest.mark.parametrize("pressure", [500, 1000, 5000])
def test_the_code_begins_above_20_cp_at_any_pressure(pressure):
    fluid = black_oil(150, 25, 0.75, 200)
    at, above = (oil(fluid, pressure_psia=pressure, dead_oil_viscosity_cp=dead)
                 for dead in (20, 20.001))
    assert at.diagnostics == () and above.diagnostics == (CODE,)
    assert above.viscosity_cp == pytest.approx(at.viscosity_cp, rel=1e-3)


def test_the_code_also_marks_a_correlated_dead_oil():
    state = oil(black_oil(100, 20, 0.75, 100), pressure_psia=300)
    assert state.dead_oil_viscosity_cp > 20 and state.diagnostics == (CODE,)


def test_no_code_without_a_viscosity():
    state = oil(black_oil(300, 30, 0.75, 350), pressure_psia=1000, dead_oil_viscosity_cp=50)
    assert state.viscosity_cp is state.bubblepoint_viscosity_cp is None
    assert state.diagnostics == ()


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
        explicit = call("fluids.oil", case["request"] | {"dead_oil_viscosity_cp": None})
        assert json.loads(json.dumps(explicit)) == response
        # Later contracts add fields, options and codes and change no saved number.
        assert response["operation"].pop("contract") == 5
        assert case["response"]["operation"].pop("contract") == 1
        response["result"]["data"].pop("diagnostics")
        assert response["result"]["data"].pop("bubblepoint_model") == "standing_1947"
        same(response, case["response"])
        record = loads(json.dumps(case["response"]["result"]))
        assert isinstance(record, fluids.OilState) and record.diagnostics is None


def test_supplied_dead_viscosity_is_not_credited_to_a_correlation():
    hot = black_oil(250, 30, 0.75, 350)
    plain = oil(hot, pressure_psia=1000)
    assert plain.dead_oil_viscosity_cp is None and "ng_egbogah" in plain.viscosity_unavailable_reason
    for pressure in (1000, 4000):
        state = oil(hot, pressure_psia=pressure, dead_oil_viscosity_cp=2.5)
        assert state.dead_oil_viscosity_cp == 2.5 and state.viscosity_cp > 0
        assert state.viscosity_unavailable_reason is None
        assert "ng_egbogah" not in dumps(state)
        assert state.viscosity_model.startswith("caller_supplied_dead_beggs_robinson")
        assert loads(dumps(state)) == state
        # Nothing but viscosity changes.
        other = oil(hot, pressure_psia=pressure)
        for field in ("bubblepoint_pressure_psia", "solution_gor_scf_stb", "density_lbm_ft3",
                      "formation_volume_factor_rb_stb", "compressibility_per_psi",
                      "outside_data_reasons"):
            assert getattr(state, field) == getattr(other, field)


def test_the_other_viscosity_data_still_apply():
    state = oil(black_oil(300, 30, 0.75, 350), pressure_psia=1000, dead_oil_viscosity_cp=2)
    assert state.dead_oil_viscosity_cp == 2 and state.viscosity_cp is None
    assert "beggs_robinson_1975: temperature_f = 300" in state.viscosity_unavailable_reason
    thick = oil(black_oil(200, 17, 0.75, 100), pressure_psia=4000, dead_oil_viscosity_cp=3000)
    assert thick.bubblepoint_viscosity_cp > 148 and thick.viscosity_cp is None
    assert "vazquez_beggs_1980_viscosity" in thick.viscosity_unavailable_reason


def test_stable_through_call_without_a_warning():
    assert oil_dead_viscosity.__stability__ == oil.__stability__ == "stable"
    request = SAVED[0]["request"] | {"dead_oil_viscosity_cp": 50}
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        reply = call("fluids.oil", request)
        direct = call("fluids.oil_dead_viscosity", {
            "stock_tank_api": 22, "temperature_f": 137, "correlation": BEGGS})
    assert reply["ok"] and reply["operation"]["contract"] == 5
    assert direct["result"]["data"] == pytest.approx(17.44, abs=0.005)
