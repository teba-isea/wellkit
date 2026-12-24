"""Crude with diluent through the public API, against published cases and measurements."""
import json
import runpy
import warnings
from pathlib import Path

import pytest

from wellkit import ExperimentalWarning, WellkitError

with warnings.catch_warnings():
    warnings.simplefilter("ignore", ExperimentalWarning)
    from wellkit import diluent, fluids

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "specs/cases/diluent.json").read_text(encoding="utf-8"))
EVALUATION = runpy.run_path(str(ROOT / "evaluation/evaluate_diluent.py"))
WATER = 999.016


def api(kg_m3):
    return 141.5 * WATER / kg_m3 - 131.5


def density(**changes):
    return diluent.blend_density(**dict(
        crude_api=14, diluent_api=60, diluent_fraction=0.3, fraction_basis="volume",
        volume_method="ideal") | changes)


FLUIDS = dict(temperature_f=122, crude_viscosity_cp=871, diluent_viscosity_cp=0.28,
              crude_density_lbm_ft3=60.84, diluent_density_lbm_ft3=42.01)


def viscosity(**changes):
    return diluent.blend_viscosity(**FLUIDS | dict(diluent_mass_fraction=0.06,
                                                   rule="wallace_henry") | changes)


def dose(**changes):
    return diluent.diluent_for_viscosity(**FLUIDS | dict(target_viscosity_cp=250,
                                                         rule="wallace_henry") | changes)


def gravity_dose(**changes):
    return diluent.diluent_for_api(**dict(crude_api=14, diluent_api=60, target_api=20,
                                          volume_method="ideal") | changes)


def net(**changes):
    return diluent.net_crude(**dict(
        gross_liquid_stb=1000, water_sediment_fraction=0.3, water_sediment_basis="blend",
        diluent_stb=350, interval_days=1, crude_api=14, diluent_api=60, volume_method="ideal",
        gross_liquid_relative_error=0.02, water_sediment_error=0.02,
        diluent_relative_error=0.02) | changes)


@pytest.mark.parametrize("case", CASES["shrinkage"], ids=lambda case: case["source"])
def test_published_shrinkage(case):
    total = case["crude_m3"] + case["diluent_m3"]
    result = density(crude_api=api(case["crude_kg_m3"]), diluent_api=api(case["diluent_kg_m3"]),
                     diluent_fraction=case["diluent_m3"] / total, volume_method="api_12_3")
    assert 100 * result.shrinkage_fraction == pytest.approx(
        case["shrinkage_percent"], abs=case["percent_tolerance"])
    assert result.shrinkage_fraction * total == pytest.approx(
        case["shrinkage_m3"], abs=case["volume_tolerance_m3"])
    if "blend_kg_m3" in case:
        assert result.blend_specific_gravity * WATER == pytest.approx(
            case["blend_kg_m3"], abs=case["density_tolerance_kg_m3"])
        assert result.blend_api == pytest.approx(api(case["blend_kg_m3"]), abs=0.001)


@pytest.mark.parametrize("case", CASES["diluent_for_density"]["cases"],
                         ids=lambda case: f"{case['diluent_m3']}")
def test_published_diluent_for_a_density(case):
    shared = CASES["diluent_for_density"]
    result = gravity_dose(
        crude_api=api(case["crude_kg_m3"]), diluent_api=api(case["diluent_kg_m3"]),
        target_api=api(shared["target_kg_m3"]), volume_method="api_12_3")
    assert result.diluent_per_crude * shared["crude_m3"] == pytest.approx(
        case["diluent_m3"], abs=shared["tolerance_m3"])


@pytest.mark.parametrize("case", CASES["shrinkage"], ids=lambda case: case["source"])
@pytest.mark.parametrize("water", [0.0, 0.4])
def test_net_crude_recovers_the_crude_of_a_published_blend(case, water):
    blend = case["crude_m3"] + case["diluent_m3"] - case["shrinkage_m3"]
    volumes = {"blend": (blend / (1 - water), water),
               "crude": (blend + case["crude_m3"] * water / (1 - water), water)}
    for basis, (gross, fraction) in volumes.items():
        result = net(gross_liquid_stb=gross, water_sediment_fraction=fraction,
                     water_sediment_basis=basis, diluent_stb=case["diluent_m3"],
                     crude_api=api(case["crude_kg_m3"]), diluent_api=api(case["diluent_kg_m3"]),
                     volume_method="api_12_3")
        assert result.net_crude_stb == pytest.approx(case["crude_m3"],
                                                     abs=1.1 * case["volume_tolerance_m3"])
        assert result.shrinkage_stb == pytest.approx(case["shrinkage_m3"],
                                                     abs=1.1 * case["volume_tolerance_m3"])


