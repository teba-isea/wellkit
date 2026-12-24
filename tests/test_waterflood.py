"""``wellkit.waterflood`` against the printed cases of specs/cases/linear-waterflood.json."""
import json
import math
import runpy
from pathlib import Path

import pytest

from wellkit import WellkitError
from wellkit.waterflood import RelativePermeabilityPoint, linear_waterflood

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "specs/cases/linear-waterflood.json").read_text(encoding="utf-8"))
EVALUATION = runpy.run_path(str(ROOT / "evaluation/evaluate_linear_waterflood.py"))
flood = EVALUATION["flood"]
power_law = EVALUATION["power_law"]
DAKE = CASES["perm_example_4_3"]
GREEN = CASES["perm_example_4_2"]
ANY_TABLE = DAKE["table"]


def inputs(**changes):
    values = dict(
        relative_permeability=tuple(RelativePermeabilityPoint(*row) for row in ANY_TABLE),
        relative_permeability_source="measured", initial_water_saturation=0.2,
        free_gas_saturation=0.0, oil_viscosity_cp=5.0, water_viscosity_cp=0.5,
        oil_volume_factor_bbl_per_stb=1.0, water_volume_factor_bbl_per_stb=1.0,
        oil_viscosity_relative_error=0.0, water_viscosity_relative_error=0.0,
        relative_permeability_ratio_relative_error=0.0, pore_volumes_injected=(0.2, 1.0))
    return values | changes


def run(**changes):
    return linear_waterflood(**inputs(**changes))


def rejected(**changes):
    with pytest.raises(WellkitError) as caught:
        run(**changes)
    return caught.value


@pytest.mark.parametrize("case", DAKE["cases"], ids=lambda case: f"{case['oil_cp']} cP")
def test_dake_viscosity_ratios(case):
    result = flood(DAKE["table"], DAKE["initial_water_saturation"], case["oil_cp"],
                   case["water_cp"], ())
    tolerance = DAKE["tolerance"]["value"]
    low, high = case["front_between_rows"]
    assert result.front_between_rows == (low, high)
    assert low <= result.front_water_saturation.value <= high
    oil = result.breakthrough_pore_volumes.value
    assert oil == pytest.approx(case["oil_at_breakthrough"], abs=tolerance)
    assert 0.2 + oil == pytest.approx(case["average_saturation"], abs=tolerance)
    assert result.front_mobility_ratio.value == pytest.approx(
        case["front_mobility_ratio"], abs=case["front_mobility_tolerance"])
    assert result.end_point_mobility_ratio.value == pytest.approx(
        case["end_point_mobility_ratio"], rel=1e-12)
    assert result.stability == case["stability"]
    assert result.recovery_reading == ("estimate" if case["stability"] == "stable"
                                       else "upper_bound")


def test_surface_water_cut_uses_the_volume_factors_of_the_printed_case():
    result = flood(DAKE["table"], 0.2, 50, 0.5, (1.0,), oil_factor=1.3)
    for reservoir, surface in ((result.front_water_cut, result.front_surface_water_cut),
                               (result.points[0].water_cut, result.points[0].surface_water_cut)):
        water_oil_ratio = reservoir.value / (1 - reservoir.value) * 1.3
        assert surface.value == pytest.approx(water_oil_ratio / (1 + water_oil_ratio), rel=1e-12)
    for cut, printed in DAKE["surface_water_cut"]:
        # A table whose front is the row with that water cut: one mobile row, piston-like.
        rows = ((0.2, 0.0, 1.0), (0.3, cut, 1 - cut), (0.8, 1.0, 0.0))
        front = flood(rows if cut < 1 else ((0.2, 0.0, 1.0), (0.3, 0.0, 0.5), (0.8, 1.0, 0.0)),
                      0.2, 1.0, 1.0, (), oil_factor=1.3)
        assert front.front_water_cut.value == pytest.approx(cut, abs=1e-12)
        assert front.front_surface_water_cut.value == pytest.approx(printed, abs=0.005)


