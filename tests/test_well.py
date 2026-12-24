"""Published worked cases and limits of ``wellkit.well``."""

import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from wellkit import WellkitError, well


CASES = json.loads((Path(__file__).resolve().parents[1] / "specs/cases/well-inflow.json")
                   .read_text(encoding="utf-8"))
ATMOSPHERE = 14.7
DAY = date(2026, 1, 15)
GAS = well.AnnulusGas(gas_specific_gravity=0.8, surface_temperature_f=80, deep_temperature_f=170,
                      deep_temperature_tvd_ft=6000)


def _level(casing_psig, level_ft, **extra):
    fields = dict(date=DAY, level_tvd_ft=level_ft, depth_datum="wellhead",
                  casing_pressure_psi=casing_psig, casing_pressure_basis="gauge",
                  atmospheric_pressure_psia=ATMOSPHERE)
    fields.update(extra)
    return well.FluidLevel(**fields)


def _printed(expected):
    value, tolerance = expected
    return pytest.approx(value, abs=tolerance, rel=0)


def _calibrate(rate, pressure, reservoir, bubblepoint, water_cut=0, reservoir_error=0,
               pressure_error=0, rate_error=0, day=DAY):
    test = well.WellTest(date=day, liquid_rate_stb_day=rate, water_cut=water_cut,
                         bottomhole_pressure_psia=pressure)
    return well.calibrate_inflow(
        (test,), reservoir_pressure_psia=reservoir, bubblepoint_pressure_psia=bubblepoint,
        reservoir_pressure_uncertainty_psi=reservoir_error,
        bottomhole_pressure_uncertainty_psi=pressure_error, rate_uncertainty_fraction=rate_error)


# The sources take the gas column as Pc*L/30000 and print no gas gravity, so only their liquid part
# is held to the printed value. The gas columns are in evaluation/evaluate_well_promotion.py.
@pytest.mark.parametrize("case", CASES["gaseous_column"], ids=lambda case: case["id"])
def test_published_gaseous_columns(case):
    result = well.annulus_pressure(
        _level(case["casing_pressure_psig"], case["level_tvd_ft"]), gas=GAS,
        depth_tvd_ft=case["depth_tvd_ft"], intake_tvd_ft=case["intake_tvd_ft"],
        oil_gradient_psi_per_ft=case["oil_gradient_psi_per_ft"],
        effective_oil_fraction=case["effective_oil_fraction"])
    assert result.oil_column_psi == _printed(case["oil_column_psi"])
    assert result.pressure_psia == pytest.approx(
        case["casing_pressure_psig"] + ATMOSPHERE + result.gas_column_psi + result.oil_column_psi)
    assert result.gas_free_pressure_psia > result.pressure_psia


@pytest.mark.parametrize("case", CASES["pumped_wells"]["rates"], ids=lambda case: case["id"])
def test_published_pumped_well_rates_with_water(case):
    inflow = _calibrate(case["test_total"], case["producing_psig"], case["static_psig"],
                        case["static_psig"],
                        water_cut=1 - case["test_oil"] / case["test_total"])
    if "max_total" in case:
        assert inflow.max_liquid_rate_stb_day == _printed(case["max_total"])
    at_zero = well.inflow_rate(inflow, bottomhole_pressure_psia=0)
    assert at_zero.oil_rate_stb_day == _printed(case["max_oil"])


def test_published_producing_efficiency():
    case = CASES["pumped_wells"]["well_8_efficiency"]
    inflow = _calibrate(105, case["producing_psig"], case["static_psig"], case["static_psig"])
    assert 100 * 105 / inflow.max_liquid_rate_stb_day == _printed(case["producing_rate_percent"])


@pytest.mark.parametrize("case", CASES["inflow"], ids=lambda case: case["id"])
def test_published_inflow(case):
    inflow = _calibrate(case["test_rate"], case["test_pressure"], case["reservoir"],
                        case["bubblepoint"], water_cut=case["water_cut"])
    if "index" in case:
        assert inflow.productivity_index_stb_day_per_psi == _printed(case["index"])
    for pressure, rate, tolerance in case["rates"]:
        result = well.inflow_rate(inflow, bottomhole_pressure_psia=pressure)
        assert result.liquid_rate_stb_day == _printed((rate, tolerance))
        assert (result.oil_rate_stb_day + result.water_rate_stb_day
                == pytest.approx(result.liquid_rate_stb_day))


