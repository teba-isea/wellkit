import json
import math
from pathlib import Path
import unittest

from petro_methods.pvt.water import WaterInputError, viscosity_mccain, volumetrics_mccain

FIXTURE = Path(__file__).resolve().parents[1] / 'specs/cases/pvt-water.json'


class WaterTests(unittest.TestCase):
    def setUp(self):
        self.inputs = dict(temperature_f=140, pressure_psia=3000,
                           salinity_weight_percent=5, bubble_point_psia=1000)

    def test_independent_decimal_fixture(self):
        data = json.loads(FIXTURE.read_text())
        for case in data['cases']:
            with self.subTest(case=case['id']):
                value = viscosity_mccain(**case['inputs'])
                self.assertTrue(math.isclose(value, float(case['expected_cp']),
                                            rel_tol=data['relative_tolerance']))

    def test_invalid_numbers(self):
        for field in self.inputs:
            for invalid in (True, False, None, '100', [], float('inf'),
                            float('-inf'), float('nan'), 10**400):
                with self.subTest(field=field, invalid=repr(invalid)):
                    inputs = dict(self.inputs, **{field: invalid})
                    with self.assertRaises(WaterInputError) as error:
                        viscosity_mccain(**inputs)
                    self.assertEqual(error.exception.code, 'INVALID_NUMBER')
                    self.assertEqual(error.exception.field, field)

    def test_domain_rejections(self):
        for field, invalid in (
            ('temperature_f', 99.999), ('temperature_f', 167.001),
            ('pressure_psia', 14.69), ('pressure_psia', 10000.001),
            ('salinity_weight_percent', -0.001), ('salinity_weight_percent', 26.001),
            ('bubble_point_psia', 0), ('bubble_point_psia', 10001),
        ):
            with self.subTest(field=field, value=invalid):
                with self.assertRaises(WaterInputError) as error:
                    viscosity_mccain(**dict(self.inputs, **{field: invalid}))
                self.assertEqual(error.exception.code, 'OUTSIDE_DOMAIN')
                self.assertEqual(error.exception.field, field)

    def test_phase_boundary(self):
        with self.assertRaises(WaterInputError) as error:
            viscosity_mccain(**dict(self.inputs, bubble_point_psia=3000.001))
        self.assertEqual(error.exception.code, 'BELOW_BUBBLE_POINT')
        self.assertGreater(viscosity_mccain(**dict(self.inputs, bubble_point_psia=3000)), 0)

    def test_pressure_correction_ratio(self):
        low = viscosity_mccain(**dict(self.inputs, pressure_psia=1000))
        high = viscosity_mccain(**dict(self.inputs, pressure_psia=10000))
        # Independently evaluated pressure factors at 1000 and 10000 psia.
        self.assertAlmostEqual(high / low, 1.70757 / 1.0374012, places=12)

    def test_missing_or_unknown_units_are_not_inferred(self):
        with self.assertRaises(TypeError):
            viscosity_mccain(temperature_c=60, pressure_psia=3000,
                             salinity_weight_percent=5, bubble_point_psia=1000)
        with self.assertRaises(TypeError):
            viscosity_mccain(temperature_f=140, pressure_psia=3000,
                             salinity_weight_percent=5)


class WaterVolumetricsTests(unittest.TestCase):
    def setUp(self):
        self.inputs = dict(temperature_f=150, pressure_psia=2500,
                           salinity_weight_percent=5, gas_saturated=True)

    def test_independent_decimal_fixture(self):
        data = json.loads(FIXTURE.read_text())['volumetrics']
        for case in data['cases']:
            with self.subTest(case=case['id']):
                result = volumetrics_mccain(**case['inputs'])
                for field in ('bw_rb_stb', 'density_lbm_ft3', 'stock_tank_density_lbm_ft3'):
                    self.assertTrue(math.isclose(getattr(result, field), float(case[field]),
                                                rel_tol=data['relative_tolerance']))
                self.assertEqual(result.standard_temperature_f, 60)
                self.assertEqual(result.standard_pressure_psia, 14.65)

    def test_fixture_rejections(self):
        for case in json.loads(FIXTURE.read_text())['volumetrics']['rejections']:
            with self.subTest(case=case['id']):
                with self.assertRaises(WaterInputError) as error:
                    volumetrics_mccain(**case['inputs'])
                self.assertEqual(error.exception.code, case['expected_error'])
                self.assertEqual(error.exception.field, case['expected_field'])

    def test_adjacent_float_limits(self):
        for field, lo, hi in [('temperature_f',100.,260.), ('pressure_psia',1000.,5000.),
                              ('salinity_weight_percent',0.,26.)]:
            for value in (lo, hi):
                self.assertGreater(volumetrics_mccain(**dict(self.inputs, **{field:value})).bw_rb_stb, 0)
            for value in (math.nextafter(lo, -math.inf), math.nextafter(hi, math.inf)):
                with self.subTest(field=field, value=value):
                    with self.assertRaises(WaterInputError) as error:
                        volumetrics_mccain(**dict(self.inputs, **{field:value}))
                    self.assertEqual(error.exception.code, 'OUTSIDE_DOMAIN')
                    self.assertEqual(error.exception.field, field)

    def test_invalid_numeric_inputs(self):
        for field in ('temperature_f', 'pressure_psia', 'salinity_weight_percent'):
            for value in (True, None, '100', float('nan'), float('inf'), -float('inf'), 10**400):
                with self.subTest(field=field, value=repr(value)):
                    with self.assertRaises(WaterInputError) as error:
                        volumetrics_mccain(**dict(self.inputs, **{field:value}))
                    self.assertEqual(error.exception.code, 'INVALID_NUMBER')

    def test_requires_explicit_saturated_state(self):
        for state in (False, 1, 'gas_saturated', None):
            with self.assertRaises(WaterInputError) as error:
                volumetrics_mccain(**dict(self.inputs, gas_saturated=state))
            self.assertEqual(error.exception.code, 'UNSUPPORTED_PHASE')
        with self.assertRaises(TypeError):
            volumetrics_mccain(temperature_f=150, pressure_psia=2500, salinity_weight_percent=5)

    def test_physical_relationships_within_contract(self):
        fresh = volumetrics_mccain(**dict(self.inputs, salinity_weight_percent=0))
        saline = volumetrics_mccain(**dict(self.inputs, salinity_weight_percent=26))
        compressed = volumetrics_mccain(**dict(self.inputs, pressure_psia=5000))
        self.assertEqual(fresh.bw_rb_stb, saline.bw_rb_stb)
        self.assertGreater(saline.density_lbm_ft3, fresh.density_lbm_ft3)
        self.assertLess(compressed.bw_rb_stb, fresh.bw_rb_stb)
        self.assertAlmostEqual(saline.density_lbm_ft3 * saline.bw_rb_stb,
                               saline.stock_tank_density_lbm_ft3, places=12)


if __name__ == '__main__':
    unittest.main()
