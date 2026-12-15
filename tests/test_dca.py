"""Independent checks through the installed public production API."""

from dataclasses import replace
from datetime import date
from pathlib import Path
from runpy import run_path

import pytest

from wellkit import WellkitError, decline, production

engine = run_path(str(Path(__file__).resolve().parents[1] / "evaluation" / "dca.py"))
backtest = engine["backtest"]


def constant_rate():
    # 10 bbl/day, January 2022 to June 2024 inclusive.
    days = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31] * 2 + [
        31,
        29,
        31,
        30,
        31,
        30,
    ]
    return [
        decline.MonthlyVolume(date(2022 + i // 12, i % 12 + 1, 1), 10 * count)
        for i, count in enumerate(days)
    ]


def test_expanding_calendar_tie_and_signed_cumulative_error():
    rows = constant_rate()
    rows[24] = replace(rows[24], volume_bbl=270)
    rows[25] = replace(rows[25], volume_bbl=310)
    results = backtest(reversed(rows))
    assert [r["as_of"] for r in results] == ["2023-06-30"] * 4 + ["2023-12-31"] * 4
    assert [r["policy"] for r in results] == ["naive", "exp", "hyp", "select"] * 2
    assert results[-1]["validation_mae_bbl"] == {"exp": 0, "hyp": 0}
    assert results[-1]["model"] == "exp"
    for result in results[4:]:
        assert result["status"] == "ok"
        assert "error_code" not in result
        assert "validation_error_codes" not in result
        assert result["predicted_bbl"] == [310, 290, 310, 300, 310, 300]
        assert result["actual_bbl"] == [270, 310, 310, 300, 310, 300]
        assert result["mae_bbl"] == 10
        assert result["bias_bbl"] == 20


def test_hyperbolic_integral_and_unseen_regime_change():
    rows = constant_rate()
    # Integral of 100/(1+t/1000)^2 from day zero to t.
    days = [(r.month - rows[0].month).days for r in rows] + [912]
    cumulative = [100000 * t / (1000 + t) for t in days]
    series = [
        replace(row, volume_bbl=cumulative[i + 1] - cumulative[i])
        for i, row in enumerate(rows)
    ]
    smooth = backtest(series, first=24)
    shifted = backtest(
        series[:24] + [replace(r, volume_bbl=0.6 * r.volume_bbl) for r in series[24:]],
        first=24,
    )
    for before, after in zip(smooth, shifted, strict=True):
        assert before["predicted_bbl"] == after["predicted_bbl"]
        assert before["validation_mae_bbl"] == after["validation_mae_bbl"]
    assert smooth[-1]["model"] == shifted[-1]["model"] == "hyp"
    assert smooth[-1]["mae_bbl"] < 1e-8
    assert shifted[-1]["bias_bbl"] == pytest.approx(
        0.4 * (cumulative[-1] - cumulative[24]), rel=1e-11
    )
    assert shifted[-1]["mae_bbl"] > shifted[1]["mae_bbl"]


def test_only_complete_horizons_and_measured_zero_remains_visible():
    rows = constant_rate()
    rows[18] = replace(rows[18], volume_bbl=0)
    reports = backtest(rows[:27], first=18, step=2)
    assert len(reports) == 8
    assert reports[0]["actual_bbl"][0] == 0
    assert reports[0]["bias_bbl"] == 310
    assert reports[4]["as_of"] == "2023-08-31"
    assert reports[4]["status"] == "ok"
    for row in reports[5:]:
        assert row["status"] == "fit_failed"
        assert row["mae_bbl"] is row["bias_bbl"] is row["predicted_bbl"] is None
    assert reports[6]["error_code"] == reports[7]["error_code"] == "measured_zero"
    assert "validation_error_codes" not in reports[7]


@pytest.mark.parametrize("fault", ["date", "nan"])
def test_invalid_candidate_does_not_win_by_default(monkeypatch, fault):
    original = production.forecast_monthly

    def corrupt(history, model, **kwargs):
        result = original(history, model, **kwargs)
        if isinstance(model, decline.Exponential):
            return result
        last = result.forecast[-1]
        if fault == "date":
            last = replace(last, month_end=result.forecast[0].month_end)
        else:
            last = replace(last, volume_bbl=float("nan"))
        return replace(result, forecast=(*result.forecast[:-1], last))

    monkeypatch.setattr(production, "forecast_monthly", corrupt)
    runs = backtest(constant_rate()[:24])
    assert [r["status"] for r in runs] == [
        "ok",
        "ok",
        "invalid_forecast",
        "selection_failed",
    ]
    assert runs[-1]["model"] is runs[-1]["mae_bbl"] is None
    assert runs[-1]["validation_mae_bbl"] == {"exp": 0, "hyp": None}
    assert runs[-1]["validation_error_codes"] == {"hyp": None}
    assert "error_code" not in runs[-1]


def test_failed_validation_reports_its_code_instead_of_outer_fit_code(monkeypatch):
    original = production.forecast_monthly

    def reject(history, model, **kwargs):
        if isinstance(model, decline.Exponential):
            if len(history) == 12:
                raise OverflowError("unstructured exception text")
            raise WellkitError("numeric_range: unstructured exception text")
        return original(history, model, **kwargs)

    monkeypatch.setattr(production, "forecast_monthly", reject)
    rows = constant_rate()
    rows[0] = replace(rows[0], volume_bbl=0)
    runs = {r["policy"]: r for r in backtest(rows[:24])}
    assert runs["exp"]["status"] == "fit_failed"
    assert runs["exp"]["error_code"] is None
    assert runs["hyp"]["error_code"] == "measured_zero"
    selected = runs["select"]
    assert selected["status"] == "selection_failed"
    assert selected["validation_error_codes"] == {
        "exp": "numeric_range",
        "hyp": "measured_zero",
    }
    assert "error_code" not in selected


def test_window_validation_reports_failures_by_window(monkeypatch):
    original = production.forecast_monthly

    def reject(history, model, **kwargs):
        if len(history) in (6, 18):
            raise OverflowError("unstructured exception text")
        return original(history, model, **kwargs)

    monkeypatch.setattr(production, "forecast_monthly", reject)
    runs = {r["policy"]: r for r in engine["backtest_windows"](constant_rate()[:24])}
    assert runs["exp"]["error_code"] == "numeric_range"
    assert runs["exp6"]["error_code"] == "numeric_range"
    assert runs["exp12"]["status"] == "ok"
    selected = runs["select_window"]
    assert selected["status"] == "selection_failed"
    assert selected["validation_mae_bbl"] == {"exp": 0, "exp12": 0, "exp6": None}
    assert selected["validation_error_codes"] == {"exp6": "numeric_range"}
    assert "error_code" not in selected


@pytest.mark.parametrize(
    "kwargs", [{"first": 8}, {"step": False}, {"horizon": 0}, {"first": 25}]
)
def test_invalid_split(kwargs):
    with pytest.raises(ValueError):
        backtest(constant_rate(), **kwargs)


def test_reject_gaps_duplicates_and_invalid_observations():
    rows = constant_rate()
    for invalid in (
        rows[:3] + rows[4:],
        rows + rows[:1],
        [*rows[:-1], replace(rows[-1], complete=False)],
        [*rows[:-1], replace(rows[-1], month=date(2024, 6, 2))],
        *(
            [*rows[:-1], replace(rows[-1], volume_bbl=v)]
            for v in (True, -1, float("inf"), float("nan"))
        ),
    ):
        with pytest.raises(ValueError):
            backtest(invalid)
