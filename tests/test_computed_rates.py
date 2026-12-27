"""A computed rate never passes for a measured one: it is used only when asked, and named."""

from datetime import date, timedelta

from wellkit import changes, diluent_plan, last_test, quality, well_allocation
from wellkit.pumped_test import PumpedWellTest

BLANK = "rate_computable_not_reported"
START = date(2026, 1, 1)


def _test(day, *, without=None, well="A", **other):
    """Oil and water reported; the liquid without diluent only when given."""
    values = dict(oil_rate_stb_day=60.0, water_rate_stb_day=40.0, diluent_rate_stb_day=10.0,
                  liquid_with_diluent_stb_day=110.0, diluent_injection="above_pump",
                  speed_rpm=200.0, volumetric_efficiency=0.5,
                  displacement_bbl_day_per_rpm=1.0, intake_pressure_psi=500.0,
                  pressure_basis="absolute")
    values.update(other)
    return PumpedWellTest(well=well, date=START + timedelta(day),
                          liquid_without_diluent_stb_day=without, **values)


def test_test_rates_skips_a_blank_and_says_it_can_be_computed():
    tests = [_test(0, without=100.0), _test(30), _test(60, oil_rate_stb_day=None,
                                                       water_rate_stb_day=None,
                                                       liquid_with_diluent_stb_day=None)]
    rows = well_allocation.test_rates(tests, quantity="liquid_without_diluent",
                                      relative_error=None)
    assert [r.status for r in rows] == ["ok", BLANK, "missing_value"]
    assert "compute_missing_rates=True" in rows[1].reason
    allowed = well_allocation.test_rates(tests, quantity="liquid_without_diluent",
                                         relative_error=None, compute_missing_rates=True)
    assert [r.computed_rates for r in allowed] == [(), ("liquid_without_diluent_stb_day",), ()]
    assert allowed[1].rate.rate_stb_day == 100.0


def test_current_rate_stays_on_the_reported_test_and_notes_the_newer_one():
    wells = {f"w{i}": [_test(d, without=100.0, well=f"w{i}") for d in range(0, 120, 30)]
             for i in range(12)}
    misses = last_test.learn_misses(wells, quantity="liquid_without_diluent",
                                    age_limits_days=(45,))
    newer = [_test(0, without=80.0), _test(30, oil_rate_stb_day=100.0)]
    ask = dict(misses=misses, as_of=START + timedelta(40), speed_rpm={},
               speed_otherwise="last_test", level=0.8)
    row, = last_test._rates_now({"A": newer}, **ask)
    assert (row.status, row.rate_now.test_value, row.rate_now.computed_rates) == ("ok", 80.0, ())
    assert "compute_missing_rates=True" in row.reason
    row, = last_test._rates_now({"A": newer}, compute_missing_rates=True, **ask)
    assert row.rate_now.test_value == 100.0
    assert "compute_missing_rates" not in row.reason and "outside" in row.reason
    assert row.rate_now.computed_rates == ("liquid_without_diluent_stb_day",)
    row, = last_test._rates_now({"A": [_test(30)]}, **ask)
    assert row.status == BLANK


def test_changes_refuses_a_blank_unless_asked_and_names_it():
    wells = {"A": [_test(0), _test(60, liquid_with_diluent_stb_day=None, without=100.0)]}
    ask = dict(as_of=START + timedelta(60), min_days=1, max_days=90, maximum_test_age_days=10,
               balance_tolerance=0.05, relative_errors=dict(
                   displacement_bbl_day_per_rpm=0.03, speed_rpm=0.01,
                   liquid_with_diluent_stb_day=0.05, water_fraction=0.05,
                   diluent_rate_stb_day=0.05))
    row, = changes._explain_latest(wells, **ask)
    assert row.status == BLANK
    row, = changes._explain_latest(wells, compute_missing_rates=True, **ask)
    assert (row.status, row.computed_rates) == ("ok", ("liquid_with_diluent_stb_day",))


def test_diluent_plan_skips_blanks():
    blank = _test(30, diluent_rate_stb_day=None, without=100.0)
    ask = dict(crude_api=10.0, diluent_api=40.0, as_of=START + timedelta(30),
               maximum_test_age_days=10)
    row, = diluent_plan._well_diluents({"A": [blank]}, **ask)
    assert row.status == BLANK
    row, = diluent_plan._well_diluents({"A": [blank]}, compute_missing_rates=True, **ask)
    assert row.computed_rates == ("diluent_rate_stb_day",)


def test_repeatability_counts_only_reported_values():
    wells = {f"w{i}": [_test(0, well=f"w{i}"), _test(5, well=f"w{i}")] for i in range(12)}
    pairs = lambda **kw: {r.quantity: r.pairs for r in quality.repeatability(
        wells, max_days=10, max_speed_change_fraction=0.0, **kw)}
    assert pairs()["liquid_without_diluent"] == 0 and pairs()["oil"] == 12
    assert pairs(compute_missing_rates=True)["liquid_without_diluent"] == 12
