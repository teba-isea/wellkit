import importlib.util
import json
import random
from dataclasses import replace
from datetime import date
from math import log
from pathlib import Path

import pytest

from wellkit import WellkitError, call, changes, dumps, loads, to_dict
from wellkit.pumped_test import PumpedWellTest

CASES = json.loads((Path(__file__).resolve().parents[1] / "specs/cases/changes.json")
                   .read_text(encoding="utf-8"))
INPUTS = ("displacement_bbl_day_per_rpm", "speed_rpm", "liquid_with_diluent_stb_day", "water_fraction",
          "diluent_rate_stb_day")


def state(values):
    return changes.RateState(**(values | {"date": date.fromisoformat(values["date"])}))


def errors(first, size=0.02):
    names = INPUTS + (("uptime_fraction",) if first.uptime_fraction is not None else ())
    return dict.fromkeys(names, size)


def explain(first, last, size=0.02):
    return changes.explain_change(first, last, relative_errors=errors(first, size))


def by_cause(result):
    return {effect.cause: effect.change_stb_day for effect in result.effects}


BASE = state(CASES["base"]["before"]), state(CASES["base"]["after"])


@pytest.mark.parametrize("case", CASES["nominal"], ids=lambda case: case["id"])
def test_published_formula_in_high_precision(case):
    result = explain(state(case["before"]), state(case["after"]))
    expected = case["expected"]
    scale = max(expected["before_net_stb_day"], expected["after_net_stb_day"])
    tolerance = CASES["relative_tolerance"] * scale
    assert result.before_net_stb_day == pytest.approx(expected["before_net_stb_day"], abs=tolerance)
    assert result.after_net_stb_day == pytest.approx(expected["after_net_stb_day"], abs=tolerance)
    assert by_cause(result) == pytest.approx(expected["effects_bbl_day"], abs=tolerance)


def test_hand_case():
    # V 2, N 100 -> 150, E 0.8 -> 0.6, w 0.2 -> 0.4: net 128 -> 108.
    result = explain(state(CASES["nominal"][0]["before"]), state(CASES["nominal"][0]["after"]))
    mean = -20 / log(108 / 128)
    assert by_cause(result) == pytest.approx({
        "pump_displacement": 0, "speed": mean * log(1.5), "efficiency": mean * log(0.75),
        "water": mean * log(0.75), "diluent": 0}, abs=1e-12)
    assert result.change_stb_day == pytest.approx(-20)
    assert result.pumped_liquid.change_stb_day == pytest.approx(mean * log(180 / 160))


def test_only_speed_changes():
    case = CASES["nominal"][2]
    result = explain(state(case["before"]), state(case["after"]))
    values = by_cause(result)
    assert values.pop("speed") == pytest.approx(result.change_stb_day, rel=1e-15)
    assert set(values.values()) == {0.0}


def random_state(rng, day, uptime):
    gross, water = rng.uniform(20, 2000), rng.uniform(0, 0.9)
    return changes.RateState(
        date=day, displacement_bbl_day_per_rpm=rng.choice((1.5, 3.0)),
        speed_rpm=rng.uniform(30, 400), liquid_with_diluent_stb_day=gross, water_fraction=water,
        diluent_rate_stb_day=rng.choice((0.0, rng.uniform(0, 0.9) * gross * (1 - water))),
        uptime_fraction=rng.uniform(0.05, 1) if uptime else None,
        diluent_injection=rng.choice(("below_pump", "above_pump")))


def test_effects_add_to_the_change_and_swap_sign():
    rng = random.Random(1)
    for index in range(1000):
        uptime = bool(index % 2)
        first = random_state(rng, date(2026, 1, 1), uptime)
        last = random_state(rng, date(2026, 2, 1), uptime)
        result = explain(first, last)
        close = 1e-12 * max(result.before_net_stb_day, result.after_net_stb_day)
        values = by_cause(result)
        assert sum(values.values()) == pytest.approx(result.change_stb_day, abs=close)
        parts = result.pumped_liquid.change_stb_day + sum(
            values.get(cause, 0) for cause in ("water", "diluent", "downtime"))
        assert parts == pytest.approx(result.change_stb_day, abs=close)
        swapped = explain(replace(last, date=first.date), replace(first, date=last.date))
        assert by_cause(swapped) == pytest.approx({k: -v for k, v in values.items()}, abs=close)
        assert swapped.error_stb_day == pytest.approx(result.error_stb_day)


def test_equal_net_uses_the_limit_of_the_logarithmic_mean():
    first = BASE[0]
    last = replace(first, date=date(2026, 2, 10), speed_rpm=200.0)
    result = explain(first, last)
    assert result.change_stb_day == 0
    assert by_cause(result)["speed"] == pytest.approx(result.before_net_stb_day * log(2))
    assert by_cause(result)["efficiency"] == pytest.approx(-result.before_net_stb_day * log(2))
    assert "within_reading_error" in result.diagnostics


