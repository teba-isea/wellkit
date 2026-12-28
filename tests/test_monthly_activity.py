import calendar
import dataclasses
import statistics
import wellkit
import json
import subprocess
import sys
from calendar import monthrange
from datetime import date, datetime
from math import inf, nan
from pathlib import Path

import pytest

from wellkit import WellkitError, call, decline, dumps, loads, production, to_dict

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "specs/cases/monthly-activity-forecast.json").read_text())


def month(index, first=date(2019, 1, 1)):
    year, number = divmod(first.year * 12 + first.month - 1 + index, 12)
    return date(year, number + 1, 1)


def end(day):
    return day.replace(day=monthrange(day.year, day.month)[1])


def rows(rates, first=date(2019, 1, 1)):
    return [decline.MonthlyVolume(month(i, first), rate * monthrange(month(i, first).year, month(i, first).month)[1])
            for i, rate in enumerate(rates)]


def forecast(history, *, months=3, **options):
    as_of = options.pop("as_of") if "as_of" in options else end(history[-1].month)
    return production.forecast_monthly_with_activity(history, as_of=as_of, months=months, **options)


def near(value):
    return pytest.approx(value, rel=1e-9, abs=0)


@pytest.mark.parametrize("case", CASES["forecast_cases"], ids=lambda case: case["id"])
def test_activity_path_cases(case):
    rates = [rate for count, rate in case["segments"] for _ in range(count)]
    expected = case["expected"]
    result = forecast(rows(rates, date.fromisoformat(case["first_month"])), months=case["months"], weight=1)
    assert result.as_of.isoformat() == expected["as_of"]
    assert result.stop_probability == near(expected["stop_probability"])
    assert result.restart_probability == near(expected["restart_probability"])
    assert result.active_rate_bbl_day == near(expected["active_rate_bbl_day"])
    assert list(result.producing_share) == near(expected["producing_share"])
    assert [row.volume_bbl for row in result.activity_path] == near(expected["activity_path_bbl"])
    if case["segments"][-1][1]:
        assert result.forecast == result.activity_path
    assert ("under_twelve_months" in result.diagnostics) == (expected["months_read"] < 12)
    assert ("activity_horizon_over_12" in result.diagnostics) == (case["months"] > 12)


def record(well, curve, path, observed, issued=date(2023, 12, 31), last=date(2024, 6, 1)):
    return production.PastActivityForecast(well, curve, path, observed, issued, last)


@pytest.mark.parametrize("case", CASES["tune_cases"], ids=lambda case: case["id"])
def test_weight_cases(case):
    tuned = production.tune_activity_weight([record(*row) for row in case["records"]], as_of=date(2024, 6, 30))
    expected = case["expected"]
    assert (tuned.wells, tuned.cases, tuned.months) == (expected["wells"], expected["cases"], 6)
    assert tuned.best_unshrunk == near(expected["best_unshrunk"]) if expected["best_unshrunk"] else tuned.best_unshrunk == 0
    assert tuned.weight == near(expected["weight"])


def test_no_past_forecast_gives_the_default():
    tuned = production.tune_activity_weight([], as_of=date(2024, 6, 30))
    assert (tuned.weight, tuned.months, tuned.wells, tuned.best_unshrunk) == (0.25, None, 0, None)


def test_weight_ends_are_the_two_legs():
    history = rows([100] * 10 + [0, 0] + [80] * 14)
    curve = production.forecast_monthly_with_fallback(history, as_of=end(history[-1].month), months=12,
                                                      method="blended_decline")
    zero, one, default = (forecast(history, months=12, weight=w) for w in (0, 1, 0.25))
    assert zero.forecast == curve.forecast == zero.curve
    assert one.forecast == one.activity_path
    for c, p, mixed in zip(curve.forecast, one.activity_path, default.forecast):
        assert mixed.volume_bbl == pytest.approx(0.75 * c.volume_bbl + 0.25 * p.volume_bbl, rel=1e-12)


