"""Contract quality: published data, closed forms and properties of the flags."""

import json
import math
import random
from datetime import date, timedelta
from fractions import Fraction
from math import log
from pathlib import Path

import pytest

import wellkit
from wellkit import changes, pumped_test, quality

CASES = json.loads((Path(__file__).resolve().parents[1] / "specs/cases/quality.json").read_text())
PUBLISHED = CASES["published"]


def days(values, step=1):
    return [(date(2024, 1, 1) + timedelta(step * i), v) for i, v in enumerate(values)]


def codes(report):
    return sorted(flag.code for flag in report.flags)


@pytest.mark.parametrize("case", CASES["rows"], ids=lambda c: c["id"])
def test_identities_flag_what_breaks_them(case):
    rate = case.get("efficiency_rate")
    report = quality.check_tests([pumped_test.PumpedWellTest(**case["test"])], balance_tolerance=0.01,
                                 efficiency_rate=rate, efficiency_tolerance=0.01 if rate else None)
    assert codes(report) == sorted(case["codes"])


@pytest.mark.parametrize("case", CASES["rejections"], ids=lambda c: c["id"])
def test_rejections(case):
    if case["operation"] == "check_tests":
        with pytest.raises(wellkit.WellkitError) as error:
            quality.check_tests(**case["arguments"])
        assert error.value.code == case["code"]
    else:
        result = wellkit.call(f"quality.{case['operation']}", case["arguments"])
        assert not result["ok"] and result["error"]["code"] == case["code"]


def test_duplicates_conflicts_and_limits():
    day = date(2024, 1, 1)
    first = pumped_test.PumpedWellTest(date=day, oil_rate_stb_day=10)
    report = quality.check_tests([first, first, pumped_test.PumpedWellTest(date=day, oil_rate_stb_day=11)],
                                 balance_tolerance=0, limits={"oil_rate_stb_day": (None, 10.5)})
    assert [(f.index, f.code) for f in report.flags] == [
        (0, "conflicting_rows"), (1, "duplicate_row"), (2, "above_limit"), (2, "conflicting_rows")]


def test_stale_unit_slip_and_duplicate_in_a_series():
    rows = days([50, 51, 49, 500, 50, 52, 52, 52, 48, 0, 0, 0])
    rows.append(rows[0])
    report = quality.check_series(rows, stale_count=3, slip_window_days=10, slip_tolerance_decades=0.1)
    assert [(f.index, f.code) for f in report.flags] == [
        (3, "unit_slip"), (6, "stale_value"), (7, "stale_value"), (12, "duplicate_row")]
    assert report.flags[0].limit == 50.5  # median of the neighbours, by hand


def test_cobb_nile_change_point():
    nile = PUBLISHED["nile"]
    rows = [(date(nile["first_year"] + i, 1, 1), v) for i, v in enumerate(nile["flow"])]
    events = quality.find_level_shifts(rows, trend="level", scale="linear",
                                       false_alarm_rate=0.01).events
    assert [e.date.year for e in events] == [nile["first_year_of_new_level"]]


def _least_squares(x, y):
    """Exact rational normal equations: the oracle for the fits."""
    x, y = [Fraction(str(v)) for v in x], [Fraction(str(v)) for v in y]
    mean_x, mean_y = sum(x) / len(x), sum(y) / len(y)
    slope = sum((a - mean_x) * (b - mean_y) for a, b in zip(x, y)) / sum((a - mean_x) ** 2 for a in x)
    return float(slope), float(mean_y - slope * mean_x)


def test_anscombe_third_set():
    data = PUBLISHED["anscombe_3"]
    x, y, wrong = data["x"], data["y"], data["wrong_point"]
    slope, intercept = _least_squares(x[:wrong] + x[wrong + 1:], y[:wrong] + y[wrong + 1:])
    ransac = quality.fit_line(x, y, method="ransac")
    assert wrong not in ransac.inliers and len(ransac.inliers) == 10
    assert (ransac.slope, ransac.intercept) == pytest.approx((slope, intercept), rel=1e-12)
    theil = quality.fit_line(x, y, method="theil_sen")
    assert theil.slope == pytest.approx(slope, abs=2e-3)
    assert _least_squares(x, y)[0] > 0.49


def test_telephone_calls_with_a_third_of_mixed_units():
    data = PUBLISHED["telephone_calls"]
    years, calls = data["year"], data["calls"]
    clean = [i for i, year in enumerate(years) if 1900 + year not in data["mixed_units"]]
    fit = quality.fit_line(years, calls, method="ransac")
    slope, _ = _least_squares([years[i] for i in clean], [calls[i] for i in clean])
    assert set(fit.inliers) <= set(range(24)) - set(range(14, 21))
    assert fit.slope == pytest.approx(slope, rel=0.1)
    assert abs(fit.slope - slope) < abs(quality.fit_line(years, calls, method="theil_sen").slope - slope)