def test_double_log_worked_case():
    case = CASES["double_log"]
    fluids = dict(temperature_f=212, crude_viscosity_cp=case["crude_cst"],
                  diluent_viscosity_cp=case["diluent_cst"], crude_density_lbm_ft3=62.42796,
                  diluent_density_lbm_ft3=62.42795, rule="refutas")
    result = diluent.diluent_for_viscosity(target_viscosity_cp=case["target_cst"], **fluids)
    assert result.diluent_mass_fraction == pytest.approx(
        case["diluent_mass_fraction"], abs=case["fraction_tolerance"])
    blend = diluent.blend_viscosity(diluent_mass_fraction=case["check_mass_fraction"], **fluids)
    assert blend.viscosity_cp == pytest.approx(case["check_cst"], abs=case["check_tolerance_cst"])


# Error limits as the guide and the docstring print them, in percent, rounded.
PRINTED = {
    "condensate": {"wallace_henry": (-16, 9), "refutas": (-20, 19), "shu": (-37, 44)},
    "n-heptane": {"wallace_henry": (0, 24), "refutas": (-10, 12), "shu": (-14, 51)},
    "n-pentane": {"wallace_henry": (-7, 68), "refutas": (-14, 32), "shu": (-55, 61)},
    "toluene": {"wallace_henry": (-10, 32), "refutas": (-9, 17), "shu": (4, 185)},
}


def test_measured_blends_give_the_printed_errors():
    found = {}
    for (_, light, _), by_rule in EVALUATION["viscosity_errors"]().items():
        for rule, values in by_rule.items():
            found.setdefault((light, rule), []).extend(100 * error for _, error in values)
    for light, rules in PRINTED.items():
        for rule, (low, high) in rules.items():
            values = found[light, rule]
            assert (round(min(values)), round(max(values))) == (low, high)


def test_the_other_thesis_for_one_bitumen_widens_wallace_henry():
    errors = []
    for blend in CASES["blends"]:
        if blend["diluent"] != "condensate":
            continue
        scale = 2.38 if blend["crude"] == "WC-B-B2" else 1
        for celsius, _, crude, crude_density, light, light_density, measured, _ in blend["rows"]:
            errors.append(viscosity(
                temperature_f=1.8 * celsius + 32, crude_viscosity_cp=scale * crude,
                diluent_viscosity_cp=light, crude_density_lbm_ft3=crude_density / 16.018463,
                diluent_density_lbm_ft3=light_density / 16.018463,
                diluent_mass_fraction=blend["mass_fraction"]).viscosity_cp / measured - 1)
    assert (round(100 * min(errors)), round(100 * max(errors))) == (-15, 28)


def test_other_measured_blends():
    second = EVALUATION["second_laboratory_errors"]()
    assert [round(100 * f(second[rule])) for rule in ("wallace_henry", "refutas")
            for f in (min, max)] == [11, 39, 7, 33]
    light = EVALUATION["light_crude_errors"]()
    assert [round(100 * light[rule]) for rule in light] == [-53, -50, -46]


def test_blend_gravity_is_not_an_average_of_api():
    # By hand: SG 1.0 and 0.7796, 100 and 50 bbl.
    result = density(crude_api=10, diluent_api=50, diluent_fraction=1 / 3)
    assert result.blend_specific_gravity == pytest.approx((2 + 141.5 / 181.5) / 3)
    assert result.blend_api == pytest.approx(21.219, abs=0.001)
    by_mass = density(crude_api=10, diluent_api=50, fraction_basis="mass",
                      diluent_fraction=result.diluent_mass_fraction)
    assert by_mass.blend_api == pytest.approx(result.blend_api)
    assert by_mass.diluent_volume_fraction == pytest.approx(1 / 3)


@pytest.mark.parametrize("method", ["ideal", "api_12_3"])
def test_ends_return_the_components(method):
    assert density(diluent_fraction=0, volume_method=method).blend_api == pytest.approx(14)
    assert density(diluent_fraction=1, volume_method=method).blend_api == pytest.approx(60)
    assert gravity_dose(target_api=14, volume_method=method).diluent_per_crude == 0


