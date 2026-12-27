"""Contract last-test-range: hand-counted ranks, refusals, and coverage on simulated wells."""

import json
import math
import random
from datetime import date, timedelta
from pathlib import Path

import pytest

import wellkit
from wellkit import dumps, loads
from wellkit import last_test as lt
from wellkit.pumped_test import PumpedWellTest

CASES = json.loads((Path(__file__).resolve().parents[1] / "specs/cases/last-test-range.json").read_text())
CLOSE = CASES["relative_tolerance"]
QUERY = CASES["query"]
START = date(2025, 1, 1)


def near(expected):
    return pytest.approx(expected, rel=CLOSE, abs=CLOSE)


def pump_test(row):
    return PumpedWellTest(**{**row, "date": date.fromisoformat(row["date"])})


def declared():
    data = QUERY["misses"]
    return lt.PastMisses(
        quantity=data["quantity"], age_limits_days=tuple(data["age_limits_days"]),
        misses=tuple(lt.PastMiss(**{**m, "date": date.fromisoformat(m["date"])})
                     for m in data["misses"]))


def question(**changes):
    args = {"tests": QUERY["tests"], "well": QUERY["well"], "as_of": QUERY["as_of"],
            "speed_rpm": QUERY["speed_rpm"], "level": QUERY["level"], **changes}
    args["tests"] = [pump_test(row) for row in args["tests"]]
    args["as_of"] = date.fromisoformat(args["as_of"])
    return args


def code_of(function, *args, **kwargs):
    with pytest.raises(wellkit.WellkitError) as error:
        function(*args, **kwargs)
    return error.value.code


def steady(wells=12, tests=6, gap=10, **extra):
    """Wells tested every ``gap`` days whose rate rises 1 % per test."""
    return {f"w{i}": [PumpedWellTest(date=START + timedelta(gap * k), speed_rpm=100,
                                  liquid_without_diluent_stb_day=100 * 1.01 ** k, **extra)
                      for k in range(tests)] for i in range(wells)}


def test_learned_misses_match_the_hand_history():
    case = CASES["learn"]
    history = [pump_test(row) for row in case["history"]]
    misses = lt.learn_misses({f"w{i}": history for i in range(case["wells"])},
                             quantity=case["quantity"], age_limits_days=case["age_limits_days"])
    expected = case["misses_per_well"]
    assert len(misses.misses) == case["wells"] * len(expected)
    for got, want in zip(misses.misses[:len(expected)], expected):
        assert (got.date.isoformat(), got.age_days) == (want["date"], want["age_days"])
        assert got.log_miss == near(want["log_miss"])


def test_range_next_test_and_surprise():
    misses = declared()
    now = lt.rate_now(misses=misses, **question())
    for name, value in QUERY["rate_now"].items():
        assert getattr(now, name) == near(value)
    assert now.diagnostics == ("speed_changed", "last_test_not_judged")

    due = QUERY["next_test_due"]
    args = question()
    args.pop("speed_rpm")
    plan = lt.next_test_due(misses=misses, max_relative_width=due["max_relative_width"], **args)
    assert (plan.after_days, plan.due_date.isoformat()) == (due["after_days"], due["due_date"])
    assert [r.relative_width for r in plan.ranges] == near(due["relative_widths"])
    wide = lt.next_test_due(misses=misses, max_relative_width=2, **args)
    assert (wide.after_days, wide.diagnostics, wide.known_through_days) == (None, ("within_limit",), 90)

    for case in QUERY["new_tests"]:
        new = PumpedWellTest(date=args["as_of"], speed_rpm=150,
                          liquid_without_diluent_stb_day=case["liquid_without_diluent_stb_day"])
        seen = lt.compare_new_test(args["tests"], new, misses=misses, well="new", level=0.8)
        assert seen.p_value == near(case["p_value"])
        assert seen.outside_range is case["outside_range"]
        assert seen.outside_range is not (seen.expected.low <= seen.observed <= seen.expected.high)


@pytest.mark.parametrize("case", CASES["rejections"], ids=lambda c: c["id"])
def test_refusals_of_rate_now(case):
    args = question(**case["change"])
    assert code_of(lt.rate_now, misses=declared(), **args) == case["code"]