@pytest.mark.parametrize("method", ["theil_sen", "ransac"])
def test_exact_line_and_units(method):
    x = [0, 1, 2, 5, 9, 12]
    y = [3 - 2 * v for v in x]
    fit = quality.fit_line(x, y, method=method)
    assert (fit.slope, fit.intercept) == pytest.approx((-2, 3))
    scaled = quality.fit_line([10 * v for v in x], [1000 * v for v in y], method=method)
    assert (scaled.slope, scaled.intercept) == pytest.approx((-200, 3000))


def noisy_history():
    rng = random.Random(7)
    ages = sorted(rng.sample(range(600), 50))
    values = [200 * math.exp(-0.0005 * a + rng.gauss(0, 0.04)) * (1.5 if a >= 300 else 1) for a in ages]
    values[10] *= 10
    values[20] = 0
    values[35] *= 0.5
    return [(date(2024, 1, 1) + timedelta(a), v) for a, v in zip(ages, values)]


OPTIONS = {"stopped_at_or_below": 0, "half_window_days": 90, "trend": "line", "scale": "log",
           "false_alarm_rate": 0.01, "slip_tolerance_decades": 0.15}


def test_review_separates_errors_from_events():
    rows = noisy_history()
    shift = next(d for d, _ in rows if (d - date(2024, 1, 1)).days >= 300)
    before = list(rows)
    review = quality.review_series(rows, **OPTIONS, declared=[(shift - timedelta(1), "speed change")])
    assert rows == before and [(r.date, r.value) for r in review.rows] == rows
    reasons = {r.index: r.reasons for r in review.rows if not r.use}
    assert reasons[10] == ("unit_slip",) and reasons[20] == ("stopped",) and reasons[35] == ("outlier",)
    shifts = [e for e in review.events if e.kind == "level_shift"]
    assert [(e.date, e.explained_by) for e in shifts] == [(shift, "speed change")]
    assert [e.kind for e in review.events if e.kind != "level_shift"] == ["stop", "restart"]
    assert len(review.used) == 50 - len(reasons)
    assert wellkit.from_dict(wellkit.to_dict(review)) == review


def test_order_and_units_do_not_change_the_flags():
    rows = noisy_history()
    base = quality.review_series(rows, **OPTIONS)
    order = list(range(len(rows)))
    random.Random(1).shuffle(order)
    shuffled = quality.review_series([rows[i] for i in order], **OPTIONS)
    assert {(order[f.index], f.code) for f in shuffled.flags} == {(f.index, f.code) for f in base.flags}
    assert shuffled.used == base.used
    scaled = quality.review_series([(d, 0.158987294928 * v) for d, v in rows], **OPTIONS)
    assert [(r.use, r.reasons) for r in scaled.rows] == [(r.use, r.reasons) for r in base.rows]


@pytest.mark.parametrize("trend", ["level", "line"])
def test_declared_false_alarm_rate(trend):
    rng = random.Random(3)
    flagged = judged = 0
    for _ in range(30):
        ages = sorted(rng.sample(range(900), 45))
        slope = 0.02 if trend == "line" else 0
        report = quality.find_outliers(
            [(date(2024, 1, 1) + timedelta(a), slope * a + rng.gauss(0, 1)) for a in ages],
            half_window_days=150, trend=trend, scale="linear", false_alarm_rate=0.05)
        flagged += len(report.flags)
        judged += report.rows - len(report.unjudged)
    assert 0.03 < flagged / judged < 0.07


def test_stops_and_gaps():
    rows = days([5, 0, None, 0, 4], step=10) + [(date(2024, 6, 1), 4)]
    events = quality.find_stops(rows, stopped_at_or_below=0, max_gap_days=60).events
    assert [(e.kind, e.date.month, e.before) for e in events] == [
        ("stop", 1, 5), ("restart", 2, 0), ("gap", 6, 112)]


def test_numpy_numbers_are_read_as_numbers():
    numpy = pytest.importorskip("numpy")
    fit = quality.fit_line(numpy.arange(5.0), 2 * numpy.arange(5.0), method="theil_sen")
    assert fit.slope == 2


def test_a_rule_failing_in_most_rows_is_one_definition_mismatch():
    percent = [pumped_test.PumpedWellTest(water_rate_stb_day=40, liquid_without_diluent_stb_day=100, water_cut=40)] * 9
    good = pumped_test.PumpedWellTest(water_rate_stb_day=40, liquid_without_diluent_stb_day=100, water_cut=0.4)
    negative = pumped_test.PumpedWellTest(oil_rate_stb_day=-1)
    rows = [*percent, good, negative]
    plain = quality.check_tests(rows, balance_tolerance=0.01)
    assert plain.mismatches == () and len(plain.flags) == 19
    report = quality.check_tests(rows, balance_tolerance=0.01, mismatch_share=0.5)
    assert codes(report) == ["negative_value"]
    assert [(m.code, m.rows_checked, m.indices, m.median_ratio) for m in report.mismatches] == [
        ("water_cut_above_one", 10, tuple(range(9)), 40), ("water_cut_mismatch", 10, tuple(range(9)), 100)]
    # Too few rows to speak of a column, or a failing share that is not above the one given.
    for options in ({"mismatch_min_rows": 11}, {"mismatch_share": 0.9}):
        kept = quality.check_tests(rows, balance_tolerance=0.01, **({"mismatch_share": 0.5} | options))
        assert kept == plain
    assert wellkit.from_dict(wellkit.to_dict(report)) == report


