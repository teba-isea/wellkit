"""Availability, forecast and score controls for dated DCA comparisons."""

from pathlib import Path
from runpy import run_path

import pytest

ENGINE = run_path(
    str(Path(__file__).resolve().parents[1] / "evaluation/dca_comparison.py")
)
read_csv = ENGINE["read_csv"]
backtest = ENGINE["backtest"]
HEADER = "well,month,volume_bbl\n"
DATED = "well,month,volume_bbl,available_on\n"


def compare(csv, issued="2024-01-31", lag=1, horizon=2):
    rows = read_csv(csv.encode())["A"]
    runs = backtest(rows, issued_on=[issued], lag_months=lag, horizon=horizon)
    assert [r["policy"] for r in runs] == ["exp", "rescaled", "naive"]
    return runs


def test_gap_uses_true_months_and_keeps_missing_targets_in_paired_bounds():
    # The profile optimum for Aug, Oct and Dec is C=400 and exp(-61D)=1/2.
    csv = HEADER + "A,2023-08-01,405\nA,2023-10-01,180\nA,2023-12-01,120\n"
    runs = compare(csv + "A,2024-01-01,0\nA,2024-02-01,0\nA,2024-03-01,\n")
    raw, scaled, naive = runs
    for row in runs:
        assert row["input_format"] == "snapshot"
        assert row["as_of"] == "2023-12-31" and row["issued_on"] == "2024-01-31"
        assert row["last_observed_month"] == "2023-12-01"
        assert row["last_available_on"] is None
        assert row["train_months"] == 3
        assert row["target_months"] == ["2024-02-29", "2024-03-31"]
        assert row["actual_bbl"] == [0, None]
        assert row["status"] == "incomplete_target"
        assert row["mae_bbl"] is row["bias_bbl"] is None
    assert raw["predicted_bbl"] == pytest.approx(
        [46.7440643832, 35.5567833441], rel=1e-7
    )
    assert scaled["predicted_bbl"] == pytest.approx(
        [56.0928772599, 42.668140013], rel=1e-7
    )
    assert naive["predicted_bbl"] == pytest.approx([120 * 29 / 31, 120], rel=1e-12)
    assert scaled["fit"]["scale_factor"] == pytest.approx(1.2, rel=1e-7)
    assert scaled["fit"]["last_fitted_bbl"] == pytest.approx(100, rel=1e-7)

    # Complete the same missing month at either endpoint, holding the forecast fixed.
    complete = [
        compare(csv + f"A,2024-02-01,0\nA,2024-03-01,{total}\n") for total in (0, 1_000)
    ]
    for index, row in enumerate((raw, scaled)):
        deltas = []
        for scenario in complete:
            assert scenario[index]["predicted_bbl"] == row["predicted_bbl"]
            deltas.append(scenario[index]["mae_bbl"] - scenario[2]["mae_bbl"])
        assert row["mae_delta_vs_naive_bbl"] == pytest.approx(sorted(deltas), abs=1e-10)
        assert deltas[0] < 0 < deltas[1]
    assert naive["mae_delta_vs_naive_bbl"] is None
    # Each comparison with persistence is ambiguous. The cost of changing
    # the level alone stays positive for every possible March volume.
    level_effect = [
        scenario[1]["mae_bbl"] - scenario[0]["mae_bbl"] for scenario in complete
    ]
    assert min(level_effect) > 1
    assert scaled["mae_delta_vs_exp_bbl"] == pytest.approx(
        sorted(level_effect), abs=1e-10
    )
    assert raw["mae_delta_vs_exp_bbl"] is naive["mae_delta_vs_exp_bbl"] is None


