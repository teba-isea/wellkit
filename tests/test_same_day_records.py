"""Two different records of one well and date are refused or resolved, in any order."""

from datetime import date, timedelta
from itertools import permutations

import pytest

from wellkit import WellkitError, changes, diluent_plan, last_test, pumped_test as pt, quality


def _test(day, liquid=200.0, **kwargs):
    values = dict(well="w", date=date(2024, 1, 1) + timedelta(day), speed_rpm=100,
                  liquid_without_diluent_stb_day=liquid, oil_rate_stb_day=liquid - 20,
                  water_rate_stb_day=20.0, liquid_with_diluent_stb_day=liquid + 50,
                  diluent_rate_stb_day=50.0, diluent_injection="below_pump",
                  intake_pressure_psi=300.0, pressure_basis="absolute",
                  volumetric_efficiency=0.6)
    return pt.PumpedWellTest(**{**values, **kwargs})


HISTORY = tuple(_test(30 * k, 300.0 + k % 3) for k in range(5))
TWO = (_test(150, 305.0), _test(150, 60.0))
AS_OF = date(2024, 6, 15)
ERRORS = {"liquid_with_diluent_stb_day": 0.05, "water_fraction": 0.05, "speed_rpm": 0.01,
          "diluent_rate_stb_day": 0.05, "displacement_bbl_day_per_rpm": 0.01}


def _misses():
    wells = {f"w{i}": tuple(_test(30 * k, 300.0 + (i + k) % 5) for k in range(6))
             for i in range(12)}
    return last_test.learn_misses(wells, quantity="liquid_without_diluent", age_limits_days=(31,))


def _orders():
    return [HISTORY + pair for pair in permutations(TWO)]


def _both(run):
    found = [run(tests) for tests in _orders()]
    assert found[0] == found[1]
    return found[0]


def test_current_rate_and_latest_comparison_refuse():
    misses = _misses()
    now = _both(lambda t: last_test._rates_now({"w": t}, misses=misses, as_of=AS_OF, speed_rpm={},
                                             speed_otherwise="last_test", level=0.8)[0])
    assert now.status == "conflicting_tests" and "2024-05-30" in now.reason


def test_change_and_diluent_plan_refuse():
    change = _both(lambda t: changes._explain_latest(
        {"w": t}, as_of=AS_OF, min_days=10, max_days=90, maximum_test_age_days=90,
        balance_tolerance=0.05, relative_errors=ERRORS)[0])
    plan = _both(lambda t: diluent_plan._well_diluents(
        {"w": t}, crude_api=8.5, diluent_api=47, as_of=AS_OF, maximum_test_age_days=90)[0])
    assert {change.status, plan.status} == {"conflicting_tests"}


def test_a_rejected_twin_resolves_to_the_valid_record():
    tests = (*HISTORY, _test(150, 60.0, valid=False), _test(150, 305.0))
    rows = [last_test._rates_now({"w": order}, misses=_misses(), as_of=AS_OF, speed_rpm={},
                                speed_otherwise="last_test", level=0.8)[0]
            for order in (tests, (*HISTORY, tests[-1], tests[-2]))]
    assert rows[0] == rows[1]
    assert (rows[0].status, rows[0].rate_now.test_value) == ("ok", 305.0)


def test_an_old_conflict_is_left_out_of_learning_and_pairs_in_any_order():
    old = (_test(15, 280.0), _test(15, 90.0))
    learned = [last_test.learn_misses(
        {f"w{i}": tuple(sorted((*HISTORY, *pair), key=lambda t: t.date)) for i in range(12)},
        quantity="liquid_without_diluent", age_limits_days=(31,))
        for pair in permutations(old)]
    assert learned[0] == learned[1]
    assert learned[0].dates_conflicting == 12
    repeated = [quality.repeatability(
        {"w": tuple(sorted((*HISTORY, *pair), key=lambda t: t.date))}, max_days=45,
        max_speed_change_fraction=0.02) for pair in permutations(old)]
    assert repeated[0] == repeated[1]


def test_a_single_record_call_is_not_affected():
    with pytest.raises(WellkitError) as error:
        last_test.rate_now(HISTORY + TWO, misses=_misses(), well="w", as_of=AS_OF, speed_rpm=100,
                           level=0.8)
    assert error.value.code == "conflicting_tests"