def test_viscosity_ends_and_inverse():
    for rule in ("wallace_henry", "refutas", "shu"):
        assert viscosity(rule=rule, diluent_mass_fraction=0).viscosity_cp == pytest.approx(871)
        assert viscosity(rule=rule, diluent_mass_fraction=1).viscosity_cp == pytest.approx(0.28)
        fraction = dose(rule=rule).diluent_mass_fraction
        assert viscosity(rule=rule, diluent_mass_fraction=fraction).viscosity_cp \
            == pytest.approx(250)
    assert dose(target_viscosity_cp=871).diluent_mass_fraction == 0


def test_the_other_rules_and_the_evaluated_range_are_reported():
    result = viscosity()
    assert [item.rule for item in result.by_rule] == ["wallace_henry", "refutas", "shu"]
    assert result.viscosity_cp == result.by_rule[0].viscosity_cp
    assert result.outside_evaluated == ()
    hot = viscosity(temperature_f=302, diluent_viscosity_cp=0.12, diluent_density_lbm_ft3=35.72)
    assert hot.by_rule[1].viscosity_cp is None and "0.3" in hot.by_rule[1].reason
    assert viscosity(diluent_viscosity_cp=16, diluent_mass_fraction=0.6,
                     temperature_f=60).outside_evaluated == (
        "temperature_f", "diluent_kinematic_viscosity_cst", "diluent_mass_fraction")


def test_net_crude_by_hand_on_both_bases():
    blend = net()
    assert (blend.net_crude_stb, blend.water_sediment_stb) == pytest.approx((350, 300))
    assert blend.crude_share_of_gross == pytest.approx(0.35)
    assert blend.diluent_volume_fraction == pytest.approx(0.5)
    crude = net(water_sediment_basis="crude", interval_days=2)
    assert (crude.net_crude_stb, crude.water_sediment_stb) == pytest.approx((455, 195))
    assert crude.net_crude_stb_d == pytest.approx(227.5)


def test_net_crude_error_by_hand_and_by_sampling():
    result = net()
    assert [part.error_stb_d for part in result.error_parts] == pytest.approx([14, 20, 7])
    assert result.error_stb_d == pytest.approx((14**2 + 20**2 + 7**2) ** 0.5)
    for basis in ("blend", "crude"):
        for _, gross, water, light in EVALUATION["NET_CASES"]:
            result = net(gross_liquid_stb=gross, water_sediment_fraction=water,
                         diluent_stb=light, water_sediment_basis=basis)
            _, deviation = EVALUATION["monte_carlo"](gross, water, light, basis, samples=20_000)
            assert result.error_stb_d == pytest.approx(deviation, rel=0.03)


@pytest.mark.parametrize("basis", ["blend", "crude"])
def test_errors_with_shrinkage_follow_finite_differences(basis):
    base = dict(water_sediment_basis=basis, volume_method="api_12_3")
    parts = {part.field: part.error_stb_d for part in net(**base).error_parts}
    for field, value in (("gross_liquid_stb", 1000), ("water_sediment_fraction", 0.3),
                         ("diluent_stb", 350)):
        step = value * 1e-5
        slope = (net(**base, **{field: value + step}).net_crude_stb
                 - net(**base, **{field: value - step}).net_crude_stb) / (2 * step)
        declared = 0.02 if field == "water_sediment_fraction" else 0.02 * value
        assert parts[field] == pytest.approx(abs(slope) * declared, rel=1e-6)


def test_a_net_crude_lost_in_its_error_says_so():
    assert net().diagnostics == ()
    assert net(diluent_stb=670).diagnostics == ("not_distinguishable_from_zero",)


def test_no_diluent_is_a_plain_water_balance():
    for basis in ("blend", "crude"):
        result = net(diluent_stb=0, volume_method="api_12_3", water_sediment_basis=basis)
        assert result.net_crude_stb == pytest.approx(700)
        assert result.shrinkage_stb == pytest.approx(0, abs=1e-9)
    assert net(diluent_stb=0, water_sediment_fraction=1).net_crude_stb == 0


@pytest.mark.parametrize("diluent_stb, words", [(705, "could explain"),
                                                (900, "do not explain")])
def test_negative_net_crude_is_refused_with_the_inconsistency(diluent_stb, words):
    with pytest.raises(WellkitError) as caught:
        net(diluent_stb=diluent_stb)
    error = caught.value
    assert (error.code, error.field) == ("negative_net_crude", "diluent_stb")
    assert error.context["value"] == pytest.approx(700 - diluent_stb)
    assert words in str(error) and "same interval" in str(error)


