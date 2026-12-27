"""Which test speaks for a well, and whether it can be true: every question of ``field`` agrees."""

from datetime import date, datetime, timezone

import pytest

pl = pytest.importorskip("polars")

from wellkit import field

from .test_field_questions import ROWS, TODAY

X04 = max((row for row in ROWS if row["well"] == "X-04" and row["date"] <= TODAY),
          key=lambda row: row["date"])


def _table(*more, instead=False):
    """The synthetic field with more rows; ``instead`` puts them in place of the last of X-04."""
    kept = [row for row in ROWS if not (instead and row is X04)]
    return pl.DataFrame([*kept, *more], infer_schema_length=None)


def _x04(answer):
    return next(row for row in answer.rows.to_dicts() if row["well"] == "X-04")


def _questions(table):
    """The answer of each question for X-04, with the blank rates computed."""
    options = {"as_of": TODAY, "compute_missing_rates": True}
    return {"rates_now": _x04(field.rates_now(table, **options)),
            "rate_changes": _x04(field.rate_changes(table, **options)),
            "diluent_need": _x04(field.diluent_need(table, target_api=16, crude_api=8.5,
                                                    diluent_api=47, **options))}


def test_records_of_a_date_that_differ_in_nothing_a_question_reads_do_not_conflict():
    alone = _questions(_table())
    for twin in ({"casing_pressure_psi": 50.0}, {"reservoir_pressure_psi": 900.0}):
        both = _questions(_table({**X04, **twin}))
        assert both == alone


def test_records_of_a_date_conflict_only_for_the_questions_that_read_the_difference():
    alone, both = _questions(_table()), _questions(_table({**X04, "speed_rpm": 160.0}))
    assert both["rates_now"]["status"] == both["rate_changes"]["status"] == "conflicting_tests"
    assert both["diluent_need"] == alone["diluent_need"]          # it reads no speed


@pytest.mark.parametrize("flip", [False, True])
def test_a_conflict_shows_neither_record_as_the_last_test(flip):
    pair = [{**X04, "liquid_with_diluent_stb_day": rate} for rate in (520.0, 300.0)]
    row = _x04(field.rates_now(_table(*(reversed(pair) if flip else pair), instead=True),
                               as_of=TODAY, compute_missing_rates=True))
    assert (row["status"], row["last_test_stb_day"]) == ("conflicting_tests", None)
    assert str(X04["date"]) in row["reason"]


def test_a_conflict_is_said_also_with_too_little_history_for_a_range():
    row = _x04(field.rates_now(
        _table({**X04, "liquid_with_diluent_stb_day": 300.0}).filter(pl.col("well") == "X-04"),
        as_of=TODAY, compute_missing_rates=True))
    assert (row["status"], row["oil_rate_stb_day"]) == ("conflicting_tests", None)


def _changed(**values):
    return _table({**X04, **values}, instead=True)


def _judged(**values):
    """X-04 in ``suspect_tests``, for its last test up to the date asked."""
    answer = field.suspect_tests(_changed(**values), compute_missing_rates=True)
    return next(row for row in answer.rows.to_dicts()
                if (row["well"], row["date"]) == ("X-04", X04["date"]))


PUMPED = X04["liquid_with_diluent_stb_day"] / X04["speed_rpm"]     # the constant at efficiency 1


@pytest.mark.parametrize("values, doubted", [
    ({"volumetric_efficiency": 1.03}, True),                          # reported: above 1
    ({"volumetric_efficiency": 0.99}, False),
    ({"displacement_bbl_day_per_rpm": PUMPED / 1.03}, False),         # computed: above 1.05
    ({"displacement_bbl_day_per_rpm": PUMPED / 1.07}, True)])
def test_one_efficiency_limit_in_every_question(values, doubted):
    for question, row in _questions(_changed(**values)).items():
        assert ("efficiency_above_one" in (row["notes"] or "")) is doubted, question
        assert row["status"] == "ok", question
        assert ("doubtful" in (row["reason"] or "")) is doubted, question
    judged = _judged(**values)
    assert ("efficiency_above" in judged["status"]) is doubted
    assert "efficiency_limit" in judged["checks"]


