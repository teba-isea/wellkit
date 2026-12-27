"""wellkit.tables.join_nearest and regular_steps, on invented data only."""

from datetime import date, datetime, timedelta, timezone

import pytest

from wellkit import WellkitError, tables

pl = pytest.importorskip("polars")


def at(day, hour=0):
    return datetime(2025, 1, day, hour, tzinfo=timezone.utc)


def readings(rows, basis=True):
    wells, times, rpm, pip, bases = zip(*rows)
    data = {"well": wells, "time": times, "speed_rpm": rpm, "intake_pressure_psi": pip}
    if basis:
        data["pressure_basis"] = bases
    return pl.DataFrame(data, schema_overrides={"speed_rpm": pl.Float64, "intake_pressure_psi": pl.Float64,
                                                "time": pl.Datetime("us", "UTC")})


def test_nearest_fills_only_blanks_within_reach_and_marks_them():
    rows = pl.DataFrame({"well": ["A", "A", "B"], "date": [date(2025, 1, 10), date(2025, 1, 20), date(2025, 1, 10)],
                         "speed_rpm": [None, 90.0, None]}, schema_overrides={"speed_rpm": pl.Float64})
    log = readings([("A", at(10, 6), 100, None, None), ("A", at(10, 20), 120, None, None),
                    ("B", at(20), 300, None, None)])
    out = tables.join_nearest(rows, log, ["speed_rpm"], within=timedelta(days=2))
    assert out["speed_rpm"].to_list() == [100.0, 90.0, None]
    assert out["computed"].to_list() == ["speed_rpm", None, None]
    assert out["speed_rpm_read_at"].to_list() == [at(10, 6), None, None]
    assert out["speed_rpm_not_joined"].to_list() == [None, None, "none_within"]
    later = tables.join_nearest(rows, log, "speed_rpm", within=timedelta(days=2), direction="forward")
    assert later["speed_rpm"].to_list() == [120.0, 90.0, None]
    assert rows["speed_rpm"].to_list() == [None, 90.0, None]


def test_two_readings_equally_near_that_differ_stay_blank():
    rows = pl.DataFrame({"well": ["A", "B", "C"], "time": [at(10, 12)] * 3})
    log = readings([("A", at(10, 11), 100, None, None), ("A", at(10, 13), 120, None, None),
                    ("B", at(10, 11), 100, None, None), ("B", at(10, 13), 100, None, None),
                    ("C", at(10, 12), 1, None, None), ("C", at(10, 12), 2, None, None)])
    out = tables.join_nearest(rows, log, "speed_rpm", within=timedelta(days=1))
    assert out["speed_rpm"].to_list() == [None, 100.0, None]
    assert out["speed_rpm_not_joined"].to_list() == ["equally_near_differ", None, "equally_near_differ"]


def test_pressures_of_one_row_share_one_basis():
    rows = pl.DataFrame({"well": ["A", "B", "C", "D"], "time": [at(10)] * 4,
                         "casing_pressure_psi": [None, 50.0, 50.0, 50.0],
                         "pressure_basis": [None, "gauge", "absolute", None]})
    log = readings([(w, at(10), None, 400, "gauge") for w in "ABCD"])
    out = tables.join_nearest(rows, log, "intake_pressure_psi", within=timedelta(0))
    assert out["intake_pressure_psi"].to_list() == [400.0, 400.0, None, None]
    assert out["pressure_basis"].to_list() == ["gauge", "gauge", "absolute", None]
    assert out["computed"].to_list() == ["pressure_basis; intake_pressure_psi", "intake_pressure_psi", None, None]
    assert out["intake_pressure_psi_not_joined"].to_list()[2:] == ["pressure_basis_differs", "pressure_basis_unknown"]
    unknown = tables.join_nearest(rows, readings([("B", at(10), None, 1, None)], basis=False), "intake_pressure_psi",
                                  within=timedelta(0))
    assert unknown["intake_pressure_psi_not_joined"].to_list()[1] == "pressure_basis_unknown"


def test_join_refusals():
    rows = pl.DataFrame({"well": ["A"], "date": [date(2025, 1, 10)]})
    log = readings([("A", at(10), 1, None, None)])
    for bad, code in [(dict(within=3), "invalid_options"), (dict(columns="torque"), "missing_columns"),
                      (dict(columns="well"), "invalid_options"), (dict(direction="near"), "invalid_options")]:
        options = dict(columns="speed_rpm", within=timedelta(1)) | bad
        with pytest.raises(WellkitError) as refused:
            tables.join_nearest(rows, log, **options)
        assert refused.value.code == code


def test_regular_steps_adds_blank_marked_instants():
    rows = pl.DataFrame({"well": ["B", "A", "A"], "date": [date(2025, 1, 2), date(2025, 1, 3), date(2025, 1, 1)],
                         "rpm": [3, 2, 1]})
    out = tables.regular_steps(rows, every="1d", through=date(2025, 1, 4))
    assert out.columns == ["well", "date", "rpm", "gap"]
    assert out["well"].to_list() == ["B"] * 3 + ["A"] * 4
    assert out["rpm"].to_list() == [3, None, None, 1, None, 2, None]
    assert out["gap"].to_list() == [False, True, True, False, True, False, True]
    months = tables.regular_steps(pl.DataFrame({"well": ["A", "A"], "month": [date(2025, 1, 1), date(2025, 3, 1)]}),
                                  every="1mo")
    assert months["gap"].to_list() == [False, True, False]
    hours = tables.regular_steps(pl.DataFrame({"well": ["A", "A"], "time": [at(1, 0), at(1, 2)]}),
                                 every=timedelta(hours=1))
    assert hours["time"].to_list() == [at(1, 0), at(1, 1), at(1, 2)]


@pytest.mark.parametrize("times, options, code", [
    ([(1, 0), (1, 3)], {"every": "2h"}, "off_grid"), ([(1, 0), (1, 0)], {"every": "1h"}, "conflicting_rows"),
    ([(1, 0)], {"every": "soon"}, "invalid_options"), ([(1, 0)], {"every": "1h", "through": date(2025, 1, 2)}, "invalid_options"),
])
def test_regular_steps_refuses_rather_than_drops(times, options, code):
    rows = pl.DataFrame({"well": ["A"] * len(times), "time": [at(*t) for t in times]})
    with pytest.raises(WellkitError) as refused:
        tables.regular_steps(rows, **options)
    assert refused.value.code == code
