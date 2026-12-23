import json
from dataclasses import replace
from datetime import date
from math import sqrt
from pathlib import Path
from runpy import run_path

import pytest

from wellkit import WellkitError, call, dumps, from_dict, loads, to_dict
from wellkit.multiphase import GasStandard
from wellkit.production_clock import MonthlyReport
from wellkit.ratio_fit import RatioCandidate, compare_monthly_ratio_fits


def test_synthetic_ratio_comparison():
    root = Path(__file__).resolve().parents[1]
    run_path(str(root / "evaluation/evaluate_ratio_comparison.py"))["evaluate"]()


MONTHS = tuple(date(2025, month, 1) for month in range(1, 8))
TEST = MONTHS[3:6]
FLAT = RatioCandidate(label="flat", domain="time", method="linear")


def _reports(volumes):
    return [MonthlyReport(month, following, following, volume, None)
            for month, following, volume in zip(MONTHS, MONTHS[1:], volumes)]


def _compare(primary, associated, *, kind="WOR", **options):
    request = dict(gas_basis=GasStandard(14.73, 60), history_start=MONTHS[0],
                   test_start=MONTHS[3], test_stop=MONTHS[6], candidates=(FLAT,))
    return compare_monthly_ratio_fits(kind, _reports(primary), _reports(associated),
                                      **(request | options))


def _values(errors):
    return errors.rmse, errors.mae, errors.mean_error


# History at a constant WOR of 0.2: predicted water is 20, 40 and 80 STB.
OIL, WATER = (100, 100, 100, 100, 200, 400), (20, 20, 20, 10, 50, 80)


def test_hand_worked_errors():
    result = _compare(OIL, WATER)
    volume, ratio = result.outcomes[0].errors
    # Volume differences 10, -10, 0 STB and ratio differences 0.1, -0.05, 0.
    assert _values(volume) == pytest.approx((sqrt(200 / 3), 20 / 3, 0), abs=1e-12)
    assert _values(ratio) == pytest.approx((sqrt(0.0125 / 3), 0.05, 0.05 / 3), abs=1e-12)
    assert (volume.quantity, volume.unit, volume.months) == ("associated_volume", "STB", 3)
    assert (ratio.quantity, ratio.unit, ratio.months) == ("ratio", "bbl/bbl", 3)
    assert result.test_weights == tuple((month, 1.0) for month in TEST)
    assert _compare(OIL, WATER, test_weights=result.test_weights) == result


def test_weights_and_single_month():
    weighted = _compare(OIL, WATER, test_weights=zip(TEST, (1, 1, 2)))
    volume, ratio = weighted.outcomes[0].errors
    assert _values(volume) == pytest.approx((sqrt(50), 5, 0), abs=1e-12)
    assert _values(ratio) == pytest.approx((sqrt(0.0125 / 4), 0.0375, 0.0125), abs=1e-12)

    for options in (dict(test_stop=MONTHS[4]), dict(test_weights=zip(TEST, (1, 0, 0)))):
        outcome = _compare(OIL, WATER, **options).outcomes[0]
        assert _values(outcome.errors[0]) == pytest.approx((10, 10, 10), abs=1e-12)
        assert outcome.errors[0].months == 1 and outcome.test_months == TEST[:1]


def test_zero_volumes():
    # No water in the second test month is a zero ratio; no oil in the third has no ratio.
    result = _compare((100, 100, 100, 100, 200, 0), (20, 20, 20, 10, 0, 5))
    outcome = result.outcomes[0]
    assert outcome.test_months == TEST[:2]
    assert result.test_rows[2].exclusions == ("zero_primary",)
    assert _values(outcome.errors[0]) == pytest.approx((sqrt((10**2 + 40**2) / 2), 25, 25))

    none = _compare((100, 100, 100, 0, 0, 0), (20, 20, 20, 0, 0, 0))
    assert none.scored_months == 0 and none.outcomes[0].errors == ()
    assert none.outcomes[0].status == "fitted" and none.test_weights == ()