def test_learning_refusals():
    wells = steady()
    learn = lambda w, **k: code_of(lt.learn_misses, w, **{"quantity": "liquid_without_diluent",
                                                          "age_limits_days": (30,), **k})
    assert learn(steady(wells=9)) == "too_few_misses"          # 45 misses, 9 wells
    assert learn(steady(wells=12, tests=3)) == "too_few_misses"  # 24 misses
    assert learn(wells, quantity="water") == "invalid_option"
    assert learn(wells, age_limits_days=(30, 30)) == "invalid_age_limits"
    assert learn({}) == "invalid_wells"
    assert learn({"a": list(reversed(wells["w0"]))}) == "unordered_tests"
    assert learn({"a": [object()]}) == "invalid_tests"
    assert code_of(lt.rate_now, [], misses="x", well="a", as_of=START, speed_rpm=1,
                   level=0.8) == "invalid_misses"


def test_the_refusal_of_a_quantity_lists_every_quantity():
    with pytest.raises(wellkit.WellkitError) as error:
        lt.suggest_age_limits(steady(), quantity="water", most_classes=1)
    for name in ("liquid_without_diluent", "liquid_with_diluent", "oil", "intake_pressure"):
        assert f"'{name}'" in str(error.value)


def test_rejected_and_incomplete_tests():
    wells = steady()
    misses = lt.learn_misses(wells, quantity="liquid_without_diluent", age_limits_days=(30,))
    tests = [*wells["w0"],
             PumpedWellTest(date=START + timedelta(60), speed_rpm=100, liquid_without_diluent_stb_day=300,
                         valid=False),
             PumpedWellTest(date=START + timedelta(70), liquid_without_diluent_stb_day=50)]
    now = lt.rate_now(tests, misses=misses, well="w0", as_of=START + timedelta(75),
                      speed_rpm=100, level=0.8)
    assert now.test_value == wells["w0"][-1].liquid_without_diluent_stb_day
    assert (now.age_days, now.valid_age_days) == (25, 25)
    assert now.diagnostics == ("later_test_skipped", "own_well_in_range")


def test_a_rejected_test_predicts_no_other_and_can_itself_be_judged():
    wells = steady()
    misses = lt.learn_misses(wells, quantity="liquid_without_diluent", age_limits_days=(30,))
    rejected = PumpedWellTest(date=START + timedelta(55), speed_rpm=100,
                              liquid_without_diluent_stb_day=300, valid=False)
    after = PumpedWellTest(date=START + timedelta(60), speed_rpm=100, liquid_without_diluent_stb_day=106)
    options = {"misses": misses, "well": "w0", "level": 0.8}
    alone = lt.compare_new_test(wells["w0"], after, **options)
    assert lt.compare_new_test([*wells["w0"], rejected], after, **options) == alone
    judged = lt.compare_new_test(wells["w0"], rejected, **options)
    assert judged.observed == 300 and judged.outside_range
    with_it = {**wells, "w0": [*wells["w0"], rejected]}
    assert lt.learn_misses(with_it, quantity="liquid_without_diluent",
                           age_limits_days=(30,)) == misses
    with pytest.raises(wellkit.WellkitError) as error:
        lt.rate_now([rejected], misses=misses, well="w0", as_of=START + timedelta(60),
                    speed_rpm=100, level=0.8)
    assert error.value.code == "no_test" and "no valid test" in str(error.value)


def test_a_well_does_not_judge_a_test_with_its_own_miss():
    wells = steady()
    odd = PumpedWellTest(date=START + timedelta(60), speed_rpm=100, liquid_without_diluent_stb_day=500)
    wells["w0"] = [*wells["w0"], odd]
    misses = lt.learn_misses(wells, quantity="liquid_without_diluent", age_limits_days=(30,))
    seen = lt.compare_new_test(wells["w0"][:-1], odd, misses=misses, well="w0", level=0.8)
    assert seen.expected.past_misses == len(misses.misses) - 1
    assert seen.expected.own_well_misses == 5
    assert "own_misses_left_out" in seen.expected.diagnostics
    assert seen.outside_range
    early = lt.rate_now(wells["w0"][:2], misses=misses, well="w0", as_of=START + timedelta(10),
                        speed_rpm=100, level=0.8)
    assert early.own_well_misses == 1


