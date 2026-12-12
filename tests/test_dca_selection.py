"""Analytical integrals, information boundaries and selective coverage."""

from pathlib import Path
from runpy import run_path

import pytest

engine = run_path(
    str(Path(__file__).resolve().parents[1] / "evaluation/dca_selection.py")
)
samples = engine["pilot"]()


def policies(name):
    rows = samples[name]
    result = engine["backtest"](rows)
    assert result[:4] == engine["base"]["backtest"](rows, first=24)
    return {record["policy"]: record for record in result}


@pytest.mark.parametrize("name", ["exp", "hyp"])
def test_two_historical_wins_recover_integrated_curve(name):
    runs = policies(name)
    choice = runs["selective"]
    assert [r["as_of"] for r in choice["validation"]] == ["2022-12-31", "2023-06-30"]
    assert all(r["winner"] == name for r in choice["validation"])
    assert choice["model"] == name
    assert choice["mae_bbl"] < 1e-7
    assert runs["fallback"]["predicted_bbl"] == runs[name]["predicted_bbl"]


def test_unseen_step_cannot_change_decision_or_predictions():
    clean = policies("hyp")["selective"]
    step = policies("step")["selective"]
    for key in ("model", "fit", "reason", "validation", "predicted_bbl"):
        assert step[key] == clean[key]
    # Jan 2022 through Dec 2023, then the first six months of leap year 2024.
    lost = 40000 * (912 / 1912 - 730 / 1730)
    assert step["bias_bbl"] == pytest.approx(lost, abs=1e-6)
    assert step["mae_bbl"] == pytest.approx(lost / 6, abs=1e-7)


@pytest.mark.parametrize(
    ("name", "reason"), [("steady", "no_gain_over_naive"), ("stop", "refit_failed")]
)
def test_abstention_is_unscored_and_fallback_is_observable(name, reason):
    runs = policies(name)
    choice = runs["selective"]
    assert choice["reason"] == reason
    assert choice["status"] == "abstained"
    for key in ("model", "fit", "predicted_bbl", "mae_bbl", "bias_bbl"):
        assert choice[key] is None
    assert runs["fallback"]["predicted_bbl"] == runs["naive"]["predicted_bbl"]
    if name == "stop":
        assert runs["fallback"]["mae_bbl"] > 0


def test_disagreement_overrides_latest_winner():
    blocks = [{"winner": name, "reason": None} for name in ("exp", "hyp")]
    assert engine["_decision"](blocks, {}) == (None, "winner_changed")
