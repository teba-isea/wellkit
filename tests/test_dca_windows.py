"""Paired calendar forecasts with a strictly earlier window-selection block."""

from dataclasses import replace
from pathlib import Path
from runpy import run_path

import pytest

engine = run_path(str(Path(__file__).resolve().parents[1] / "evaluation" / "dca.py"))
windows = engine["backtest_windows"]
pilot = engine["window_pilot"]


def test_first_unseen_step_then_six_month_recovery():
    runs = windows(pilot()["step"])
    for row in runs[:5]:
        assert row["bias_bbl"] == pytest.approx(40 * 184)
    second = {r["policy"]: r for r in runs[5:10]}
    short = second["exp6"]
    assert short["fit_start"] == "2023-07-01"
    assert short["predicted_bbl"] == [1860, 1740, 1860, 1800, 1860, 1800]
    assert short["mae_bbl"] == 0
    assert second["exp12"]["fit_start"] == "2023-01-01"
    assert second["exp12"]["mae_bbl"] > second["exp"]["mae_bbl"] > 0
    # A tie on pre-step fits keeps all 24 months, even though six now win.
    choice = second["select_window"]
    assert choice["train_months"] == 24
    assert choice["predicted_bbl"] == second["exp"]["predicted_bbl"]
    assert choice["validation_mae_bbl"] == pytest.approx(
        dict.fromkeys(("exp", "exp12", "exp6"), 40 * 184 / 6)
    )
    assert runs[-1]["train_months"] == 6
    assert runs[-1]["mae_bbl"] == 0


def test_future_sentinel_cannot_change_selection_or_parameters():
    rows = pilot()["step"]
    changed = rows[:30] + [replace(r, volume_bbl=1e7) for r in rows[30:]]
    for old, new in zip(windows(rows), windows(changed), strict=True):
        for key in ("predicted_bbl", "fit", "fit_start", "validation_mae_bbl"):
            assert old[key] == new[key]
    assert windows(changed)[-1]["mae_bbl"] > 1e6


def test_old_zero_invalidates_full_fit_but_recent_window_can_score():
    rows = pilot()["constant"]
    rows[0] = replace(rows[0], volume_bbl=0)
    _, full, six, twelve, choice = windows(rows, first=30)
    assert full["status"] == "fit_failed"
    assert six["mae_bbl"] == twelve["mae_bbl"] == 0
    assert choice["status"] == "selection_failed"
    assert choice["fit_start"] is choice["train_months"] is None
    assert choice["validation_mae_bbl"] == {"exp": None, "exp6": 0, "exp12": 0}


def test_recover_integrated_curve_at_other_horizons():
    rows = pilot()["exp"]
    results = windows(rows, first=15, horizon=3, step=9)
    assert len(results) == 15
    for row in results:
        if row["policy"] != "naive":
            assert row["predicted_bbl"] == pytest.approx(row["actual_bbl"], rel=1e-10)
    with pytest.raises(ValueError):
        windows(rows, first=14, horizon=3)
    with pytest.raises(ValueError):
        windows(rows[:23])
    with pytest.raises(ValueError):
        windows(rows, step=False)
