"""Heavy oil with gas from measurements: hand calculations, published points, refusals."""
import importlib.util
import unittest
from math import exp
from pathlib import Path

from wellkit import heavy_oil
from wellkit._errors import WellkitError

ROOT = Path(__file__).resolve().parents[1]
OIL = dict(stock_tank_api=8.5, temperature_f=120, dead_oil_viscosity_cp=20000.0,
           solution_gor_scf_stb=80.0, gas_specific_gravity=0.6)


def evaluation():
    spec = importlib.util.spec_from_file_location(
        "evaluate_heavy_oil", ROOT / "evaluation/evaluate_heavy_oil.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def saturated_by_hand(dead, rs):
    a = 1 / (1 + (rs / 344.198) ** 0.855344)
    return a * dead ** (0.382323 + 0.617677 / (1 + (rs / 567.953) ** 0.819326))


class HeavyOilTests(unittest.TestCase):
    def assert_refused(self, code, field, **changes):
        with self.assertRaises(WellkitError) as caught:
            heavy_oil.state(**{**OIL, **changes})
        self.assertEqual((caught.exception.code, caught.exception.field), (code, field))

    def test_saturated_state_by_hand(self):
        state = heavy_oil.state(**OIL)
        go = 141.5 / 140.0
        bo = (1 + 5.53e-7 * 80 * 60 + 0.000181 * 80 / go + 0.000449 * 60 / go
              + 0.000206 * 80 * 0.6 / go)
        self.assertEqual(state.phase, "saturated")
        self.assertAlmostEqual(state.viscosity_cp, saturated_by_hand(20000, 80), places=8)
        self.assertAlmostEqual(state.formation_volume_factor_rb_stb, bo, places=12)
        self.assertAlmostEqual(state.density_lbm_ft3,
                               (62.368 * go + 0.01357 * 80 * 0.6) / bo, places=10)

    def test_without_gas_the_oil_keeps_its_measured_viscosity(self):
        state = heavy_oil.state(**{**OIL, "solution_gor_scf_stb": 0})
        self.assertAlmostEqual(state.viscosity_cp, 20000, places=8)

    def test_above_the_bubblepoint(self):
        state = heavy_oil.state(**OIL, pressure_psia=900, bubblepoint_pressure_psia=600,
                                compressibility_per_psi=5e-6)
        m = 2.6 * 900 ** 1.187 * exp(-11.513 - 8.98e-5 * 900)
        saturated = heavy_oil.state(**OIL)
        self.assertAlmostEqual(state.viscosity_cp, saturated_by_hand(20000, 80) * 1.5 ** m,
                               places=8)
        at_bubblepoint = heavy_oil.state(**OIL, pressure_psia=600,
                                         bubblepoint_pressure_psia=600)
        self.assertAlmostEqual(state.formation_volume_factor_rb_stb,
                               at_bubblepoint.formation_volume_factor_rb_stb * exp(-5e-6 * 300))
        self.assertAlmostEqual(state.density_lbm_ft3,
                               at_bubblepoint.density_lbm_ft3 * exp(5e-6 * 300))
        self.assertEqual(saturated.correlations[-1], "al_shammasi_1999")

    def test_below_the_bubblepoint_gas_follows_pressure(self):
        state = heavy_oil.state(**OIL, pressure_psia=300, bubblepoint_pressure_psia=600)
        self.assertEqual(state.solution_gor_scf_stb, 40)
        self.assertAlmostEqual(state.viscosity_cp, saturated_by_hand(20000, 40), places=8)
        self.assertEqual(state.solution_gor_error.median_percent, 9.6)

    def test_published_bitumen_with_methane(self):
        # Coates, Pierce and Fung (2005), Tables 5 and 6: MacKay River at 70 degC and 4000 kPa.
        state = heavy_oil.state(stock_tank_api=8.32, temperature_f=158,
                                dead_oil_viscosity_cp=1301, solution_gor_scf_stb=9.12 * 5.614583,
                                gas_specific_gravity=0.554)
        self.assertLess(abs(state.viscosity_cp / 626 - 1), 0.1)

    def test_with_pressures_the_volume_factor_is_mccain_hill(self):
        state = heavy_oil.state(**OIL, pressure_psia=600, bubblepoint_pressure_psia=600)
        oil = dict(api=8.5, t=120, gor=80, gas=0.6, p=600)
        density = evaluation().mccain_hill(oil)
        self.assertEqual(state.correlations[-1], "mccain_hill_1995")
        self.assertAlmostEqual(state.density_lbm_ft3, density, places=8)
        self.assertAlmostEqual(state.formation_volume_factor_rb_stb,
                               (62.368 * 141.5 / 140 + 0.01357 * 80 * 0.6) / density, places=10)

    def test_the_correlation_fills_only_what_was_not_measured(self):
        valko = evaluation().valko_mccain_pb
        oil = dict(stock_tank_api=9.0, temperature_f=160, dead_oil_viscosity_cp=2000.0,
                   gas_specific_gravity=0.8, solubility_correlation="valko_mccain_2003")
        pb = valko(9.0, 160, 0.8, 80)
        computed = heavy_oil.state(**oil, solution_gor_scf_stb=80)
        self.assertEqual(computed.solubility_estimated, "bubblepoint_pressure")
        self.assertAlmostEqual(computed.bubblepoint_pressure_psia, pb, places=8)
        self.assertEqual(computed.bubblepoint_pressure_range_psia,
                         (computed.bubblepoint_pressure_psia * 1.0,
                          computed.bubblepoint_pressure_psia * 1.45))
        gas = heavy_oil.state(**oil, bubblepoint_pressure_psia=pb)
        self.assertEqual(gas.solubility_estimated, "solution_gor")
        self.assertAlmostEqual(gas.solution_gor_scf_stb, 80, places=6)
        self.assertEqual(gas.phase, "saturated")
        low, high = gas.viscosity_range_cp
        # At 10 degAPI or less, 8 in 10 oils held less gas than computed: the range runs from
        # the estimate to thicker oil.
        self.assertTrue(gas.viscosity_cp == low < high)
        self.assertAlmostEqual(high, saturated_by_hand(2000, gas.solution_gor_range_scf_stb[0]), places=8)
        measured = heavy_oil.state(**oil, solution_gor_scf_stb=80, pressure_psia=pb,
                                   bubblepoint_pressure_psia=None)
        self.assertEqual(measured.phase, "saturated")
        for changes, field in ((dict(solution_gor_scf_stb=80, pressure_psia=pb,
                                     bubblepoint_pressure_psia=pb), "solubility_correlation"),
                               (dict(), "solubility_correlation")):
            with self.assertRaises(WellkitError) as caught:
                heavy_oil.state(**oil, **changes)
            self.assertEqual((caught.exception.code, caught.exception.field),
                             ("invalid_option", field))
        self.assertIsNone(heavy_oil.state(**OIL).solubility_estimated)

    def test_solubility_refuses_unlike_oils_and_checks_a_measured_one(self):
        oil = dict(stock_tank_api=9.0, temperature_f=130, gas_specific_gravity=0.6,
                   correlation="valko_mccain_2003")
        for field in ("temperature_f", "gas_specific_gravity"):
            changes = {} if field == "temperature_f" else {"temperature_f": 160}
            with self.assertRaises(WellkitError) as caught:
                heavy_oil.solubility(**{**oil, **changes}, solution_gor_scf_stb=80)
            self.assertEqual(caught.exception.field, field)
        check = heavy_oil.solubility(**oil, solution_gor_scf_stb=80, pressure_psia=900)
        self.assertEqual(check.estimated, "neither")
        self.assertEqual(check.outside_checked_data, ("temperature_f", "gas_specific_gravity"))
        self.assertAlmostEqual(check.correlation_difference_percent, 100 * (
            evaluation().valko_mccain_pb(9.0, 130, 0.6, 80) / 900 - 1), places=8)
        self.assertIsNone(check.bubblepoint_pressure_range_psia)

    def test_stated_solubility_errors_are_those_of_the_evaluation(self):
        tables = evaluation().solubility_tables()
        for name, stated in (("bubblepoint", heavy_oil._BUBBLEPOINT),
                             ("solution_gor", heavy_oil._GAS_CORRELATED),
                             ("bubblepoint_band", heavy_oil._BUBBLEPOINT_BAND),
                             ("solution_gor_band", heavy_oil._GAS_CORRELATED_BAND)):
            self.assertEqual(tuple(tables[name].values()), stated)
        self.assertEqual(tuple(tables["ranges"][key] for key in ("t", "gas", "rs", "pb")),
                         heavy_oil._SOLUBILITY_RANGES[1:])

    def test_the_bubblepoint_case(self):
        case = evaluation().CASES["bubblepoint_synthetic"]
        names = ("stock_tank_api", "temperature_f", "gas_specific_gravity",
                 "solution_gor_scf_stb")
        found = heavy_oil.solubility(**{name: case[name] for name in names},
                                     correlation="valko_mccain_2003")
        self.assertAlmostEqual(found.bubblepoint_pressure_psia / case["bubblepoint_pressure_psia"],
                               1, delta=case["tolerance_relative"])
        back = heavy_oil.solubility(
            **{name: case[name] for name in names[:3]}, correlation="valko_mccain_2003",
            pressure_psia=case["bubblepoint_pressure_psia"])
        self.assertAlmostEqual(back.solution_gor_scf_stb, case["solution_gor_scf_stb"], places=6)

    def test_refusals(self):
        self.assert_refused("outside_measured_error", "stock_tank_api", stock_tank_api=23)
        self.assert_refused("outside_measured_error", "temperature_f", temperature_f=50)
        self.assert_refused("outside_measured_error", "temperature_f",
                            stock_tank_api=18, temperature_f=120, dead_oil_viscosity_cp=100.0)
        self.assert_refused("outside_measured_error", "dead_oil_viscosity_cp",
                            dead_oil_viscosity_cp=2e5)
        self.assert_refused("outside_measured_error", "solution_gor_scf_stb",
                            solution_gor_scf_stb=600)
        self.assert_refused("outside_measured_error", "pressure_psia", pressure_psia=2700,
                            bubblepoint_pressure_psia=600)
        self.assert_refused("outside_measured_error", "pressure_psia", stock_tank_api=14,
                            dead_oil_viscosity_cp=500.0, pressure_psia=300,
                            bubblepoint_pressure_psia=600)
        self.assert_refused("invalid_option", "bubblepoint_pressure_psia", pressure_psia=300)
        self.assert_refused("unused_compressibility", "compressibility_per_psi",
                            compressibility_per_psi=5e-6)
        self.assert_refused("invalid_viscosity", "dead_oil_viscosity_cp", dead_oil_viscosity_cp=0)
        self.assert_refused("invalid_gas_gravity", "gas_specific_gravity",
                            gas_specific_gravity=2)

    def test_a_mistyped_compressibility_is_refused(self):
        # 5e-6 typed as 5e-4 gave Bo 0.388 and 164 lbm/ft3.
        self.assert_refused("invalid_number", "compressibility_per_psi", pressure_psia=2600,
                            bubblepoint_pressure_psia=600, compressibility_per_psi=5e-4)

    def test_more_gas_than_the_bubblepoint_can_hold_is_refused(self):
        self.assert_refused("outside_measured_error", "bubblepoint_pressure_psia",
                            solution_gor_scf_stb=400, pressure_psia=2000,
                            bubblepoint_pressure_psia=14.65)

    def test_a_compressibility_holds_through_the_bubblepoint(self):
        state = heavy_oil.state(**OIL, pressure_psia=600, bubblepoint_pressure_psia=600,
                                compressibility_per_psi=5e-6)
        self.assertEqual(state.formation_volume_factor_rb_stb, heavy_oil.state(
            **OIL, pressure_psia=600,
            bubblepoint_pressure_psia=600).formation_volume_factor_rb_stb)

    def test_stated_errors_are_those_of_the_evaluation(self):
        tables = evaluation().tables()
        self.assertEqual(tables["viscosity"], heavy_oil._VISCOSITY)
        self.assertEqual(tables["volume"], heavy_oil._VOLUME)
        self.assertEqual(tables["volume_without_pressure"], heavy_oil._VOLUME_NO_PRESSURE)
        self.assertEqual(tables["viscosity_below"], heavy_oil._VISCOSITY_BELOW)
        self.assertEqual(tables["gas_below"], heavy_oil._GAS_BELOW)

METHANE_LAW = "coates_2005_methane_bitumen"
BITUMEN = dict(stock_tank_api=8.0, temperature_f=130.0, gas_specific_gravity=0.554,
               correlation=METHANE_LAW)


class MethaneInBitumenTests(unittest.TestCase):
    def test_it_follows_the_printed_constants_and_inverts(self):
        law = evaluation().coates_fit
        found = heavy_oil.solubility(**BITUMEN, pressure_psia=600.0)
        self.assertAlmostEqual(found.solution_gor_scf_stb, law(130.0, 600.0), places=3)
        self.assertEqual(found.outside_checked_data, ())
        back = heavy_oil.solubility(**BITUMEN, solution_gor_scf_stb=found.solution_gor_scf_stb)
        self.assertAlmostEqual(back.bubblepoint_pressure_psia, 600.0, places=6)
        low, high = back.bubblepoint_pressure_range_psia
        self.assertTrue(low < 600.0 < high)

    def test_it_names_what_was_not_measured_and_refuses_outside_its_window(self):
        beyond = heavy_oil.solubility(**{**BITUMEN, "stock_tank_api": 9.0,
                                         "gas_specific_gravity": 0.60}, pressure_psia=1450.0)
        self.assertEqual(beyond.outside_checked_data,
                         ("stock_tank_api", "gas_specific_gravity", "pressure_psia",
                          "solution_gor_scf_stb"))
        for change in (dict(stock_tank_api=11.0, pressure_psia=600.0),
                       dict(temperature_f=70.0, pressure_psia=600.0),
                       dict(gas_specific_gravity=0.61, pressure_psia=600.0),
                       dict(pressure_psia=2000.0), dict(solution_gor_scf_stb=500.0)):
            with self.subTest(change), self.assertRaises(WellkitError):
                heavy_oil.solubility(**{**BITUMEN, **change})

    def test_the_stated_errors_are_those_of_the_published_measurements(self):
        tables = evaluation().methane_tables()
        self.assertEqual(tables["bubblepoint"], heavy_oil._METHANE_BUBBLEPOINT)
        self.assertEqual(tables["solution_gor"], heavy_oil._METHANE_GAS_ERROR)
        self.assertEqual(tables["bubblepoint_band"], heavy_oil._METHANE_BUBBLEPOINT_BAND)
        self.assertEqual(tables["solution_gor_band"], heavy_oil._METHANE_GAS_BAND)
        for name, limits in (("p", heavy_oil._METHANE_MEASURED_PSIA),
                             ("rs", heavy_oil._METHANE_MEASURED_GOR)):
            low, high = tables["ranges"][name]
            self.assertTrue(limits[0] <= low + 0.3 and high <= limits[1], (name, low, high))


class RangeAndExtrapolationTests(unittest.TestCase):
    """Defects of the independent review of 2026-12-26."""

    OIL = dict(stock_tank_api=14, temperature_f=180, dead_oil_viscosity_cp=1000,
               gas_specific_gravity=0.8, solution_gor_scf_stb=80,
               solubility_correlation="valko_mccain_2003")

    def assert_range_holds(self, result):
        low, high = result.viscosity_range_cp
        self.assertTrue(low <= result.viscosity_cp <= high, (low, result.viscosity_cp, high))

    def test_the_viscosity_range_contains_the_value(self):
        bubblepoint = heavy_oil.state(**self.OIL).bubblepoint_pressure_psia
        for factor in (0.9, 1.05, 1.1, 1.3):
            if factor < 1:
                continue
            pressure = bubblepoint * factor
            result = heavy_oil.state(**self.OIL, pressure_psia=pressure)
            self.assert_range_holds(result)
            given = {k: v for k, v in self.OIL.items() if k != "solubility_correlation"}
            at_pressure = heavy_oil.state(**given, pressure_psia=pressure,
                                          bubblepoint_pressure_psia=pressure)
            self.assertLessEqual(result.viscosity_range_cp[0], at_pressure.viscosity_cp * 1.000001)

    def test_it_does_so_where_the_gas_range_lies_below_the_estimate(self):
        result = heavy_oil.state(stock_tank_api=9, temperature_f=180, dead_oil_viscosity_cp=1000,
                                 gas_specific_gravity=0.8, pressure_psia=600,
                                 solubility_correlation="valko_mccain_2003")
        self.assert_range_holds(result)

    def test_a_computed_value_outside_the_checked_oils_is_named_and_has_no_range(self):
        for inputs, name in (
                (dict(stock_tank_api=16.5, temperature_f=147.9, gas_specific_gravity=1.491,
                      pressure_psia=4000), "solution_gor_scf_stb"),
                (dict(stock_tank_api=6, temperature_f=269.6, gas_specific_gravity=0.675,
                      pressure_psia=210), "solution_gor_scf_stb"),
                (dict(stock_tank_api=6, temperature_f=269.6, gas_specific_gravity=0.675,
                      solution_gor_scf_stb=580), "bubblepoint_pressure_psia")):
            with self.subTest(inputs):
                result = heavy_oil.solubility(**inputs, correlation="valko_mccain_2003")
                self.assertEqual(result.outside_checked_data, (name,))
                self.assertIsNone(result.solution_gor_range_scf_stb)
                self.assertIsNone(result.bubblepoint_pressure_range_psia)

    def test_the_state_names_it_too_and_gives_no_range(self):
        result = heavy_oil.state(stock_tank_api=9, temperature_f=180, dead_oil_viscosity_cp=1000,
                                 gas_specific_gravity=0.675, pressure_psia=210,
                                 solubility_correlation="valko_mccain_2003")
        self.assertEqual(result.solubility_outside_checked_data, ("solution_gor_scf_stb",))
        self.assertIsNone(result.solution_gor_range_scf_stb)
        self.assertIsNone(result.viscosity_range_cp)


if __name__ == "__main__":
    unittest.main()


def test_the_blend_then_gas_order_and_its_missing_evaluation_are_stated():
    root = Path(__file__).resolve().parents[1]
    spec = (root / "specs/heavy-oil.md").read_text()
    assert "That chain, blend rule then gas, was not evaluated" in spec
    assert "not measured on the blend-then-gas chain" in (root / "docs/python-api/heavy_oil.md").read_text()
