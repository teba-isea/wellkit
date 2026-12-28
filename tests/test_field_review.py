"""What ``wellkit.field`` says about awkward inputs, on an invented field of 16 wells."""
import calendar
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from wellkit import WellkitError, field

pl = pytest.importorskip("polars")

WELLS = [f"N-{n:02d}" for n in range(1, 17)]
TODAY = date(2025, 1, 10)
ONE = "N-01"


def _rows():
    rows = []
    for i, well in enumerate(WELLS):
        for k in range(14):
            liquid = (400 + 15 * i) * (1 + ((5 * i + 3 * k) % 7 - 3) / 100)
            rows.append({
                "well": well, "date": date(2023, 12, 3) + timedelta(days=30 * k + i),
                "speed_rpm": 150.0 + (20 if k >= 10 and i % 2 else 0),
                "oil_rate_stb_day": round(liquid * 0.8, 1),
                "water_rate_stb_day": round(liquid * 0.2, 1),
                "liquid_without_diluent_stb_day": round(liquid * 0.8, 1) + round(liquid * 0.2, 1),
                "diluent_rate_stb_day": 50.0, "diluent_injection": "above_pump",
                "displacement_bbl_day_per_rpm": 4.0, "intake_pressure_psi": 330.0 + 5 * i - 2 * k,
                "pressure_basis": "gauge", "uptime_fraction": None})
    return rows


ROWS = _rows()
LAST = max((row for row in ROWS if row["well"] == ONE), key=lambda row: row["date"])
ZERO = dict(LAST, date=LAST["date"] + timedelta(1), speed_rpm=0.0, oil_rate_stb_day=0.0,
            water_rate_stb_day=0.0, liquid_without_diluent_stb_day=0.0)


def _table(rows):
    return pl.DataFrame(rows, infer_schema_length=None)


def _row(answer, well=ONE):
    return next(row for row in answer.rows.to_dicts() if row["well"] == well)


def test_a_reading_older_than_the_test_is_not_the_speed_now():
    old = pl.DataFrame({"well": [ONE], "time": [datetime(2024, 1, 1, tzinfo=ZoneInfo("UTC"))],
                        "speed_rpm": [300.0]})
    row = _row(field.rates_now(_table(ROWS), as_of=TODAY, readings=old))
    assert (row["speed_from"], row["speed_rpm"], row["speed_date"]) == (
        "last_test", LAST["speed_rpm"], LAST["date"])


def test_every_question_calls_a_well_with_a_zero_latest_test_stopped():
    table = _table([*ROWS, ZERO])
    answers = [field.rates_now(table, as_of=TODAY),
               field.rate_changes(table, as_of=TODAY),
               field.diluent_need(table, as_of=TODAY, target_api=15, crude_api=9, diluent_api=45)]
    for answer in answers:
        row = _row(answer)
        assert row["status"] == "stopped_well"
        assert str(LAST["date"]) in row["reason"] and str(ZERO["date"]) in row["reason"]
    assert _row(answers[0])["oil_rate_stb_day"] is None
    assert answers[2].total.to_dicts()[0]["wells_left_out"] == 1
    flagged = [r for r in field.suspect_tests(table).rows.to_dicts()
               if r["well"] == ONE and r["date"] == ZERO["date"]]
    assert "stopped_well" in flagged[0]["status"]


def test_the_speed_printed_is_that_of_the_record_used():
    second = dict(LAST, speed_rpm=400.0, oil_rate_stb_day=None, water_rate_stb_day=None,
                  liquid_without_diluent_stb_day=None, intake_pressure_psi=50.0)
    rate = _row(field.rates_now(_table([*ROWS, second]), as_of=TODAY))
    assert rate["speed_rpm"] == LAST["speed_rpm"]


