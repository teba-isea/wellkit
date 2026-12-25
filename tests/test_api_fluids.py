"""Public fluids API: fixture oracles through `wellkit.fluids` and typed rejections."""
from dataclasses import FrozenInstanceError, asdict
from fractions import Fraction
import json
import math
from pathlib import Path
import unittest
import warnings

from wellkit import WellkitError, fluids

CASES = Path(__file__).resolve().parents[1] / "specs/cases"


def load(name):
    return json.loads((CASES / f"{name}.json").read_text())


RENAMED = {"gas_specific_gravity_air": "gas_specific_gravity", "bg_rb_scf": "formation_volume_factor_rb_scf",
           "bg_rcf_scf": "formation_volume_factor_rcf_scf", "bw_rb_stb": "formation_volume_factor_rb_stb",
           "rsw_scf_stb": "solution_gwr_scf_stb", "cg_per_psi": "compressibility_per_psi",
           "cg_per_kpa": "compressibility_per_kpa", "bg_m3_m3": "formation_volume_factor_m3_m3",
           "bw_model": "formation_volume_factor_model", "bubble_point_psia": "bubblepoint_pressure_psia",
           "reference_pressure_kpa": "standard_pressure_kpa",
           "reference_temperature_k": "standard_temperature_k",
           "reference_z_factor": "standard_z_factor",
           "pseudocritical_temperature_rankine": "pseudocritical_temperature_r",
           "negative_log_bo_derivative_per_psi": "negative_log_formation_volume_factor_derivative_per_psi"}
RANKINE = {"temperature_rankine": "temperature_f",
           "standard_temperature_rankine": "standard_temperature_f"}


def public(mapping):
    """Spell a kernel fixture with the public names; degR fixtures become degF."""
    result = {}
    for key, value in mapping.items():
        if key in RANKINE:
            result[RANKINE[key]] = float(Fraction(str(value)) - Fraction("459.67"))
        else:
            result[RENAMED.get(key, key)] = value
    return result


def black_oil(fluid):
    return fluids.BlackOil(**{key: fluid[key] for key in (
        "temperature_f", "stock_tank_api", "gas_specific_gravity",
        "solution_gor_at_bubblepoint_scf_stb")})


def free_gas(bg_rb_scf, pressure_psia, temperature_f):
    return fluids.FreeGasVolumeFactor(
        formation_volume_factor_rb_scf=bg_rb_scf, pressure_psia=pressure_psia, temperature_f=temperature_f,
        standard_pressure_psia=14.65, standard_temperature_f=60.0)


OIL = fluids.BlackOil(temperature_f=150, stock_tank_api=35, gas_specific_gravity=.75,
                      solution_gor_at_bubblepoint_scf_stb=600)


