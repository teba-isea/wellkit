import json
import math
from pathlib import Path
import unittest

from wellkit.fluids import water_viscosity_mccain
from wellkit._kernels.pvt.water import (WaterInputError, _viscosity_mccain, viscosity_mccain, volumetrics_mccain,
    solution_gas_mccain, compressibility_above_bubble_point_osif,
    compressibility_below_bubble_point_mccain)

FIXTURE = Path(__file__).resolve().parents[1] / 'specs/cases/pvt-water.json'


class WaterTests(unittest.TestCase):
    def setUp(self):
        self.inputs = dict(temperature_f=140, pressure_psia=3000,
                           salinity_weight_percent=5, bubble_point_psia=1000)

    def test_independent_decimal_fixture(self):
        data = json.loads(FIXTURE.read_text())
        for case in data['cases']:
            with self.subTest(case=case['id']):
                value = water_viscosity_mccain(**case['inputs'])
                self.assertTrue(math.isclose(value, float(case['expected_cp']),
                                            rel_tol=data['relative_tolerance']))

    def test_blasingame_example_a10(self):
        # Blasingame's Texas A&M PVT notes (1988), Example A-10, pp. A-60 and A-64.
        # At 200 °F the example is outside the public API's 100–167 °F window.
        value = _viscosity_mccain(200, 2000, 20)
        self.assertAlmostEqual(value, 0.5594, places=4)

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
        self.assertAlmostEqual(high / low, 1.71297 / 1.0428012, places=12)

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