def test_share_stays_a_probability_and_tends_to_the_long_run():
    result = forecast(rows([100, 100, 0, 100, 0, 0, 100, 0]), months=600)
    long_run = result.restart_probability / (result.stop_probability + result.restart_probability)
    assert all(0 <= share <= 1 for share in result.producing_share)
    assert result.producing_share[-1] == pytest.approx(long_run, rel=1e-12)


def test_later_months_change_nothing():
    history = rows([100] * 20)
    as_of = end(history[-1].month)
    later = history + rows([0, 9999], month(20))
    assert forecast(later, as_of=as_of) == forecast(history)


def test_gaps_before_the_window_are_allowed():
    history = rows([100] * 80)
    assert forecast(history[:3] + history[10:]) == forecast(history)


@pytest.mark.parametrize("history, options, code", [
    (rows([100] * 20), {"weight": -0.1}, "invalid_weight"),
    (rows([100] * 20), {"weight": 1.01}, "invalid_weight"),
    (rows([100] * 20), {"weight": nan}, "invalid_weight"),
    (rows([100] * 20), {"weight": True}, "invalid_weight"),
    (rows([100, 100, 0, 0]), {}, "insufficient_data"),
    (rows([100] * 8) + rows([100] * 8, month(9)), {}, "missing_month"),
    (rows([100] * 20), {"as_of": date(2020, 9, 30)}, "missing_month"),
    (rows([100] * 5, date(2010, 1, 1)) + rows([0] * 61), {}, "missing_month"),
    (rows([100] * 5) + [decline.MonthlyVolume(month(5), -1)], {}, "invalid_volume"),
    (rows([100] * 5) + [decline.MonthlyVolume(month(5), inf)], {}, "invalid_volume"),
    (rows([100] * 5), {"as_of": date(2019, 5, 30)}, "invalid_month"),
    (rows([100] * 5), {"months": -1}, "invalid_horizon"),
    ([1, 2, 3], {"as_of": date(2019, 5, 31)}, "invalid_observation"),
])
def test_forecast_refusals(history, options, code):
    with pytest.raises(WellkitError) as raised:
        forecast(history, **options)
    assert raised.value.code == code


@pytest.mark.parametrize("past, as_of, code", [
    ([record("A", 1, 1, 1)], date(2024, 5, 31), "invalid_date"),
    ([record("A", 1, 1, 1), record("B", 1, 1, 1, last=date(2024, 3, 1))], date(2024, 6, 30), "invalid_horizon"),
    ([record("A", 1, 1, 1, last=date(2023, 12, 1))], date(2024, 6, 30), "invalid_horizon"),
    ([record("", 1, 1, 1)], date(2024, 6, 30), "invalid_well"),
    ([record("A", -1, 1, 1)], date(2024, 6, 30), "invalid_volume"),
    ([record("A", 1, nan, 1)], date(2024, 6, 30), "invalid_volume"),
    ([record("A", 1, 1, 1, issued=date(2023, 12, 30))], date(2024, 6, 30), "invalid_month"),
    ([record("A", 1, 1, 1, last=date(2024, 6, 30))], date(2024, 6, 30), "invalid_month"),
    ([record("A", 1, 1, 1, issued=datetime(2023, 12, 31))], date(2024, 6, 30), "date_required"),
    ([], datetime(2024, 6, 30), "date_required"),
    ([1], date(2024, 6, 30), "invalid_observation"),
    ([record("A", 1e308, 1e308, 0)] * 2, date(2024, 6, 30), "numeric_range"),
])
def test_tune_refusals(past, as_of, code):
    with pytest.raises(WellkitError) as raised:
        production.tune_activity_weight(past, as_of=as_of)
    assert raised.value.code == code


@pytest.mark.parametrize("histories, months, code", [
    ({"A": rows([100] * 30)}, 0, "invalid_horizon"),
    ([rows([100] * 30)], 6, "invalid_observation"),
    ({1: rows([100] * 30)}, 6, "invalid_well"),
    ({"A": rows([100] * 29) + [decline.MonthlyVolume(month(29), -1)]}, 6, "invalid_volume"),
])
def test_back_forecast_refusals(histories, months, code):
    with pytest.raises(WellkitError) as raised:
        production.back_forecast_activity(histories, as_of=date(2021, 6, 30), months=months)
    assert raised.value.code == code


