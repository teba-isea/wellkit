"""Oil and water from liquid and water cut, only when allowed and when the basis is known."""

from dataclasses import replace
from datetime import date, timedelta

import pytest

from wellkit import WellkitError, changes, diluent_plan, last_test, pumped_test as pt


def _test(k=0, **kwargs):
    values = dict(well="w", date=date(2024, 1, 1) + timedelta(30 * k), speed_rpm=150,
                  liquid_with_diluent_stb_day=600.0, diluent_rate_stb_day=100.0,
                  diluent_injection="below_pump", water_cut=0.1,
                  water_cut_basis="without_diluent", displacement_bbl_day_per_rpm=5)
    return pt.PumpedWellTest(**{**values, **kwargs})


def test_basis_without_diluent():
    rates = _test().rates()
    assert rates.water_rate_stb_day == pytest.approx(50.0)
    assert rates.oil_rate_stb_day == pytest.approx(450.0)
    assert {"water_rate_stb_day", "oil_rate_stb_day"} <= set(rates.filled)


def test_basis_with_diluent():
    rates = _test(water_cut_basis="with_diluent").rates()
    assert rates.water_rate_stb_day == pytest.approx(60.0)
    assert rates.oil_rate_stb_day == pytest.approx(440.0)


def test_unknown_basis_fills_nothing_unless_there_is_no_diluent():
    assert _test(water_cut_basis=None).rates().oil_rate_stb_day is None
    dry = _test(water_cut_basis=None, diluent_rate_stb_day=0.0)
    assert dry.rates().oil_rate_stb_day == pytest.approx(540.0)


def test_a_percent_water_cut_fills_nothing():
    assert _test(water_cut=10.0).rates().oil_rate_stb_day is None


def test_the_balance_check_follows_the_basis():
    test = _test(water_cut_basis="with_diluent", water_rate_stb_day=60.0,
                 liquid_without_diluent_stb_day=500.0)
    assert "water_cut_mismatch" not in test.balance_failures(0.01)


def test_basis_values_are_checked():
    with pytest.raises(WellkitError) as error:
        _test(water_cut_basis="dry")
    assert error.value.code == "invalid_option"


def _wells(**kwargs):
    return {"w": tuple(_test(k, **kwargs) for k in (0, 1, 2))}


def _plan(wells, **kwargs):
    return diluent_plan._well_diluents(wells, crude_api=8.5, diluent_api=47, as_of=date(2024, 3, 5),
                                      maximum_test_age_days=90, **kwargs)[0]


def _explain(wells, **kwargs):
    return changes._explain_latest(
        wells, as_of=date(2024, 3, 5), min_days=10, max_days=90, maximum_test_age_days=90,
        balance_tolerance=0.05, relative_errors={
            "liquid_with_diluent_stb_day": 0.05, "water_fraction": 0.05, "speed_rpm": 0.01,
            "diluent_rate_stb_day": 0.05, "displacement_bbl_day_per_rpm": 0.01}, **kwargs)[0]


def test_plan_and_explain_work_from_a_sheet_without_an_oil_column():
    row = _plan(_wells(), compute_missing_rates=True)
    assert (row.status, row.well_diluent.crude_stb_d) == ("ok", pytest.approx(450.0))
    assert "oil_rate_stb_day" in row.computed_rates
    change = _explain(_wells(), compute_missing_rates=True)
    assert change.status == "ok"
    assert "water_rate_stb_day" in change.computed_rates


@pytest.mark.parametrize("run", [_plan, _explain])
def test_they_say_the_rate_can_be_computed(run):
    row = run(_wells())
    assert row.status == "rate_computable_not_reported"
    assert "compute_missing_rates=True" in row.reason


@pytest.mark.parametrize("run", [_plan, _explain])
@pytest.mark.parametrize("allowed", [False, True])
def test_unknown_basis_is_refused_and_named(run, allowed):
    row = run(_wells(water_cut_basis=None), compute_missing_rates=allowed)
    assert row.status == "unknown_water_cut_basis"
    assert "water_cut_basis" in row.reason


def test_last_test_oil_history_names_the_basis():
    with pytest.raises(WellkitError) as error:
        last_test.learn_misses(_wells(water_cut_basis=None), quantity="oil",
                               age_limits_days=(31,), compute_missing_rates=True)
    assert error.value.code == "unknown_water_cut_basis"


def test_a_reported_oil_rate_is_never_replaced():
    test = _test(oil_rate_stb_day=400.0, water_cut_basis=None)
    assert replace(test).rates().oil_rate_stb_day == 400.0
