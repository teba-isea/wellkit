"""Calendar forecasts must never use production hours beyond the cutoff."""

from math import exp
from pathlib import Path
from runpy import run_path

import pytest

engine = run_path(str(Path(__file__).resolve().parents[1] / "evaluation/dca_uptime.py"))
samples = engine["pilot"]()
backtest = engine["backtest"]


def first(rows):
    return {r["policy"]: r for r in backtest(rows[:30], first=24)}


def test_full_uptime_scenario_is_not_the_prediction():
    steady = first(samples["steady"])["uptime"]
    assert steady["full_uptime_bbl"] == [3100, 2900, 3100, 3000, 3100, 3000]
    assert steady["availability"] == 0.5
    assert steady["predicted_bbl"] == [1550, 1450, 1550, 1500, 1550, 1500]
    assert steady["mae_bbl"] == 0
    assert "error_code" not in steady
    resumed = first(samples["recovery"])["uptime"]
    assert resumed["predicted_bbl"] == steady["predicted_bbl"]
    assert resumed["bias_bbl"] == -9100


def test_future_hours_including_missing_cannot_influence_any_forecast():
    rows = samples["steady"]
    changed = rows[:24] + [r._replace(on_stream_hours=None) for r in rows[24:]]
    assert first(rows) == first(changed)
    sentinel = rows[:24] + [r._replace(on_stream_hours=1.0) for r in rows[24:]]
    assert first(sentinel) == first(rows)


def test_missing_exposure_is_not_a_shutdown_and_does_not_move_cutoff():
    rows = list(samples["interruption"])
    runs = first(rows)
    assert runs["exp"]["status"] == "fit_failed"
    adjusted = runs["uptime"]
    assert adjusted["used_months"] == runs["matched"]["used_months"]
    assert adjusted["used_months"][-1] == "2023-11-01"
    assert adjusted["as_of"] == "2023-12-31"
    assert adjusted["availability"] == pytest.approx(334 / (2 * 365))
    assert adjusted["predicted_bbl"][1] == pytest.approx(2900 * 167 / 365)
    rows[23] = rows[23]._replace(on_stream_hours=None)
    assert first(rows)["uptime"]["availability"] == 0.5


def test_varying_exposure_recovers_calendar_decline_despite_gaps():
    rows = samples["steady"]
    data = []
    for i, row in enumerate(rows):
        a = (row.month - rows[0].month).days
        b = a + row.calendar_hours / 24
        u = (0.25, 0.5, 1.0)[i % 3]
        volume = u * 50000 * (exp(-a / 500) - exp(-b / 500))
        hours = None if i in (0, 2, 23) else row.calendar_hours * u
        data.append(row._replace(volume_bbl=volume, on_stream_hours=hours))
    runs = first(data)
    r = runs["uptime"]
    assert r["fit"]["anchor"] == "2022-02-01"
    assert r["fit"]["decline_per_day"] == pytest.approx(0.002, rel=1e-10)
    expected = 50000 * (exp(-730 / 500) - exp(-761 / 500))
    assert r["full_uptime_bbl"][0] == pytest.approx(expected, rel=1e-10)
    assert runs["matched"]["used_months"] == r["used_months"]
    assert r["availability"] == pytest.approx(
        sum(r.on_stream_hours for r in data[12:23]) / (24 * 334)
    )


def test_abstain_if_hours_are_too_sparse_or_measured_oil_is_zero_while_online():
    rows = samples["steady"]
    sparse = rows[:17] + [r._replace(on_stream_hours=None) for r in rows[17:]]
    runs = first(sparse)
    assert runs["matched"]["status"] == "ok"
    assert runs["uptime"]["status"] == "insufficient_recent_hours"
    assert first([*rows[:18], *sparse[18:]])["uptime"]["status"] == "ok"
    unknown = first(samples["unknown"])["uptime"]
    assert unknown["status"] == "insufficient_exposure"
    assert "error_code" not in unknown
    stopped = [rows[0]._replace(volume_bbl=0), *rows[1:]]
    assert first(stopped)["uptime"]["status"] == "fit_failed"


@pytest.mark.parametrize("hours", [5e-324, 1e-305])
def test_unrepresentable_exposure_fails_only_the_normalized_fit(hours):
    rows = samples["steady"]
    runs = first([rows[0]._replace(on_stream_hours=hours), *rows[1:]])
    assert runs["matched"]["status"] == "ok"
    assert "error_code" not in runs["matched"]
    adjusted = runs["uptime"]
    assert adjusted["status"] == "fit_failed"
    assert adjusted["error_code"] == "numeric_range"
    assert adjusted["predicted_bbl"] is adjusted["mae_bbl"] is adjusted["bias_bbl"] is None


@pytest.mark.parametrize("bad", [True, 0, -1, 745, float("inf"), float("nan")])
def test_reject_inconsistent_hours(bad):
    rows = samples["steady"]
    with pytest.raises(ValueError, match="hours"):
        first([rows[0]._replace(on_stream_hours=bad), *rows[1:]])