def test_green_and_willhite_front_and_recovery_after_breakthrough():
    volumes = tuple(volume for volume, _ in GREEN["after_breakthrough"])
    result = flood(GREEN["table"], GREEN["initial_water_saturation"], GREEN["oil_cp"],
                   GREEN["water_cp"], volumes)
    printed, tolerance = GREEN["front"], GREEN["front"]["tolerance"]
    assert result.front_water_saturation.value == pytest.approx(printed["saturation"],
                                                                abs=tolerance)
    assert result.front_water_cut.value == pytest.approx(printed["water_cut"], abs=tolerance)
    assert 0.15 + result.breakthrough_pore_volumes.value == pytest.approx(
        printed["average_saturation"], abs=tolerance)
    for point, (_, oil) in zip(result.points, GREEN["after_breakthrough"], strict=True):
        assert point.oil_recovered_pore_volumes.value == pytest.approx(
            oil, abs=GREEN["tolerance_oil"])
        assert point.average_water_saturation.value == pytest.approx(
            0.15 + oil, abs=GREEN["tolerance_oil"])
        assert point.oil_recovered_fraction.value == pytest.approx(
            oil / 0.85, abs=GREEN["tolerance_oil"] / 0.85)


def test_green_and_willhite_on_fine_rows_of_the_printed_equations():
    equations = GREEN["equations"]

    def row(saturation):
        reduced = (saturation - 0.136) / (1 - 0.325 - 0.136)
        oil = max(equations["a_o"] + equations["b_o"] * math.sqrt(reduced), 0.0) ** 2
        water = math.exp(equations["a_w"] + equations["b_w"] * math.log(saturation) / saturation)
        return saturation, water, oil

    for saturation, water, oil in GREEN["table"][:-1]:
        assert row(saturation)[1:] == pytest.approx((water, oil), abs=0.00006)
    rows = [(0.15, 0.0, row(0.15)[2])] + [row(0.15 + 0.005 * i) for i in range(1, 105)]
    volumes = tuple(volume for volume, _ in GREEN["after_breakthrough"])
    result = flood(rows, 0.15, GREEN["oil_cp"], GREEN["water_cp"], volumes)
    for point, (_, oil) in zip(result.points, GREEN["after_breakthrough"], strict=True):
        assert point.oil_recovered_pore_volumes.value == pytest.approx(
            oil, abs=GREEN["tolerance_oil_fine"])

    def cut(saturation):
        _, water, oil = row(saturation)
        water, oil = water / GREEN["water_cp"], oil / GREEN["oil_cp"]
        return water / (water + oil)

    outlets = GREEN["outlet_saturation_and_water_cut"]
    slopes = [(cut(outlet + 1e-5) - cut(outlet - 1e-5)) / 2e-5 for outlet, _ in outlets]
    result = flood(rows, 0.15, GREEN["oil_cp"], GREEN["water_cp"],
                   tuple(1 / slope for slope in slopes))
    for point, (_, printed) in zip(result.points, outlets, strict=True):
        assert point.water_cut.value == pytest.approx(printed, abs=GREEN["tolerance_water_cut"])


@pytest.mark.parametrize("case", CASES["oilany"]["cases"], ids=lambda case: f"{case['oil_cp']} cP")
def test_smooth_curves_reproduce_every_printed_digit(case):
    table = power_law(1800, **CASES["oilany"]["power_law"])
    result = flood(table, 0.25, case["oil_cp"], CASES["oilany"]["water_cp"], (),
                   source="estimated")
    oil = result.breakthrough_pore_volumes.value
    for value, name in ((result.front_water_saturation.value, "front_saturation"),
                        (result.front_water_cut.value, "front_water_cut"),
                        (oil, "pore_volumes"), (0.25 + oil, "average_saturation")):
        assert value == pytest.approx(case[name], abs=0.5 * 10 ** -case["digits"])
    assert "relative_permeability_not_measured" in result.warnings