def test_intake_pressure_is_not_scaled_with_speed():
    wells = {name: [PumpedWellTest(date=t.date, pressure_basis="gauge",
                                  intake_pressure_psi=10 * t.liquid_without_diluent_stb_day)
                    for t in rows] for name, rows in steady().items()}
    misses = lt.learn_misses(wells, quantity="intake_pressure", age_limits_days=(30,))
    now = lt.rate_now(wells["w0"], misses=misses, well="w0", as_of=START + timedelta(60),
                      speed_rpm=None, level=0.8)
    assert now.value == wells["w0"][-1].intake_pressure_psi
    assert now.low == near(now.value * 1.01) and now.high == near(now.value * 1.01)


def test_a_class_without_enough_misses_stops_the_next_test_answer():
    wells = steady()
    misses = lt.learn_misses(wells, quantity="liquid_without_diluent", age_limits_days=(30, 90))
    plan = lt.next_test_due(wells["w0"], misses=misses, well="w0", as_of=START + timedelta(60),
                            max_relative_width=0.5, level=0.8)
    assert (plan.after_days, plan.known_through_days, plan.diagnostics) == (None, 30, ("too_few_misses",))
    assert plan.ranges[1].relative_width is None
    assert code_of(lt.rate_now, wells["w0"], misses=misses, well="w0",
                   as_of=START + timedelta(100), speed_rpm=100, level=0.8) == "too_few_misses"


def test_call_and_saved_form():
    misses = declared()
    result = wellkit.call("last_test.rate_now", {
        "tests": wellkit.to_dict(question()["tests"]), "misses": wellkit.to_dict(misses),
        "well": "new", "as_of": QUERY["as_of"], "speed_rpm": 150, "level": 0.8})
    assert result["ok"], result
    assert wellkit.from_dict(result["result"]) == lt.rate_now(misses=misses, **question())
    assert wellkit.loads(wellkit.dumps(misses)) == misses


@pytest.mark.parametrize("sigma", [0.05, 0.3])
def test_coverage_on_exchangeable_errors(sigma):
    """Skewed, heavy-tailed independent errors: the 80 % range holds the next test 80 % of the time."""
    rng = random.Random(7)

    def walk(count):
        rows, rate = [], 100.0
        for k in range(count):
            rate *= math.exp(sigma * (rng.expovariate(1) - 1) / max(rng.random(), 0.3))
            rows.append(PumpedWellTest(date=START + timedelta(10 * k), speed_rpm=100,
                                    liquid_without_diluent_stb_day=rate))
        return rows

    misses = lt.learn_misses({f"c{i}": walk(11) for i in range(200)}, quantity="liquid_without_diluent",
                             age_limits_days=(30,))
    hits = 0
    for i in range(2000):
        rows = walk(2)
        now = lt.rate_now(rows[:1], misses=misses, well=f"t{i}", as_of=rows[1].date,
                          speed_rpm=100, level=0.8)
        hits += now.low <= rows[1].liquid_without_diluent_stb_day <= now.high
    assert 0.77 <= hits / 2000 <= 0.83


def test_a_stale_well_is_not_reported_as_within_the_limit():
    wells = steady()
    misses = lt.learn_misses(wells, quantity="liquid_without_diluent", age_limits_days=(90,))
    args = {"misses": misses, "well": "w0", "level": 0.8}
    last = wells["w0"][-1].date
    assert lt.next_test_due(wells["w0"], as_of=last + timedelta(90), max_relative_width=3,
                            **args).diagnostics == ("within_limit",)
    assert code_of(lt.next_test_due, wells["w0"], as_of=last + timedelta(91),
                   max_relative_width=3, **args) == "stale_test"
    # A width already exceeded is still an answer: the test was due long ago.
    overdue = lt.next_test_due(wells["w0"], as_of=last + timedelta(651),
                               max_relative_width=1e-20, **args)
    assert overdue.due_date is not None and overdue.due_date <= last + timedelta(90)