@pytest.mark.parametrize("values", [
    {"casing_pressure_psi": 900.0}, {"pump_discharge_pressure_psi": 100.0},
    {"wellhead_pressure_psi": 900.0, "pump_discharge_pressure_psi": 800.0},
    {"reservoir_pressure_psi": 100.0}])
def test_each_pressure_pair_is_a_doubt_in_every_question(values):
    for question, row in _questions(_changed(**values)).items():
        assert row["status"] == "ok" and "pressure_order" in row["notes"], question
    judged = _judged(**values)
    assert "pressure_order" in judged["status"] and "pressure_order" in judged["checks"]


def test_only_the_checks_made_are_listed():
    pair = {"casing_pressure_psi": 90.0, "wellhead_pressure_psi": 80.0, "intake_pressure_psi": None}
    assert "pressure_order" not in _judged(**pair)["checks"]          # no rule for that pair
    assert "pressure_order" in _judged(casing_pressure_psi=90.0)["checks"]


def test_a_negative_water_cut_is_impossible_and_other_negative_values_are_doubts():
    for question, row in _questions(_changed(water_cut=-0.2)).items():
        assert row["status"] == "negative_value" and "water_cut below zero" in row["reason"], question
    alone = _questions(_table())
    for name in ("casing_pressure_psi", "gas_rate_mscf_day", "reservoir_pressure_psi"):
        for question, row in _questions(_changed(**{name: -5.0})).items():
            assert row["status"] == "ok" and "negative_value" in row["notes"], (name, question)
            value = "oil_rate_stb_day" if question == "rates_now" else (
                "after_stb_day" if question == "rate_changes" else "crude_stb_day")
            assert row[value] == alone[question][value], (name, question)


def test_a_gas_ratio_that_does_not_agree_is_a_doubt_also_for_the_change():
    gas = {"oil_rate_stb_day": 390.0, "water_cut": None, "water_rate_stb_day": 40.0,
           "liquid_with_diluent_stb_day": 430.0 + X04["diluent_rate_stb_day"],
           "gas_rate_mscf_day": 100.0}
    alone = _questions(_changed(**gas))
    for question, row in _questions(_changed(**gas, gor_scf_stb=900.0)).items():
        assert row["status"] == alone[question]["status"] == "ok", question
        assert "gas_ratio_mismatch" in row["notes"], question
    assert "gas_ratio_mismatch" in _judged(**gas, gor_scf_stb=900.0)["status"]


WRONG = {"well": "X-04", "date": date(2025, 1, 8), "speed_rpm": 300.0, "oil_rate_stb_day": 2000.0,
         "water_rate_stb_day": 100.0, "liquid_without_diluent_stb_day": 500.0}     # 2100 is not 500
PRESSURE_ONLY = {"well": "X-04", "date": date(2025, 1, 9), "speed_rpm": 150.0,
                 "intake_pressure_psi": 610.0, "pressure_basis": "gauge"}


@pytest.mark.parametrize("more", [
    ({**WRONG, "valid": False},), (WRONG, PRESSURE_ONLY), ({**WRONG, "valid": False}, PRESSURE_ONLY)])
def test_a_rejected_or_impossible_test_never_gives_the_rate_nor_the_speed(more):
    answer = field.rates_now(_table(*more), as_of=TODAY, compute_missing_rates=True)
    row, alone = _x04(answer), _questions(_table())["rates_now"]
    assert (row["status"], row["test_date"], row["speed_date"], row["speed_rpm"]) == (
        "ok", X04["date"], X04["date"], X04["speed_rpm"])
    assert row["oil_rate_stb_day"] == alone["oil_rate_stb_day"] == pytest.approx(393.944)
    named = answer.used.get("impossible_tests_left_out", ())
    assert named == (() if more[0].get("valid") is False else ("X-04 2025-01-08",))


