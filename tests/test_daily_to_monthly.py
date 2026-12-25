import json
import random
import subprocess
import sys
from datetime import date, datetime, timedelta
from math import fsum, inf, nan
from pathlib import Path

import pytest

from wellkit import WellkitError, call, decline, production
from wellkit.serialize import dumps, loads

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "specs/cases/daily-to-monthly.json").read_text())["cases"]
MODES = ("unknown", "closed")
JAN = date(2024, 1, 1)
END = date(2024, 1, 31)


def span(first, last, value=10):
    first, last = date.fromisoformat(str(first)), date.fromisoformat(str(last))
    return {first + timedelta(days=n): value for n in range((last - first).days + 1)}


def case_days(case):
    rows = {}
    for first, last, value in case["segments"]:
        rows.update(span(first, last, value))
    for first, last in case["drop"]:
        for day in span(first, last):
            del rows[day]
    extra = [(date.fromisoformat(day), value) for day, value in case.get("extra_rows", ())]
    return [*rows.items(), *extra]


def month_row(row):
    return [row.month.isoformat(), row.reported_days, row.zero_days, row.null_days,
            row.absent_days, row.reported_volume, row.exclusion]


@pytest.mark.parametrize("absent_day", MODES)
@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_hand_worked_cases(case, absent_day):
    through = date.fromisoformat(case["through"])
    totals = production.monthly_volumes_from_daily(case_days(case), through=through,
                                                   absent_day=absent_day)
    expected = case["expected"][absent_day]
    assert [month_row(row) for row in totals.months] == expected["months"]
    assert totals.as_of == date.fromisoformat(expected["as_of"])
    assert (totals.through, totals.absent_day) == (through, absent_day)
    assert totals.history == tuple(
        decline.MonthlyVolume(date.fromisoformat(row[0]), row[5])
        for row in expected["months"] if row[6] is None)


def test_the_forecast_reports_a_measured_zero_history():
    totals = production.monthly_volumes_from_daily(span(JAN, END, 0).items(), through=END)
    forecast = production.forecast_monthly_with_fallback(totals.history, as_of=totals.as_of, months=2)
    assert "last_report_zero" in forecast.diagnostics


def test_a_month_left_out_after_the_peak_costs_the_curve():
    days = span(JAN, date(2025, 12, 31), 0)
    for day in days:
        days[day] = 1000 * 0.9 ** (12 * (day.year - 2024) + day.month - 1)
    del days[date(2025, 6, 15)]

    def forecast(absent_day):
        totals = production.monthly_volumes_from_daily(days.items(), through=date(2025, 12, 31),
                                                       absent_day=absent_day)
        return production.forecast_monthly_with_fallback(totals.history, as_of=totals.as_of, months=12)

    assert forecast("unknown").fit_failure_code == "missing_month"
    assert forecast("closed").fit_failure_code is None


def refused(days, code, field, place="", **options):
    with pytest.raises(WellkitError) as caught:
        production.monthly_volumes_from_daily(days, **{"through": END, **options})
    assert (caught.value.code, caught.value.field) == (code, field)
    assert place in str(caught.value)
    return str(caught.value)


@pytest.mark.parametrize("days", [None, 5])
def test_refuses_days_that_are_not_iterable(days):
    refused(days, "invalid_observation", "days")


@pytest.mark.parametrize("row", [5, (JAN,), (JAN, 1, 2)])
def test_refuses_a_row_that_is_not_a_pair(row):
    refused([(END, 1), row], "invalid_observation", "days", "days[1]")


@pytest.mark.parametrize("day", [datetime(2024, 1, 2), "2024-01-02", None, datetime(2025, 1, 1)])
def test_refuses_a_day_that_is_not_a_date_even_after_through(day):
    refused([(JAN, 1), (day, 1)], "date_required", "days", "days[1]")


@pytest.mark.parametrize("through", [datetime(2024, 1, 31), "2024-01-31", None])
def test_refuses_a_through_that_is_not_a_date(through):
    refused([(JAN, 1)], "date_required", "through", through=through)


@pytest.mark.parametrize("second", [1, 2])
def test_refuses_a_repeated_day(second):
    for absent_day in MODES:
        refused([(JAN, 1), (JAN, second)], "duplicate_date", "days", "days[1]", absent_day=absent_day)


@pytest.mark.parametrize("value", [-5, nan, inf, -inf, True, "5", 10**400])
def test_refuses_a_value_that_is_not_a_volume(value):
    for absent_day in MODES:
        message = refused([(JAN, 1), (date(2024, 1, 2), value)], "invalid_volume", "days",
                          "days[1]", absent_day=absent_day)
        assert "None" in message


def test_refuses_a_pandas_nan_but_reads_none():
    numpy = pytest.importorskip("numpy")
    refused([(JAN, numpy.float64("nan"))], "invalid_volume", "days", "days[0]")


@pytest.mark.parametrize("absent_day", ["zero", None, ["closed"]])
def test_refuses_another_absent_day(absent_day):
    refused([(JAN, 1)], "invalid_options", "absent_day", absent_day=absent_day)


@pytest.mark.parametrize("days", [[], [(date(2024, 2, 1), 1)]])
def test_refuses_no_row_on_or_before_through(days):
    refused(days, "insufficient_data", "days")


