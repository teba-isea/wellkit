"""Public fluids API: fixture oracles through `petro_methods.fluids` and typed rejections."""
from dataclasses import FrozenInstanceError, asdict
from fractions import Fraction
import json
import math
from pathlib import Path
import unittest

from petro_methods import PetroMethodsError, fluids

CASES = Path(__file__).resolve().parents[1] / "specs/cases"


def load(name):
    return json.loads((CASES / f"{name}.json").read_text())


def black_oil(fluid):
    return fluids.BlackOil(**{key: fluid[key] for key in (
        "temperature_f", "stock_tank_api", "gas_specific_gravity",
        "solution_gor_at_bubblepoint_scf_stb")})


def free_gas(bg_rb_scf, pressure_psia, temperature_f):
    return fluids.FreeGasVolumeFactor(
        bg_rb_scf=bg_rb_scf, pressure_psia=pressure_psia, temperature_f=temperature_f,
        standard_pressure_psia=14.65, standard_temperature_f=60.0)


OIL = fluids.BlackOil(temperature_f=150, stock_tank_api=35, gas_specific_gravity=.75,
                      solution_gor_at_bubblepoint_scf_stb=600)


class FluidsApiTest(unittest.TestCase):
    def close(self, actual, expected, rel=1e-11):
        self.assertTrue(math.isclose(actual, float(expected), rel_tol=rel), (actual, expected))

    def rejects(self, call, code=None):
        with self.assertRaises(PetroMethodsError) as caught:
            call()
        if code is not None:
            self.assertEqual(caught.exception.code, code)

    def test_invalid_first_arguments_raise_petro_methods_error(self):
        wrong_record = fluids.DiluteLimit()
        calls = (
            (fluids.oil_bubblepoint, (), {}),
            (fluids.binary_gas_viscosity, (), dict(interaction_viscosity_pa_s=1e-5,
                cross_section_ratio=1, temperature_k=300, model=fluids.DiluteLimit())),
            (fluids.gas_from_composition, (), dict(interactions=(), molar_masses=(),
                pressure_kpa=100, temperature_k=300, reference_pressure_kpa=100,
                reference_temperature_k=300)),
        )
        for operation, args, kwargs in calls:
            for value in (None, wrong_record, 17, [None], [wrong_record]):
                with self.subTest(operation=operation.__name__, value=value):
                    with self.assertRaises(PetroMethodsError):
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
                for field, expected in case["expected"].items():
                    self.close(getattr(state, field), expected, 3e-12)
        state = fluids.oil(OIL, pressure_psia=4000)
        self.assertEqual(state.contract, "pvt-oil-checked-state/v1")
        self.assertEqual((state.standard_pressure_psia, state.standard_temperature_f), (14.65, 60.0))
        json.dumps(asdict(state))
        with self.assertRaises(FrozenInstanceError):
            state.phase = "bubblepoint"

    def test_oil_rejections(self):
        self.rejects(lambda: fluids.oil(OIL, pressure_psia=1000), "MISSING_GAS_VOLUME_FACTOR")
        self.rejects(lambda: fluids.oil(OIL, pressure_psia=4000,
                                        gas_volume_factor=free_gas(.003, 4000, 150)),
                     "UNUSED_GAS_VOLUME_FACTOR")
        self.rejects(lambda: fluids.oil(OIL, pressure_psia=1000,
                                        gas_volume_factor=free_gas(.003, 1001, 150)),
                     "GAS_STATE_MISMATCH")
        self.rejects(lambda: fluids.oil(OIL, pressure_psia=5001), "OUTSIDE_DOMAIN")
        self.rejects(lambda: fluids.oil({"temperature_f": 150}, pressure_psia=4000), "INVALID_FLUID")
        self.rejects(lambda: fluids.oil(OIL, pressure_psia="4000"), "INVALID_NUMBER")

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
                    actual = asdict(fluids.oil_equilibrium(
                        oil, pressure_psia=args["pressure_psia"],
                        above_pb_compressibility_per_psi=args["above_pb_compressibility_per_psi"]))
                    self.assertEqual(actual["phase"], args["phase"])
                for field, expected in case["expected"]["values"].items():
                    self.close(actual[field], expected, 2e-12)

    def test_oil_equilibrium_rejections(self):
        hot = fluids.BlackOil(temperature_f=300, stock_tank_api=35, gas_specific_gravity=.75,
                              solution_gor_at_bubblepoint_scf_stb=600)
        self.rejects(lambda: fluids.oil_equilibrium(hot, pressure_psia=6000), "MISSING_COMPRESSIBILITY")
        self.rejects(lambda: fluids.oil_equilibrium(hot, pressure_psia=1000,
                                                    above_pb_compressibility_per_psi=1e-5),
                     "UNUSED_COMPRESSIBILITY")
        self.rejects(lambda: fluids.oil(hot, pressure_psia=6000), "OUTSIDE_DOMAIN")
        self.rejects(lambda: fluids.oil_bubblepoint(fluids.BlackOil(
            temperature_f=150, stock_tank_api=45, gas_specific_gravity=.75,
            solution_gor_at_bubblepoint_scf_stb=600)), "OUTSIDE_DOMAIN")

    def test_water_matches_effective_state_fixture(self):
        for case in load("pvt-water-effective-state")["cases"]:
            args = case["inputs"]
            with self.subTest(args=args):
                bg = None if case["bg_rb_scf"] is None else free_gas(
                    case["bg_rb_scf"], args["pressure_psia"], args["temperature_f"])
                state = fluids.water(**args, gas_volume_factor=bg)
                for field, expected in case["expected"].items():
                    holder = state if hasattr(state, field) else state.equilibrium
                    self.close(getattr(holder, field), expected, 2e-12)
                self.assertEqual(state.viscosity_basis, "methane_free_nacl_surrogate")

    def test_water_rejections(self):
        args = dict(temperature_f=220, pressure_psia=2000, salinity_weight_percent=10,
                    bubble_point_psia=3000)
        self.rejects(lambda: fluids.water(**args), "MISSING_GAS_VOLUME_FACTOR")
        self.rejects(lambda: fluids.water(**args, gas_volume_factor=free_gas(.0012, 2000, 221)),
                     "GAS_STATE_MISMATCH")
        self.rejects(lambda: fluids.water(**dict(args, temperature_f=150),
                                          gas_volume_factor=free_gas(.0012, 2000, 150)),
                     "OUTSIDE_DOMAIN")

    def test_water_correlations_match_fixture(self):
        data = load("pvt-water")
        for case in data["cases"]:
            with self.subTest(case=case["id"]):
                self.close(fluids.water_viscosity_mccain(**case["inputs"]), case["expected_cp"], 1e-12)
        for case in data["volumetrics"]["cases"]:
            with self.subTest(case=case["id"]):
                inputs = {k: v for k, v in case["inputs"].items() if k != "gas_saturated"}
                result = fluids.water_saturated_volumetrics_mccain(**inputs)
                for field in ("bw_rb_stb", "density_lbm_ft3", "stock_tank_density_lbm_ft3"):
                    self.close(getattr(result, field), case[field], 1e-12)
        for case in data["solution_gas"]["cases"]:
            with self.subTest(case=case["id"]):
                self.close(fluids.water_solution_gas_mccain(**case["inputs"]),
                           case["expected_scf_stb"], 1e-12)
        for case in load("pvt-water-state")["cases"]:
            inputs = {k: case[k] for k in ("temperature_c", "pressure_mpa", "nacl_molality")}
            self.close(fluids.water_viscosity_kestin(**inputs), case["viscosity_cp"], 1e-12)

    def test_water_correlation_rejections(self):
        self.rejects(lambda: fluids.water_viscosity_mccain(
            temperature_f=140, pressure_psia=900, salinity_weight_percent=5,
            bubble_point_psia=1000), "BELOW_BUBBLE_POINT")
        self.rejects(lambda: fluids.water_saturated_volumetrics_mccain(
            temperature_f=270, pressure_psia=2000, salinity_weight_percent=5), "OUTSIDE_DOMAIN")
        self.rejects(lambda: fluids.water_solution_gas_mccain(
            temperature_f=150, pressure_psia=2000, salinity_weight_percent=31,
            bubble_point_psia=2000), "OUTSIDE_DOMAIN")
        self.rejects(lambda: fluids.water_viscosity_kestin(
            temperature_c=100, pressure_mpa=.5, nacl_molality=1), "OUTSIDE_DOMAIN")

    def test_gas_from_gravity_matches_fixture(self):
        data = load("pvt-gas-state")
        for case in data["cases"]:
            with self.subTest(case=case["id"]):
                inputs = {k: v for k, v in case["inputs"].items() if k != "dry_sweet_hydrocarbon_gas"}
                state = fluids.gas_from_gravity(**inputs)
                for field, expected in case["expected"].items():
                    if field == "dz_dp_per_psi":
                        self.assertLessEqual(abs(state.dz_dp_per_psi - float(expected)),
                                             data["derivative_absolute_tolerance_per_psi"])
                    else:
                        self.close(getattr(state, field), expected, data["relative_tolerance"])

    def test_gas_from_gravity_rejects_molar_mass_outside_lee_window(self):
        inputs = {k: v for k, v in load("pvt-gas-state")["cases"][0]["inputs"].items()
                  if k != "dry_sweet_hydrocarbon_gas"}
        self.rejects(lambda: fluids.gas_from_gravity(**dict(inputs, gas_specific_gravity_air=.65)),
                     "OUTSIDE_DOMAIN")

    def test_gas_correlations_match_fixture(self):
        gravity = load("pvt-gas-gravity")
        for case in gravity["cases"]:
            with self.subTest(case=case["id"]):
                result = fluids.gas_pseudocritical_mccain(
                    gas_specific_gravity_air=case["inputs"]["gas_specific_gravity_air"])
                self.close(result.pressure_psia, case["expected"]["pressure_psia"], 1e-12)
                self.close(result.temperature_rankine, case["expected"]["temperature_rankine"], 1e-12)
        for case in gravity["bg_from_z"]["cases"]:
            with self.subTest(case=case["id"]):
                inputs = {k: v for k, v in case["inputs"].items() if k != "dry_hydrocarbon_gas"}
                result = fluids.gas_volume_factor_from_z(**inputs)
                self.close(result.bg_rcf_scf, case["expected_bg_rcf_scf"], 1e-12)
                self.close(result.bg_rb_scf, case["expected_bg_rb_scf"], 1e-12)
        explicit = load("pvt-gas-explicit-z")
        for case in explicit["cases"]:
            with self.subTest(case=case["id"]):
                inputs = {k: v for k, v in case["inputs"].items() if k != "dry_hydrocarbon_gas"}
                self.close(fluids.gas_z_kareem(**inputs), case["expected_z"],
                           explicit["relative_tolerance"])

    def test_gas_correlation_rejections(self):
        self.rejects(lambda: fluids.gas_pseudocritical_mccain(gas_specific_gravity_air=1.7),
                     "OUTSIDE_DOMAIN")
        self.rejects(lambda: fluids.gas_z_kareem(pressure_reduced=16, temperature_reduced=1.5),
                     "OUTSIDE_DOMAIN")
        self.rejects(lambda: fluids.gas_volume_factor_from_z(
            pressure_psia=2400, temperature_rankine=600, z_factor=0, standard_pressure_psia=14.65,
            standard_temperature_rankine=519.67, standard_z_factor=1), "OUTSIDE_DOMAIN")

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
                    **{k: case[k] for k in ("pressure_kpa", "temperature_k",
                                            "reference_pressure_kpa", "reference_temperature_k")})
                for field, expected in case["expected"].items():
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
            components.pop("components"), **components, **dict(state, **rejection["overrides"])),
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
                        co_volumes_m3_per_mol=tuple(options["co_volumes_m3_per_mol"]),
                        molar_density_mol_m3=case["density_mol_m3"]))
                self.assertIsInstance(result, fluids.FirstDensityViscosity)
                self.close(result.viscosity_pa_s, case["viscosity_pa_s"], 3e-14)

    def test_binary_gas_viscosity_rejections(self):
        rows = [fluids.DiluteComponent("A", .25, .02, 1e-5), fluids.DiluteComponent("B", .75, .04, 2e-5)]
        common = dict(interaction_viscosity_pa_s=1.5e-5, cross_section_ratio=1, temperature_k=350)
        self.rejects(lambda: fluids.binary_gas_viscosity(rows, **common, model="dilute"), "invalid_model")
        self.rejects(lambda: fluids.binary_gas_viscosity(rows, **common, model=fluids.FirstDensity(
            contact_diameters_m=(2e-10, 3e-10), co_volumes_m3_per_mol=(4e-5, 6e-5, 5e-5),
            molar_density_mol_m3=301)), "density_outside_domain")
        self.rejects(lambda: fluids.binary_gas_viscosity(rows[:1], **common, model=fluids.DiluteLimit()),
                     "binary_required")


if __name__ == "__main__":
    unittest.main()