def test_ranked_puts_physical_bounds_before_contradictions():
    report = quality.check_tests(
        [pumped_test.PumpedWellTest(oil_rate_stb_day=60, water_rate_stb_day=40, liquid_without_diluent_stb_day=90), pumped_test.PumpedWellTest(volumetric_efficiency=1.2)],
        balance_tolerance=0.01)
    assert [(f.code, f.rank) for f in report.ranked] == [
        ("efficiency_above_maximum", 1), ("liquid_balance", 3)]


def test_one_call_can_take_many_wells():
    day = date(2024, 1, 1)
    rows = [pumped_test.PumpedWellTest(date=day, well=name, oil_rate_stb_day=rate) for name, rate in (("a", 1), ("b", 2), ("b", 2))]
    report = quality.check_tests(rows, balance_tolerance=0)
    assert [(f.index, f.code) for f in report.flags] == [(2, "duplicate_row")]


def test_repeatability_from_close_tests():
    def test(day, oil, speed=100):
        return pumped_test.PumpedWellTest(date=date(2026, 1, 1) + timedelta(day), speed_rpm=speed,
                                          oil_rate_stb_day=oil, water_rate_stb_day=10)

    # 12 tests a week apart, oil alternating 100 and 110: every log ratio is ln 1.1.
    wells = {"a": [test(7 * k, 100 if k % 2 else 110) for k in range(12)],
             "b": [test(0, 100), test(200, 300), test(207, 100, speed=150)]}
    rows = {r.quantity: r for r in quality.repeatability(wells, max_days=15,
                                                         max_speed_change_fraction=0.02)}
    assert rows["oil"].pairs == 11 and rows["oil"].wells == 1
    assert rows["oil"].relative_error == pytest.approx(1.4826 * log(1.1) / 2 ** 0.5)
    assert rows["water"].relative_error == 0
    assert rows["intake_pressure"].relative_error is None and rows["intake_pressure"].pairs == 0
    with pytest.raises(wellkit.WellkitError) as error:
        changes.relative_errors(tuple(rows.values()), speed=0.01, displacement=0.03)
    assert error.value.code == "too_few_pairs"


def rounded(mean, sd, seed, rows=60, step=1.0, jump=0.0):
    rng = random.Random(seed)
    return days([step * round((rng.gauss(mean, sd) + (jump if i >= rows // 2 else 0)) / step)
                 for i in range(rows)])


@pytest.mark.parametrize("mean, sd", [(100.3, 0.4), (100.4, 0.3), (100.0, 0.6), (100.45, 0.1)])
@pytest.mark.parametrize("trend", ["level", "line"])
def test_rounding_is_not_a_level_shift(mean, sd, trend):
    split = sum(bool(quality.find_level_shifts(rounded(mean, sd, seed), trend=trend, scale="linear",
                                               false_alarm_rate=0.01).events) for seed in range(100))
    assert split <= 4  # 1 expected at the declared rate; 4 is its 99.6 % point


@pytest.mark.parametrize("sd", [0.1, 0.4, 2.0])
def test_a_true_step_in_rounded_data_is_still_found(sd):
    for seed in range(20):
        rows = rounded(100.3, sd, seed, jump=max(2.0, 3 * sd))
        events = quality.find_level_shifts(rows, trend="level", scale="linear",
                                           false_alarm_rate=0.01).events
        assert any(abs((e.date - rows[30][0]).days) <= 2 for e in events), seed


def test_review_calls_a_negative_rate_impossible_not_a_stop():
    rows = days([100, 101, 99, 102, -50, 100, 98, 101, 100, 99])
    review = quality.review_series(rows, stopped_at_or_below=0, half_window_days=20, trend="level",
                                   scale="linear", false_alarm_rate=0.01)
    assert review.rows[4].reasons == ("below_limit",) and review.events == ()


@pytest.mark.parametrize("call", [
    lambda: quality.check_tests([pumped_test.PumpedWellTest(oil_rate_stb_day=10**400)], balance_tolerance=0),
    lambda: quality.check_series(days([10**400])),
    lambda: quality.fit_line([1, 2, 3], [1, 2, 10**400], method="theil_sen")])
def test_a_number_beyond_float_range_is_a_wellkit_error(call):
    with pytest.raises(wellkit.WellkitError):
        call()


@pytest.mark.parametrize("slope, sd", [(0.02, 0.05), (0.05, 0.2), (0.1, 0.3)])
def test_a_rounded_trend_is_not_a_level_shift(slope, sd):
    split = 0
    for seed in range(40):
        rng = random.Random(seed)
        rows = days([float(round(rng.gauss(100.3, sd) + slope * i)) for i in range(60)])
        split += bool(quality.find_level_shifts(rows, trend="line", scale="linear",
                                                false_alarm_rate=0.01).events)
    assert split <= 4  # measured 0 to 5 % on these; without the rule almost every series split
