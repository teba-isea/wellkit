"""``wellkit.field`` against the one-well functions, on an invented field of 36 wells.

Every number must be equal with ``==``: the field layer adds no formula, except the uptime taken
from ``producing_days``, whose expectation is written here as days over days.
"""
import calendar
import subprocess
import sys
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import pytest

from wellkit import (WellkitError, changes, decline, diluent_plan, field, forecast_range,
                     last_test, production, pumped_test, quality)

pl = pytest.importorskip("polars")

WELLS = [f"X-{n:02d}" for n in range(1, 37)]
TODAY = date(2025, 1, 10)
CUTOFF = date(2024, 12, 31)


def _tests():
    rows = []
    for i, well in enumerate(WELLS):
        for k in range(14):
            worn = 1 - 0.035 * max(0, k - 7) * (i < 3)
            wobble = 1 + ((5 * i + 3 * k) % 7 - 3) / 100
            rows.append({
                "well": well, "date": date(2023, 12, 3) + timedelta(days=30 * k + i % 20),
                "speed_rpm": 150.0 + 5 * (i % 3) + (15 if k >= 10 and i % 2 else 0),
                "liquid_with_diluent_stb_day": round((500 + 20 * (i % 12)) * worn * wobble, 1),
                "water_cut": 0.10 + 0.01 * (i % 5), "water_cut_basis": "with_diluent",
                "diluent_rate_stb_day": 100.0 + i, "diluent_injection": "below_pump",
                "displacement_bbl_day_per_rpm": 5.0,
                "intake_pressure_psi": 330.0 + 8 * (i % 9) - 2 * k, "pressure_basis": "gauge",
                "valid": True, "computed": None})
            row = rows[-1]
            if well == "X-30":
                row["diluent_injection"] = None
            if well == "X-32" and k == 13:          # typed in m3/d
                row["liquid_with_diluent_stb_day"] = round(row["liquid_with_diluent_stb_day"] / 6.29, 1)
            if (well == "X-33" and k > 3) or (well == "X-34" and k < 13):
                rows.pop()
            if well == "X-35":                      # a pressure with no basis
                row["pressure_basis"] = None
            if well == "X-36":
                row["computed"] = "liquid_with_diluent_stb_day"
    return rows


ROWS = _tests()
TESTS = pl.DataFrame(ROWS, infer_schema_length=None)


def _records():
    """The same field built by hand, without the field layer."""
    made = {}
    for row in ROWS:
        if row["well"] != "X-35" and row["date"] <= TODAY:
            values = {k: v for k, v in row.items() if k != "computed" and v is not None}
            made.setdefault(row["well"], []).append(pumped_test.PumpedWellTest(**values))
    return {well: tuple(sorted(found, key=lambda t: t.date)) for well, found in made.items()}


RECORDS = _records()


def _months():
    rows = []
    for i, well in enumerate(WELLS):
        for k in range(36):
            year, month = 2022 + k // 12, k % 12 + 1
            days = calendar.monthrange(year, month)[1]
            rate = (300 + 12 * (i % 12)) * 0.99**k * (1 + ((7 * i + 3 * k) % 9 - 4) / 40)
            if well == "X-04" and k > 33:
                rate = 0.0
            if well == "X-05" and k == 28:
                continue
            rows.append({"well": well, "month": date(year, month, 1),
                         "oil_stb": float(round(rate * days)),
                         "producing_days": float(27 - i % 3) if rate else 0.0})
    return rows


MONTHS = _months()
MONTHLY = pl.DataFrame(MONTHS)


def _by_well(answer, key="well"):
    return {row[key]: row for row in answer.rows.to_dicts()}


def _learned(quantity, records=RECORDS):
    limits = last_test.suggest_age_limits(records, quantity=quantity, most_classes=3,
                                          compute_missing_rates=True)
    return last_test.learn_misses(records, quantity=quantity, age_limits_days=limits,
                                  compute_missing_rates=True)


def _every_well(answer, wells=WELLS):
    rows = answer.rows.to_dicts()
    assert {row["well"] for row in rows} == set(wells)
    assert all(row["reason"] for row in rows if row["status"] != "ok")
    text = str(answer)
    assert "…" not in text
    for status in {code for row in rows for code in row["status"].split("; ")}:
        assert status in text
    return rows


@pytest.fixture(scope="module")
def rates():
    return field.rates_now(TESTS, as_of=TODAY, compute_missing_rates=True)


