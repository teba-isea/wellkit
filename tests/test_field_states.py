"""What a few tests say about one small well: stopped, without oil, at what speed, before a job."""

from datetime import date, datetime, timedelta, timezone

import pytest

pl = pytest.importorskip("polars")

from wellkit import field

TODAY = date(2025, 1, 10)


def _day(age):
    return TODAY - timedelta(age)


def _test(age, **values):
    return {"well": "A", "date": _day(age), **values}


def _table(*rows):
    return pl.DataFrame(list(rows), infer_schema_length=None)


def _readings(*pairs):
    return pl.DataFrame([{"well": "A", "speed_rpm": float(speed),
                          "time": datetime.combine(_day(age), datetime.min.time(), timezone.utc)}
                         for age, speed in pairs])


def _now(*rows, readings=None, **options):
    options = {"as_of": TODAY, "compute_missing_rates": True, **options}
    return field.rates_now(_table(*rows), readings=readings, **options).rows.to_dicts()[0]


def _change(*rows, **options):
    options = {"as_of": TODAY, "compute_missing_rates": True, **options}
    return field.rate_changes(_table(*rows), **options).rows.to_dicts()[0]


IMPOSSIBLE = _test(15, oil_rate_stb_day=100.0, water_rate_stb_day=50.0, speed_rpm=100.0,
                   liquid_without_diluent_stb_day=500.0)
PRESSURE = _test(5, intake_pressure_psi=400.0, pressure_basis="gauge")
MAY_RUN = (f"the test of {_day(15)}, which cannot be true, shows production: the well may have "
           "restarted, correct that test or test again")


@pytest.mark.parametrize("last, status, zero", [
    ({"oil_rate_stb_day": 0.0, "water_rate_stb_day": 300.0}, "no_oil", None),
    ({"speed_rpm": 0.0}, "stopped_well", None),
    ({"oil_rate_stb_day": 0.0, "water_rate_stb_day": 0.0}, "stopped_well", None),
    ({"intake_pressure_psi": 390.0, "pressure_basis": "gauge"}, "stopped_well", 20)])
def test_an_impossible_test_does_not_lift_a_stop_or_a_lack_of_oil(last, status, zero):
    rows = (_test(28, oil_rate_stb_day=300.0, speed_rpm=100.0), _test(20, **last), IMPOSSIBLE, PRESSURE)
    readings = None if zero is None else _readings((zero, 0.0))
    now, plain = (_now(*kept, readings=readings) for kept in (rows, (*rows[:2], PRESSURE)))
    assert (now["status"], now["oil_rate_stb_day"]) == (status, None)
    assert now["reason"] == f"{plain['reason']}; {MAY_RUN}"
    if zero is None:
        change = _change(*rows, min_days=5)
        assert (change["status"], change["change_stb_day"]) == (status, None)
        assert change["reason"] == now["reason"]


def test_an_impossible_test_does_not_stop_a_well_either():
    zero = {**IMPOSSIBLE, "oil_rate_stb_day": 0.0, "water_rate_stb_day": 0.0, "speed_rpm": 0.0}
    now = _now(_test(28, oil_rate_stb_day=300.0, speed_rpm=100.0), zero, PRESSURE)
    assert (now["status"], now["oil_rate_stb_day"]) == ("value_without_range", 300.0)


def _orders(*rows):
    return rows, tuple(reversed(rows))


GOOD = _test(25, oil_rate_stb_day=300.0, speed_rpm=100.0)


def test_records_of_a_date_that_disagree_about_the_speed_give_none():
    pair = _test(5, speed_rpm=100.0), _test(5, speed_rpm=200.0)
    first, second = (_now(*rows, readings=_readings((10, 120.0))) for rows in _orders(GOOD, *pair))
    assert first == second
    assert (first["status"], first["oil_rate_stb_day"], first["speed_rpm"]) == (
        "conflicting_tests", None, None)
    assert str(_day(5)) in first["reason"] and "speed" in first["reason"]
    assert (first["last_test_stb_day"], first["test_date"]) == (300.0, _day(25))
    # The pressure needs no speed; a pair that agrees gives it.
    psi = _test(25, intake_pressure_psi=400.0, pressure_basis="gauge", speed_rpm=100.0)
    row = _now(psi, *pair, readings=_readings((10, 120.0)), quantity="intake_pressure")
    assert (row["intake_pressure_psi"], row["speed_rpm"], row["speed_date"]) == (400.0, None, None)
    same = _now(GOOD, pair[1], {**pair[1], "casing_pressure_psi": 50.0, "pressure_basis": "gauge"}, readings=_readings((10, 120.0)))
    assert (same["oil_rate_stb_day"], same["speed_rpm"]) == (600.0, 200.0)