@pytest.mark.parametrize("case", CASES["rejections"], ids=lambda case: case["id"])
def test_weak_test_is_refused(case):
    with pytest.raises(WellkitError) as caught:
        _calibrate(100, case["test_pressure"], case["reservoir"], case["bubblepoint"],
                   reservoir_error=case["reservoir_uncertainty"],
                   pressure_error=case["pressure_uncertainty"])
    assert caught.value.code == case["code"]
    assert caught.value.context["unit"] == "psi"
    assert caught.value.context["limit"] == (case["reservoir_uncertainty"]
                                             + case["pressure_uncertainty"])


def test_zero_bubblepoint_is_a_straight_line():
    inflow = _calibrate(100, 500, 1000, 0)
    assert inflow.max_liquid_rate_stb_day == pytest.approx(200)
    assert well.inflow_rate(inflow, bottomhole_pressure_psia=750).liquid_rate_stb_day \
        == pytest.approx(50)


def test_uncertainty_range_brackets_the_estimate_and_is_reached_by_its_corners():
    inflow = _calibrate(300, 1500, 2500, 2000, reservoir_error=100, pressure_error=60,
                        rate_error=0.1)
    low = _calibrate(270, 1440, 2600, 2000)
    high = _calibrate(330, 1560, 2400, 2000)
    assert inflow.max_liquid_rate_low_stb_day == pytest.approx(low.max_liquid_rate_stb_day)
    assert inflow.max_liquid_rate_high_stb_day == pytest.approx(high.max_liquid_rate_stb_day)
    assert (low.max_liquid_rate_stb_day < inflow.max_liquid_rate_stb_day
            < high.max_liquid_rate_stb_day)


def test_several_tests_give_the_least_squares_index_and_the_latest_water_cut():
    tests = (
        well.WellTest(date=date(2026, 2, 1), liquid_rate_stb_day=110, water_cut=0.4,
                      bottomhole_pressure_psia=500),
        well.WellTest(date=date(2026, 1, 1), liquid_rate_stb_day=45, water_cut=0.2,
                      bottomhole_pressure_psia=750),
    )
    inflow = well.calibrate_inflow(
        tests, reservoir_pressure_psia=1000, bubblepoint_pressure_psia=0,
        reservoir_pressure_uncertainty_psi=0, bottomhole_pressure_uncertainty_psi=0,
        rate_uncertainty_fraction=0)
    # Straight line: J = (110*500 + 45*250) / (500**2 + 250**2)
    assert inflow.productivity_index_stb_day_per_psi == pytest.approx(0.212)
    assert inflow.water_cut == 0.4
    assert [fit.productivity_index_stb_day_per_psi for fit in inflow.tests] \
        == pytest.approx([0.22, 0.18])


def test_pressure_sensitivity_to_the_level_matches_a_moved_level():
    arguments = dict(gas=GAS, depth_tvd_ft=5000, intake_tvd_ft=5000, oil_gradient_psi_per_ft=0.4,
                     effective_oil_fraction=0.8)
    base = well.annulus_pressure(_level(90, 3000), **arguments)
    moved = well.annulus_pressure(_level(90, 3100), **arguments)
    assert moved.pressure_psia - base.pressure_psia \
        == pytest.approx(100 * base.psi_per_ft_of_level)


@pytest.mark.parametrize("which", ["first", "second"])
def test_two_level_sensitivity_matches_a_moved_level(which):
    levels = {"first": 2000.0, "second": 3500.0}
    casing = {"first": 100, "second": 250}

    def solve(step):
        moved = dict(levels)
        moved[which] += step
        return well.annulus_pressure_two_levels(
            _level(casing["first"], moved["first"]), _level(casing["second"], moved["second"]),
            gas=GAS, depth_tvd_ft=5000, intake_tvd_ft=5000)

    slope = getattr(solve(0), f"psi_per_ft_of_{which}_level")
    assert (solve(0.01).pressure_psia - solve(-0.01).pressure_psia) / 0.02 \
        == pytest.approx(slope, rel=1e-6)