class FluidsApiTest(unittest.TestCase):
    def close(self, actual, expected, rel=1e-11):
        self.assertTrue(math.isclose(actual, float(expected), rel_tol=rel), (actual, expected))

    def rejects(self, call, code=None):
        with self.assertRaises(WellkitError) as caught:
            call()
        self.assertRegex(caught.exception.code, r"^[a-z][a-z0-9_]*$")
        self.assertTrue(caught.exception.field)
        self.assertIn("Expected ", str(caught.exception))
        if code is not None:
            self.assertEqual(caught.exception.code, code)

    def test_invalid_first_arguments_raise_wellkit_error(self):
        wrong_record = fluids.DiluteLimit()
        calls = (
            (fluids.oil_bubblepoint, (), {}),
            (fluids.binary_gas_viscosity, (), dict(interaction_viscosity_pa_s=1e-5,
                cross_section_ratio=1, temperature_k=300, model=fluids.DiluteLimit())),
            (fluids.gas_from_composition, (), dict(interactions=(), molar_masses=(),
                pressure_kpa=100, temperature_k=300, standard_pressure_kpa=100,
                standard_temperature_k=300)),
        )
        for operation, args, kwargs in calls:
            for value in (None, wrong_record, 17, [None], [wrong_record]):
                with self.subTest(operation=operation.__name__, value=value):
                    with self.assertRaises(WellkitError):
                        operation(value, *args, **kwargs)

    def test_public_names_resolve(self):
        for name in fluids.__all__:
            self.assertTrue(hasattr(fluids, name), name)

    def test_oil_matches_checked_state_fixture_and_reports_phase(self):
        for case in load("pvt-oil-checked-state")["cases"]:
            with self.subTest(case=case["id"]):
                record = case["gas_volume_factor"]
                bg = None if record is None else free_gas(
                    record["value"], record["pressure_psia"], record["temperature_f"])
                state = fluids.oil(black_oil(case["fluid"]), pressure_psia=case["pressure_psia"],
                                   gas_volume_factor=bg)
                self.assertEqual(state.phase, case["phase"])
                self.assertEqual(state.gas_volume_factor, bg)
                for field, expected in public(case["expected"]).items():
                    field = "viscosity_cp" if field == "live_oil_viscosity_cp" else field
                    self.close(getattr(state, field), expected, 3e-12)
        state = fluids.oil(OIL, pressure_psia=4000)
        self.assertEqual(state.contract, "pvt-oil-checked-state/v2")
        self.assertEqual((state.standard_pressure_psia, state.standard_temperature_f), (14.65, 60.0))
        json.dumps(asdict(state))
        with self.assertRaises(FrozenInstanceError):
            state.phase = "bubblepoint"

    def test_oil_rejections(self):
        self.assertIsNone(fluids.oil(OIL, pressure_psia=1000).compressibility_per_psi)
        self.rejects(lambda: fluids.oil(OIL, pressure_psia=4000,
                                        gas_volume_factor=free_gas(.003, 4000, 150)),
                     "unused_gas_volume_factor")
        self.rejects(lambda: fluids.oil(OIL, pressure_psia=1000,
                                        gas_volume_factor=free_gas(.003, 1001, 150)),
                     "gas_state_mismatch")
        self.rejects(lambda: fluids.oil(OIL, pressure_psia=7001), "invalid_domain")
        self.rejects(lambda: fluids.oil({"temperature_f": 150}, pressure_psia=4000), "invalid_fluid")
        self.rejects(lambda: fluids.oil(OIL, pressure_psia="4000"), "invalid_number")

    def test_oil_bubblepoint_and_equilibrium_match_fixture(self):
        for case in load("pvt-oil-equilibrium")["cases"]:
            if "values" not in case["expected"]:
                continue
            with self.subTest(case=case["id"]):
                args = case["input"]
                oil = black_oil(args["fluid"])
                if case["operation"] == "bubblepoint":
                    actual = {"bubblepoint_pressure_psia": fluids.oil_bubblepoint(oil)}
                else:
                    actual = asdict(fluids.oil(
                        oil, pressure_psia=args["pressure_psia"],
                        above_bubblepoint_compressibility_per_psi=args["above_pb_compressibility_per_psi"]))
                    self.assertEqual(actual["phase"], args["phase"])
                for field, expected in case["expected"]["values"].items():
                    self.close(actual[field], expected, 2e-12)

    def test_oil_above_standing_data_rejections(self):
        hot = fluids.BlackOil(temperature_f=300, stock_tank_api=35, gas_specific_gravity=.75,
                              solution_gor_at_bubblepoint_scf_stb=600)
        self.rejects(lambda: fluids.oil(hot, pressure_psia=1000,
                                                    above_bubblepoint_compressibility_per_psi=1e-5),
                     "unused_compressibility")
        self.rejects(lambda: fluids.oil(hot, pressure_psia=7001), "invalid_domain")
        self.rejects(lambda: fluids.oil_bubblepoint(fluids.BlackOil(
            temperature_f=150, stock_tank_api=57.5, gas_specific_gravity=.75,
            solution_gor_at_bubblepoint_scf_stb=600)), "invalid_domain")

    def test_water_matches_effective_state_fixture(self):
        for case in load("pvt-water-effective-state")["cases"]:
            args = case["inputs"]
            with self.subTest(args=args):
                bg = None if case["bg_rb_scf"] is None else free_gas(
                    case["bg_rb_scf"], args["pressure_psia"], args["temperature_f"])
                state = fluids.water(**public(args), gas_volume_factor=bg)
                for field, expected in public(case["expected"]).items():
                    holder = state if hasattr(state, field) else state.equilibrium
                    self.close(getattr(holder, field), expected, 2e-12)
                self.assertEqual(state.viscosity_basis, "methane_free_nacl_surrogate")

    def test_water_rejections(self):
        args = dict(temperature_f=220, pressure_psia=2000, salinity_weight_percent=10,
                    bubblepoint_pressure_psia=3000)
        self.rejects(lambda: fluids.water(**args), "missing_gas_volume_factor")
        self.rejects(lambda: fluids.water(**args, gas_volume_factor=free_gas(.0012, 2000, 221)),
                     "gas_state_mismatch")
        self.rejects(lambda: fluids.water(**dict(args, temperature_f=150),
                                          gas_volume_factor=free_gas(.0012, 2000, 150)),
                     "invalid_domain")

    def test_water_correlations_match_fixture(self):
        data = load("pvt-water")
        for case in data["volumetrics"]["cases"]:
            with self.subTest(case=case["id"]):
                inputs = {k: v for k, v in case["inputs"].items() if k != "gas_saturated"}
                result = fluids.water_saturated_volumetrics_mccain(**inputs)
                for field in ("formation_volume_factor_rb_stb", "density_lbm_ft3", "stock_tank_density_lbm_ft3"):
                    self.close(getattr(result, field), public(case)[field], 1e-12)
        for case in data["solution_gas"]["cases"]:
            with self.subTest(case=case["id"]):
                self.close(fluids.water_solution_gas_mccain(**public(case["inputs"])),
                           case["expected_scf_stb"], 1e-12)
        for case in load("pvt-water-state")["cases"]:
            inputs = {k: case[k] for k in ("temperature_c", "pressure_mpa", "nacl_molality")}
            self.close(fluids.water_viscosity_kestin(**inputs), case["viscosity_cp"], 1e-12)

    def test_water_correlation_rejections(self):
        self.rejects(lambda: fluids.water_saturated_volumetrics_mccain(
            temperature_f=270, pressure_psia=2000, salinity_weight_percent=5), "invalid_domain")
        self.rejects(lambda: fluids.water_solution_gas_mccain(
            temperature_f=150, pressure_psia=2000, salinity_weight_percent=31,
            bubblepoint_pressure_psia=2000), "invalid_domain")
        self.rejects(lambda: fluids.water_viscosity_kestin(
            temperature_c=100, pressure_mpa=.05, nacl_molality=1), "invalid_domain")

    def test_gas_from_gravity_matches_fixture(self):
        data = load("pvt-gas-state")
        for case in data["cases"]:
            with self.subTest(case=case["id"]):
                inputs = {k: v for k, v in case["inputs"].items() if k != "dry_sweet_hydrocarbon_gas"}
                state = fluids.gas_from_gravity(**public(inputs))
                for field, expected in public(case["expected"]).items():
                    if field == "density_g_cm3":  # the public state reports field units only
                        self.close(state.density_lbm_ft3 * .45359237 / .3048 ** 3 / 1000, expected,
                                   data["relative_tolerance"])
                    elif field == "dz_dp_per_psi":
                        self.assertLessEqual(abs(state.dz_dp_per_psi - float(expected)),
                                             data["derivative_absolute_tolerance_per_psi"])
                    else:
                        self.close(getattr(state, field), expected, data["relative_tolerance"])

    def test_gas_from_gravity_rejects_gravity_below_sutton_range(self):
        inputs = {k: v for k, v in load("pvt-gas-state")["cases"][0]["inputs"].items()
                  if k != "dry_sweet_hydrocarbon_gas"}
        self.rejects(lambda: fluids.gas_from_gravity(**dict(public(inputs), gas_specific_gravity=.55)),
                     "invalid_domain")

    def test_gas_correlations_match_fixture(self):
        gravity = load("pvt-gas-gravity")
        for case in gravity["cases"]:
            with self.subTest(case=case["id"]):
                result = fluids.gas_pseudocritical_mccain(
                    gas_specific_gravity=case["inputs"]["gas_specific_gravity_air"])
                self.close(result.pseudocritical_pressure_psia, case["expected"]["pressure_psia"], 1e-12)
                self.close(result.pseudocritical_temperature_r, case["expected"]["temperature_rankine"], 1e-12)
        for case in gravity["bg_from_z"]["cases"]:
            with self.subTest(case=case["id"]):
                inputs = {k: v for k, v in case["inputs"].items() if k != "dry_hydrocarbon_gas"}
                result = fluids.gas_volume_factor_from_z(**public(inputs))
                self.close(result.formation_volume_factor_rcf_scf, case["expected_bg_rcf_scf"], 1e-12)
                self.close(result.formation_volume_factor_rb_scf, case["expected_bg_rb_scf"], 1e-12)
        explicit = load("pvt-gas-explicit-z")
        for case in explicit["cases"]:
            with self.subTest(case=case["id"]):
                inputs = {k: v for k, v in case["inputs"].items() if k != "dry_hydrocarbon_gas"}
                self.close(fluids.gas_z_kareem(**inputs), case["expected_z"],
                           explicit["relative_tolerance"])

    def test_gas_correlation_rejections(self):
        self.rejects(lambda: fluids.gas_pseudocritical_mccain(gas_specific_gravity=1.7),
                     "invalid_domain")
        self.rejects(lambda: fluids.gas_z_kareem(pressure_reduced=16, temperature_reduced=1.5),
                     "invalid_domain")
        self.rejects(lambda: fluids.gas_volume_factor_from_z(
            pressure_psia=2400, temperature_f=140, z_factor=0, standard_z_factor=1), "invalid_domain")

    def test_published_gas_volume_factor(self):
        # McCain (1991), SPE 18571, p. 268, eq. 32: at 14.65 psia and 60 degF,
        # Bg = 0.0282 z T/p rcf/scf = 0.00502 z T/p RB/scf (T in degR).
        state = fluids.gas_volume_factor_from_z(
            pressure_psia=2000, temperature_f=200, z_factor=.9, standard_z_factor=1)
        self.assertEqual((state.standard_pressure_psia, state.standard_temperature_f), (14.65, 60.0))
        coefficient = 2000 / (.9 * (200 + 459.67))
        self.assertAlmostEqual(state.formation_volume_factor_rcf_scf * coefficient, .0282, delta=5e-5)
        self.assertAlmostEqual(state.formation_volume_factor_rb_scf * coefficient, .00502, delta=5e-6)
        # Blasingame (1988) notes, p. A-63: z = 0.9038, 2000 psia, 660 degR (200.33 degF)
        # give 8.435e-3 rcf/scf with the printed constant 0.02828. The page states no
        # base; 14.696 psia and 60 degF is the one assumed here to match that constant.
        # Tolerance: half a digit of the result plus half a digit of the constant.
        state = fluids.gas_volume_factor_from_z(
            pressure_psia=2000, temperature_f=200.33, z_factor=.9038,
            standard_pressure_psia=14.696, standard_z_factor=1)
        self.assertAlmostEqual(state.formation_volume_factor_rcf_scf, 8.435e-3, delta=2e-6)

    def test_hand_worked_gas_volume_factor_and_free_gas_path(self):
        # T = 140 + 459.67 = 599.67 degR, Tsc = 60 + 459.67 = 519.67 degR.
        # Bg = .8 * 599.67 * 14.65 / (1 * 519.67 * 2000) = 7028.1324 / 1039340 rcf/scf;
        # one barrel is 539/96 ft3.
        state = fluids.gas_volume_factor_from_z(
            pressure_psia=2000, temperature_f=140, z_factor=.8, standard_z_factor=1)
        self.close(state.formation_volume_factor_rcf_scf, 7028.1324 / 1039340)
        self.close(state.formation_volume_factor_rb_scf, 7028.1324 / 1039340 * 96 / 539)
        oil = fluids.oil(OIL, pressure_psia=1000, gas_volume_factor=fluids.gas_volume_factor_from_z(
            pressure_psia=1000, temperature_f=150, z_factor=.87, standard_z_factor=1))
        self.assertEqual(oil.gas_volume_factor.pressure_psia, 1000.0)
        gas = fluids.gas_from_gravity(gas_specific_gravity=.75, pressure_psia=1000,
                                      temperature_f=150, standard_z_factor=1)
        oil = fluids.oil(OIL, pressure_psia=1000, gas_volume_factor=gas)
        self.assertEqual(oil.gas_volume_factor.formation_volume_factor_rb_scf,
                         gas.formation_volume_factor_rb_scf)
        self.rejects(lambda: fluids.oil(OIL, pressure_psia=900, gas_volume_factor=gas),
                     "gas_state_mismatch")

    def test_gas_temperature_limits_and_errors_are_in_degf(self):
        args = dict(gas_specific_gravity=.75, pressure_psia=2000, standard_z_factor=1)
        for edge in (100, 340):
            self.assertEqual(fluids.gas_from_gravity(**args, temperature_f=edge).temperature_f, edge)
        for outside in (99.9999, 340.0001):
            state = fluids.gas_from_gravity(**args, temperature_f=outside)
            self.assertIsNone(state.viscosity_cp)
            self.assertIn(f"temperature_f = {outside} degF", state.viscosity_unavailable_reason)
        for outside in (-459.67, -500):
            with self.subTest(temperature_f=outside), self.assertRaises(WellkitError) as caught:
                fluids.gas_from_gravity(**args, temperature_f=outside)
            self.assertEqual(caught.exception.field, "temperature_f")
            self.assertNotIn("°R", str(caught.exception))
        good = dict(pressure_psia=2000, temperature_f=140, z_factor=.8, standard_z_factor=1)
        for field, value in (("temperature_f", None), ("temperature_f", True), ("temperature_f", 10**400),
                             ("standard_temperature_f", -460), ("temperature_f", float("nan"))):
            with self.subTest(field=field, value=type(value)), self.assertRaises(WellkitError) as caught:
                fluids.gas_volume_factor_from_z(**dict(good, **{field: value}))
            self.assertEqual(caught.exception.field, field)

    def test_unrepresentable_gas_volume_factor_names_the_result(self):
        for z, pressure in ((1e300, 1e-300), (1e-300, 1e300)):
            with self.subTest(z=z), self.assertRaises(WellkitError) as caught:
                fluids.gas_volume_factor_from_z(
                    pressure_psia=pressure, temperature_f=140, z_factor=z, standard_z_factor=1)
            self.assertEqual(caught.exception.code, "numeric_range")
            self.assertTrue(caught.exception.field.startswith("formation_volume_factor_"))
            self.assertNotIn("((", str(caught.exception))
            self.assertNotIn("599.67", str(caught.exception))

    def test_standard_z_factor_defaults_to_one_and_is_echoed(self):
        for function, arguments in (
                (fluids.gas_volume_factor_from_z,
                 dict(pressure_psia=2000, temperature_f=140, z_factor=.8)),
                (fluids.gas_from_gravity,
                 dict(gas_specific_gravity=.75, pressure_psia=2000, temperature_f=140))):
            with self.subTest(function=function.__name__):
                state = function(**arguments)
                self.assertEqual(state.standard_z_factor, 1.0)
                self.assertEqual(state, function(**arguments, standard_z_factor=1.0))

    def test_names_from_0_6_0_warn_and_agree(self):
        new = fluids.gas_volume_factor_from_z(
            pressure_psia=2000, temperature_f=140, z_factor=.8, standard_z_factor=1)
        with self.assertWarnsRegex(DeprecationWarning,
                                   r"use temperature_f \(degF = degR - 459.67\)"):
            old = fluids.gas_volume_factor_from_z(
                pressure_psia=2000, temperature_rankine=599.67, z_factor=.8,
                standard_pressure_psia=14.65, standard_temperature_rankine=519.67,
                standard_z_factor=1)
        self.assertEqual(old, new)
        with self.assertWarnsRegex(DeprecationWarning, "use formation_volume_factor_rb_scf"):
            self.assertEqual(old.bg_rb_scf, new.formation_volume_factor_rb_scf)
        with self.assertWarnsRegex(DeprecationWarning, "use temperature_f"):
            self.assertEqual(fluids.gas_from_gravity(
                gas_specific_gravity=.75, pressure_psia=2000, temperature_f=150,
                standard_z_factor=1).temperature_rankine, 609.67)
        critical = fluids.gas_pseudocritical_mccain(gas_specific_gravity=.65)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            self.assertEqual(critical.temperature_rankine, critical.pseudocritical_temperature_r)
        self.assertTrue(str(caught[0].message).endswith("use pseudocritical_temperature_r"))
        with self.assertWarnsRegex(DeprecationWarning, "use density_lbm_ft3 .lbm/ft3 = 62.42796"):
            fluids.gas_from_gravity(gas_specific_gravity=.75, pressure_psia=2000, temperature_f=150,
                                    standard_z_factor=1).density_g_cm3
        with self.assertWarnsRegex(DeprecationWarning, "use formation_volume_factor_rb_scf"):
            bg = fluids.FreeGasVolumeFactor(bg_rb_scf=.001, pressure_psia=2000, temperature_f=140)
        self.assertEqual(bg.formation_volume_factor_rb_scf, .001)
        with self.assertRaises(TypeError), warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            fluids.gas_volume_factor_from_z(pressure_psia=2000, temperature_f=140,
                                            temperature_rankine=599.67, z_factor=.8,
                                            standard_z_factor=1)

    def test_old_rankine_names_convert_every_accepted_number_type(self):
        class Float(float):
            def __repr__(self):  # as numpy.float64 does
                return f"Float({float(self)})"

        class Int(int):
            pass

        def outcome(call, **arguments):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)
                try:
                    return call(**arguments)
                except WellkitError as error:
                    return error.code, error.field

        cases = (
            (fluids.gas_volume_factor_from_z, "temperature",
             dict(pressure_psia=2000, z_factor=.8, standard_z_factor=1), 140),
            (fluids.gas_volume_factor_from_z, "standard_temperature",
             dict(pressure_psia=2000, temperature_f=140, z_factor=.8), 60),
            (fluids.gas_from_gravity, "temperature",
             dict(gas_specific_gravity=.75, pressure_psia=2000), 150),
            (fluids.gas_from_gravity, "standard_temperature",
             dict(gas_specific_gravity=.75, pressure_psia=2000, temperature_f=150), 60),
        )
        for function, stem, base, degf in cases:
            rankine = float(Fraction(degf) + Fraction("459.67"))
            expected = function(**base, **{f"{stem}_f": degf})
            for value in (rankine, Float(rankine)):
                with self.subTest(function=function.__name__, stem=stem, value=value):
                    self.assertEqual(outcome(function, **base, **{f"{stem}_rankine": value}), expected)
            self.assertEqual(outcome(function, **base, **{f"{stem}_rankine": Int(600)}),
                             outcome(function, **base, **{f"{stem}_rankine": 600}))
            for value in (True, None, "600", math.nan, math.inf, 10**400, -5, Float(-5), 0):
                with self.subTest(function=function.__name__, stem=stem, refused=type(value)):
                    old = outcome(function, **base, **{f"{stem}_rankine": value})
                    self.assertEqual(old[1], f"{stem}_f")
                    self.assertEqual(old[0], "invalid_domain" if type(value) in (int, Float)
                                     and value <= 0 else "invalid_number")

    def test_unrepresentable_gas_state_volume_factor_has_no_kernel_terms(self):
        with self.assertRaises(WellkitError) as caught:
            fluids.gas_from_gravity(gas_specific_gravity=.75, pressure_psia=1000, temperature_f=150,
                                    standard_pressure_psia=1e308, standard_z_factor=1e-10)
        self.assertEqual(caught.exception.code, "numeric_range")
        self.assertNotIn("((", str(caught.exception))

    def composition(self, case):
        return dict(components=[fluids.PRComponent(**row) for row in case["components"]],
                    interactions=[fluids.PRInteraction(**row) for row in case["interactions"]],
                    molar_masses=[fluids.ComponentMolarMass(**row) for row in case["molar_masses"]])

    def test_gas_from_composition_matches_fixture(self):
        for case in load("pvt-gas-composition-state")["cases"]:
            with self.subTest(case=case["id"]):
                data = self.composition(case)
                state = fluids.gas_from_composition(
                    data.pop("components"), **data,
                    **public({k: case[k] for k in ("pressure_kpa", "temperature_k",
                                                   "reference_pressure_kpa", "reference_temperature_k")}))
                for field, expected in public(case["expected"]).items():
                    value = (state.reservoir.molar_volume_m3_mol if field == "molar_volume_m3_mol"
                             else getattr(state, field))
                    self.close(value, expected, 1e-10)

    def test_gas_from_composition_rejects_multiple_roots(self):
        data = load("pvt-gas-composition-state")
        case = data["cases"][0]
        rejection = data["rejections"][0]
        state = {k: case[k] for k in ("pressure_kpa", "temperature_k",
                                      "reference_pressure_kpa", "reference_temperature_k")}
        components = self.composition(case)
        self.rejects(lambda: fluids.gas_from_composition(
            components.pop("components"), **components,
            **public(dict(state, **rejection["overrides"]))),
            rejection["expected_code"])

    def test_binary_gas_viscosity_models_match_fixtures(self):
        dilute = load("pvt-dilute-gas-mixture-viscosity")
        scale = dilute["viscosity_scale_pa_s"]
        for case in dilute["cases"]:
            if "expected_viscosity_rational_multiplier" in case:
                expected = float(Fraction(case["expected_viscosity_rational_multiplier"])) * scale
            elif "expected_viscosity_multiplier" in case:
                expected = case["expected_viscosity_multiplier"] * scale
            else:
                continue
            with self.subTest(case=case["name"]):
                rows = [fluids.DiluteComponent(f"C{i}", x, m, mu * scale) for i, (x, m, mu) in enumerate(zip(
                    case["fractions"], case["molar_masses_kg_per_mol"], case["pure_viscosity_multipliers"]))]
                result = fluids.binary_gas_viscosity(
                    rows, interaction_viscosity_pa_s=case["interaction_viscosity_multiplier"] * scale,
                    cross_section_ratio=case["cross_section_ratio"], temperature_k=dilute["temperature_k"],
                    model=fluids.DiluteLimit())
                self.assertIsInstance(result, fluids.DiluteViscosity)
                self.close(result.viscosity_pa_s, expected, 1e-14)
        first = load("pvt-first-density-gas-viscosity")
        rows = [fluids.DiluteComponent(**row) for row in first["components"]]
        options = first["options"]
        for case in first["cases"]:
            with self.subTest(density=case["density_mol_m3"]):
                result = fluids.binary_gas_viscosity(
                    rows, interaction_viscosity_pa_s=options["interaction_viscosity_pa_s"],
                    cross_section_ratio=options["cross_section_ratio"],
                    temperature_k=options["temperature_k"],
                    model=fluids.FirstDensity(
                        contact_diameters_m=tuple(options["contact_diameters_m"]),
                        pure_co_volumes_m3_per_mol=tuple(options["co_volumes_m3_per_mol"][:2]),
                        cross_co_volume_m3_per_mol=options["co_volumes_m3_per_mol"][2],
                        molar_density_mol_m3=case["density_mol_m3"]))
                self.assertIsInstance(result, fluids.FirstDensityViscosity)
                self.close(result.viscosity_pa_s, case["viscosity_pa_s"], 3e-14)

    def test_binary_gas_viscosity_rejections(self):
        rows = [fluids.DiluteComponent("A", .25, .02, 1e-5), fluids.DiluteComponent("B", .75, .04, 2e-5)]
        common = dict(interaction_viscosity_pa_s=1.5e-5, cross_section_ratio=1, temperature_k=350)
        self.rejects(lambda: fluids.binary_gas_viscosity(rows, **common, model="dilute"), "invalid_model")
        self.rejects(lambda: fluids.binary_gas_viscosity(rows, **common, model=fluids.FirstDensity(
            contact_diameters_m=(2e-10, 3e-10), pure_co_volumes_m3_per_mol=(4e-5, 6e-5), cross_co_volume_m3_per_mol=5e-5,
            molar_density_mol_m3=671)), "invalid_domain")
        self.rejects(lambda: fluids.binary_gas_viscosity(rows[:1], **common, model=fluids.DiluteLimit()),
                     "binary_required")


if __name__ == "__main__":
    unittest.main()
