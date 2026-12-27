"""A latest test that does not fit the well's own past is named, never hidden or replaced."""

from datetime import date, timedelta

import pytest

from wellkit import last_test, pumped_test as pt, quality


def _test(well, k, liquid):
    return pt.PumpedWellTest(well=well, date=date(2024, 1, 1) + timedelta(30 * k), speed_rpm=150,
                             liquid_without_diluent_stb_day=liquid,
                             displacement_bbl_day_per_rpm=5)


def _wells(last=None, count=12):
    wells = {f"w{i:02d}": [_test(f"w{i:02d}", k, 450.0 + (i + k) % 5 * 3) for k in range(count)]
             for i in range(12)}
    if last is not None:
        wells["w00"][-1] = _test("w00", count - 1, last)
    return wells


def _now(wells):
    misses = last_test.learn_misses(wells, quantity="liquid_without_diluent",
                                    age_limits_days=(31,))
    return last_test._rates_now(wells, misses=misses, as_of=date(2024, 12, 1), speed_rpm={},
                               speed_otherwise="last_test", level=0.8)


def test_a_latest_test_outside_its_range_is_named_and_the_number_kept():
    row = _now(_wells(last=72.0))[0]
    assert row.status == "ok"
    assert row.rate_now.value == pytest.approx(72.0)
    assert "last_test_outside_expected_range" in row.rate_now.diagnostics
    assert row.rate_now.last_test_expected_low > 400.0
    assert "changed" in row.reason and "wrong" in row.reason


def test_a_latest_test_inside_its_range_is_not_named():
    row = _now(_wells())[1]
    assert not {d for d in row.rate_now.diagnostics if d.startswith("last_test_")}
    assert row.reason is None


def test_a_latest_test_with_no_earlier_one_is_said_to_be_unjudged():
    wells = _wells()
    wells["w00"] = wells["w00"][-1:]
    row = _now(wells)[0]
    assert "last_test_not_judged" in row.rate_now.diagnostics
    assert "could not be judged" in row.reason


def _check(rates, **kwargs):
    tests = [_test("w", k, rate) for k, rate in enumerate(rates)]
    return quality.check_tests(tests, balance_tolerance=0.05,
                               efficiency_rate="liquid_without_diluent_stb_day",
                               efficiency_tolerance=0.1, **kwargs)


def test_efficiency_far_below_the_wells_own_past_is_flagged():
    report = _check([450, 460, 455, 448, 72])
    assert [(f.index, f.code, f.severity) for f in report.flags] == [
        (4, "efficiency_far_below_own_past", "suspect")]
    assert report.efficiency_not_judged == ()


def test_the_flag_can_be_turned_off_and_a_new_pump_starts_afresh():
    assert not _check([450, 460, 455, 448, 72], low_efficiency_share=None).flags
    tests = [_test("w", k, 450) for k in range(4)]
    tests.append(pt.PumpedWellTest(well="w", date=date(2024, 8, 1), speed_rpm=150,
                                   liquid_without_diluent_stb_day=200,
                                   displacement_bbl_day_per_rpm=10))
    report = quality.check_tests(tests, balance_tolerance=0.05,
                                 efficiency_rate="liquid_without_diluent_stb_day",
                                 efficiency_tolerance=0.1)
    assert not report.flags
    assert report.efficiency_not_judged == (4,)


def test_a_latest_test_without_enough_past_is_listed_as_not_judged():
    assert _check([450, 72]).efficiency_not_judged == (1,)


def test_outliers_say_when_the_latest_value_was_not_judged():
    series = [(date(2024, 1, 1) + timedelta(30 * k), 450.0 + k % 3) for k in range(12)]
    short = quality.find_outliers(series, half_window_days=90, trend="line", scale="log",
                                  false_alarm_rate=0.01)
    wide = quality.find_outliers(series, half_window_days=365, trend="line", scale="log",
                                 false_alarm_rate=0.01)
    assert short.latest_unjudged == 11
    assert wide.latest_unjudged is None