@pytest.mark.parametrize("speeds", [(100.0, 200.0), (0.0, 200.0)])
def test_two_readings_of_one_time_that_disagree_give_no_speed(speeds):
    pairs = [(5, speed) for speed in speeds]
    first, second = (_now(GOOD, readings=_readings((10, 120.0), *order)) for order in _orders(*pairs))
    assert first == second
    assert (first["status"], first["oil_rate_stb_day"]) == ("conflicting_readings", None)
    assert first["last_test_stb_day"] == 300.0


@pytest.mark.parametrize("last, status, said", [
    ({"speed_rpm": 0.0}, "stopped_well", f"last producing test {_day(25)}"),
    ({"oil_rate_stb_day": 0.0, "water_rate_stb_day": 300.0}, "no_oil",
     f"last test with oil {_day(25)} (its records disagree)")])
def test_records_that_disagree_are_not_shown_as_the_last_producing_test(last, status, said):
    twin = {**GOOD, "oil_rate_stb_day": 500.0}
    first, second = (_now(*rows) for rows in _orders(GOOD, twin, _test(5, **last)))
    assert first == second
    assert (first["status"], first["last_test_stb_day"]) == (status, None)
    assert first["reason"].endswith(said)
    assert _now(GOOD, dict(GOOD, casing_pressure_psi=50.0, pressure_basis="gauge"), _test(5, **last))["last_test_stb_day"] == 300.0


def test_the_order_of_the_rows_does_not_choose_the_words_either():
    twins = (_test(5, water_rate_stb_day=-5.0), _test(5, water_cut=1.5),
             _test(5, oil_rate_stb_day=200.0, computed="oil_rate_stb_day"),
             _test(5, oil_rate_stb_day=200.0, computed="water_rate_stb_day", casing_pressure_psi=1.0,
                   pressure_basis="gauge"))
    first, second = (_now(*rows) for rows in _orders(GOOD, *twins))
    assert first == second


def test_a_reading_of_zero_older_than_a_producing_test_does_not_stop_the_well():
    zero = _readings((20, 0.0))
    row = _now(_test(5, oil_rate_stb_day=300.0), readings=zero)
    assert (row["status"], row["oil_rate_stb_day"], row["test_date"]) == (
        "value_without_range", 300.0, _day(5))
    assert _now(_test(20, oil_rate_stb_day=300.0), readings=zero)["status"] == "stopped_well"
    # A later test that also reads zero is the one that says it.
    row = _now(GOOD, _test(5, speed_rpm=0.0), readings=zero)
    assert row["status"] == "stopped_well" and f"latest valid test, {_day(5)}" in row["reason"]


LIQUID = {"speed_rpm": 100.0, "diluent_rate_stb_day": 0.0}


def test_a_test_newer_than_the_latest_with_oil_does_not_hide_the_change():
    rows = (_test(100, oil_rate_stb_day=300.0, water_rate_stb_day=100.0,
                  liquid_with_diluent_stb_day=400.0, **LIQUID),
            _test(5, oil_rate_stb_day=280.0, water_rate_stb_day=100.0,
                  liquid_with_diluent_stb_day=380.0, **LIQUID))
    blank = {"water_rate_stb_day": 100.0, "liquid_with_diluent_stb_day": 390.0, **LIQUID}
    alone = _change(*rows, compute_missing_rates=False)
    assert (alone["status"], alone["change_stb_day"]) == ("other_interval", -20.0)
    for age in (3, 300):            # newer than the pair, or in a window that gives none
        row = _change(*rows, _test(age, **blank), compute_missing_rates=False)
        assert (row["status"], row["change_stb_day"]) == ("other_interval", -20.0), age
        assert ("newer_test_left_out" in (row["notes"] or "")) is (age == 3)
    row = _change(*rows, _test(200, **blank), compute_missing_rates=False)
    assert row["status"] == "rate_computable_not_reported"    # computing it gives the pair asked