def test_gas_gradient_enters_the_level_sensitivity_of_a_dense_column():
    arguments = dict(gas=GAS, depth_tvd_ft=5000, intake_tvd_ft=5000, oil_gradient_psi_per_ft=0.4,
                     effective_oil_fraction=0.8)
    base = well.annulus_pressure(_level(290, 3000), **arguments)
    moved = [well.annulus_pressure(_level(290, 3000 + step), **arguments).pressure_psia
             for step in (-0.1, 0.1)]
    assert (moved[1] - moved[0]) / 0.2 == pytest.approx(base.psi_per_ft_of_level, rel=1e-6)


def test_z_is_continuous_where_the_correlation_starts():
    # Sutton's pseudocritical pressure at gravity 0.8 is 649.696 psia: 0.2 of it is 129.9392 psia.
    columns = [well.annulus_pressure(
        _level(psia, 1, casing_pressure_basis="absolute"), gas=GAS, depth_tvd_ft=1,
        intake_tvd_ft=1, oil_gradient_psi_per_ft=0.4, effective_oil_fraction=1).gas_column_psi
        for psia in (129.93919, 129.93921)]
    assert columns[1] == pytest.approx(columns[0], rel=1e-6)


def _column(gravity, temperature_f, casing_psig, length_ft=1000, impurities=None):
    return well.annulus_pressure(
        _level(casing_psig, length_ft), gas=well.AnnulusGas(
            gravity, temperature_f, temperature_f, length_ft, impurities), depth_tvd_ft=length_ft,
        intake_tvd_ft=length_ft, oil_gradient_psi_per_ft=0.4, effective_oil_fraction=1)


def test_a_gas_heavier_than_the_measured_ones_is_refused_with_its_gradient():
    assert _column(0.8, 80, 310).gas_column_psi < 10
    with pytest.raises(WellkitError) as caught:
        _column(0.8, 80, 340)
    assert caught.value.code == "gas_outside_range"
    assert caught.value.context["unit"] == "psi/ft"
    assert caught.value.context["value"] > caught.value.context["limit"] == 0.010
    assert caught.value.context["tier"] == "any_gas"


@pytest.mark.parametrize("outside", [
    {"gravity": 0.621}, {"temperature_f": 64.9}, {"impurities": 0.021}, {"impurities": None}],
    ids=str)
def test_a_lean_gas_passes_the_limit_for_any_gas_only_with_every_condition(outside):
    edge = dict(gravity=0.62, temperature_f=65, casing_psig=1500, impurities=0.02)
    assert _column(**edge).diagnostics == ()
    with pytest.raises(WellkitError) as caught:
        _column(**{**edge, **outside})
    assert caught.value.code == "gas_outside_range"
    assert caught.value.context["tier"] == "any_gas"


def test_the_declared_fraction_changes_no_number():
    assert _column(0.6, 80, 300, impurities=0).gas_column_psi == _column(0.6, 80, 300).gas_column_psi


def test_a_lean_gas_past_the_highest_pressure_with_a_z_is_refused():
    with pytest.raises(WellkitError) as caught:
        _column(0.6, 80, 10200, impurities=0)
    assert caught.value.code == "gas_outside_range"
    context = caught.value.context
    # 15 times the pseudocritical pressure of McCain, 756.8 - 131 G - 3.6 G^2.
    assert context["limit"] == pytest.approx(15 * (756.8 - 131 * 0.6 - 3.6 * 0.36))
    assert (context["tier"], context["unit"]) == ("lean_gas", "psia")


def test_methane_is_accepted_and_a_gas_that_may_condense_is_named():
    assert _column(0.554, 80, 400).diagnostics == ()
    assert _column(1.04, 120, 150).diagnostics == ()
    # Peng-Robinson puts the dew point of a usual casing gas of gravity 0.99 at 109 F and 200 psia.
    assert _column(0.99, 90, 185).diagnostics == ("gas_may_condense",)


def test_below_the_intake_needs_its_own_gradient():
    arguments = dict(gas=GAS, depth_tvd_ft=5200, intake_tvd_ft=5000, oil_gradient_psi_per_ft=0.4,
                     effective_oil_fraction=1)
    with pytest.raises(WellkitError) as caught:
        well.annulus_pressure(_level(0, 3000), **arguments)
    assert caught.value.code == "gradient_below_intake_required"
    result = well.annulus_pressure(_level(0, 3000), gradient_below_intake_psi_per_ft=0.45,
                                   **arguments)
    assert result.pressure_psia == pytest.approx(
        ATMOSPHERE + result.gas_column_psi + 0.4 * 2000 + 0.45 * 200)


