"""DCA-005. Require repeated historical wins before issuing a decline forecast."""

from pathlib import Path
from runpy import run_path

from wellkit import decline

base = run_path(str(Path(__file__).with_name("dca.py")))
read_csv = base["read_csv"]
RESOLUTION = 0.01  # DCA-001 reporting resolution, bbl per calendar month


def pilot():
    series = base["pilot"]()
    steady = [
        decline.MonthlyVolume(row.month, 100 * base["_end"](row.month).day)
        for row in series["exp"]
    ]
    series["steady"] = steady
    series["stop"] = [
        decline.MonthlyVolume(row.month, 0 if i == 23 else row.volume_bbl)
        for i, row in enumerate(series["exp"])
    ]
    return series


def _validation(train, validation):
    runs = {
        name: base["_evaluate"](name, train, validation)
        for name in ("naive", "exp", "hyp")
    }
    losses = {name: row["mae_bbl"] for name, row in runs.items()}
    block = {
        "as_of": runs["naive"]["as_of"],
        "mae_bbl": losses,
        "winner": None,
        "reason": None,
    }
    if None in losses.values():
        return dict(
            block,
            reason="validation_failed",
            validation_error_codes=base["_failed_codes"](runs),
        )
    best, other = sorted(("exp", "hyp"), key=losses.__getitem__)
    if losses["naive"] - losses[best] <= RESOLUTION:
        return dict(block, reason="no_gain_over_naive")
    if losses[other] - losses[best] <= RESOLUTION:
        return dict(block, reason="indistinguishable_curves")
    if runs[best]["fit"]["decline_per_day"] <= 0:
        return dict(block, reason="no_decline")
    return dict(block, winner=best)


def _decision(blocks, runs):
    earlier, latest = blocks
    for block in blocks:
        if block["reason"]:
            return None, block["reason"]
    winner = latest["winner"]
    if earlier["winner"] != winner:
        return None, "winner_changed"
    fit = runs[winner]["fit"]
    if fit is None:
        return None, "refit_failed"
    if fit["decline_per_day"] <= 0:
        return None, "no_decline"
    return winner, None


def backtest(history, *, first=24, horizon=6, step=6):
    if any(type(k) is not int or k <= 0 for k in (first, horizon, step)):
        raise ValueError("positive integer month counts required")
    if first < 12 + 2 * horizon:
        raise ValueError(
            "selection requires twelve months before two validation blocks"
        )
    rows = base["_series"](history)
    if len(rows) < first + horizon:
        raise ValueError("insufficient history for a complete test horizon")

    reports = []
    for n in range(first, len(rows) - horizon + 1, step):
        blocks = [
            _validation(rows[:k], rows[k : k + horizon])
            for k in (n - 2 * horizon, n - horizon)
        ]
        controls = base["backtest"](
            rows[: n + horizon], first=n, horizon=horizon, step=step
        )
        # A scoring overflow depends on the target and must never trigger fallback.
        if any(row["status"] == "invalid_score" for row in controls):
            raise ValueError("outer score overflow")
        reports.extend(controls)
        runs = {row["policy"]: row for row in controls}
        winner, reason = _decision(blocks, runs)
        chosen = runs[winner or "naive"]
        if winner is None:
            selective = dict(
                chosen,
                model=None,
                fit=None,
                status="abstained",
                predicted_bbl=None,
                mae_bbl=None,
                bias_bbl=None,
            )
            selective.pop("error_code", None)
        else:
            selective = chosen
        for policy, row in (("selective", selective), ("fallback", chosen)):
            reports.append(dict(row, policy=policy, reason=reason, validation=blocks))
    return reports