def test_back_forecast_cutoffs():
    history = rows([100] * 20 + [0] + [100] * 9)
    records = production.back_forecast_activity({"A": history}, as_of=date(2021, 6, 30), months=6).records
    # Every third month back from December 2020, never the stopped month (September 2020).
    assert [r.issued for r in records] == [date(2019, 12, 31), date(2020, 3, 31), date(2020, 6, 30),
                                           date(2020, 12, 31)]
    past = forecast(history[:12], months=6)
    assert records[0].curve_bbl == near(sum(r.volume_bbl for r in past.curve))
    assert records[0].path_bbl == near(sum(r.volume_bbl for r in past.activity_path))
    assert records[0].observed_bbl == sum(r.volume_bbl for r in history[12:18])
    assert production.back_forecast_activity({"A": rows([100] * 5)}, as_of=date(2021, 6, 30), months=6).records == ()


def test_results_save_and_load_and_answer_through_call():
    history = rows([100] * 20)
    result = forecast(history)
    assert loads(dumps(result)) == result
    reply = call("production.forecast_monthly_with_activity", {
        "history": [to_dict(row) for row in history],
        "as_of": "2020-08-31", "months": 3})
    assert reply["ok"], reply


def test_independent_check_and_example():
    for script in ("evaluation/evaluate_monthly_activity.py", "examples/activity_forecast.py"):
        subprocess.run([sys.executable, "-I", str(ROOT / script)], check=True, capture_output=True)


@pytest.mark.parametrize("stopped", [48, 72])
def test_a_long_dead_well_is_not_forecast_to_produce(stopped):
    # Review 2, F1: 48 months of 3000 bbl and then zeros gave 440 bbl, 72 zeros gave 370 bbl.
    history = [decline.MonthlyVolume(month(i), 3000 if i < 48 else 0) for i in range(48 + stopped)]
    result = forecast(history, months=12)
    curve = sum(row.volume_bbl for row in result.curve)
    total = sum(row.volume_bbl for row in result.forecast)
    assert "no_production_in_12_months" in result.diagnostics
    assert total - curve < 100
    if stopped >= 60:
        assert result.applied_weight == 0 and result.forecast == result.curve


def test_the_weight_falls_with_the_age_of_the_last_production():
    history = rows([100] * 30 + [0] * 3)
    result = forecast(history, weight=0.5)
    memory = 1 - result.stop_probability - result.restart_probability
    assert result.applied_weight == near(0.5 * memory**3)
    assert forecast(history[:30], weight=0.5).applied_weight == 0.5


def test_back_forecast_leaves_out_a_well_without_rows():
    # Review 2, F2: one empty well made the whole batch refuse with insufficient_data.
    good = rows([100] * 48)
    as_of = end(good[-1].month)
    alone = production.back_forecast_activity({"A": good}, as_of=as_of, months=6)
    later = rows([100], month(60))
    assert production.back_forecast_activity({"A": good, "B": [], "C": later}, as_of=as_of, months=6) == alone


def test_back_forecast_counts_the_cutoffs_it_drops():
    # Review 2, F3: months that are absent instead of zero made cutoffs vanish without notice.
    zeros = rows([100] * 37 + [0] * 11)
    as_of = end(zeros[-1].month)
    whole = production.back_forecast_activity({"A": zeros}, as_of=as_of, months=6)
    cut = production.back_forecast_activity({"A": zeros[:37]}, as_of=as_of, months=6)
    assert whole.dropped == 0
    assert cut.dropped == len(whole.records) - len(cut.records) > 0


