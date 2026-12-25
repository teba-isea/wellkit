"""The producer-based CRM against specs/cases/connectivity-crm.json and simulated fields."""
import json
import runpy
import sys
from pathlib import Path

import numpy as np
import pytest

from wellkit import WellkitError
from wellkit_preview.connectivity import Injector, Producer, fit_connectivity

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "specs/cases/connectivity-crm.json").read_text(encoding="utf-8"))
EXACT = DATA["exact"]
sys.path.insert(0, str(ROOT / "evaluation"))
EVALUATION = runpy.run_path(str(ROOT / "evaluation/evaluate_connectivity.py"))
sys.path.pop(0)


def records(water=None, liquid=None):
    water = water or EXACT["water_rm3_per_day"]
    liquid = liquid or EXACT["liquid_rm3_per_day"]
    return ([Injector(name=n, water_rm3_per_day=tuple(v)) for n, v in water.items()],
            [Producer(name=n, liquid_rm3_per_day=tuple(v)) for n, v in liquid.items()])


def fit_exact(water=None, liquid=None, holdout_periods=0, days=None):
    return fit_connectivity(days or EXACT["period_days"], *records(water, liquid),
                            holdout_periods=holdout_periods)


def assert_exact(result):
    expected, tolerance = EXACT["expected"], EXACT["relative_tolerance"]
    for pair in result.pairs:
        assert pair.connectivity == pytest.approx(expected["connectivity"][pair.injector],
                                                  rel=tolerance)
        assert pair.reasons == ()
        assert pair.lower <= pair.connectivity <= pair.upper
    (producer,) = result.producers
    assert producer.time_constant_days == pytest.approx(expected["time_constant_days"],
                                                        rel=tolerance)
    assert producer.initial_rate_rm3_per_day == pytest.approx(
        expected["initial_rate_rm3_per_day"], rel=tolerance)


def test_exact_case():
    assert_exact(fit_exact())


def test_missing_months_are_skipped():
    liquid = {"P1": list(EXACT["liquid_rm3_per_day"]["P1"])}
    liquid["P1"][7] = liquid["P1"][8] = None
    assert_exact(fit_exact(liquid=liquid))


def test_held_out_months_are_predicted_and_compared():
    water = EXACT["water_rm3_per_day"]
    liquid = EXACT["liquid_rm3_per_day"]
    result = fit_exact(holdout_periods=6)
    (row,) = result.holdout
    assert result.fitted_periods == 18
    assert row.predicted_rm3_per_day == pytest.approx(liquid["P1"][18:], rel=1e-5)
    last = liquid["P1"][17]
    assert row.last_rate_rmse_rm3_per_day == pytest.approx(
        np.sqrt(np.mean((np.array(liquid["P1"][18:]) - last) ** 2)))
    assert row.distance_rmse_rm3_per_day is None
    assert row.distance_reason == "missing_coordinates"
    injectors = [Injector(name=n, water_rm3_per_day=tuple(v), x_m=100.0 * k, y_m=0.0)
                 for k, (n, v) in enumerate(water.items())]
    producers = [Producer(name="P1", liquid_rm3_per_day=tuple(liquid["P1"]), x_m=50.0, y_m=50.0)]
    (row,) = fit_connectivity(EXACT["period_days"], injectors, producers,
                              holdout_periods=6).holdout
    assert row.distance_reason is None
    # One producer takes all of every injector; only its factor is fitted.
    total = np.sum(list(water.values()), axis=0)
    observed = np.array(liquid["P1"])
    factor = total[:18] @ observed[:18] / (total[:18] @ total[:18])
    assert row.distance_rmse_rm3_per_day == pytest.approx(
        np.sqrt(np.mean((factor * total[18:] - observed[18:]) ** 2)))


@pytest.mark.parametrize("case", DATA["rejections"], ids=lambda c: c["name"])
def test_rejections(case):
    water = {n: list(v) for n, v in EXACT["water_rm3_per_day"].items()}
    liquid = {n: list(v) for n, v in EXACT["liquid_rm3_per_day"].items()}
    change = case["change"]
    for key, target in (("water", water), ("liquid", liquid)):
        if key in change:
            name, period, value = change[key]
            target[name][period] = value
    if "rename_producer" in change:
        liquid = {change["rename_producer"]: liquid["P1"]}
    with pytest.raises(WellkitError) as caught:
        fit_exact(water, liquid, change.get("holdout_periods", 0))
    assert caught.value.code == case["code"]
    assert caught.value.field


def test_shut_in_names_the_longest_usable_window():
    liquid = {"P1": list(EXACT["liquid_rm3_per_day"]["P1"])}
    liquid["P1"][5] = 0.0
    with pytest.raises(WellkitError, match="periods 6 to 23") as caught:
        fit_exact(liquid=liquid)
    assert caught.value.field == "producers[0].liquid_rm3_per_day[5]"
    assert caught.value.context["limit"] == "6..23"


def test_more_pairs_than_can_be_fitted_are_refused():
    water = {f"I{i}": [1.0] * 24 for i in range(21)}
    liquid = {f"P{j}": [1.0] * 24 for j in range(20)}
    with pytest.raises(WellkitError, match="at most 400") as caught:
        fit_exact(water, liquid)
    assert caught.value.context["value"] == 420


def reasons_of(result, injector):
    (pair,) = [p for p in result.pairs if p.injector == injector]
    return pair


