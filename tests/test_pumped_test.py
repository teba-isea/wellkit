"""The test record, the pump in force on a date and the crude gravity a blend implies."""
from datetime import date

import pytest

from wellkit import WellkitError, call, diluent, dumps, loads, pumped_test, to_dict
from wellkit.pumped_test import PumpedWellTest, PumpInstallation


def test_missing_rates_are_filled_only_from_what_suffices():
    rates = PumpedWellTest(liquid_with_diluent_stb_day=160, diluent_rate_stb_day=40,
                           oil_rate_stb_day=100).rates()
    assert (rates.liquid_without_diluent_stb_day, rates.water_rate_stb_day) == (120, 20)
    alone = PumpedWellTest(oil_rate_stb_day=100).rates()
    assert alone.liquid_without_diluent_stb_day is None and alone.water_rate_stb_day is None
    # A reported total is kept even when the parts disagree, and the disagreement is named.
    odd = PumpedWellTest(oil_rate_stb_day=100, water_rate_stb_day=20,
                         liquid_without_diluent_stb_day=150)
    assert odd.rates().liquid_without_diluent_stb_day == 150
    assert odd.balance_failures(0.02) == ("liquid_balance",) and odd.balance_failures(0.5) == ()


def test_a_pressure_needs_its_basis():
    with pytest.raises(WellkitError) as error:
        PumpedWellTest(intake_pressure_psi=300)
    assert error.value.code == "unknown_pressure_basis"
    made = PumpedWellTest(well="a", date=date(2026, 1, 1), intake_pressure_psi=300,
                          pressure_basis="gauge")
    assert loads(dumps(made)) == made
    answer = call("pumped_test.by_well", {"tests": [to_dict(made)]})
    assert answer["ok"] and list(answer["result"]["data"]) == ["a"]


def test_pump_constant_in_force_on_a_date():
    pumps = [PumpInstallation(well="a", installed_on=date(2025, 6, 1),
                              displacement_bbl_day_per_rpm=None),
             PumpInstallation(well="a", installed_on=date(2025, 1, 1),
                              displacement_bbl_day_per_rpm=2.0),
             PumpInstallation(well="a", installed_on=date(2026, 1, 1),
                              displacement_bbl_day_per_rpm=3.0)]
    on = lambda day: pumped_test.displacement_in_force(pumps, well="a", on=day)
    assert [on(date(2024, 1, 1)), on(date(2025, 1, 1)), on(date(2025, 7, 1)),
            on(date(2026, 5, 1))] == [None, 2.0, None, 3.0]
    tests = [PumpedWellTest(well="a", date=date(2025, 2, 1)),
             PumpedWellTest(well="a", date=date(2025, 2, 1), displacement_bbl_day_per_rpm=9),
             PumpedWellTest(well="b", date=date(2025, 2, 1))]
    assert [t.displacement_bbl_day_per_rpm
            for t in pumped_test.with_pump_displacement(tests, pumps)] == [2.0, 9, None]


def test_implied_crude_gravity_returns_the_crude_that_made_the_blend():
    def blend(crude=8.5, ratio=0.4, light=47.0):
        return diluent.blend_density(crude_api=crude, diluent_api=light,
                                     diluent_fraction=ratio / (1 + ratio),
                                     fraction_basis="volume", volume_method="ideal").blend_api

    def implied(blend_api, ratio=0.4, light=47.0):
        return diluent.implied_crude_api(blend_api=blend_api, diluent_api=light,
                                         crude_stb_d=100, diluent_stb_d=100 * ratio)

    made = implied(blend())
    assert made.crude_api == pytest.approx(8.5, abs=1e-9)
    step = 1e-5
    assert made.per_blend_api == pytest.approx(
        (implied(blend() + step).crude_api - made.crude_api) / step, rel=1e-4)
    assert made.per_diluent_api == pytest.approx(
        (implied(blend(), light=47 + step).crude_api - made.crude_api) / step, rel=1e-4)
    assert made.per_percent_diluent_ratio == pytest.approx(
        implied(blend(), ratio=0.4 * 1.01).crude_api - made.crude_api, rel=2e-2)
    assert "does_not_check_itself" in made.diagnostics
    with pytest.raises(WellkitError) as error:
        implied(50)
    assert error.value.code == "diluent_not_lighter"


def test_the_rates_name_what_was_computed_and_not_read():
    test = PumpedWellTest(oil_rate_stb_day=40, liquid_without_diluent_stb_day=100,
                          diluent_rate_stb_day=10)
    assert test.rates().filled == ("water_rate_stb_day", "liquid_with_diluent_stb_day")
    assert PumpedWellTest(oil_rate_stb_day=40).rates().filled == ()