def test_gauge_and_absolute_readings_agree_and_tubing_does_not_enter():
    arguments = dict(gas=GAS, depth_tvd_ft=5000, intake_tvd_ft=5000, oil_gradient_psi_per_ft=0.4,
                     effective_oil_fraction=1)
    gauge = well.annulus_pressure(_level(100, 3000), **arguments)
    absolute = well.annulus_pressure(
        _level(100 + ATMOSPHERE, 3000, casing_pressure_basis="absolute",
               tubing_pressure_psi=250, tubing_pressure_basis="gauge"), **arguments)
    assert absolute.pressure_psia == pytest.approx(gauge.pressure_psia)
    assert absolute.tubing_pressure_psia == pytest.approx(250 + ATMOSPHERE)
    assert gauge.tubing_pressure_psia is None


@pytest.mark.parametrize(("code", "build"), [
    ("invalid_pressure_basis", lambda: _level(100, 3000, casing_pressure_basis="psig")),
    ("invalid_pressure_basis", lambda: _level(100, 3000, tubing_pressure_psi=50)),
    ("invalid_casing_pressure", lambda: _level(-1, 3000)),
    ("invalid_datum", lambda: _level(100, 3000, depth_datum=" ")),
    ("invalid_date", lambda: _level(100, 3000, date="2026-01-15")),
    ("invalid_depth", lambda: _level(100, float("nan"))),
    ("invalid_gas_gravity", lambda: replace(GAS, gas_specific_gravity=0.5)),
    ("invalid_fraction", lambda: replace(GAS, co2_h2s_n2_mole_fraction=3)),
    ("invalid_temperature", lambda: replace(GAS, deep_temperature_f=float("inf"))),
    ("invalid_gas", lambda: well.annulus_pressure(
        _level(100, 3000), gas=0.8, depth_tvd_ft=3500, intake_tvd_ft=3500,
        oil_gradient_psi_per_ft=0.4, effective_oil_fraction=1)),
    ("level_below_intake", lambda: well.annulus_pressure(
        _level(100, 3000), gas=GAS, depth_tvd_ft=3500, intake_tvd_ft=2500, oil_gradient_psi_per_ft=0.4,
        effective_oil_fraction=1)),
    ("invalid_oil_fraction", lambda: well.annulus_pressure(
        _level(100, 3000), gas=GAS, depth_tvd_ft=4000, intake_tvd_ft=4000, oil_gradient_psi_per_ft=0.4,
        effective_oil_fraction=1.2)),
    ("inconsistent_levels", lambda: well.annulus_pressure_two_levels(
        _level(100, 3000), _level(200, 2500), gas=GAS, depth_tvd_ft=4000, intake_tvd_ft=4000)),
    ("inconsistent_levels", lambda: well.annulus_pressure_two_levels(
        _level(300, 3000), _level(100, 3500), gas=GAS, depth_tvd_ft=4000, intake_tvd_ft=4000)),
    ("depth_above_level", lambda: well.annulus_pressure_two_levels(
        _level(100, 3000), _level(200, 3500), gas=GAS, depth_tvd_ft=3200, intake_tvd_ft=4000)),
    ("invalid_test", lambda: well.calibrate_inflow(
        (), reservoir_pressure_psia=1000, bubblepoint_pressure_psia=0,
        reservoir_pressure_uncertainty_psi=0, bottomhole_pressure_uncertainty_psi=0,
        rate_uncertainty_fraction=0)),
    ("invalid_uncertainty", lambda: _calibrate(100, 500, 1000, 0, rate_error=1)),
    ("invalid_pressure", lambda: well.inflow_rate(
        _calibrate(100, 500, 1000, 0), bottomhole_pressure_psia=1001)),
    ("invalid_inflow", lambda: well.inflow_rate(None, bottomhole_pressure_psia=0)),
])
def test_rejections(code, build):
    with pytest.raises(WellkitError) as caught:
        build()
    assert caught.value.code == code
    assert caught.value.field


def test_water_cut_above_the_reported_range_is_named():
    code = "water_cut_above_97_percent"
    assert code not in _calibrate(200, 1500, 2000, 2000, water_cut=0.97).diagnostics
    assert code in _calibrate(200, 1500, 2000, 2000, water_cut=0.975).diagnostics
    # With no bubblepoint the curve is a straight line and Vogel's does not enter.
    assert code not in _calibrate(200, 1500, 2000, 0, water_cut=1).diagnostics