def test_months_after_the_date_asked_change_nothing():
    months = [{"well": well, "month": date(2022 + k // 12, k % 12 + 1, 1),
               "oil_stb": float(round((300 + 10 * i) * 0.99**k
                                      * calendar.monthrange(2022 + k // 12, k % 12 + 1)[1]))}
              for i, well in enumerate(WELLS[:12]) for k in range(36)]
    later = {"well": ONE, "month": date(2025, 2, 1), "oil_stb": 5.0}
    plain = field.forecast(_table(months), as_of=TODAY, months=3)
    more = field.forecast(_table([*months, later, later]), as_of=TODAY, months=3)
    assert more.rows.equals(plain.rows) and more.total.equals(plain.total)
    assert more.used["months_after_cutoff_ignored"] == 2
    # A forecast outside its own range is not "ok", and the total says the same.
    for row in plain.rows.to_dicts():
        outside = not row["low_stb"] <= row["oil_stb"] <= row["high_stb"]
        assert (row["status"] == "centre_outside_range") == outside
    total = plain.total.to_dicts()[0]
    assert (total["status"] != "ok") == (not total["low_stb"] <= total["oil_stb"] <= total["high_stb"])


def test_a_name_that_matches_no_well_is_said():
    wells = pl.DataFrame({"well": ["N 01"], "crude_api": [12.0]})
    answer = _diluent(ROWS, wells=wells)
    assert answer.used["names_matching_no_well"] == {"wells": ("N 01",)}
    assert "N 01" in str(answer)


def test_a_bad_value_of_one_well_is_a_row_of_that_well():
    wells = pl.DataFrame({"well": [ONE, "N-02"], "crude_api": [-200.0, 9.0]})
    answer = _diluent(ROWS, wells=wells)
    assert _row(answer)["status"] == "invalid_gravity"
    assert _row(answer, "N-02")["status"] == "ok"
    pumps = pl.DataFrame({"well": [ONE], "installed_on": [date(2020, 1, 1)],
                          "displacement_bbl_day_per_rpm": [-1.0]})
    row = _row(field.rate_changes(_table(ROWS), as_of=TODAY, pumps=pumps))
    assert row["status"] == "invalid_displacement" and "pumps row 1" in row["reason"]


@pytest.mark.parametrize("zone", ["Asia/Tokyo", "America/Caracas"])
def test_a_zoned_date_keeps_its_calendar_day(zone):
    zoned = _table(ROWS).with_columns(
        pl.col("date").cast(pl.Datetime).dt.replace_time_zone(zone))
    row = _row(field.rates_now(zoned, as_of=TODAY))
    assert row["test_date"] == LAST["date"]


def test_a_copied_row_is_named_by_its_date_not_by_a_row_number():
    answer = field.suspect_tests(_table([LAST, *reversed(ROWS)]))
    reason = next(r["reason"] for r in answer.rows.to_dicts() if "duplicate_row" in r["status"])
    assert str(LAST["date"]) in reason and " row " not in reason


DAY_AFTER = LAST["date"] + timedelta(1)
WATER = dict(LAST, date=DAY_AFTER, oil_rate_stb_day=0.0, water_rate_stb_day=600.0,
             liquid_without_diluent_stb_day=600.0)
BLANK = dict(LAST, date=DAY_AFTER, oil_rate_stb_day=None, water_rate_stb_day=None,
             liquid_without_diluent_stb_day=None)


def _diluent(rows, **options):
    options.setdefault("crude_api", 9)
    return field.diluent_need(_table(rows), as_of=TODAY, target_api=15, diluent_api=45, **options)


def _monthly(wells=WELLS[:12]):
    return [{"well": well, "month": date(2022 + k // 12, k % 12 + 1, 1),
             "oil_stb": float(round((300 + 10 * i) * 0.99**k * 30)), "water_stb": 100.0}
            for i, well in enumerate(wells) for k in range(36)]


@pytest.mark.parametrize("watered", [WATER, dict(
    BLANK, liquid_without_diluent_stb_day=600.0, water_cut=1.0, water_cut_basis="without_diluent"),
    dict(BLANK, oil_rate_stb_day=0.0, liquid_with_diluent_stb_day=600.0, diluent_rate_stb_day=None)])
def test_a_watered_out_well_has_no_oil_in_every_question_that_needs_oil(watered):
    rows = [*ROWS, watered]
    oil = field.rates_now(_table(rows), as_of=TODAY)
    for answer in (oil, field.rate_changes(_table(rows), as_of=TODAY), _diluent(rows)):
        row = _row(answer)
        assert row["status"] == "no_oil" and str(LAST["date"]) in row["reason"]
    assert _row(oil)["oil_rate_stb_day"] is None
    assert _row(oil)["last_test_stb_day"] == LAST["oil_rate_stb_day"]
    assert _diluent(rows).total.to_dicts()[0]["wells_left_out"] == 1
    liquid = _row(field.rates_now(_table(rows), as_of=TODAY, quantity="liquid_without_diluent"))
    assert liquid["status"] == "ok" and "no_oil" in liquid["notes"]
    flagged = [r for r in field.suspect_tests(_table(rows)).rows.to_dicts()
               if r["well"] == ONE and r["date"] == DAY_AFTER]
    assert "no_oil" in flagged[0]["status"]
    months = _monthly()
    months[35] = dict(months[35], oil_stb=0.0)
    assert _row(field.forecast(_table(months), as_of=TODAY, months=3))["status"] == "no_oil"


def test_one_well_with_diluent_does_not_leave_the_others_uncompared():
    rows = [dict(row, liquid_with_diluent_stb_day=None) for row in ROWS]
    rows[0]["liquid_with_diluent_stb_day"] = (
        rows[0]["liquid_without_diluent_stb_day"] + rows[0]["diluent_rate_stb_day"])
    answer = field.suspect_tests(_table(rows))
    table = answer.rows.to_dicts()
    assert {row["quantity"] for row in table} == {"oil"}
    missed = sum(row["notes"] == "not_compared_with_past" for row in table)
    assert missed < len(table) / 4
    assert f"{missed} not compared" in str(answer).splitlines()[0]
    assert "first of its well" in str(answer)


def test_an_answer_from_an_older_test_says_so():
    rows = [*ROWS, BLANK]
    changed = field.rate_changes(_table(rows), as_of=TODAY, compute_missing_rates=True)
    for answer in (changed, _diluent(rows)):
        row = _row(answer)
        assert "newer_test_left_out" in row["notes"] and "1 newer sound test" in row["reason"]


def _reading(day, speed):
    return pl.DataFrame({"well": [ONE], "speed_rpm": [speed],
                         "time": [datetime(day.year, day.month, day.day, 12, tzinfo=ZoneInfo("UTC"))]})


def test_a_reading_after_the_stop_says_that_the_well_may_have_restarted():
    row = _row(field.rates_now(_table([*ROWS, ZERO]), as_of=TODAY,
                               readings=_reading(ZERO["date"] + timedelta(1), 130.0)))
    assert row["status"] == "stopped_well" and "may have restarted" in row["reason"]


def test_a_speed_only_test_newer_than_the_reading_wins():
    speed = dict(BLANK, date=DAY_AFTER + timedelta(1), speed_rpm=90.0)
    row = _row(field.rates_now(_table([*ROWS, speed]), as_of=TODAY,
                               readings=_reading(DAY_AFTER, 400.0)))
    assert (row["speed_rpm"], row["speed_from"], row["speed_date"]) == (
        90.0, "last_test", speed["date"])


def test_a_name_that_matches_no_well_is_under_the_header():
    wells = pl.DataFrame({"well": ["N 01"], "crude_api": [12.0]})
    assert "N 01" in str(_diluent(ROWS, wells=wells)).splitlines()[2]


def test_a_well_with_only_later_months_has_a_row_and_is_left_out_of_the_total():
    later = {"well": "NEW", "month": date(2025, 2, 1), "oil_stb": 5.0, "water_stb": 0.0}
    plain = field.forecast(_table(_monthly()), as_of=TODAY, months=3)
    answer = field.forecast(_table([*_monthly(), later]), as_of=TODAY, months=3)
    row = _row(answer, "NEW")
    assert (row["status"], row["oil_stb"]) == ("insufficient_data", None)
    assert "no month up to 2024-12-31" in row["reason"]
    before, after = plain.total.to_dicts()[0], answer.total.to_dicts()[0]
    assert after == {**before, "wells_left_out": before["wells_left_out"] + 1}


def test_zero_speed_with_a_rate_says_that_one_of_them_is_wrong():
    row = _row(field.rates_now(_table([*ROWS, dict(LAST, date=DAY_AFTER, speed_rpm=0.0)]),
                               as_of=TODAY))
    assert row["status"] == "stopped_well" and "one of the two is wrong" in row["reason"]


def test_a_forecast_outside_its_range_says_how_far():
    answer = field.forecast(_table(_monthly()), as_of=TODAY, months=3)
    for row in [*answer.rows.to_dicts(), *answer.total.to_dicts()]:
        centre, low, high = row["oil_stb"], row["low_stb"], row["high_stb"]
        if row["status"] == "centre_outside_range":
            assert row["outside_percent"] == pytest.approx(
                100 * max(low - centre, centre - high) / centre)
        else:
            assert row["outside_percent"] is None


def test_a_misspelt_name_in_monthly_is_said_and_a_well_with_only_monthly_data_is_not():
    months = [{"well": name, "month": date(2024, 8, 1), "oil_stb": 100.0, "producing_days": 15.0}
              for name in (ONE.lower().replace("-", " "), "OTHER")]
    answer = field.rate_changes(_table(ROWS), as_of=TODAY, monthly=_table(months),
                                compute_missing_rates=True)
    assert answer.used["names_matching_no_well"] == {"monthly": ("n 01",)}
    assert answer.used["wells_only_in_monthly"] == ("OTHER",)


def test_computed_oil_below_zero_is_a_contradiction_not_an_answer():
    bad = dict(BLANK, liquid_with_diluent_stb_day=500.0, diluent_rate_stb_day=100.0,
               water_cut=0.85, water_cut_basis="with_diluent")
    rows = [*ROWS, bad]
    oil = field.rates_now(_table(rows), as_of=TODAY)
    for answer in (oil, field.rate_changes(_table(rows), as_of=TODAY), _diluent(rows)):
        assert _row(answer)["status"] == "oil_below_zero"
        assert "contradiction" in _row(answer)["reason"]
    assert _row(oil)["oil_rate_stb_day"] is None
    flagged = [r for r in field.suspect_tests(_table(rows)).rows.to_dicts()
               if r["well"] == ONE and r["date"] == DAY_AFTER]
    assert "oil_below_zero" in flagged[0]["status"]


def test_a_well_that_changed_what_it_reports_is_still_compared():
    rows = [dict(row, liquid_with_diluent_stb_day=row["liquid_without_diluent_stb_day"] + 50.0,
                 oil_rate_stb_day=None, water_rate_stb_day=None,
                 liquid_without_diluent_stb_day=None) for row in ROWS]
    spike = dict(LAST, date=DAY_AFTER, oil_rate_stb_day=5000.0, liquid_with_diluent_stb_day=None,
                 water_rate_stb_day=None, liquid_without_diluent_stb_day=None)
    other = [row for row in ROWS if row["well"] != ONE]
    table = field.suspect_tests(_table([*[r for r in rows if r["well"] == ONE], *other, spike]))
    found = next(r for r in table.rows.to_dicts() if r["well"] == ONE and r["date"] == DAY_AFTER)
    assert found["quantity"] == "oil"


def test_liquid_without_oil_after_a_stop_does_not_bring_back_the_old_oil_rate():
    since = dict(BLANK, date=DAY_AFTER + timedelta(1), liquid_without_diluent_stb_day=300.0)
    rows = [*ROWS, ZERO, since]
    for answer in (field.rates_now(_table(rows), as_of=TODAY), _diluent(rows)):
        assert _row(answer)["status"] == "no_oil"