class WaterSolutionTests(unittest.TestCase):
    def setUp(self):
        self.rsw = dict(temperature_f=220, pressure_psia=3000,
                        salinity_weight_percent=10, bubble_point_psia=5000)
        self.above = dict(temperature_f=230, pressure_psia=4000,
                          salinity_mg_l=60000, bubble_point_psia=2000)
        self.below = dict(self.rsw, bw_rb_stb=1.04, bg_rb_scf=0.001,
                          liquid_compressibility_per_psi=3.5e-6)
        self.methods = ((solution_gas_mccain, self.rsw, 'solution_gas', 'expected_scf_stb'),
                        (compressibility_above_bubble_point_osif, self.above,
                         'compressibility_above', 'expected_per_psi'),
                        (compressibility_below_bubble_point_mccain, self.below,
                         'compressibility_below', 'expected_per_psi'))

    def test_independent_decimal_fixtures(self):
        data = json.loads(FIXTURE.read_text())
        for method, _, section, expected in self.methods:
            for case in data[section]['cases']:
                with self.subTest(section=section, case=case['id']):
                    self.assertTrue(math.isclose(method(**case['inputs']), float(case[expected]),
                                                rel_tol=data[section]['relative_tolerance']))

    def test_fixture_rejections(self):
        data = json.loads(FIXTURE.read_text())
        for method, _, section, _ in self.methods:
            for case in data[section]['rejections']:
                with self.subTest(section=section, case=case['id']):
                    with self.assertRaises(WaterInputError) as error:
                        method(**case['inputs'])
                    self.assertEqual(error.exception.code, case['expected_error'])
                    self.assertEqual(error.exception.field, case['expected_field'])

    def test_no_nonfinite_boolean_or_string_inputs(self):
        for method, inputs, _, _ in self.methods:
            for field in inputs:
                for value in (True, None, '100', math.inf, -math.inf, math.nan, 10**400):
                    with self.subTest(method=method.__name__, field=field, value=repr(value)):
                        with self.assertRaises(WaterInputError) as error:
                            method(**dict(inputs, **{field:value}))
                        self.assertEqual(error.exception.code, 'INVALID_NUMBER')
                        self.assertEqual(error.exception.field, field)

    def test_solution_domain_adjacent_float_limits(self):
        for field, low, high in (('temperature_f',100.,250.), ('pressure_psia',1000.,10000.),
                                ('salinity_weight_percent',0.,30.), ('bubble_point_psia',1000.,10000.)):
            for value in (low, high):
                self.assertGreater(solution_gas_mccain(**dict(self.rsw, **{field:value})), 0)
            for value in (math.nextafter(low,-math.inf), math.nextafter(high,math.inf)):
                with self.assertRaises(WaterInputError) as error:
                    solution_gas_mccain(**dict(self.rsw, **{field:value}))
                self.assertEqual(error.exception.code, 'OUTSIDE_DOMAIN')
                self.assertEqual(error.exception.field, field)

    def test_above_domain_adjacent_float_limits(self):
        for field, low, high in (('temperature_f',200.,270.), ('pressure_psia',1000.,20000.),
                                ('salinity_mg_l',0.,200000.), ('bubble_point_psia',1000.,20000.)):
            valid = dict(self.above)
            if field == 'pressure_psia':
                valid['bubble_point_psia'] = 1000
            if field == 'bubble_point_psia':
                valid['pressure_psia'] = 20000
            for value in (low, high):
                self.assertGreater(compressibility_above_bubble_point_osif(**dict(valid, **{field:value})), 0)
            for value in (math.nextafter(low,-math.inf), math.nextafter(high,math.inf)):
                with self.assertRaises(WaterInputError) as error:
                    compressibility_above_bubble_point_osif(**dict(valid, **{field:value}))
                self.assertEqual(error.exception.code, 'OUTSIDE_DOMAIN')

    def test_rsw_freezes_above_pb_and_is_continuous(self):
        at = solution_gas_mccain(**dict(self.rsw, pressure_psia=5000))
        high = solution_gas_mccain(**dict(self.rsw, pressure_psia=9000))
        near = solution_gas_mccain(**dict(self.rsw, pressure_psia=math.nextafter(5000,-math.inf)))
        self.assertEqual(at, high)
        self.assertTrue(math.isclose(at, near, rel_tol=1e-14))
        self.assertGreater(at, solution_gas_mccain(**self.rsw))
        self.assertGreater(solution_gas_mccain(**dict(self.rsw, salinity_weight_percent=0)),
                           solution_gas_mccain(**self.rsw))

    def test_below_correction_matches_rsw_numerical_derivative(self):
        h = 0.1
        slope = (solution_gas_mccain(**dict(self.rsw, pressure_psia=3000+h))
                 - solution_gas_mccain(**dict(self.rsw, pressure_psia=3000-h))) / (2*h)
        expected = 3.5e-6 + 0.001 / 1.04 * slope
        self.assertTrue(math.isclose(compressibility_below_bubble_point_mccain(**self.below),
                                    expected, rel_tol=1e-10))

    def test_phase_branches_and_external_inputs(self):
        self.assertGreater(compressibility_above_bubble_point_osif(**dict(self.above, bubble_point_psia=4000)), 0)
        with self.assertRaises(WaterInputError) as error:
            compressibility_above_bubble_point_osif(**dict(self.above, bubble_point_psia=4001))
        self.assertEqual(error.exception.code, 'BELOW_BUBBLE_POINT')
        for pb in (3000, 2000):
            with self.assertRaises(WaterInputError) as error:
                compressibility_below_bubble_point_mccain(**dict(self.below, bubble_point_psia=pb))
            self.assertEqual(error.exception.code, 'NOT_BELOW_BUBBLE_POINT')
        for field in ('bw_rb_stb', 'bg_rb_scf', 'liquid_compressibility_per_psi'):
            for value in (0, -1):
                with self.assertRaises(WaterInputError) as error:
                    compressibility_below_bubble_point_mccain(**dict(self.below, **{field:value}))
                self.assertEqual(error.exception.code, 'OUTSIDE_DOMAIN')
            inputs = dict(self.below)
            del inputs[field]
            with self.assertRaises(TypeError):
                compressibility_below_bubble_point_mccain(**inputs)

    def test_overflowing_external_ratio_is_rejected(self):
        with self.assertRaises(WaterInputError) as error:
            compressibility_below_bubble_point_mccain(**dict(self.below, bw_rb_stb=5e-324, bg_rb_scf=1e308))
        self.assertEqual(error.exception.code, 'NONFINITE_RESULT')


if __name__ == '__main__':
    unittest.main()