@pytest.mark.parametrize("injection", ["below_pump", "above_pump"])
@pytest.mark.parametrize("uptime", [None, 0.8])
@pytest.mark.parametrize("after_speed", [110.0, 100.0])
def test_errors_match_finite_differences(uptime, after_speed, injection):
    first, last = (replace(s, uptime_fraction=uptime, diluent_injection=injection) for s in BASE)
    last = replace(last, speed_rpm=after_speed, displacement_bbl_day_per_rpm=2.5)
    result = explain(first, last, 0.01)
    names = INPUTS + (("uptime_fraction",) if uptime else ())
    totals = {}
    for which in (0, 1):
        for name in names:
            states, step, moved = [first, last], 1e-6, []
            for factor in (1 + step, 1 - step):
                pair = list(states)
                pair[which] = replace(states[which],
                                      **{name: getattr(states[which], name) * factor})
                moved.append(explain(*pair))
            high, low = moved
            for cause, value in by_cause(high).items():
                slope = (value - by_cause(low)[cause]) / (2 * step)
                totals[cause] = totals.get(cause, 0) + (slope * 0.01) ** 2
    for effect in result.effects:
        assert effect.error_stb_day == pytest.approx(totals[effect.cause] ** 0.5, rel=1e-6,
                                                     abs=1e-9)


def test_same_pump_has_one_shared_error():
    result = explain(*BASE)
    assert {e.cause: e.error_stb_day for e in result.effects}["pump_displacement"] == 0
    other = explain(BASE[0], replace(BASE[1], displacement_bbl_day_per_rpm=2.0000001))
    assert other.effects[0].error_stb_day > 1


def test_diagnostics():
    assert explain(*BASE, size=0).diagnostics == ()
    assert "within_reading_error" in explain(*BASE, size=0.5).diagnostics
    fast = replace(BASE[1], liquid_with_diluent_stb_day=260.0)
    assert "efficiency_above_one" in explain(BASE[0], fast).diagnostics


@pytest.mark.parametrize("case", CASES["rejections"], ids=lambda case: case["id"])
def test_rejections(case):
    after = CASES["base"]["after"] | case["after_changes"]
    with pytest.raises(WellkitError) as caught:
        explain(BASE[0], state(after))
    assert (caught.value.code, caught.value.field) == (case["code"], case["field"])


@pytest.mark.parametrize("relative", [None, {}, dict.fromkeys(INPUTS[1:], 0.1),
                                      dict.fromkeys((*INPUTS, "uptime_fraction"), 0.1),
                                      dict.fromkeys(INPUTS, -0.1)])
def test_errors_must_be_declared(relative):
    with pytest.raises(WellkitError) as caught:
        changes.explain_change(*BASE, relative_errors=relative)
    assert caught.value.code == "invalid_error"


def test_not_a_state():
    with pytest.raises(WellkitError) as caught:
        changes.explain_change(None, BASE[1], relative_errors=errors(BASE[0]))
    assert caught.value.code == "invalid_state"


def test_json_call_and_round_trip():
    result = explain(*BASE)
    assert loads(dumps(result)) == result
    reply = call("changes.explain_change", {"before": to_dict(BASE[0]), "after": to_dict(BASE[1]),
                                            "relative_errors": errors(BASE[0])})
    assert reply["ok"] and reply["result"] == to_dict(result)


def test_numpy_numbers():
    numpy = pytest.importorskip("numpy")
    first = replace(BASE[0], speed_rpm=numpy.int64(100))
    assert explain(first, BASE[1]) == explain(*BASE)


def well(day, speed, gross, diluent, injection, water=0.0):
    return changes.RateState(
        date=date(2026, day, 1), displacement_bbl_day_per_rpm=2.0, speed_rpm=speed,
        liquid_with_diluent_stb_day=gross, water_fraction=water, diluent_rate_stb_day=diluent,
        diluent_injection=injection, uptime_fraction=None)


@pytest.mark.parametrize(("first", "last", "speed_effect", "pumped_efficiency"), [
    # Wellhead diluent doubled, pump untouched.
    (well(1, 100, 150, 30, "above_pump"), well(2, 100, 180, 60, "above_pump"), 0.0, (0.6, 0.6)),
    # Speed +20 % at the same pumped efficiency.
    (well(1, 100, 180, 60, "above_pump"), well(2, 120, 204, 60, "above_pump"), 24.0, (0.6, 0.6)),
    # The same with water, so the surface water fraction moves with the dose.
    (well(1, 100, 150, 30, "above_pump", 40 / 150), well(2, 100, 180, 60, "above_pump", 40 / 180),
     0.0, (0.6, 0.6)),
    (well(1, 100, 220, 60, "above_pump"), well(2, 100, 220, 60, "above_pump"), 0.0, (0.8, 0.8)),
])
def test_diluent_above_the_pump_is_not_pumped(first, last, speed_effect, pumped_efficiency):
    result = explain(first, last)
    assert by_cause(result) == pytest.approx({
        "pump_displacement": 0, "speed": speed_effect, "efficiency": 0, "water": 0,
        "diluent": 0}, abs=1e-12)
    assert result.pumped_liquid.change_stb_day == pytest.approx(speed_effect, abs=1e-12)
    assert (result.efficiency_before, result.efficiency_after) == pytest.approx(pumped_efficiency)
    assert "efficiency_above_one" not in result.diagnostics


