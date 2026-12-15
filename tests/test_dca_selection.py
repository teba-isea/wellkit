"""Analytical integrals, information boundaries and selective coverage."""

from dataclasses import replace
from pathlib import Path
from runpy import run_path

import pytest

from wellkit import decline, production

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
    assert all("validation_error_codes" not in r for r in choice["validation"])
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
    assert "error_code" not in choice
    assert "error_code" not in runs["fallback"]
    if name == "stop":
        assert runs["hyp"]["error_code"] == "measured_zero"
        assert all("validation_error_codes" not in r for r in choice["validation"])
        assert runs["fallback"]["mae_bbl"] > 0


def test_validation_rejection_codes_stay_with_the_failing_block(monkeypatch):
    original = production.forecast_monthly

    def reject(history, model, **kwargs):
        if isinstance(model, decline.Exponential) and len(history) == 18:
            raise OverflowError("unstructured exception text")
        return original(history, model, **kwargs)

    monkeypatch.setattr(production, "forecast_monthly", reject)
    rows = samples["exp"].copy()
    rows[12] = replace(rows[12], volume_bbl=0)
    runs = {row["policy"]: row for row in engine["backtest"](rows)}
    assert runs["hyp"]["error_code"] == "measured_zero"
    for policy in ("selective", "fallback"):
        row = runs[policy]
        earlier, latest = row["validation"]
        assert "validation_error_codes" not in earlier
        assert row["reason"] == latest["reason"] == "validation_failed"
        assert latest["validation_error_codes"] == {
            "exp": "numeric_range",
            "hyp": "measured_zero",
        }
        assert "error_code" not in row
    assert runs["selective"]["status"] == "abstained"
    assert runs["fallback"]["predicted_bbl"] == runs["naive"]["predicted_bbl"]


def test_disagreement_overrides_latest_winner():
    blocks = [{"winner": name, "reason": None} for name in ("exp", "hyp")]
    assert engine["_decision"](blocks, {}) == (None, "winner_changed")