JOB = _day(60)
AGES = [*range(70, 200, 10), *range(20, 60, 5)]


def test_without_an_earlier_test_the_reason_names_the_days_asked():
    answer = _change(_test(5, oil_rate_stb_day=300.0, speed_rpm=100.0))
    assert answer["status"] == "no_earlier_test"
    assert "from 150 to 240 days before" in answer["reason"]


def _job(*more, rows=None, compute_missing_rates=True, **table):
    rows = [_test(age, oil_rate_stb_day=300.0, water_rate_stb_day=100.0, uptime_fraction=1.0)
            for age in AGES] if rows is None else rows
    jobs = pl.DataFrame([{"well": "A", "job_date": JOB, **table}])
    return field.job_outcomes(jobs, tests=_table(*rows, *more), as_of=TODAY, review_days=50,
                              compute_missing_rates=compute_missing_rates).rows.to_dicts()[0]


def test_a_record_that_only_lacks_a_rate_does_not_conflict_in_a_job():
    alone = _job()
    assert alone["status"] == "value_without_range"
    for blank in ({"intake_pressure_psi": 400.0, "pressure_basis": "gauge"}, {"speed_rpm": 90.0},
                  {"uptime_fraction": 1.0}, {"oil_rate_stb_day": 300.0}):
        assert _job(_test(30, **blank)) == alone, blank
    for other in ({"oil_rate_stb_day": 200.0}, {"uptime_fraction": 0.5}, {
            "liquid_without_diluent_stb_day": 500.0}):
        row = _job(_test(30, **other))
        assert row["status"] == "conflicting_tests" and str(_day(30)) in row["reason"], other