def test_condensate_ratio_is_per_million_scf():
    result = _compare((5e6, 5e6, 5e6, 1e6, 2e6, 1e6), (100, 100, 100, 10, 50, 20), kind="CGR")
    volume, ratio = result.outcomes[0].errors
    # 20 STB/MMscf predicts 20, 40 and 20 STB.
    assert volume.mae == pytest.approx(20 / 3) and volume.unit == "STB"
    assert ratio.unit == "bbl/MMscf"
    assert ratio.mae == pytest.approx((10 + 5 + 0) / 3)


def test_test_volumes_never_reach_a_fit():
    base = _compare(OIL, WATER)
    changed = _compare((100, 100, 100, 900, 800, 700), (20, 20, 20, 1, 2, 3))
    assert changed.outcomes[0].fit == base.outcomes[0].fit
    assert changed.history_rows == base.history_rows
    assert changed.outcomes[0].errors != base.outcomes[0].errors


def test_failed_candidate_has_no_number_and_leaves_the_others():
    power = RatioCandidate(label="power", domain="cumulative", method="power")
    water = (0, 20, 20, 10, 50, 80)
    failed, flat = _compare(OIL, water, candidates=(power, FLAT)).outcomes
    assert (failed.status, failed.failure.stage, failed.failure.code) == ("failed", "fit", "ratio_domain")
    assert failed.fit is None and failed.errors == failed.predictions == ()
    assert failed.fit_months == failed.test_months == ()
    assert (flat,) == _compare(OIL, water).outcomes


@pytest.mark.parametrize(("options", "code", "field"), [
    (dict(test_weights=[(TEST[0], 1)]), "invalid_weights", "test_weights"),
    (dict(test_weights=zip(TEST, (0, 0, 0))), "invalid_weights", "test_weights"),
    (dict(test_weights=zip(TEST, (1, -1, 1))), "invalid_weights", "test_weights[1]"),
    (dict(test_weights=zip(TEST, (1, float("nan"), 1))), "invalid_weights", "test_weights[1]"),
    (dict(test_weights=zip(TEST, (1, 10**400, 1))), "numeric_range", "test_weights[1]"),
    (dict(test_weights=[(MONTHS[0], 1)]), "invalid_weights", "test_weights[0]"),
    (dict(test_weights=[(TEST[0], 1), (TEST[0], 1)]), "invalid_weights", "test_weights[1]"),
    (dict(test_weights=[1]), "invalid_weights", "test_weights[0]"),
    (dict(candidates=()), "invalid_options", "candidates"),
    (dict(candidates=(FLAT, FLAT)), "invalid_options", "candidates[1].label"),
    (dict(candidates=(replace(FLAT, domain="age"),)), "invalid_options", "candidates[0].domain"),
    (dict(test_start=MONTHS[0]), "invalid_window", "test_start"),
    (dict(test_stop=date(2025, 4, 2)), "invalid_window", "test_stop"),
    (dict(kind="GLR"), "invalid_kind", "kind"),
])
def test_rejections(options, code, field):
    with pytest.raises(WellkitError) as caught:
        _compare(OIL, WATER, **options)
    assert (caught.value.code, caught.value.field) == (code, field)


def test_stable_through_call_and_json():
    weights = tuple(zip(TEST, (1.0, 1.0, 2.0)))
    expected = _compare(OIL, WATER, test_weights=weights)
    assert loads(dumps(expected)) == expected
    request = dict(
        kind="WOR", primary=[to_dict(row) for row in _reports(OIL)],
        associated=[to_dict(row) for row in _reports(WATER)],
        gas_basis=to_dict(GasStandard(14.73, 60)), history_start="2025-01-01",
        test_start="2025-04-01", test_stop="2025-07-01", candidates=[to_dict(FLAT)],
        test_weights=[[month.isoformat(), weight] for month, weight in weights],
    )
    response = call("ratio_fit.compare_monthly_ratio_fits", json.loads(json.dumps(request)))
    assert response["ok"], response
    assert from_dict(response["result"]) == expected