def test_rates_now_is_rate_now(rates):
    misses = _learned("oil")
    rows = _by_well(rates)
    checked = 0
    # X-32's last test was typed in m3/d: less liquid than the diluent in it.
    assert rows["X-32"]["status"] == "oil_below_zero"
    for well, records in RECORDS.items():
        if well == "X-32":
            continue
        speed = records[-1].speed_rpm
        try:
            expected = last_test.rate_now(records, misses=misses, well=well, as_of=TODAY,
                                          speed_rpm=speed, level=0.8, compute_missing_rates=True)
        except WellkitError as error:
            assert rows[well]["status"] == error.code
            assert rows[well]["last_test_stb_day"] is not None
            continue
        row = rows[well]
        checked += 1
        assert (row["oil_rate_stb_day"], row["low_oil_rate_stb_day"], row["high_oil_rate_stb_day"],
                row["last_test_stb_day"], row["test_date"], row["age_days"]) == (
            expected.value, expected.low, expected.high, expected.test_value, expected.test_date,
            expected.age_days)
        assert "oil_rate_stb_day" in row["computed"]
    assert checked >= 30
    _every_well(rates)
    assert rows["X-35"]["status"] == "unknown_pressure_basis"
    assert "liquid_with_diluent_stb_day" in rows["X-36"]["computed"]
    assert rates.used["age_limits_days"] == misses.age_limits_days


def test_rates_now_takes_the_speed_of_the_readings():
    stamp = datetime(2025, 1, 9, 12, tzinfo=timezone.utc)
    readings = pl.DataFrame({"well": ["X-06", "X-06"], "time": [stamp, stamp + timedelta(days=30)],
                             "speed_rpm": [200.0, 250.0]})
    row = _by_well(field.rates_now(TESTS, as_of=TODAY, readings=readings,
                                   compute_missing_rates=True))["X-06"]
    expected = last_test.rate_now(RECORDS["X-06"], misses=_learned("oil"), well="X-06", as_of=TODAY,
                                  speed_rpm=200.0, level=0.8, compute_missing_rates=True)
    assert (row["oil_rate_stb_day"], row["speed_from"], row["speed_rpm"]) == (
        expected.value, "readings", 200.0)


def test_too_little_history_still_shows_the_last_test():
    few = TESTS.filter(pl.col("well").is_in(["X-01", "X-02"]))
    answer = field.rates_now(few, as_of=TODAY, compute_missing_rates=True)
    rows = _every_well(answer, ["X-01", "X-02"])
    assert {row["status"] for row in rows} == {"value_without_range"}
    for row in rows:
        assert row["oil_rate_stb_day"] == pytest.approx(
            row["last_test_stb_day"] * row["speed_rpm"] / [
                t for t in RECORDS[row["well"]] if t.date == row["test_date"]][-1].speed_rpm)
        assert row["low_oil_rate_stb_day"] is None and row["high_oil_rate_stb_day"] is None
        assert "too few past comparisons" in row["range_reason"]


def test_rate_changes_is_explain_change():
    answer = field.rate_changes(TESTS, as_of=TODAY, monthly=MONTHLY, compute_missing_rates=True)
    rows = _by_well(answer)
    days = {(m["well"], m["month"]): m["producing_days"] for m in MONTHS}

    def timed(test):
        # The month of the test when it had ended by TODAY, else the one before.
        month = test.date.replace(day=1)
        if month > CUTOFF or not days.get((test.well, month)):
            month = (month - timedelta(days=1)).replace(day=1)
        share = days.get((test.well, month))
        length = calendar.monthrange(month.year, month.month)[1]
        return replace(test, uptime_fraction=share / length if share else None)

    records = {well: tuple(map(timed, found)) for well, found in RECORDS.items()}
    errors = changes.relative_errors(
        quality.repeatability(records, max_days=45, max_speed_change_fraction=0.02,
                              compute_missing_rates=True), speed=0.01, displacement=0.03)
    errors["uptime_fraction"] = 0.02
    assert answer.used["relative_errors"] == errors
    checked = 0
    for well, found in records.items():
        row = rows[well]
        if row["status"] != "ok":
            continue
        pair = [next(t for t in found if t.date == row[name])
                for name in ("before_date", "after_date")]
        assert 150 <= (pair[1].date - pair[0].date).days <= 240
        if None in (pair[0].uptime_fraction, pair[1].uptime_fraction):
            pair = [replace(t, uptime_fraction=None) for t in pair]
        expected = changes.explain_change(*[changes.rate_state(
            t, balance_tolerance=0.05, compute_missing_rates=True) for t in pair],
            relative_errors={k: v for k, v in errors.items()
                             if k != "uptime_fraction" or pair[0].uptime_fraction is not None})
        checked += 1
        assert (row["before_stb_day"], row["after_stb_day"], row["change_stb_day"],
                row["error_stb_day"]) == (expected.before_net_stb_day, expected.after_net_stb_day,
                                          expected.change_stb_day, expected.error_stb_day)
        for effect in expected.effects:
            assert row[f"{effect.cause}_stb_day"] == effect.change_stb_day
        if expected.rate_basis == "calendar_day":
            assert "uptime_fraction" in row["computed"]
            assert not expected.effects or "downtime" in {e.cause for e in expected.effects}
    assert checked >= 30
    _every_well(answer)
    ordered = [(row["rate_basis"], row["change_stb_day"]) for row in answer.rows.to_dicts()
               if row["status"] == "ok"]
    assert ordered == sorted(ordered)
    assert rows["X-03"]["main_cause"] == "efficiency"
    assert rows["X-30"]["main_cause"] is None
    assert "diluent_injection_not_recorded" in rows["X-30"]["notes"]
    assert rows["X-34"]["status"] == "no_earlier_test"