def test_a_conflict_on_a_day_that_the_job_does_not_read_does_not_refuse_it():
    alone = _job(job_end_date=_day(58))
    for age in (960, 60, 59, 5):          # long before, on the days of the job, after the review
        pair = (_test(age, oil_rate_stb_day=rate, uptime_fraction=1.0) for rate in (200.0, 100.0))
        assert _job(*pair, job_end_date=_day(58)) == alone, age
    # The other wells too: a conflict that is not read does not take one from the cohort.
    others = [{**_test(age, oil_rate_stb_day=300.0, uptime_fraction=1.0), "well": well}
              for well in "BCDEF" for age in AGES]
    twins = [{**_test(960, oil_rate_stb_day=rate), "well": "B"} for rate in (1.0, 2.0)]
    assert _job(*others)["field_ratio"] is not None
    assert _job(*others, *twins) == _job(*others)
    # Months are read from the first one on, and not after the review.
    months = [{"well": "A", "month": date(2022 + k // 12, k % 12 + 1, 1), "oil_stb": 9000.0,
               "producing_days": 28.0} for k in range(36)]
    ask = lambda *more: field.job_outcomes(
        pl.DataFrame({"well": ["A"], "job_date": [date(2024, 6, 15)]}), as_of=TODAY, review_days=92,
        monthly=pl.DataFrame([*months, *more])).rows.to_dicts()[0]
    assert ask(months[-1]) == ask(months[29]) == ask()
    assert ask(months[0])["status"] == ask(months[31])["status"] == "conflicting_records"


def test_a_test_with_oil_below_zero_is_left_out_of_a_job_and_named():
    alone = _job()
    below = {"liquid_with_diluent_stb_day": 100.0, "water_rate_stb_day": 80.0,
             "diluent_rate_stb_day": 40.0}
    for computing in (True, False):
        row = _job(_test(33, **below), compute_missing_rates=computing)
        assert row["gain_oil_rate_stb_day"] == alone["gain_oil_rate_stb_day"]
        assert row["status"] == "value_without_range" and "oil_below_zero_left_out" in row["notes"]
        assert f"left out: in the test of {_day(33)}" in row["reason"]
    assert "left_out" not in _job(_test(5, **below))["notes"]            # after the review


def _efficiency(**values):
    """Whether each question doubts the efficiency of the latest of three equal tests."""
    rows = [_test(age, speed_rpm=100.0, liquid_with_diluent_stb_day=600.0, water_cut=0.1,
                  water_cut_basis="with_diluent", diluent_rate_stb_day=50.0, **values)
            for age in (200, 190, 5)]
    table, options = _table(*rows), {"as_of": TODAY, "compute_missing_rates": True}
    rows = [field.rates_now(table, **options), field.rate_changes(table, **options),
            field.diluent_need(table, target_api=16, crude_api=8.5, diluent_api=47, **options)]
    told = {"efficiency_above_one" in (answer.rows["notes"][0] or "") for answer in rows}
    judged = field.suspect_tests(table, compute_missing_rates=True).rows.to_dicts()
    return told | {"efficiency_above" in next(r["status"] for r in judged if r["date"] == _day(5))}


@pytest.mark.parametrize("values, doubted", [
    # A place not recorded counts as above the pump: 550 of 560 pumped, not 600.
    ({"displacement_bbl_day_per_rpm": 5.6}, False),
    ({"displacement_bbl_day_per_rpm": 5.6, "diluent_injection": "below_pump"}, True),
    ({"displacement_bbl_day_per_rpm": 5.9}, False),
    ({"displacement_bbl_day_per_rpm": 4.5}, True),
    # Both are checked: 0.8 reported does not excuse 1.2 from the constant, nor the other way.
    ({"displacement_bbl_day_per_rpm": 4.5, "volumetric_efficiency": 0.8}, True),
    ({"displacement_bbl_day_per_rpm": 6.0, "volumetric_efficiency": 1.1}, True),
    ({"displacement_bbl_day_per_rpm": 6.0, "volumetric_efficiency": 0.8}, False)])
def test_every_question_judges_the_efficiency_of_a_test_the_same(values, doubted):
    assert _efficiency(**values) == {doubted}


def test_a_job_names_the_doubtful_tests_it_reads():
    rows = [_test(age, oil_rate_stb_day=300.0, uptime_fraction=1.0,
                  volumetric_efficiency=1.2 if age in (5, 30, 40, 50, 100) else 0.8) for age in [*AGES, 5]]
    row = _job(rows=rows)
    assert "efficiency_above_one" in row["notes"]
    assert f"doubtful: the tests of {_day(100)}, {_day(50)}, {_day(40)} and 1 more" in row["reason"]
    plain = _job(rows=[{**r, "volumetric_efficiency": 0.8} for r in rows])
    assert "doubtful" not in plain["reason"]
    assert plain["gain_oil_rate_stb_day"] == row["gain_oil_rate_stb_day"]


@pytest.mark.parametrize("wrong", [{"valid": False}, {"water_cut": 12.0}])
def test_a_rejected_or_impossible_record_does_not_change_the_judgement_of_another(wrong):
    # Efficiency 0.8 four times and then 0.3; the wrong records say 0.1 and give only the oil.
    rows = [_test(age, liquid_with_diluent_stb_day=500.0, volumetric_efficiency=0.8)
            for age in (100, 90, 80, 70)] + [
        _test(60, liquid_with_diluent_stb_day=500.0, volumetric_efficiency=0.3)]
    more = [_test(age, oil_rate_stb_day=300.0, volumetric_efficiency=0.1, **wrong)
            for age in (100, 95, 94, 93, 92, 91, 60)]
    ask = lambda *given: [
        (row["date"], row["status"], row["quantity"]) for row in field.suspect_tests(
            _table(*given)).rows.sort("date").to_dicts()]
    alone, among = ask(*rows), ask(*rows, *more)
    assert (_day(60), "efficiency_far_below_own_past", "liquid_with_diluent") in alone
    assert set(alone) <= set(among)


def test_the_speed_of_a_rejected_test_does_not_hide_the_last_test_as_measured():
    alone = _now(_test(5, oil_rate_stb_day=300.0))
    assert (alone["status"], alone["oil_rate_stb_day"]) == ("value_without_range", 300.0)
    assert _now(_test(5, oil_rate_stb_day=300.0), _test(9, speed_rpm=100.0, valid=False)) == alone


def test_a_well_with_a_bad_pump_and_a_bad_test_is_reported():
    pumps = pl.DataFrame({"well": ["A"], "installed_on": [_day(300)],
                          "displacement_bbl_day_per_rpm": [-1.0]})
    answer = field.suspect_tests(_table(GOOD, _test(5, speed_rpm=float("inf"))), pumps=pumps)
    assert answer.rows["date"].null_count() == 1 and answer.rows.height == 3