def test_constant_injection_gives_no_value():
    water = {"I1": [200.0] * 24, "I2": EXACT["water_rm3_per_day"]["I2"]}
    liquid = {"P1": [170.0 + 0.25 * v for v in water["I2"]]}
    pair = reasons_of(fit_exact(water, liquid), "I1")
    assert pair.connectivity is None
    assert "injector_not_varying" in pair.reasons
    assert (pair.lower, pair.upper) == (0.0, 1.0)


def test_injectors_that_move_together_give_no_value():
    w = EXACT["water_rm3_per_day"]["I1"]
    water = {"I1": w, "I2": [2.0 * v for v in w]}
    result = fit_exact(water, {"P1": [0.5 * v for v in w]})
    for name in water:
        pair = reasons_of(result, name)
        assert pair.connectivity is None
        assert "injectors_move_together" in pair.reasons


def test_history_too_short_for_the_parameters():
    water = {n: v[:8] for n, v in EXACT["water_rm3_per_day"].items()}
    liquid = {"P1": EXACT["liquid_rm3_per_day"]["P1"][:8]}
    result = fit_exact(water, liquid, days=[30.0] * 8)
    assert all(p.connectivity is None and "too_few_periods" in p.reasons for p in result.pairs)


def test_history_short_against_the_time_constant():
    # A producer that only declines, with a time constant of 2000 days, over 720 days.
    liquid = {"P1": (500.0 * np.exp(-30.0 * np.arange(24) / 2000.0)).tolist()}
    result = fit_exact(liquid=liquid)
    assert result.producers[0].time_constant_days * 3 > 24 * 30
    assert all(p.connectivity is None and "short_history" in p.reasons for p in result.pairs)


def slow_case(factor, months, seed):
    return EVALUATION["case"]("homogeneous", months, seed, noise=0.02,
                              storage=factor * EVALUATION["STORAGE_PER_PA"])


def test_slow_response_gives_an_estimate_without_limits():
    # Five times the storage: time constants of about 3 periods.
    data = slow_case(5, 100, 0)
    result = EVALUATION["fit"](data)
    value = EVALUATION["matrix"](result, "connectivity")
    for pair in result.pairs:
        assert pair.reasons == ("slow_response",)
        assert (pair.lower, pair.upper) == (0.0, 1.0)
    assert np.abs(value - data.truth).max() <= 0.1


def test_slow_response_does_not_hide_the_other_reasons():
    # Twenty-two times the storage: the profile is also wide, so those values stay withheld.
    result = EVALUATION["fit"](slow_case(22, 36, 0))
    for pair in result.pairs:
        assert "slow_response" in pair.reasons
        assert (pair.connectivity is None) == (pair.reasons != ("slow_response",))
    assert any(pair.connectivity is None for pair in result.pairs)


def test_marked_values_are_not_ranked_above_the_others():
    result = EVALUATION["fit"](EVALUATION["case"]("streaks", 100, 0, noise=0.02))
    assert any("slow_response" in pair.reasons for pair in result.pairs)
    assert any(pair.connectivity is not None and not pair.reasons for pair in result.pairs)
    assert [(p.producer, p.injector) for p in result.pairs] == [
        (producer, injector) for producer in EVALUATION["PRODUCERS"]
        for injector in EVALUATION["INJECTORS"]]


def test_the_pressure_assumption_is_reported_as_unchecked():
    assert fit_exact().diagnostics == ("bottomhole_pressure_not_checked",)


@pytest.mark.parametrize("kind", ["homogeneous", "streaks"])
def test_published_connectivities(kind):
    published = DATA["published"][kind]
    table = np.array(published["connectivity"])
    result = EVALUATION["fit"](EVALUATION["case"](kind, 100, 1))
    value = EVALUATION["matrix"](result, "connectivity")
    fitted = EVALUATION["fitted_values"](EVALUATION["case"](kind, 100, 1))
    gap = np.abs(fitted - table)                  # withheld pairs included
    if kind == "homogeneous":
        truth = EVALUATION["reservoir"](kind).connectivity()
        assert np.abs(truth - table).max() <= 0.005        # half a printed unit
        assert gap.max() <= published["tolerance"]
        assert not np.isnan(value).any()
    else:
        assert gap.mean() <= published["mean_tolerance"]
        for i in (0, 2, 3, 4):              # I02 has no dominant producer
            assert np.argmax(fitted[i]) == np.argmax(table[i])


def test_no_producer_takes_more_than_an_injector_gives():
    result = EVALUATION["fit"](EVALUATION["case"]("streaks", 60, 0, noise=0.1))
    lower = EVALUATION["matrix"](result, "lower")
    values = EVALUATION["fitted_values"](EVALUATION["case"]("streaks", 60, 0, noise=0.1))
    assert (values >= 0).all()
    assert (values.sum(axis=1) <= 1 + 1e-8).all()
    assert (lower >= 0).all() and (EVALUATION["matrix"](result, "upper") <= 1).all()


def test_limits_contain_the_truth_in_noisy_histories():
    inside = total = 0
    for seed in range(6):
        data = EVALUATION["case"]("sealed", 48, seed, noise=0.05, correlation=0.6)
        result = EVALUATION["fit"](data)
        low = EVALUATION["matrix"](result, "lower")
        high = EVALUATION["matrix"](result, "upper")
        inside += ((data.truth >= low - 1e-3) & (data.truth <= high + 1e-3)).sum()
        total += data.truth.size
    assert inside / total >= 0.93