@pytest.mark.parametrize("call, changes, code, field", [
    (net, {"diluent_stb": None}, "missing_diluent", "diluent_stb"),
    (net, {"diluent_stb": -1}, "invalid_volume", "diluent_stb"),
    (net, {"gross_liquid_stb": 0}, "invalid_volume", "gross_liquid_stb"),
    (net, {"gross_liquid_stb": None}, "invalid_volume", "gross_liquid_stb"),
    (net, {"water_sediment_fraction": 30}, "invalid_fraction", "water_sediment_fraction"),
    (net, {"water_sediment_fraction": 1, "water_sediment_basis": "crude"}, "invalid_fraction",
     "water_sediment_fraction"),
    (net, {"water_sediment_basis": "oil"}, "unknown_water_basis", "water_sediment_basis"),
    (net, {"interval_days": 0}, "invalid_interval", "interval_days"),
    (net, {"diluent_relative_error": -0.1}, "invalid_error", "diluent_relative_error"),
    (net, {"crude_api": 9, "volume_method": "api_12_3"}, "outside_shrinkage_data", "crude_api"),
    (density, {"crude_api": 9, "volume_method": "api_12_3"}, "outside_shrinkage_data",
     "crude_api"),
    (density, {"diluent_api": 25, "volume_method": "api_12_3"}, "outside_shrinkage_data",
     "diluent_api"),
    (density, {"diluent_api": 14}, "diluent_not_lighter", "diluent_api"),
    (density, {"diluent_fraction": 30}, "invalid_fraction", "diluent_fraction"),
    (density, {"fraction_basis": "molar"}, "unknown_fraction_basis", "fraction_basis"),
    (density, {"volume_method": None}, "unknown_volume_method", "volume_method"),
    (density, {"crude_api": float("nan")}, "invalid_gravity", "crude_api"),
    (gravity_dose, {"target_api": 60}, "target_unreachable", "target_api"),
    (gravity_dose, {"target_api": 13}, "target_unreachable", "target_api"),
    (viscosity, {"rule": "cragoe"}, "unknown_rule", "rule"),
    (viscosity, {"diluent_viscosity_cp": 900}, "diluent_not_lighter", "diluent_viscosity_cp"),
    (viscosity, {"crude_density_lbm_ft3": 975}, "invalid_density", "crude_density_lbm_ft3"),
    (viscosity, {"diluent_density_lbm_ft3": 61}, "diluent_not_lighter",
     "diluent_density_lbm_ft3"),
    (viscosity, {"crude_viscosity_cp": 0}, "invalid_viscosity", "crude_viscosity_cp"),
    (viscosity, {"diluent_viscosity_cp": 1e-320}, "invalid_viscosity", "diluent_viscosity_cp"),
    (viscosity, {"temperature_f": None}, "invalid_temperature", "temperature_f"),
    (dose, {"target_viscosity_cp": 900}, "target_unreachable", "target_viscosity_cp"),
    (dose, {"target_viscosity_cp": 0.28}, "target_unreachable", "target_viscosity_cp"),
])
def test_rejections(call, changes, code, field):
    with pytest.raises(WellkitError) as caught:
        call(**changes)
    assert (caught.value.code, caught.value.field) == (code, field)


# Crude 1 g/cm3 and diluent 0.8, so that the crude has fewer cSt per cP. For Shu the crude needs
# mu_d exp(17.04 * 0.2^0.5237 * 0.8^1.6316) = mu_d exp(5.09684) cP, from the printed equation.
ONE_G_CM3 = 1000 / 16.018463
SHU_LIMIT = 163.504