def test_later_revisions_change_only_eligible_origins_and_final_scores():
    past = (
        DATED
        + "A,2024-03-01,310,2024-04-30\n"
        + "A,2024-01-01,310,2024-02-20\n"
        + "A,2024-02-01,290,2024-03-05\n"
    )
    snapshot = past + (
        "A,2024-03-01,620,2024-05-01\n"
        "A,2024-04-01,500,2024-05-02\n"
        "A,2024-04-01,,2024-05-31\n"
        "A,2024-05-01,999,2024-06-10\n"
        "A,2024-05-01,275,2024-08-01\n"
        "A,2024-06-01,310,2024-07-01\n"
    )
    april = "2024-04-30"
    may = "2024-05-31"
    controls = compare(past, april)
    rows = read_csv(snapshot.encode())["A"]
    runs = backtest(rows, issued_on=[may, april], lag_months=1, horizon=2)
    assert len(runs) == 6
    assert runs == backtest(
        list(reversed(rows)), issued_on=[april, may], lag_months=1, horizon=2
    )
    for issued, later in zip(controls, runs[:3], strict=True):
        assert issued["actual_bbl"] == [None, None]
        assert issued["predicted_bbl"] == later["predicted_bbl"]
        assert issued["fit"] == later["fit"]
        assert later["input_format"] == "availability_dated"
        assert later["last_available_on"] == "2024-04-30"
        assert later["actual_bbl"] == [275, 310]
        assert later["predicted_bbl"] == pytest.approx([310, 300])
        assert later["mae_bbl"] == pytest.approx(22.5)
        assert later["bias_bbl"] == pytest.approx(25)
    for row in runs[3:]:
        assert row["issued_on"] == may and row["as_of"] == april
        assert row["last_observed_month"] == "2024-03-01"
        assert row["last_available_on"] == "2024-05-01"
        assert row["last_observed_bbl"] == 620 and row["train_months"] == 3
        assert row["actual_bbl"] == [310, None]
    assert runs[-1]["predicted_bbl"] == pytest.approx([600, 620])


def test_lag_excludes_even_an_early_publication_and_preserves_the_leap_day():
    # December's revision arrives too late. January and February are known,
    # but the design deliberately stops the production window in December.
    csv = DATED + (
        "A,2023-10-01,310,2023-11-08\n"
        "A,2023-11-01,300,2023-12-09\n"
        "A,2023-12-01,310,2024-02-29\n"
        "A,2023-12-01,620,2024-03-01\n"
        "A,2024-01-01,0,2024-02-01\n"
        "A,2024-02-01,0,2024-02-29\n"
    )
    for row in compare(csv, "2024-02-29", lag=2):
        assert row["as_of"] == "2023-12-31"
        assert row["train_months"] == 3
        assert row["last_observed_bbl"] == 310
        assert row["target_months"] == ["2024-03-31", "2024-04-30"]
        assert row["status"] == "incomplete_target"
        assert row["predicted_bbl"] == pytest.approx([310, 300])
        assert row["actual_bbl"] == [None, None]


def test_zero_and_a_missing_history_are_distinct_failures():
    csv = HEADER + (
        "A,2023-10-01,310\nA,2023-11-01,300\nA,2023-12-01,0\n"
        "A,2024-02-01,0\nA,2024-03-01,120\n"
    )
    raw, scaled, naive = compare(csv)
    for row in (raw, scaled):
        assert row["status"] == "fit_failed"
        assert row["error_code"] == "measured_zero"
        assert row["predicted_bbl"] is row["mae_delta_vs_naive_bbl"] is None
        assert row["mae_bbl"] is row["bias_bbl"] is None
    assert naive["status"] == "ok" and naive["predicted_bbl"] == [0, 0]
    assert naive["mae_bbl"] == 60 and naive["bias_bbl"] == -120
    for row in compare(csv, "2023-08-31", lag=0):
        assert row["train_months"] == 0
        assert row["last_observed_month"] is None
        assert row["status"] == "fit_failed"
        assert row["error_code"] == "insufficient_data"