def test_rate_changes_takes_pumps():
    pumps = pl.DataFrame({"well": WELLS, "installed_on": [date(2020, 1, 1)] * 36,
                          "displacement_bbl_day_per_rpm": [5.0] * 36})
    bare = TESTS.drop("displacement_bbl_day_per_rpm")
    given = field.rate_changes(TESTS, as_of=TODAY, compute_missing_rates=True)
    joined = field.rate_changes(bare, as_of=TODAY, pumps=pumps, compute_missing_rates=True)
    assert joined.rows.equals(given.rows)


def test_forecast_is_the_activity_forecast_and_its_ranges():
    answer = field.forecast(MONTHLY, as_of=TODAY, months=(3, 6))
    assert answer.used["cutoff"] == CUTOFF
    histories = {}
    for row in MONTHS:
        histories.setdefault(row["well"], []).append(
            decline.MonthlyVolume(row["month"], row["oil_stb"]))
    del histories["X-05"]
    totals = {row["months"]: row for row in answer.total.to_dicts()}
    for months in (3, 6):
        past = production.back_forecast_activity(histories, as_of=CUTOFF, months=months,
                                                 step_months=1)
        today = {name: production.forecast_monthly_with_activity(rows, as_of=CUTOFF, months=months)
                 for name, rows in histories.items() if name != "X-04"}
        ranges = forecast_range.monthly_forecast_ranges(past.records, today)
        rows = {row["well"]: row for row in answer.rows.to_dicts() if row["months"] == months}
        assert set(rows) == set(WELLS)
        for item in ranges.wells:
            assert (rows[item.well]["oil_stb"], rows[item.well]["low_stb"],
                    rows[item.well]["high_stb"]) == (item.centre_bbl, item.lower_bbl, item.upper_bbl)
        assert len(ranges.wells) == 34
        total = totals[months]
        assert (total["oil_stb"], total["low_stb"], total["high_stb"], total["past_coverage"],
                total["wells"], total["wells_left_out"]) == (
            ranges.total_centre_bbl, ranges.total_lower_bbl, ranges.total_upper_bbl,
            ranges.past_coverage, 34, 2)
        assert rows["X-04"]["status"] == "stopped_well"
        assert rows["X-04"]["oil_stb"] is None and rows["X-04"]["low_stb"] is None
        gap = rows["X-05"]
        assert gap["status"] in ("value_without_range", "missing_month")
        assert gap["low_stb"] is None and gap["high_stb"] is None
        assert gap["status"] == "missing_month" or "missing" in gap["range_reason"]
    _every_well(answer)


def test_diluent_need_is_diluent_balance():
    wells = pl.DataFrame({"well": ["X-02"], "crude_api": [9.5]})
    answer = field.diluent_need(TESTS, as_of=TODAY, target_api=16, crude_api=8.5, diluent_api=47,
                                wells=wells, compute_missing_rates=True)
    rows = _by_well(answer)
    made = []
    for well, found in RECORDS.items():
        row = rows[well]
        if row["status"] != "ok":
            continue
        rates = next(t for t in found if t.date == row["test_date"]).rates()
        made.append(diluent_plan.WellDiluent(
            well=well, crude_stb_d=rates.oil_rate_stb_day, diluent_stb_d=rates.diluent_rate_stb_day,
            crude_api=9.5 if well == "X-02" else 8.5, diluent_api=47))
    balance = diluent_plan.diluent_balance(tuple(made), target_api=16, volume_method="ideal")
    assert len(balance.wells) >= 30
    for item, well in zip(balance.wells, made):
        row = rows[item.well]
        assert (row["crude_stb_day"], row["needed_stb_day"], row["injected_stb_day"],
                row["difference_stb_day"]) == (
            well.crude_stb_d, item.needed_diluent_stb_d, item.injected_diluent_stb_d,
            item.difference_stb_d)
    total = answer.total.to_dicts()[0]
    assert (total["needed_stb_day"], total["injected_stb_day"], total["difference_stb_day"],
            total["pool_blend_api"]) == (
        balance.needed_diluent_stb_d, balance.injected_diluent_stb_d, balance.difference_stb_d,
        balance.pool_blend_api)
    _every_well(answer)