@pytest.mark.parametrize("call", [viscosity, dose])
@pytest.mark.parametrize("rule, crude, light, field, value, unit, limit", [
    ("refutas", 871, 0.2, "diluent_viscosity_cp", 0.25, "cSt", 0.3),
    ("refutas", 871, 0.08, "diluent_viscosity_cp", 0.1, "cSt", 0.3),
    ("refutas", 0.29, 0.28, "crude_viscosity_cp", 0.29, "cSt", 0.3),
    ("refutas", 0.25, 0.248, "crude_viscosity_cp", 0.25, "cSt", 0.3),
    ("refutas", 10, 9, "crude_viscosity_cp", 10, "cSt", 11.25),
    ("wallace_henry", 871, 0.008, "diluent_viscosity_cp", 0.01, "cSt", 0.01),
    ("wallace_henry", 0.01, 0.009, "crude_viscosity_cp", 0.01, "cSt", 0.01),
    ("wallace_henry", 10, 9, "crude_viscosity_cp", 10, "cSt", 11.25),
    ("shu", 163, 1, "crude_viscosity_cp", 163, "cP", SHU_LIMIT),
    ("shu", 871, 6, "crude_viscosity_cp", 871, "cP", 6 * SHU_LIMIT),
    ("shu", 1.0000000000000002, 1, "crude_viscosity_cp", 1, "cP", SHU_LIMIT),
])
def test_each_rule_is_guarded_on_both_fluids(call, rule, crude, light, field, value, unit,
                                             limit):
    with pytest.raises(WellkitError) as caught:
        call(rule=rule, crude_viscosity_cp=crude, diluent_viscosity_cp=light,
             crude_density_lbm_ft3=ONE_G_CM3, diluent_density_lbm_ft3=0.8 * ONE_G_CM3)
    error = caught.value
    assert (error.code, error.field) == ("rule_not_applicable", field)
    assert error.context["unit"] == unit
    assert (error.context["value"], error.context["limit"]) == pytest.approx(
        (value, limit), rel=1e-4)


@pytest.mark.parametrize("rule, crude, light", [
    ("refutas", 871, 0.241), ("refutas", 0.31, 0.241), ("wallace_henry", 871, 0.0081),
    ("wallace_henry", 0.0102, 0.0081), ("shu", 164, 1), ("shu", 871, 5.3),
])
def test_each_rule_answers_just_inside_its_limits(rule, crude, light):
    fluid = dict(rule=rule, crude_viscosity_cp=crude, diluent_viscosity_cp=light,
                 crude_density_lbm_ft3=ONE_G_CM3, diluent_density_lbm_ft3=0.8 * ONE_G_CM3)
    middle = viscosity(**fluid, diluent_mass_fraction=0.5).viscosity_cp
    assert light < middle < crude
    assert dose(**fluid, target_viscosity_cp=middle).diluent_mass_fraction \
        == pytest.approx(0.5, abs=1e-6)


def test_a_rule_without_a_value_does_not_stop_the_others():
    result = viscosity(crude_viscosity_cp=100, diluent_viscosity_cp=1,
                       crude_density_lbm_ft3=ONE_G_CM3, diluent_density_lbm_ft3=0.8 * ONE_G_CM3)
    assert [item.reason is None for item in result.by_rule] == [True, True, False]
    assert result.by_rule[2].viscosity_cp is None and "crude" in result.by_rule[2].reason


def test_gravities_are_asked_for_only_when_they_are_used():
    unknown = dict(crude_api=None, diluent_api=None)
    assert net(**unknown).net_crude_stb == pytest.approx(350)
    assert net(**unknown, diluent_stb=0, volume_method="api_12_3").net_crude_stb \
        == pytest.approx(700)
    for field in unknown:
        with pytest.raises(WellkitError) as caught:
            net(volume_method="api_12_3", **{field: None})
        assert (caught.value.code, caught.value.field) == ("missing_gravity", field)


def test_extra_heavy_crude_is_answered_with_ideal_volumes():
    assert net(crude_api=8.5).net_crude_stb == pytest.approx(350)


def test_blend_viscosity_goes_into_heavy_oil():
    # Heavy oil WC-HO-S1 and condensate at 75 C, 2.5 MPa (Motahhari, Tables E.4 and E.6).
    blend = density(crude_api=10.4, diluent_api=69.8, diluent_fraction=0.08)
    dead = viscosity(temperature_f=167, crude_viscosity_cp=197, diluent_viscosity_cp=0.22,
                     crude_density_lbm_ft3=59.84, diluent_density_lbm_ft3=40.53,
                     diluent_mass_fraction=blend.diluent_mass_fraction).viscosity_cp
    fluid = fluids.BlackOil(temperature_f=167, stock_tank_api=blend.blend_api,
                            gas_specific_gravity=0.8, solution_gor_at_bubblepoint_scf_stb=80)
    state = fluids.heavy_oil(fluid, pressure_psia=500, dead_oil_viscosity_cp=dead,
                             correlation_set="de_ghetto_1995_heavy")
    assert state.dead_oil_viscosity_cp == dead
    assert 0 < state.bubblepoint_viscosity_cp < state.viscosity_cp < dead