def test_refuses_a_sum_outside_floating_point_range():
    refused(span(JAN, date(2024, 1, 2), 1e308).items(), "numeric_range", "days")


def test_calendar_limits():
    refused([(date(9999, 12, 1), 1)], "calendar_domain", "through", through=date(9999, 12, 1))
    totals = production.monthly_volumes_from_daily([(date(9999, 11, 1), 1)], through=date(9999, 11, 30))
    assert totals.as_of == date(9999, 11, 30)
    early = production.monthly_volumes_from_daily([(date.min, 1)], through=date(1, 1, 2))
    with pytest.raises(WellkitError) as caught:
        _ = early.as_of
    assert caught.value.code == "calendar_domain"


def random_days(rng):
    first = date(2023, 11, 1) + timedelta(days=rng.randrange(60))
    days = [first + timedelta(days=n) for n in range(rng.randrange(1, 200))]
    kept = rng.sample(days, max(1, int(len(days) * rng.choice((0.3, 0.97, 1)))))
    rows = {day: rng.choice((None, 0, rng.uniform(0, 100))) if rng.random() < 0.1
            else rng.uniform(0, 100) for day in kept}
    through = max(min(rows), first + timedelta(days=rng.randrange(220)))
    return rows, through


@pytest.mark.parametrize("seed", range(200))
def test_counts_order_sums_and_the_closed_equivalence(seed):
    rng = random.Random(seed)
    rows, through = random_days(rng)
    days = list(rows.items())
    shuffled = rng.sample(days, len(days))
    for absent_day in MODES:
        totals = production.monthly_volumes_from_daily(days, through=through, absent_day=absent_day)
        assert totals == production.monthly_volumes_from_daily(shuffled, through=through,
                                                               absent_day=absent_day)
        for row in totals.months:
            elapsed = sum(1 for day in span(row.month, through) if day.replace(day=1) == row.month)
            assert row.reported_days + row.null_days + row.absent_days == elapsed
            assert 0 <= row.zero_days <= row.reported_days
        for row in totals.history:
            assert row.volume_bbl == fsum(value for day, value in rows.items()
                                          if day.replace(day=1) == row.month and value is not None)

    read = [day for day in rows if day <= through]
    reporting = {day.replace(day=1) for day in read}
    zeros = {day: 0 for day in span(min(read), max(read)) if day.replace(day=1) in reporting}
    filled = production.monthly_volumes_from_daily((zeros | rows).items(), through=through)
    closed = production.monthly_volumes_from_daily(days, through=through, absent_day="closed")
    assert filled.history == closed.history


@pytest.mark.parametrize("seed", range(50))
def test_an_incomplete_or_open_month_never_enters_history(seed):
    rng = random.Random(seed)
    days = span("2024-01-01", "2024-03-31")
    for day in rng.sample(list(span("2024-02-01", "2024-02-29")), 4):
        del days[day]
    days |= span("2024-04-01", "2024-04-10")
    totals = production.monthly_volumes_from_daily(days.items(), through=date(2024, 4, 10))
    assert [row.month.month for row in totals.history] == [1, 3]


def test_history_feeds_the_forecast_without_conversion():
    days, written, month = {}, [], date(2022, 1, 1)
    for index in range(36):
        following = (month + timedelta(days=32)).replace(day=1)
        rows = span(month, following - timedelta(days=1), 500 - 10 * index)
        days |= rows
        written.append(decline.MonthlyVolume(month, float(sum(rows.values()))))
        month = following
    totals = production.monthly_volumes_from_daily(days.items(), through=date(2024, 12, 31))
    assert totals.history == tuple(written)
    assert production.forecast_monthly_with_fallback(
        totals.history, as_of=totals.as_of, months=12
    ) == production.forecast_monthly_with_fallback(written, as_of=date(2024, 12, 31), months=12)


def test_numpy_values_give_the_plain_result():
    numpy = pytest.importorskip("numpy")
    plain = production.monthly_volumes_from_daily([(JAN, 0.5), (date(2024, 1, 2), 3)], through=END)
    given = production.monthly_volumes_from_daily(
        [(JAN, numpy.float32(0.5)), (date(2024, 1, 2), numpy.int64(3))], through=END)
    assert given == plain
    assert {type(value) for row in given.months for value in vars(row).values()} <= {
        date, int, float, str, type(None)}


def test_call_and_codec_round_trip():
    request = {"days": [["2024-01-01", 5], ["2024-01-02", None]], "through": "2024-01-31"}
    response = call("production.monthly_volumes_from_daily", request)
    assert response["ok"] and response["operation"]["contract"] == 1
    assert "history" not in response["result"]["data"]
    totals = production.monthly_volumes_from_daily([(JAN, 5), (date(2024, 1, 2), None)], through=END)
    assert loads(json.dumps(response["result"])) == totals
    assert loads(dumps(totals)) == totals
    assert loads(dumps(totals.months[0])) == totals.months[0]
    refusal = call("production.monthly_volumes_from_daily", {**request, "days": [["2024-01-01", -1]]})
    assert (refusal["ok"], refusal["error"]["code"], refusal["error"]["field"]) == (
        False, "invalid_volume", "days")


def test_independent_check():
    subprocess.run([sys.executable, "-I", str(ROOT / "evaluation/evaluate_daily_to_monthly.py")],
                   check=True)