def several_wells(count=6, months=60):
    return {f"w{i}": [decline.MonthlyVolume(
        month=date(2019 + k // 12, k % 12 + 1, 1),
        volume_bbl=0 if (k + 2 * i) % 17 == 0
        else 3000 * (0.96 + 0.005 * i) ** k * (1 + ((i + k * 5) % 7) / 20))
        for k in range(months)] for i in range(count)}


def assert_same_records(found, expected):
    """Equal but for rounding: the same fit made twice can differ in the last digit on some processors."""
    assert len(found) == len(expected)
    for one, other in zip(found, expected):
        for name, value in dataclasses.asdict(other).items():
            same = pytest.approx(value, rel=1e-12) if isinstance(value, float) else value
            assert getattr(one, name) == same, name


def test_several_horizons_give_the_numbers_of_one_call_each():
    histories, as_of = several_wells(), date(2023, 12, 31)
    together = production.back_forecast_horizons(histories, as_of=as_of, horizons=(6, 12, 7))
    for months, back in zip((6, 12, 7), together):
        alone = production.back_forecast_activity(histories, as_of=as_of, months=months)
        assert_same_records(back.records, alone.records)
        assert dataclasses.replace(back, records=alone.records) == alone
        assert back.records
    # Independent of the shared fit: one record against its own forecast of its cutoff.
    record = next(r for r in together[0].records if r.well == "w1")
    known = [row for row in histories["w1"] if row.month <= record.issued]
    made = production.forecast_monthly_with_activity(known, as_of=record.issued, months=6)
    assert record.curve_bbl == pytest.approx(sum(row.volume_bbl for row in made.curve), rel=1e-12)
    assert record.path_bbl == pytest.approx(sum(row.volume_bbl for row in made.activity_path), rel=1e-12)


def test_persistence_rivals_and_scores():
    histories, as_of = several_wells(), date(2023, 12, 31)
    records = production.back_forecast_activity(histories, as_of=as_of, months=6).records
    record = records[0]
    volumes = {row.month: row.volume_bbl for row in histories[record.well]}
    cutoff = record.issued.replace(day=1)
    before = [m for m in sorted(volumes) if m <= cutoff][-3:]
    days = (record.last_target_month.replace(
        day=calendar.monthrange(record.last_target_month.year,
                                record.last_target_month.month)[1]) - record.issued).days
    assert record.last_rate_bbl == pytest.approx(volumes[cutoff] / record.issued.day * days)
    assert record.three_month_bbl == pytest.approx(
        sum(volumes[m] for m in before)
        / sum(calendar.monthrange(m.year, m.month)[1] for m in before) * days)

    score = production.score_back_forecast(records, as_of=as_of)
    assert (score.wells, score.cases, score.months) == (6, len(records), 6)
    weight = production.tune_activity_weight(
        [r for r in records if r.well != "w0"], as_of=as_of).weight
    first = next(f for f in score.forecasts if f.well == "w0")
    assert first.weight == weight
    assert first.weighted_bbl == pytest.approx(
        (1 - weight) * first.curve_bbl + weight * records[0].path_bbl)
    last = next(m for m in score.methods if m.method == "last_rate")
    observed = sum(r.observed_bbl for r in records)
    errors = [abs(r.last_rate_bbl - r.observed_bbl) for r in records]
    assert last.total_error == pytest.approx(sum(errors) / observed)
    assert last.bias == pytest.approx(sum(r.last_rate_bbl for r in records) / observed - 1)
    assert last.median_error == pytest.approx(statistics.median(
        e / r.observed_bbl for e, r in zip(errors, records) if r.observed_bbl > 0))
    assert loads(dumps(score)) == score
    with pytest.raises(wellkit.WellkitError):
        production.score_back_forecast([r for r in records if r.well == "w0"], as_of=as_of)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -500.0, "70", True])
@pytest.mark.parametrize("name", ["last_rate_bbl", "three_month_bbl"])
def test_a_past_forecast_with_an_impossible_rival_is_refused(name, bad):
    histories, as_of = several_wells(), date(2023, 12, 31)
    records = production.back_forecast_activity(histories, as_of=as_of, months=6).records
    wrong = (dataclasses.replace(records[0], **{name: bad}), *records[1:])
    with pytest.raises(wellkit.WellkitError) as refused:
        production.score_back_forecast(wrong, as_of=as_of)
    assert refused.value.code == "invalid_volume"
    assert "past[0]" in str(refused.value)