def test_diluent_injection_has_no_default_and_is_checked():
    with pytest.raises(TypeError):
        changes.RateState(date=date(2026, 1, 1), displacement_bbl_day_per_rpm=2, speed_rpm=100,
                          liquid_with_diluent_stb_day=150, water_fraction=0, diluent_rate_stb_day=30,
                          uptime_fraction=None)
    with pytest.raises(WellkitError) as caught:
        explain(BASE[0], replace(BASE[1], diluent_injection="bottom"))
    assert (caught.value.code, caught.value.field) == ("invalid_option", "after.diluent_injection")


def test_moved_injection_point_is_named():
    result = explain(well(1, 100, 150, 30, "below_pump"), well(2, 100, 150, 30, "above_pump"))
    assert "diluent_injection_changed" in result.diagnostics
    assert sum(by_cause(result).values()) == pytest.approx(0, abs=1e-12)


ERRORS = dict(speed_rpm=0.01, liquid_with_diluent_stb_day=0.05, water_fraction=0.1,
              diluent_rate_stb_day=0.05, displacement_bbl_day_per_rpm=0.03)


def test_without_a_pump_constant_pump_and_efficiency_are_one_effect():
    known = explain(*BASE)
    first, last = (replace(s, displacement_bbl_day_per_rpm=None) for s in BASE)
    result = changes.explain_change(first, last, relative_errors=ERRORS)
    assert result.change_stb_day == known.change_stb_day
    assert result.efficiency_before is None and "no_pump_constant" in result.diagnostics
    both = by_cause(known)
    merged = by_cause(result)
    assert merged["rate_per_revolution"] == pytest.approx(
        both["pump_displacement"] + both["efficiency"])
    assert merged["speed"] == pytest.approx(both["speed"])
    assert sum(merged.values()) == pytest.approx(result.change_stb_day)


def test_unrecorded_diluent_entry_gives_both_readings():
    def pair(place):
        return [changes.RateState(
            date=date(2026, month, 1), displacement_bbl_day_per_rpm=2.0, speed_rpm=speed,
            liquid_with_diluent_stb_day=160, water_fraction=20 / 160, diluent_rate_stb_day=40,
            diluent_injection=place, uptime_fraction=None)
            for month, speed in ((1, 100), (2, 120))]

    result = changes.explain_change(*pair(None), relative_errors=ERRORS)
    below, above = (changes.explain_change(*pair(place), relative_errors=ERRORS)
                    for place in ("below_pump", "above_pump"))
    assert result.effects == () and result.pumped_liquid is None
    assert result.before_net_stb_day == pytest.approx(100)
    assert [r.effects for r in result.readings] == [below.effects, above.effects]
    speed = next(d for d in result.reading_differences if d.cause == "speed")
    assert speed.below_minus_above_stb_day == pytest.approx(
        by_cause(below)["speed"] - by_cause(above)["speed"])
    assert loads(dumps(result)) == result


def record(day, oil, **values):
    return PumpedWellTest(**{"well": "a", "date": day, "speed_rpm": 100, "oil_rate_stb_day": oil,
                             "water_rate_stb_day": 20, "diluent_rate_stb_day": 40,
                             "liquid_with_diluent_stb_day": oil + 60,
                             "diluent_injection": "above_pump"} | values)


def test_latest_change_of_each_well_from_a_table():
    early, late = date(2026, 1, 1), date(2026, 3, 1)
    wells = {
        "a": [record(early, 100), record(late, 80)],
        "unbalanced": [record(early, 100), record(late, 80, liquid_with_diluent_stb_day=300)],
        "no_water": [record(early, 100, water_rate_stb_day=None,
                            liquid_with_diluent_stb_day=None), record(late, 80)],
        "one": [record(late, 80)],
        "old": [record(date(2020, 1, 1), 100)],
    }
    rows = {r.well: r for r in changes._explain_latest(
        wells, as_of=date(2026, 3, 15), min_days=7, max_days=365, maximum_test_age_days=90,
        balance_tolerance=0.02, relative_errors=ERRORS)}
    assert {w: r.status for w, r in rows.items()} == {
        "a": "ok", "unbalanced": "unbalanced_test", "no_water": "missing_value",
        "one": "no_earlier_test", "old": "no_recent_test"}
    assert rows["a"].change.change_stb_day == pytest.approx(-20)
    assert "water_rate_stb_day" in rows["no_water"].reason


def test_stored_cases_are_those_of_the_independent_oracle():
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("evaluate_changes",
                                                  root / "evaluation/evaluate_changes.py")
    oracle = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(oracle)
    stored = json.loads((root / "specs/cases/changes.json").read_text(encoding="utf-8"))
    assert stored == oracle.cases()
