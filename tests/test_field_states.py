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
