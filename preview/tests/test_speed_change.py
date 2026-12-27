import json
import random
from datetime import date, timedelta
from math import exp, log
from pathlib import Path

import pytest

from wellkit import WellkitError
from wellkit.pumped_test import PumpedWellTest
from wellkit_preview import pcp

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "specs/cases/speed-change.json").read_text(encoding="utf-8"))


def options(case):
    return {key: value for key, value in case.items()
            if key in ("new_speed_rpm", "reservoir_pressure_psia", "level",
                       "intake_pressure_limit_psia")}


def answer(efficiency=0.5, speed=200.0, **more):
    more.setdefault("reservoir_pressure_psia", 1000)
    return pcp.speed_change(pcp.SpeedTest(100, 100, 500, efficiency, 0, "above_pump"), new_speed_rpm=speed, **more)


@pytest.mark.parametrize("case", CASES["nominal"], ids=lambda c: c["id"])
def test_cases(case):
    result = pcp.speed_change(pcp.SpeedTest(**case["before"]), **options(case))
    for name, value in case["expected"].items():
        assert getattr(result, name) == pytest.approx(value, rel=case["tolerance"],
                                                      abs=case["tolerance"] * 1000)


@pytest.mark.parametrize("case", CASES["rejections"], ids=lambda c: c["id"])
def test_rejections(case):
    with pytest.raises(WellkitError) as caught:
        pcp.speed_change(pcp.SpeedTest(**case["before"]), **options(case))
    assert caught.value.code == case["code"]


def test_pump_and_inflow_agree_and_signs_follow_the_speed():
    for efficiency in (0.05, 0.4, 0.9, 1.0):
        for ratio in (0.5, 0.95, 1.05, 2.0):
            for reservoir in (520.0, 900.0, 3000.0):
                result = answer(efficiency, 100 * ratio, reservoir_pressure_psia=reservoir)
                p, q = result.intake_pressure_psia, result.coupled_liquid_without_diluent_stb_day
                gas = 500 * (1 - efficiency) / efficiency
                if p > 0:
                    pumped = 100 * (500 + gas) / (100 * 500) * 100 * ratio * p / (p + gas)
                    assert pumped == pytest.approx(q, rel=1e-9)
                if ratio > 1:
                    assert p < 500 and 100 < q <= 100 * ratio * (1 + 1e-12)
                else:
                    assert p > 500 and 100 * ratio * (1 - 1e-12) <= q < 100


def test_diagnostics_of_the_estimate():
    assert "efficiency_above_one" in answer(1.2).diagnostics
    assert answer(1.0, 200).diagnostics == ("near_pumped_off",)
    assert answer(0.5, 80).diagnostics == ("low_efficiency", "pressure_gain_not_shown_for_decrease")
    assert answer().coupled_rate_note.startswith("A gain over")


def made_changes(reservoir=1000.0, noise=0.0, count=12, seed=1, diluent=False):
    """Past changes that follow the model with a known reservoir pressure, plus optional noise."""
    random_ = random.Random(seed)
    rows = []
    for index in range(count):
        before = pcp.SpeedTest(100, 100 + index, 300 + 20 * (index % 7), 0.4 + 0.04 * (index % 9),
                               0, "above_pump")
        speed = (120, 140, 80, 160)[index % 4]
        truth = pcp.speed_change(before, new_speed_rpm=speed, reservoir_pressure_psia=reservoir)
        rows.append(pcp.PastSpeedChange(
            f"W{index % 6}", before, speed,
            truth.coupled_liquid_without_diluent_stb_day * exp(random_.gauss(0, noise)),
            truth.intake_pressure_psia + random_.gauss(0, 100 * noise), diluent))
    return tuple(rows)


@pytest.mark.parametrize("reservoir", (700.0, 1000.0, 2500.0))
def test_calibration_recovers_a_known_reservoir_pressure(reservoir):
    found = pcp.calibrate_speed_change(made_changes(reservoir))
    assert abs(found.reservoir_pressure_psia - reservoir) <= 10
    assert found.reservoir_pressure_source == "calibrated" and found.wells == 6
    assert max(map(abs, found.intake_pressure_residuals_psi)) < 1e-9


