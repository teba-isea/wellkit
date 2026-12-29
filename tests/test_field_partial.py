"""A value the data allow is given when its range or comparison is not, labelled, on invented wells."""

from datetime import date, datetime, timezone
from pathlib import Path

import pytest

pl = pytest.importorskip("polars")

from wellkit import decline, field, production
from wellkit._kernels.field.needs import NEEDS

TODAY = date(2025, 1, 10)


def _test(well="P-1", day=date(2024, 12, 20), **values):
    row = {"well": well, "date": day, "speed_rpm": 150.0, "oil_rate_stb_day": 320.0,
           "water_rate_stb_day": 80.0, "liquid_without_diluent_stb_day": 400.0,
           "diluent_rate_stb_day": 50.0, "diluent_injection": "above_pump"}
    return {**row, **values}


def _table(*rows):
    return pl.DataFrame(list(rows), infer_schema_length=None)


def _only(answer):
    (row,) = answer.rows.to_dicts()
    return row


def test_rates_now_without_comparisons_brings_the_last_test_to_the_current_speed():
    readings = pl.DataFrame({"well": ["P-1"], "time": [datetime(2025, 1, 5, tzinfo=timezone.utc)], "speed_rpm": [180.0]})
    row = _only(field.rates_now(_table(_test()), as_of=TODAY, readings=readings))
    assert row["status"] == "value_without_range" and row["range_reason"]
    assert row["oil_rate_stb_day"] == pytest.approx(320 * 180 / 150)
    assert row["low_oil_rate_stb_day"] is None and row["high_oil_rate_stb_day"] is None
    old = _only(field.rates_now(_table(_test(day=date(2024, 6, 1))), as_of=TODAY))
    assert old["status"] == "stale_test" and old["oil_rate_stb_day"] is None


def test_rate_changes_gives_the_change_without_an_error_or_causes():
    pair = [_test(day=date(2024, 6, 20), oil_rate_stb_day=360.0, water_rate_stb_day=40.0), _test()]
    row = _only(field.rate_changes(_table(*pair), as_of=TODAY, compute_missing_rates=True))
    assert row["status"] == "value_without_range"
    assert row["change_stb_day"] == pytest.approx(-40) and row["error_stb_day"] is None
    assert "past noise" in row["range_reason"]
    bare = [{k: v for k, v in r.items() if not k.startswith(("water", "diluent", "liquid"))}
            for r in pair]
    unreported = _only(field.rate_changes(_table(*pair), as_of=TODAY))
    assert unreported["status"] == "value_without_range" and unreported["main_cause"] is None
    assert unreported["change_stb_day"] == pytest.approx(-40)
    row = _only(field.rate_changes(_table(*bare), as_of=TODAY))
    assert row["status"] == "value_without_range" and row["change_stb_day"] == pytest.approx(-40)
    assert row["main_cause"] is None and "no causes" in row["range_reason"]


def test_rate_changes_says_why_there_is_no_split_without_the_injection_point():
    before = _test(day=date(2024, 6, 20), oil_rate_stb_day=360.0, water_rate_stb_day=40.0,
                   diluent_injection=None)
    row = _only(field.rate_changes(_table(before, _test(diluent_injection=None)), as_of=TODAY,
                                   compute_missing_rates=True))
    assert row["change_stb_day"] == pytest.approx(-40) and row["main_cause"] is None
    assert "record diluent_injection" in row["reason"]


def test_rate_changes_says_when_the_earlier_test_is_outside_the_window():
    pair = [_test(day=date(2023, 6, 20), oil_rate_stb_day=360.0, water_rate_stb_day=40.0), _test()]
    row = _only(field.rate_changes(_table(*pair), as_of=TODAY, compute_missing_rates=True))
    assert row["status"] == "other_interval" and row["change_stb_day"] == pytest.approx(-40)
    assert f"{(date(2024, 12, 20) - date(2023, 6, 20)).days} days" in row["range_reason"]


