"""Which test speaks for a well, and whether it can be true: every question of ``field`` agrees."""

from datetime import date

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