def test_ranges_are_order_statistics_of_the_past_errors():
    history = pcp.calibrate_speed_change(made_changes(noise=0.1, count=24))
    result = answer(calibration=history, reservoir_pressure_psia=None)
    n = 24
    k = int((n + 1) * 0.1)
    errors = sorted(history.intake_pressure_residuals_psi)
    assert result.intake_pressure_low_psia == max(0, result.intake_pressure_psia + errors[k - 1])
    assert result.intake_pressure_high_psia == result.intake_pressure_psia + errors[n - k]
    ratios = sorted(log(c.measured_liquid_without_diluent_stb_day / (c.before.liquid_without_diluent_stb_day
                        * c.new_speed_rpm / c.before.speed_rpm)) for c in history.changes)
    assert result.proportional_liquid_without_diluent_low_stb_day == pytest.approx(200 * exp(ratios[k - 1]))
    assert result.proportional_liquid_without_diluent_high_stb_day == pytest.approx(200 * exp(ratios[n - k]))
    assert result.no_range_reason is None and result.past_changes == n


def test_range_covers_its_level_on_exchangeable_errors():
    random_ = random.Random(7)
    before = pcp.SpeedTest(100, 100, 500, 0.5, 0, "above_pump")
    inside, draws = 0, 6000
    centre = answer().intake_pressure_psia
    for _ in range(draws):
        errors = [random_.gauss(0, 20) for _ in range(20)]
        history = pcp.calibrate_speed_change(tuple(pcp.PastSpeedChange(
            "W", before, 200, 100, centre + e) for e in errors[:19]),
            reservoir_pressure_psia=1000)
        result = pcp.speed_change(before, new_speed_rpm=200, calibration=history)
        inside += (result.intake_pressure_low_psia <= centre + errors[19]
                   <= result.intake_pressure_high_psia)
    assert 0.78 <= inside / draws <= 0.82


def test_without_enough_history_there_is_no_range_and_a_reason():
    none = answer()
    assert none.no_range_reason == "no_past_changes" and none.intake_pressure_low_psia is None
    assert none.proportional_liquid_without_diluent_low_stb_day is None
    few = pcp.calibrate_speed_change(made_changes(count=8), reservoir_pressure_psia=1000)
    result = answer(calibration=few)
    assert result.no_range_reason == "too_few_past_changes"
    assert result.coupled_liquid_without_diluent_high_stb_day is None and result.past_changes == 8
    with pytest.raises(WellkitError) as caught:
        pcp.calibrate_speed_change(made_changes(count=9))
    assert caught.value.code == "too_few_past_changes"
    with pytest.raises(WellkitError) as caught:
        pcp.calibrate_speed_change(())
    assert caught.value.code == "invalid_past_changes"


def test_a_declared_pressure_wins_and_the_errors_are_taken_again():
    history = pcp.calibrate_speed_change(made_changes())
    result = answer(calibration=history, reservoir_pressure_psia=1400)
    again = pcp.calibrate_speed_change(history.changes, reservoir_pressure_psia=1400)
    assert result.reservoir_pressure_source == "declared"
    assert result.intake_pressure_low_psia == max(
        0, result.intake_pressure_psia + min(again.intake_pressure_residuals_psi))


def test_history_diagnostics():
    history = pcp.calibrate_speed_change(made_changes(diluent=True),
                                         reservoir_pressure_psia=320)
    codes = pcp.speed_change(
        pcp.SpeedTest(100, 100, 300, 0.5, 0, "above_pump"), new_speed_rpm=400, calibration=history).diagnostics
    assert {"speed_ratio_outside_history", "diluent_changed_in_history",
            "past_change_above_reservoir_pressure"} <= set(codes)
    far = pcp.calibrate_speed_change(made_changes(9000.0))
    assert "calibration_at_search_limit" in answer(
        calibration=far, reservoir_pressure_psia=None).diagnostics


def test_limit_reports_the_estimate_and_a_counted_frequency():
    history = pcp.calibrate_speed_change(made_changes(noise=0.05))
    result = answer(calibration=history, reservoir_pressure_psia=None,
                    intake_pressure_limit_psia=350)
    check = result.limit
    up = [c for c in history.changes if c.new_speed_rpm > c.before.speed_rpm]
    below = sum(500 * c.measured_intake_pressure_psia / c.before.intake_pressure_psia < 350
                for c in up)
    assert (check.past_changes_same_direction, check.past_changes_below_limit) == (len(up), below)
    assert check.frequency_below_limit == below / len(up)
    assert check.statement in ("below", "depends") if result.intake_pressure_psia < 350 else \
        check.statement in ("above", "depends")
    assert check.range_below_limit == (result.intake_pressure_low_psia < 350)
    bare = answer(intake_pressure_limit_psia=350).limit
    assert bare.range_below_limit is None and bare.frequency_below_limit is None
    assert bare.past_changes_same_direction == 0 and bare.statement in ("below", "depends")
    same = answer(speed=100, calibration=history, intake_pressure_limit_psia=350).limit
    assert same.frequency_below_limit is None
    assert not any("probab" in name for name in vars(result))