def test_unrepresentable_scale_preserves_independent_forecasts():
    # Last positive volume / fitted March volume underflows to zero.
    csv = (
        HEADER
        + "A,2024-01-01,310\nA,2024-02-01,290\nA,2024-03-01,5e-324\nA,2024-04-01,1\n"
    )
    raw, scaled, naive = compare(csv, "2024-03-31", lag=0, horizon=1)
    assert raw["status"] == naive["status"] == "ok"
    assert raw["predicted_bbl"][0] > 1
    assert naive["predicted_bbl"] == [5e-324]
    assert scaled["status"] == "fit_failed"
    assert scaled["error_code"] == "numeric_range"
    assert scaled["predicted_bbl"] is scaled["mae_delta_vs_naive_bbl"] is None
    assert scaled["mae_delta_vs_exp_bbl"] is None


def test_extreme_extrapolation_cannot_turn_arps_underflow_into_a_scored_zero():
    csv = (
        HEADER
        + "A,2000-01-01,1000\nA,2000-02-01,500\nA,2000-03-01,250\nA,2200-02-01,0\n"
    )
    raw, scaled, naive = compare(csv, "2200-01-31", lag=0, horizon=1)
    for row in (raw, scaled):
        assert row["status"] == "fit_failed"
        assert row["error_code"] == "numeric_range"
        assert row["mae_bbl"] is None
    assert naive["status"] == "ok"
    assert naive["predicted_bbl"] == pytest.approx([250 * 28 / 31])


def test_representable_mean_and_cancelling_bias_near_float_ceiling():
    # In units of 1e308 bbl, errors are 1.1 times the calendar ratios
    # [31, 29, 31, 30] / 31 minus [0, 0, 1.7, 1.7].
    data = HEADER + "A,2023-12-01,1.1e308\nA,2024-01-01,0\nA,2024-02-01,0\n"
    future = "A,2024-03-01,1.7e308\nA,2024-04-01,1.7e308\n"
    naive = compare(data + future, "2023-12-31", lag=0, horizon=4)[2]
    assert naive["status"] == "ok"
    assert naive["mae_bbl"] / 1e308 == pytest.approx((3.4 - 1.1 / 31) / 4, rel=1e-14)
    assert naive["bias_bbl"] / 1e308 == pytest.approx(1.1 * 121 / 31 - 3.4, rel=1e-14)
    # With only the first two errors, the final signed total itself overflows.
    failed = compare(data, "2023-12-31", lag=0, horizon=2)[2]
    assert failed["status"] == "invalid_score"
    assert failed["mae_bbl"] is failed["bias_bbl"] is None


@pytest.mark.parametrize(
    "csv",
    [
        HEADER,
        HEADER + "A,2024-01-01,1\nA,2024-01-01,2\n",
        DATED + "A,2024-01-01,1,2024-03-01\nA,2024-01-01,,2024-03-01\n",
        DATED + "A,2024-02-01,1,2024-02-28\n",
        DATED + "A,2024-01-01,1,\n",
        HEADER + "A,2024-01-01,1,2024-02-01\n",
        HEADER + "A,2024-01-31,1\n",
        HEADER + "A,20240101,1\n",
        HEADER + "A,2024-01-01,nan\n",
        HEADER + "A,2024-01-01,-1\n",
        HEADER + "A,2024-01-01,1e-400\n",
        HEADER + "A,2024-01-01,-1e-400\n",
        HEADER + "A,2024-01-01,inf\n",
    ],
)
def test_csv_rejects_ambiguous_releases_and_invalid_totals(csv):
    with pytest.raises(ValueError):
        read_csv(csv.encode())


@pytest.mark.parametrize(
    ("issued", "lag", "horizon"),
    [
        ([], 0, 1),
        (["2024-02-28"], 0, 1),
        (["2024-02-29", "2024-02-29"], 0, 1),
        (["2024-02-29"], 0, 0),
        (["2024-02-29"], -1, 1),
        (["0001-01-31"], 1, 1),
        (["9999-11-30"], 0, 1),
        (["9999-12-31"], 0, 1),
    ],
)
def test_rejects_invalid_schedules(issued, lag, horizon):
    history = read_csv((HEADER + "A,2023-01-01,310\n").encode())["A"]
    with pytest.raises(ValueError):
        backtest(history, issued_on=issued, lag_months=lag, horizon=horizon)
