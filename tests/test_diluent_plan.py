"""Diluent balance of a group against published blend cases and the ideal closed form."""
import json
from datetime import date
from pathlib import Path

import pytest

from wellkit import WellkitError, diluent, diluent_plan as plan
from wellkit import diluent_plan
from wellkit.pumped_test import PumpedWellTest

CASES = json.loads((Path(__file__).parents[1] / "specs/cases/diluent-plan.json").read_text())
GROUP = CASES["ideal_group"]
INPUTS = ("well", "crude_stb_d", "crude_api", "diluent_api", "diluent_stb_d")


def _api(density):
    return 141.5 * 999.016 / density - 131.5


def _well(name="A", crude=100.0, crude_api=8.5, diluent_api=47.0, injected=30.0):
    return plan.WellDiluent(well=name, crude_stb_d=crude, crude_api=crude_api,
                            diluent_api=diluent_api, diluent_stb_d=injected)


def _group():
    return [plan.WellDiluent(**{key: row[key] for key in INPUTS}) for row in GROUP["wells"]]


def _close(expected):
    return pytest.approx(expected, rel=GROUP["relative_tolerance"])


def test_balance_matches_closed_form():
    result = plan.diluent_balance(_group(), target_api=GROUP["target_api"],
                                  volume_method="ideal")
    for row, case in zip(result.wells, GROUP["wells"]):
        assert row.well == case["well"]
        assert row.needed_diluent_stb_d == _close(case["needed"])
        assert row.difference_stb_d == _close(case["diluent_stb_d"] - case["needed"])
        assert row.injected_blend_api == _close(case["injected_api"])
    assert result.needed_diluent_stb_d == _close(GROUP["needed_total"])
    assert result.injected_diluent_stb_d == 75
    assert result.excess_stb_d == _close(GROUP["excess"])
    assert result.shortfall_stb_d == _close(GROUP["shortfall"])
    assert result.difference_stb_d == _close(GROUP["excess"] - GROUP["shortfall"])
    assert result.pool_blend_api == _close(GROUP["pool_api_injected"])
    assert result.wells[2].diagnostics == ("already_above_target",)
    assert result.diagnostics == ("predicted_not_measured", "shrinkage_ignored")


def test_share_scales_needs():
    result = plan.share_diluent(_group(), total_diluent_stb_d=GROUP["share_total"],
                                target_api=GROUP["target_api"], volume_method="ideal")
    for row, case in zip(result.wells, GROUP["wells"]):
        assert row.shared_diluent_stb_d == _close(case["share_of_100"])
        assert row.shared_blend_api == _close(case["share_api"])
    assert result.share_of_need == _close(GROUP["share_of_need"])
    assert result.pool_blend_api == _close(GROUP["pool_api_share"])
    nothing = plan.share_diluent(_group(), total_diluent_stb_d=0, target_api=16,
                                 volume_method="ideal")
    assert [row.shared_diluent_stb_d for row in nothing.wells] == [0, 0, 0]


def test_printed_inverse_cases_add_up():
    case = CASES["published_needs"]
    wells = [_well(row["well"], row["crude_m3"], _api(row["crude_kg_m3"]),
                   _api(row["diluent_kg_m3"]), 0) for row in case["wells"]]
    result = plan.diluent_balance(wells, target_api=_api(case["target_kg_m3"]),
                                  volume_method="api_12_3")
    for row, printed in zip(result.wells, case["wells"]):
        assert row.needed_diluent_stb_d == pytest.approx(printed["diluent_m3"],
                                                         abs=case["tolerance_m3"])
    assert result.needed_diluent_stb_d == pytest.approx(
        sum(row["diluent_m3"] for row in case["wells"]), abs=3 * case["tolerance_m3"])
    assert result.diagnostics == ("predicted_not_measured",)


def test_printed_blend_gravity():
    case = CASES["published_blend"]
    crude, light = case["crude_kg_m3"], case["diluent_kg_m3"]
    result = plan.diluent_balance(
        [_well("aer", case["crude_m3"], _api(crude), _api(light), case["diluent_m3"])],
        target_api=_api(crude), volume_method="api_12_3")
    density = ((case["crude_m3"] * crude + case["diluent_m3"] * light)
               / (case["crude_m3"] + case["diluent_m3"] - case["shrinkage_m3"]))
    for api in (result.wells[0].injected_blend_api, result.pool_blend_api):
        assert 141.5 * 999.016 / (131.5 + api) == pytest.approx(
            density, abs=case["density_tolerance_kg_m3"])