def test_an_impossible_test_newer_than_the_reading_does_not_give_the_speed():
    readings = pl.DataFrame({"well": ["X-04"], "time": [datetime(2025, 1, 5, tzinfo=timezone.utc)],
                             "speed_rpm": [150.0]})
    row = _x04(field.rates_now(_table(WRONG, PRESSURE_ONLY | {"speed_rpm": None}), as_of=TODAY,
                               readings=readings, compute_missing_rates=True))
    assert (row["speed_rpm"], row["speed_from"], row["speed_date"]) == (
        150.0, "readings", date(2025, 1, 5))


def test_the_last_producing_test_of_a_stopped_well_is_not_an_impossible_one():
    zero = {"well": "X-04", "date": date(2025, 1, 9), "speed_rpm": 0.0}
    readings = pl.DataFrame({"well": ["X-04"], "time": [datetime(2025, 1, 9, tzinfo=timezone.utc)],
                             "speed_rpm": [0.0]})
    for table, read in ((_table(WRONG, zero), None), (_table(WRONG), readings)):
        row = _x04(field.rates_now(table, as_of=TODAY, readings=read, compute_missing_rates=True))
        assert row["status"] == "stopped_well"
        assert f"last producing test {X04['date']}" in row["reason"]
        assert row["test_date"] == X04["date"]


def test_the_last_test_with_oil_is_not_an_impossible_one():
    dry = {"well": "X-04", "date": date(2025, 1, 9), "speed_rpm": 150.0, "oil_rate_stb_day": 0.0,
           "water_rate_stb_day": 400.0}
    row = _x04(field.rates_now(_table(WRONG, dry), as_of=TODAY, compute_missing_rates=True))
    assert row["status"] == "no_oil" and f"last test with oil {X04['date']}" in row["reason"]
    assert row["test_date"] == X04["date"]


UNREADABLE = {"well": "X-04", "date": date(2025, 1, 6), "speed_rpm": float("inf")}
ZERO = {"well": "X-04", "date": date(2025, 1, 9), "speed_rpm": 0.0}
DRY = {"well": "X-04", "date": date(2025, 1, 7), "speed_rpm": 150.0, "oil_rate_stb_day": 0.0,
       "water_rate_stb_day": 400.0}
NEGATIVE = {"well": "X-04", "date": date(2025, 1, 8), "speed_rpm": 150.0, "water_rate_stb_day": -5.0}


@pytest.mark.parametrize("more, code, liquid", [
    ((UNREADABLE, DRY, NEGATIVE, ZERO), "invalid_tests", "invalid_tests"),
    ((DRY, NEGATIVE, ZERO), "stopped_well", "stopped_well"),
    ((DRY, NEGATIVE), "no_oil", "negative_value"),        # with no oil, liquid is still asked
    ((NEGATIVE,), "negative_value", "negative_value"),
    ((DRY,), "no_oil", "ok")])
def test_the_reasons_to_refuse_a_well_come_in_one_order_in_every_question(more, code, liquid):
    table = _table(*more)
    assert {row["status"] for row in _questions(table).values()} == {code}
    row = _x04(field.rates_now(table, as_of=TODAY, quantity="liquid_without_diluent",
                               compute_missing_rates=True))
    assert row["status"] == liquid
    assert ("no_oil" in (row["notes"] or "")) is (liquid == "ok")


def test_an_unreadable_row_refuses_a_well_whose_tests_have_no_speed():
    broken = {"well": "X-04", "date": date(2025, 1, 6), "oil_rate_stb_day": float("inf")}
    table = pl.DataFrame([*({**row, "speed_rpm": None} if row["well"] == "X-04" else row
                            for row in ROWS), broken], infer_schema_length=None)
    row = _x04(field.rates_now(table, as_of=TODAY, compute_missing_rates=True))
    assert row["status"] == "invalid_tests" and "2025-01-06" in row["reason"]
    assert row["oil_rate_stb_day"] is None
    assert row["test_date"] == X04["date"]         # its last readable test is still shown