def test_suspect_tests_is_check_tests_and_compare_new_test():
    answer = field.suspect_tests(TESTS, compute_missing_rates=True)
    rows = answer.rows.to_dicts()
    _every_well(answer)
    assert len(rows) == len(ROWS)
    every = {w: tuple(t for t in found) for w, found in _records().items()}
    for well in every:   # suspect_tests has no as_of: the later tests are read too
        every[well] = tuple(pumped_test.PumpedWellTest(
            **{k: v for k, v in row.items() if k != "computed" and v is not None})
            for row in sorted(ROWS, key=lambda r: r["date"]) if row["well"] == well)
    misses = _learned("liquid_with_diluent", every)
    found = {(row["well"], row["date"]): row for row in rows}
    compared = 0
    for well, records in every.items():
        for test in records:
            try:
                expected = last_test.compare_new_test(
                    tuple(t for t in records if t.date < test.date), test, misses=misses,
                    well=well, level=0.95, compute_missing_rates=True)
            except WellkitError:
                assert "not_compared_with_past" in found[well, test.date]["notes"]
                continue
            row = found[well, test.date]
            compared += 1
            assert (row["tested"], row["expected_low"], row["expected_high"]) == (
                expected.observed, expected.expected.low, expected.expected.high)
            assert ("outside_expected_range" in row["status"]) == expected.outside_range
    assert compared >= 300
    assert (rows[0]["well"], rows[0]["status"]) == ("X-32", "oil_below_zero; outside_expected_range")
    flags = quality.check_tests(tuple(t for r in every.values() for t in r),
                                balance_tolerance=0.05).flags
    assert sum(row["status"] not in ("ok", "not_compared", "outside_expected_range", "unknown_pressure_basis", "oil_below_zero; outside_expected_range")
               for row in rows) == len({flag.index for flag in flags})


def test_pandas_in_equals_polars_in(rates):
    pytest.importorskip("pandas")
    pytest.importorskip("pyarrow")
    tests, monthly = TESTS.to_pandas(), MONTHLY.to_pandas()
    pairs = [
        (rates, field.rates_now(tests, as_of=TODAY, compute_missing_rates=True)),
        *((f(TESTS, as_of=TODAY, compute_missing_rates=True, **more),
           f(tests, as_of=TODAY, compute_missing_rates=True, **more))
          for f, more in ((field.rate_changes, {}), (field.diluent_need, {"target_api": 16, "crude_api": 8.5,
                                                "diluent_api": 47}))),
        (field.suspect_tests(TESTS), field.suspect_tests(tests)),
        (field.forecast(MONTHLY, as_of=TODAY, months=3),
         field.forecast(monthly, as_of=TODAY, months=3)),
    ]
    for polars, pandas in pairs:
        assert polars.rows.equals(pandas.rows)
        assert polars.total is None or polars.total.equals(pandas.total)


@pytest.mark.parametrize("call, code", [
    (lambda: field.rates_now(TESTS.drop("well"), as_of=TODAY), "missing_columns"),
    (lambda: field.rates_now(TESTS, as_of=TODAY, quantity="water"), "invalid_option"),
    (lambda: field.rates_now(TESTS, as_of=TODAY, level=80), "invalid_level"),
    (lambda: field.rates_now(TESTS, as_of=datetime(2025, 1, 10)), "invalid_date"),
    (lambda: field.rate_changes(TESTS, as_of=TODAY, balance_tolerance=5), "invalid_tolerance"),
    (lambda: field.rate_changes(TESTS, as_of=TODAY, relative_errors={"speed_rpm": 0.01}),
     "invalid_error"),
    (lambda: field.forecast(MONTHLY, as_of=TODAY, months=0), "invalid_horizon"),
    (lambda: field.diluent_need(TESTS, as_of=TODAY, target_api=16, crude_api=8.5, diluent_api=47,
                                volume_method="other"), "invalid_option"),
])
def test_a_bad_call_raises(call, code):
    with pytest.raises(WellkitError) as raised:
        call()
    assert raised.value.code == code


def test_without_polars_the_import_works_and_a_call_says_what_to_install():
    script = """
import sys
sys.modules["polars"] = None
from datetime import date
from wellkit import WellkitError, field
assert "python_calamine" not in sys.modules
try:
    field.rates_now([], as_of=date(2025, 1, 10))
except WellkitError as error:
    print(error.code, error)
"""
    out = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=True)
    assert out.stdout.startswith("optional_backend_missing")
    assert 'pip install "polars>=2,<3"' in out.stdout