def test_needed_diluent_reaches_target_through_blend_density():
    wells = [_well("A", 120, 8.5), _well("B", 80, 11.0, 43.0)]
    needs = [row.needed_diluent_stb_d for row in
             plan.diluent_balance(wells, target_api=16, volume_method="ideal").wells]
    met = [_well(well.well, well.crude_stb_d, well.crude_api, well.diluent_api, need)
           for well, need in zip(wells, needs)]
    result = plan.diluent_balance(met, target_api=16, volume_method="ideal")
    assert result.pool_blend_api == pytest.approx(16, abs=0.01)
    assert result.difference_stb_d == pytest.approx(0, abs=1e-9)
    for well, need in zip(wells, needs):
        blend = diluent.blend_density(
            crude_api=well.crude_api, diluent_api=well.diluent_api, fraction_basis="volume",
            diluent_fraction=need / (need + well.crude_stb_d), volume_method="ideal")
        assert blend.blend_api == pytest.approx(16, abs=0.01)


def _balance(wells=None, target=16.0, method="ideal"):
    return plan.diluent_balance(wells if wells is not None else [_well()], target_api=target,
                                volume_method=method)


def _share(total=10.0, target=16.0, wells=None):
    return plan.share_diluent(wells or [_well()], total_diluent_stb_d=total, target_api=target,
                              volume_method="ideal")


@pytest.mark.parametrize("reject, code", [
    (lambda: _well(name=" "), "invalid_well"),
    (lambda: _well(crude=0), "invalid_rate"),
    (lambda: _well(injected=-1), "invalid_rate"),
    (lambda: _well(crude_api=None), "missing_gravity"),
    (lambda: _well(diluent_api=None), "missing_gravity"),
    (lambda: _well(crude_api=-1), "invalid_gravity"),
    (lambda: _well(diluent_api=8), "diluent_not_lighter"),
    (lambda: _balance([]), "invalid_wells"),
    (lambda: _balance([{"well": "A"}]), "invalid_wells"),
    (lambda: _balance([_well(), _well()]), "duplicate_well"),
    (lambda: _balance([_well(injected=None)]), "missing_diluent"),
    (lambda: _balance(target=47), "target_unreachable"),
    (lambda: _balance(target=float("nan")), "invalid_gravity"),
    (lambda: _balance(method="shrunk"), "unknown_volume_method"),
    (lambda: _balance(method="api_12_3"), "outside_shrinkage_data"),
    (lambda: _share(total=-1), "invalid_rate"),
    (lambda: _share(target=8.5), "no_diluent_needed"),
])
def test_refusals(reject, code):
    with pytest.raises(WellkitError) as caught:
        reject()
    assert caught.value.code == code


def test_refusal_names_the_well():
    with pytest.raises(WellkitError) as caught:
        _balance([_well("first"), _well("second", diluent_api=15)])
    assert caught.value.context["well_index"] == 1
    assert "'second'" in str(caught.value)


def test_unknown_injection_does_not_block_sharing():
    assert _share(wells=[_well(injected=None)]).wells[0].shared_diluent_stb_d == 10


def test_wells_from_their_latest_tests():
    def test(well, day, **values):
        return PumpedWellTest(**{"well": well, "date": day, "oil_rate_stb_day": 100,
                                 "diluent_rate_stb_day": 40} | values)

    wells = {"a": [test("a", date(2026, 1, 1)), test("a", date(2026, 2, 1), oil_rate_stb_day=80)],
             "old": [test("old", date(2020, 1, 1))],
             "unmetered": [test("unmetered", date(2026, 2, 1), diluent_rate_stb_day=None)]}
    rows = {r.well: r for r in plan._well_diluents(
        wells, crude_api=8.5, diluent_api=47, as_of=date(2026, 3, 1), maximum_test_age_days=90)}
    assert rows["a"].well_diluent == plan.WellDiluent(
        well="a", crude_stb_d=80, crude_api=8.5, diluent_api=47, diluent_stb_d=40)
    assert rows["old"].status == "no_recent_test"
    assert rows["unmetered"].well_diluent.diluent_stb_d is None