def dated(day, speed=100, well="A", pressure=400, efficiency=0.5, pump=None, diluent=0,
          injection="above_pump"):
    return pcp.DatedSpeedTest(well, date(2026, 1, 1) + timedelta(days=day), speed, 100,
                              pressure, efficiency, diluent, injection, pump)


def test_pairs_and_the_reason_of_each_excluded_pair():
    tests = (dated(0, diluent=1), dated(30, 105, diluent=2), dated(30, 130), dated(200, 100),
             dated(210, 101), dated(220, 130, pressure=None), dated(230, 100, efficiency=None),
             dated(240, 130, pump="x"), dated(250, 100, pump="y"), dated(0, 100, well="B"),
             dated(90, 130, well="B"))
    found = pcp.pair_speed_changes(tests[::-1], max_days=60, min_speed_change_fraction=0.05)
    assert [c.new_speed_rpm for c in found.changes] == []
    assert [row.reason for row in found.excluded] == [
        "same_date", "same_date", "same_date", "speed_change_too_small",
        "missing_intake_pressure", "missing_intake_pressure", "missing_efficiency",
        "pump_changed", "too_far_apart"]
    used = pcp.pair_speed_changes((dated(30, 105, diluent=2), dated(0, diluent=1)), max_days=30,
                                  min_speed_change_fraction=0.05)
    assert used.changes[0].new_speed_rpm == 105 and used.changes[0].diluent_changed
    assert not used.excluded
    with pytest.raises(WellkitError) as caught:
        pcp.pair_speed_changes(tests, max_days=0, min_speed_change_fraction=0.05)
    assert caught.value.code == "invalid_option"


# Regressions from the independent review.

def diluted(diluent=60, injection="below_pump", efficiency=0.8, rate=100):
    return pcp.SpeedTest(100, rate, 500, efficiency, diluent, injection)


def test_diluent_through_the_pump_is_pumped_liquid_and_not_gas():
    result = pcp.speed_change(diluted(), new_speed_rpm=150, reservoir_pressure_psia=1000)
    assert result.intake_pressure_psia == pytest.approx((-325 + 755625**0.5) / 2, rel=1e-12)
    assert result.coupled_liquid_without_diluent_stb_day == pytest.approx(145.573, abs=1e-3)
    assert result.proportional_liquid_without_diluent_stb_day == 150
    above = pcp.speed_change(diluted(60, "above_pump", 0.5), new_speed_rpm=150,
                             reservoir_pressure_psia=1000)
    assert above == pcp.speed_change(diluted(0, "above_pump", 0.5), new_speed_rpm=150,
                                     reservoir_pressure_psia=1000)
    with pytest.raises(TypeError):     # where diluent enters has no default
        pcp.SpeedTest(100, 100, 500, 0.5)
    with pytest.raises(WellkitError) as caught:
        diluted(injection="intake")
    assert caught.value.code == "invalid_option"


def test_a_speed_that_only_lifts_the_diluent_is_refused():
    with pytest.raises(WellkitError) as caught:
        pcp.speed_change(diluted(), new_speed_rpm=20, reservoir_pressure_psia=1000)
    assert caught.value.code == "no_inflow_at_speed"


@pytest.mark.parametrize("efficiency", (60, 1.6))
def test_an_efficiency_that_looks_like_percent_is_refused(efficiency):
    for build in (lambda: diluted(0, efficiency=efficiency),
                  lambda: dated(0, efficiency=efficiency)):
        with pytest.raises(WellkitError) as caught:
            build()
        assert caught.value.code == "invalid_fraction"


def shifted(before, pressure_after, count=12):
    return tuple(pcp.PastSpeedChange(f"W{i % 6}", before, 110, 110, pressure_after)
                 for i in range(count))


def test_a_pressure_range_outside_zero_to_reservoir_is_not_given():
    high = pcp.SpeedTest(100, 100, 950, 0.9, 0, "above_pump")
    low = pcp.SpeedTest(100, 100, 60, 1.0, 0, "above_pump")
    fell = pcp.SpeedTest(100, 100, 600, 1.0, 0, "above_pump")
    for before, rows, limit in ((high, shifted(high, 1300), 900), (low, shifted(fell, 300), 50)):
        history = pcp.calibrate_speed_change(rows, reservoir_pressure_psia=1000)
        result = pcp.speed_change(before, new_speed_rpm=110, calibration=history,
                                  intake_pressure_limit_psia=limit)
        assert result.intake_pressure_low_psia is None
        assert result.intake_pressure_high_psia is None
        assert result.limit.range_below_limit is None
        assert "pressure_range_outside_bounds" in result.diagnostics