def _months(first, count, skip=()):
    months = [date(2024 + m // 12, m % 12 + 1, 1) for m in range(first, first + count)]
    return [{"well": "P-1", "month": month, "oil_stb": 9000.0 - 100 * i, "producing_days": 28}
            for i, month in enumerate(months) if i not in skip]


@pytest.mark.parametrize("skip", [(), (2,)])
def test_forecast_without_a_range_is_the_activity_forecast(skip):
    rows = _months(-1, 13, skip)
    answer = field.forecast(_table(*rows), as_of=TODAY, months=6)
    row = _only(answer)
    used = [decline.MonthlyVolume(r["month"], r["oil_stb"]) for r in rows][len(skip) * 2:]
    expected = production.forecast_monthly_with_activity(used, as_of=date(2024, 12, 31), months=6)
    assert row["status"] == "value_without_range"
    assert row["oil_stb"] == pytest.approx(sum(point.volume_bbl for point in expected.forecast))
    assert row["low_stb"] is None and row["high_stb"] is None
    (total,) = answer.total.to_dicts()
    assert (total["status"], total["oil_stb"]) == ("value_without_range", row["oil_stb"])
    assert ("missing" in row["range_reason"]) == bool(skip)
    assert ("after a missing one" in total["reason"]) == bool(skip)


def _field(wells, count):
    return _table(*({"well": f"W-{w:02d}", "month": date(2023 + m // 12, m % 12 + 1, 1),
                     "oil_stb": 3000 * 0.99**m * (1 + 0.03 * ((7 * m + w) % 5 - 2))}
                    for w in range(wells) for m in range(24 - count, 24)))


def _why_no_range(answer):
    """The one reason that every well and the total give."""
    rows, (total,) = answer.rows.to_dicts(), answer.total.to_dicts()
    assert {row["status"] for row in [*rows, total]} == {"value_without_range"}
    (reason,) = {row["range_reason"] for row in rows} | {total["reason"]}
    return reason


def test_a_forecast_of_nine_wells_says_that_ten_are_needed():
    reason = _why_no_range(field.forecast(_field(9, 24), as_of=TODAY, months=1))
    assert reason == "no range: it is learned from at least 10 wells with past forecasts, got 9"


def test_a_forecast_of_one_well_says_everything_that_is_missing():
    # Its past forecasts are issued from 2023-12 to 2024-11: five calendar quarters.
    reason = _why_no_range(field.forecast(_field(1, 24), as_of=TODAY, months=1))
    assert reason == ("no range: it is learned from at least 10 wells with past forecasts, got 1, and "
                      "at least 30 past forecasts of different wells or calendar quarters, got 5")


def test_a_forecast_of_short_histories_says_when_a_well_has_a_past_forecast():
    reason = _why_no_range(field.forecast(_field(12, 14), as_of=TODAY, months=3))
    assert "at least 10 wells with past forecasts, got 0" in reason
    assert reason.endswith(". A well has its first after 12 producing months and the 3 that follow, "
                           "with every month reported")


def test_a_forecast_of_ten_wells_explains_the_one_without_past_forecasts():
    table = _field(10, 24).filter((pl.col("well") != "W-00") | (pl.col("month") != date(2024, 3, 1)))
    rows = field.forecast(table, as_of=TODAY, months=1).rows.to_dicts()
    assert "2024-04-01" in rows[0]["range_reason"]
    assert "got 9. A well has its first" in rows[1]["range_reason"]


@pytest.mark.parametrize("wells", [9, 10])
def test_a_forecast_whose_past_periods_overlap_says_so(wells):
    # Issued from 2023-12 to 2024-04: three calendar quarters, but every 8-month period overlaps.
    reason = _why_no_range(field.forecast(_field(wells, 24), as_of=TODAY, months=8))
    assert reason.endswith("at least 2 past periods of 8 months that do not overlap, got 1")
    assert ("at least 10 wells with past forecasts, got 9" in reason) == (wells == 9)
    assert ("calendar quarters, got 27" in reason) == (wells == 9)


def test_diluent_need_without_the_diluent_injected_is_not_compared():
    row_in = _test(diluent_rate_stb_day=None, diluent_injection=None)
    options = dict(as_of=TODAY, target_api=15, crude_api=9, diluent_api=45)
    answer = field.diluent_need(_table(row_in), **options)
    row = _only(answer)
    with_it = _only(field.diluent_need(_table(_test()), **options))
    assert row["status"] == "need_only"
    assert row["needed_stb_day"] == pytest.approx(with_it["needed_stb_day"])
    (total,) = answer.total.to_dicts()
    assert total["wells"] == 0 and total["wells_left_out"] == 1


def test_suspect_tests_still_checks_what_needs_no_past():
    good = _test(water_cut=0.2)
    high = _test("P-2", water_cut=0.2, displacement_bbl_day_per_rpm=2.0)
    rows = {r["well"]: r for r in field.suspect_tests(_table(good, high)).rows.to_dicts()}
    assert rows["P-1"]["status"] == "not_compared"
    assert {"repeats", "negative_values", "sums", "water_cut_limit"} <= set(
        rows["P-1"]["checks"].split("; "))
    assert "past_range" not in rows["P-1"]["checks"]
    assert rows["P-2"]["status"] == "efficiency_above_one"
    assert "efficiency_limit" in rows["P-2"]["checks"]


def test_the_page_shows_what_each_question_needs():
    page = (Path(__file__).parents[1] / "docs/python-api/field.md").read_text()
    assert set(NEEDS) == {"rates_now", "rate_changes", "forecast", "diluent_need", "suspect_tests"}
    for entry in NEEDS.values():
        assert entry["needs"][0] in page
        for less in entry["with_less"]:
            assert f"| {less['missing']} | {less['gives']} | `{less['status']}` |" in page


DILUENT = dict(as_of=TODAY, target_api=15, crude_api=9, diluent_api=45)


def _all_questions(table):
    return {"rates_now": field.rates_now(table, as_of=TODAY),
            "rate_changes": field.rate_changes(table, as_of=TODAY, compute_missing_rates=True),
            "diluent_need": field.diluent_need(table, **DILUENT)}


def test_an_impossible_test_feeds_no_question_and_a_doubtful_one_is_named():
    older = _test(day=date(2024, 6, 20))
    for question, answer in _all_questions(_table(older, _test(oil_rate_stb_day=1000.0))).items():
        row = _only(answer)
        assert row["status"] == "unbalanced_test" and "liquid_balance" in row["reason"], question
        assert not [k for k, v in row.items() if isinstance(v, float) and v], question
    doubted = _test(displacement_bbl_day_per_rpm=2.0)
    for question, answer in _all_questions(_table(older, doubted)).items():
        row = _only(answer)
        assert "efficiency_above_one" in row["notes"] and "doubtful" in row["reason"], question


def test_a_newest_test_marked_not_valid_does_not_hide_the_one_before():
    later = _test(day=date(2025, 1, 2), oil_rate_stb_day=999.0, valid=False)
    row = _only(field.rates_now(_table(_test(), later), as_of=TODAY))
    assert (row["oil_rate_stb_day"], row["test_date"]) == (320.0, date(2024, 12, 20))


def test_a_liquid_answer_says_that_the_well_gives_no_oil():
    watered = _test(oil_rate_stb_day=0.0, water_rate_stb_day=400.0)
    table = _table(_test(day=date(2024, 6, 20)), watered)
    row = _only(field.rates_now(table, as_of=TODAY, quantity="liquid_without_diluent"))
    assert row["status"] == "value_without_range" and "no_oil" in row["notes"]
    assert "no oil" in row["reason"]


@pytest.mark.parametrize("constant", [None, 0.9])
def test_no_main_cause_for_no_change_or_an_impossible_efficiency(constant):
    before = _test(day=date(2024, 6, 20), displacement_bbl_day_per_rpm=5.0)
    after = _test(displacement_bbl_day_per_rpm=constant or 5.0)
    row = _only(field.rate_changes(_table(before, after), as_of=TODAY, compute_missing_rates=True))
    assert row["change_stb_day"] == pytest.approx(0) and row["main_cause"] is None
    assert ("not usable" in row["reason"]) == bool(constant)


def test_a_computed_input_is_named_on_every_partial_value():
    row_in = _test(oil_rate_stb_day=None, water_rate_stb_day=None,
                   liquid_without_diluent_stb_day=None, liquid_with_diluent_stb_day=500.0,
                   diluent_rate_stb_day=100.0, water_cut=0.25,
                   water_cut_basis="without_diluent", computed="water_cut")
    for speed in (None, 100.0):
        table = _table(dict(row_in, speed_rpm=speed))
        row = _only(field.rates_now(table, as_of=TODAY, compute_missing_rates=True))
        assert row["computed"] == "water_cut; oil_rate_stb_day"


def test_rates_now_says_that_a_blank_rate_could_be_computed_in_a_field_without_an_oil_column():
    tests = [_test(f"P-{n}", oil_rate_stb_day=None) for n in range(3)]
    rows = field.rates_now(_table(*tests), as_of=TODAY).rows
    assert set(rows["status"]) == {"rate_computable_not_reported"}
    assert all("compute_missing_rates=True" in reason for reason in rows["reason"])