def test_a_numerical_flood_approaches_the_recovery():
    for _, coarse, fine in EVALUATION["numerical_check"]():
        assert fine < 0.002
        assert fine < coarse / 2


def test_cold_curves_predict_the_hot_floods_of_the_same_core():
    for _, predicted, measured, low, high, result in EVALUATION["hot_floods"]():
        # Measured water arrives earlier than the theory says, and the result warns of it.
        assert 1.05 < predicted / measured < 1.10
        assert -0.002 < low < high < 0.012
        assert result.recovery_reading == "upper_bound"


@pytest.mark.parametrize("run_name", ["3/1", "4/1"])
def test_unstable_cold_floods_say_upper_bound(run_name):
    stanford = CASES["stanford"]
    ratio, measured, inferred = next(
        row[1:] for row in stanford["breakthrough"] if row[0] == run_name)
    table = stanford["curves"][run_name]
    result = flood(table, table[0][0], ratio, 1.0, (0.2, 1.0))
    # The curves start at the first row after breakthrough, so the theory is only bounded.
    assert inferred <= result.breakthrough_pore_volumes.value < inferred + 0.02
    assert result.breakthrough_pore_volumes.value > 1.7 * measured
    assert result.stability == "unstable"
    assert result.recovery_reading == "upper_bound"
    assert [point.recovery_reading for point in result.points] == ["upper_bound"] * 2
    assert {"recovery_overstated_by_unstable_front",
            "front_not_resolved_by_table"} <= set(result.warnings)


def test_before_breakthrough_only_oil_is_produced():
    point = run(pore_volumes_injected=(0.2,)).points[0]
    assert point.oil_recovered_pore_volumes.value == 0.2
    assert point.water_cut.value == point.surface_water_cut.value == 0.0
    assert point.recovery_reading == "upper_bound"


def test_errors_give_the_range_of_the_worst_combinations():
    errors = dict(oil_viscosity_relative_error=0.2, water_viscosity_relative_error=0.1,
                  relative_permeability_ratio_relative_error=0.3)
    result = run(**errors)
    heavy = run(oil_viscosity_cp=5.0 * 1.2 / 0.9 * 1.3)
    light = run(oil_viscosity_cp=5.0 * 0.8 / 1.1 * 0.7)
    value = run()
    front = result.front_mobility_ratio
    assert all(front.low <= r.front_mobility_ratio.value <= front.high
               for r in (heavy, light, value))
    for name in ("breakthrough_pore_volumes", "end_point_mobility_ratio"):
        ranged, ends = getattr(result, name), [getattr(r, name).value for r in (heavy, light)]
        assert ranged.value == getattr(value, name).value
        assert ranged.low == pytest.approx(min(ends)) and ranged.high == pytest.approx(max(ends))
    oil = result.points[1].oil_recovered_pore_volumes
    assert oil.low == pytest.approx(heavy.points[1].oil_recovered_pore_volumes.value)
    assert oil.high == pytest.approx(light.points[1].oil_recovered_pore_volumes.value)


def test_stability_is_the_worst_over_the_errors():
    light = dict(oil_viscosity_cp=0.4, water_viscosity_cp=1.0)
    assert run(**light).recovery_reading == "estimate"
    # The end-point ratio of 0.15 rises above 1 if the oil is 90 % thicker and the water 90 % thinner.
    worst = run(**light, oil_viscosity_relative_error=0.9, water_viscosity_relative_error=0.9)
    assert (worst.stability, worst.recovery_reading) == ("disputed", "upper_bound")
    assert run().stability == "disputed"
    assert run(oil_viscosity_relative_error=0.5).stability == "unstable"
    assert run(oil_viscosity_relative_error=0.5).recovery_reading == "upper_bound"