def test_a_range_that_crosses_the_reservoir_pressure_is_cut_there():
    before = pcp.SpeedTest(100, 100, 950, 0.9, 0, "above_pump")
    rows = shifted(before, 940, 6) + shifted(before, 1300, 6)
    history = pcp.calibrate_speed_change(rows, reservoir_pressure_psia=1000)
    result = pcp.speed_change(before, new_speed_rpm=110, calibration=history)
    assert result.intake_pressure_high_psia == 1000


def test_history_without_pressure_response_is_not_calibrated():
    before = pcp.SpeedTest(100, 100, 500, 0.5, 0, "above_pump")
    with pytest.raises(WellkitError) as caught:
        pcp.calibrate_speed_change(shifted(before, 500))
    assert caught.value.code == "no_pressure_response"


def test_a_range_from_few_wells_is_said():
    rows = made_changes(count=12)
    one = tuple(pcp.PastSpeedChange("W", c.before, c.new_speed_rpm, c.measured_liquid_without_diluent_stb_day,
                                    c.measured_intake_pressure_psia) for c in rows)
    history = pcp.calibrate_speed_change(one, reservoir_pressure_psia=1000)
    assert "range_from_few_wells" in answer(calibration=history).diagnostics


def test_pairs_need_the_diluent_and_where_it_enters():
    def pair(first, second):
        return pcp.pair_speed_changes((first, second), max_days=60,
                                      min_speed_change_fraction=0.05)

    for first, second, reason in (
            (dated(0, diluent=None), dated(30, 130), "missing_diluent_rate"),
            (dated(0, diluent=5, injection=None), dated(30, 130), "missing_diluent_injection"),
            (dated(0, diluent=5), dated(30, 130, diluent=5, injection="below_pump"),
             "diluent_injection_changed")):
        assert [row.reason for row in pair(first, second).excluded] == [reason]
    used = pair(dated(0, diluent=5, injection="below_pump"),
                dated(30, 130, diluent=5, injection="below_pump")).changes[0]
    assert used.before.diluent_injection == "below_pump"
    assert used.before.diluent_rate_stb_day == 5
    assert pair(dated(0, injection=None), dated(30, 130, injection=None)).changes


def well_record(day, speed, **values):
    return PumpedWellTest(**{"well": "a", "date": day, "speed_rpm": speed, "oil_rate_stb_day": 90,
                             "water_rate_stb_day": 10, "diluent_rate_stb_day": 20,
                             "liquid_without_diluent_stb_day": 100,
                             "diluent_injection": "below_pump", "intake_pressure_psi": 300,
                             "pressure_basis": "gauge", "volumetric_efficiency": 0.6,
                             "displacement_bbl_day_per_rpm": 2.0} | values)


def test_a_table_goes_to_speed_change_without_a_converter():
    day = date(2026, 1, 1)
    made = pcp.speed_test(well_record(day, 100), efficiency_from="pump_constant",
                          atmospheric_pressure_psi=14.7)
    assert made == pcp.SpeedTest(100, 100, 314.7, (100 + 20) / 200, 20, "below_pump")
    with pytest.raises(WellkitError) as error:
        pcp.speed_test(well_record(day, 100), efficiency_from="reported")
    assert error.value.code == "unknown_atmospheric_pressure"


@pytest.mark.parametrize("values, code", (
        (dict(intake_pressure_psi=None, pressure_basis=None), "missing_value"),
        (dict(diluent_injection=None), "missing_value"),
        (dict(speed_rpm=None), "missing_value")))
def test_a_reading_the_test_lacks_is_refused(values, code):
    with pytest.raises(WellkitError) as error:
        pcp.speed_test(well_record(date(2026, 1, 1), values.pop("speed_rpm", 100), **values),
                       efficiency_from="reported", atmospheric_pressure_psi=14.7)
    assert error.value.code == code


def test_a_blank_rate_is_computed_only_when_asked():
    test = well_record(date(2026, 1, 1), 100, liquid_without_diluent_stb_day=None)
    options = dict(efficiency_from="reported", atmospheric_pressure_psi=14.7)
    with pytest.raises(WellkitError) as error:
        pcp.speed_test(test, **options)
    assert error.value.code == "rate_computable_not_reported"
    made = pcp.speed_test(test, compute_missing_rates=True, **options)
    assert made.liquid_without_diluent_stb_day == 100


def test_numpy_numbers_are_accepted():
    np = pytest.importorskip("numpy")
    before = pcp.SpeedTest(np.int64(100), np.float64(100), 500, 0.5, 0, "above_pump")
    assert pcp.speed_change(before, new_speed_rpm=np.int64(200),
                            reservoir_pressure_psia=np.float64(1000)) == answer()
