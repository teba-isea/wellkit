"""Independent controls for interruption, break and ensemble behavior."""

from dataclasses import replace
from pathlib import Path
from runpy import run_path

import pytest

from wellkit import decline, production

engine = run_path(
    str(Path(__file__).resolve().parents[1] / "evaluation/dca_operations.py")
)
backtest = engine["backtest"]
samples = engine["pilot"]()


def at(rows, n):
    return {r["policy"]: r for r in backtest(rows[: n + 6], first=n)}


def test_zero_run_and_return_require_history_available_at_origin():
    rows = samples["interruption"]
    stopped = at(rows, 18)
    for policy in ("restart", "segment"):
        r = stopped[policy]
        assert r["interruptions"] == [
            {"zero_from": "2023-05-01", "positive_again": None}
        ]
        assert r["status"] == "insufficient_positive_history"
        assert r["predicted_bbl"] is None
        assert "error_code" not in r
    assert stopped["naive"]["bias_bbl"] == -18400
    assert at(rows, 20)["restart"]["status"] == "insufficient_positive_history"
    resumed = at(rows, 24)
    assert resumed["exp"]["status"] == resumed["weighted"]["status"] == "fit_failed"
    assert (
        resumed["weighted"]["error_code"]
        == resumed["exp"]["error_code"]
        == "measured_zero"
    )
    assert resumed["blend"]["status"] == "component_failed"
    assert "error_code" not in resumed["blend"]
    assert resumed["blend"]["component_statuses"]["exp6"] == "ok"
    assert resumed["blend"]["component_error_codes"] == {
        "exp": "measured_zero",
        "exp12": "measured_zero",
    }
    for policy in ("restart", "segment"):
        r = resumed[policy]
        assert r["fit_start"] == "2023-07-01"
        assert r["interruptions"][0]["positive_again"] == "2023-07-01"
        assert r["predicted_bbl"] == [3100, 2900, 3100, 3000, 3100, 3000]
        assert "error_code" not in r


def test_weighted_success_and_blend_component_failure_do_not_inherit_code(monkeypatch):
    original = production.forecast_monthly

    def reject(history, model, **kwargs):
        if len(history) == 24:
            raise OverflowError("unstructured exception text")
        return original(history, model, **kwargs)

    monkeypatch.setattr(production, "forecast_monthly", reject)
    runs = at(samples["constant"], 24)
    assert runs["exp"]["error_code"] == "numeric_range"
    assert runs["weighted"]["status"] == "ok"
    assert runs["blend"]["status"] == "component_failed"
    assert runs["blend"]["component_statuses"] == {
        "exp": "fit_failed",
        "exp12": "ok",
        "exp6": "ok",
    }
    assert "error_code" not in runs["weighted"]
    assert "error_code" not in runs["blend"]
    assert runs["blend"]["component_error_codes"] == {"exp": "numeric_range"}


def test_segment_reports_failure_of_its_screen(monkeypatch):
    original = decline.fit_monthly

    def reject(history, model, **kwargs):
        if len(history) == 6:
            raise OverflowError("unstructured exception text")
        return original(history, model, **kwargs)

    monkeypatch.setattr(decline, "fit_monthly", reject)
    runs = at(samples["step"], 24)
    assert runs["restart"]["status"] == "ok"
    assert "error_code" not in runs["restart"]
    segment = runs["segment"]
    assert segment["status"] == "screen_failed"
    assert segment["error_code"] == "numeric_range"
    assert segment["mae_bbl"] is segment["bias_bbl"] is segment["predicted_bbl"] is None


def test_step_requires_six_observed_months_and_future_cannot_change_break():
    rows = samples["step"]
    before = at(rows, 18)
    assert before["segment"]["break_month"] is None
    assert before["segment"]["bias_bbl"] == 40 * 184
    after = at(rows, 24)
    assert after["segment"]["break_month"] == "2023-07-01"
    assert after["segment"]["mae_bbl"] == 0
    assert after["restart"]["mae_bbl"] > 0
    other = at(rows[:24] + [replace(r, volume_bbl=0) for r in rows[24:]], 24)
    for key in after:
        assert other[key]["predicted_bbl"] == after[key]["predicted_bbl"]
        assert other[key]["fit"] == after[key]["fit"]
        assert other[key]["mae_bbl"] != after[key]["mae_bbl"]
    assert other["segment"]["break_month"] == after["segment"]["break_month"]


@pytest.mark.parametrize("case", ["exp", "constant"])
def test_smooth_controls_do_not_trigger_a_split(case):
    for r in backtest(samples[case], first=24):
        assert r.get("break_month") is None
        if r["policy"] != "naive":
            assert r["predicted_bbl"] == pytest.approx(r["actual_bbl"], rel=1e-10)


def test_blend_averages_monthly_forecasts_not_scores():
    rows = samples["step"]
    windows = engine["base"]["backtest_windows"](rows[:30], first=24)
    predicted = [
        r["predicted_bbl"] for r in windows if r["policy"] in ("exp", "exp6", "exp12")
    ]
    expected = [sum(month) / 3 for month in zip(*predicted, strict=True)]
    result = at(rows, 24)["blend"]
    assert result["predicted_bbl"] == pytest.approx(expected, rel=1e-12)
    assert result["fit"] is None
    assert result["mae_bbl"] == pytest.approx(
        sum(abs(p - y) for p, y in zip(expected, result["actual_bbl"], strict=True)) / 6
    )