def test_exact_duplicate_rows_count_once():
    wells = steady(wells=10, tests=3)                         # 20 misses, one short of a range
    twice = {name: [row for row in rows for _ in range(2)] for name, rows in wells.items()}
    assert code_of(lt.learn_misses, twice, quantity="liquid_without_diluent",
                   age_limits_days=(30,)) == "too_few_misses"
    wells = steady()
    twice = {name: [row for row in rows for _ in range(2)] for name, rows in wells.items()}
    learn = lambda w: lt.learn_misses(w, quantity="liquid_without_diluent", age_limits_days=(30,))
    assert learn(twice) == learn(wells)


def with_gaps(every):
    """15 wells, 8 tests each ``every`` days apart."""
    return {f"w{i:02d}": [PumpedWellTest(well=f"w{i:02d}", date=START + timedelta(every * k),
                                         speed_rpm=100,
                                         liquid_without_diluent_stb_day=100 + (i * 7 + k * 13) % 11)
                          for k in range(8)] for i in range(15)}


def test_readings_of_zero_are_counted_and_left_out():
    wells = with_gaps(20)
    wells["w00"].append(PumpedWellTest(date=START + timedelta(200), speed_rpm=100,
                                       liquid_without_diluent_stb_day=0))
    misses = lt.learn_misses(wells, quantity="liquid_without_diluent", age_limits_days=(30,))
    assert misses.values_not_positive == 1 and len(misses.misses) == 105


def test_the_empty_age_class_is_named():
    wells = with_gaps(20)
    misses = lt.learn_misses(wells, quantity="liquid_without_diluent",
                             age_limits_days=(30, 120, 480))
    with pytest.raises(wellkit.WellkitError) as error:
        lt.rate_now(wells["w00"], misses=misses, well="new",
                    as_of=wells["w00"][-1].date + timedelta(100), speed_rpm=100, level=0.8)
    assert "31 to 120 days" in str(error.value) and "has 0 past misses" in str(error.value)
    assert "0 to 30 days has 105 from 15 wells" in str(error.value)


def test_age_classes_from_the_spacing_of_the_tests():
    wells = {**with_gaps(20), **{f"slow{k}": v for k, v in with_gaps(90).items()}}
    wells = {name: [PumpedWellTest(date=t.date, speed_rpm=100,
                                   liquid_without_diluent_stb_day=t.liquid_without_diluent_stb_day)
                    for t in rows] for name, rows in wells.items()}
    limits = lt.suggest_age_limits(wells, quantity="liquid_without_diluent", most_classes=4)
    assert limits == (20, 90)
    lt.learn_misses(wells, quantity="liquid_without_diluent", age_limits_days=limits)


def test_batch_answers_each_well():
    wells = with_gaps(20)
    misses = lt.learn_misses(wells, quantity="liquid_without_diluent", age_limits_days=(30,))
    wells["old"] = [PumpedWellTest(date=date(2020, 1, 1), speed_rpm=100,
                                   liquid_without_diluent_stb_day=50)]
    wells["blank"] = [PumpedWellTest(date=START)]
    asked = START + timedelta(150)
    rows = {r.well: r for r in lt._rates_now(wells, misses=misses, as_of=asked,
                                            speed_rpm={"w00": 120}, speed_otherwise="last_test",
                                            level=0.8)}
    assert rows["old"].status == "stale_test" and rows["old"].rate_now is None
    assert rows["blank"].status == "no_test"
    assert rows["w00"].speed_source == "given" and rows["w01"].speed_source == "last_test"
    assert rows["w01"].rate_now == lt.rate_now(wells["w01"], misses=misses, well="w01",
                                               as_of=asked, speed_rpm=100, level=0.8)
    refused = lt._rates_now(wells, misses=misses, as_of=asked, speed_rpm={},
                           speed_otherwise="refuse", level=0.8)
    assert {r.status for r in refused} >= {"invalid_speed"}