def test_a_heavier_oil_than_the_measured_floods_is_flagged():
    assert "viscosity_ratio_beyond_comparison" not in run(oil_viscosity_cp=15.0).warnings
    result = run(oil_viscosity_cp=1500.0)
    assert "viscosity_ratio_beyond_comparison" in result.warnings
    # At this ratio the front falls below the first row where water moves.
    assert "front_not_resolved_by_table" in result.warnings
    assert result.front_between_rows == (0.2, 0.25)


def test_several_fronts_are_reported():
    table = ((0.2, 0.0, 1.0), (0.3, 0.5, 0.5), (0.5, 0.55, 0.45), (0.7, 0.95, 0.05),
             (0.8, 1.0, 0.0))
    result = flood(table, 0.2, 1.0, 1.0, (0.1, 1.0))
    assert result.later_fronts == ((0.3, 0.7),)
    assert "several_fronts" in result.warnings
    # Between the two jumps the recovery follows the common tangent of the rows.
    slope = (0.95 - 0.5) / (0.7 - 0.3)
    volume = 1 / slope
    point = flood(table, 0.2, 1.0, 1.0, (volume,)).points[0]
    assert point.oil_recovered_pore_volumes.value == pytest.approx(0.1 + volume * 0.5)


def replaced(index, row):
    rows = [RelativePermeabilityPoint(*values) for values in ANY_TABLE]
    rows[index] = RelativePermeabilityPoint(*row)
    return tuple(rows)


@pytest.mark.parametrize("changes, code, field", [
    ({"relative_permeability": replaced(5, (0.45, 0.01, 0.22))}, "not_monotonic",
     "relative_permeability.water"),
    ({"relative_permeability": replaced(5, (0.45, 0.051, 0.5))}, "not_monotonic",
     "relative_permeability.oil"),
    ({"relative_permeability": replaced(5, (0.40, 0.051, 0.22))}, "not_monotonic",
     "relative_permeability.water_saturation"),
    ({"relative_permeability": replaced(5, (0.45, 0.051, 0.22))[:2]},
     "invalid_relative_permeability", "relative_permeability"),
    ({"relative_permeability": ANY_TABLE}, "invalid_relative_permeability",
     "relative_permeability"),
    ({"relative_permeability_source": "corey"}, "invalid_relative_permeability_source",
     "relative_permeability_source"),
    ({"initial_water_saturation": 0.1}, "saturation_not_covered", "initial_water_saturation"),
    ({"initial_water_saturation": 0.3}, "mobile_initial_water", "initial_water_saturation"),
    ({"free_gas_saturation": 0.05}, "free_gas", "free_gas_saturation"),
    ({"oil_viscosity_cp": 0.0}, "invalid_flood", "oil_viscosity_cp"),
    ({"oil_viscosity_cp": 1e9}, "invalid_flood", "oil_viscosity_cp"),
    ({"oil_viscosity_relative_error": 1.0}, "invalid_flood", "oil_viscosity_relative_error"),
    ({"pore_volumes_injected": (0.5, 0.0)}, "invalid_flood", "pore_volumes_injected[1]"),
])
def test_rejections(changes, code, field):
    error = rejected(**changes)
    assert (error.code, error.field) == (code, field)


def test_a_table_that_ends_while_oil_flows_is_refused_only_when_needed():
    rows = tuple(RelativePermeabilityPoint(*row) for row in ANY_TABLE[:9])
    result = run(relative_permeability=rows, pore_volumes_injected=(0.5,))
    assert result.points[0] == run(pore_volumes_injected=(0.5,)).points[0]
    assert result.end_point_mobility_ratio is None
    error = rejected(relative_permeability=rows, pore_volumes_injected=(0.5, 20.0))
    assert error.code == "saturation_not_covered"
    assert error.context["value"] == 0.6


def test_the_source_of_the_curves_has_no_default():
    values = inputs()
    del values["relative_permeability_source"]
    with pytest.raises(TypeError):
        linear_waterflood(**values)
