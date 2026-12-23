"""Public API conformance against independent synthetic constants."""
import copy
import json
import math
from pathlib import Path
import unittest

from wellkit._kernels.grid.subtract_aligned import GridError, subtract_aligned

FIXTURE = Path(__file__).resolve().parents[1] / 'specs/cases/grid-subtract-aligned.json'


def reject_constant(token):
    raise ValueError('Nonstandard JSON token: ' + token)


def load_cases():
    # parse_constant rejects nonstandard tokens, while legal 1e309 reaches the API
    # as binary64 infinity and must produce invalid_number, never None.
    return json.loads(FIXTURE.read_text(), parse_constant=reject_constant)['cases']


class GridSubtractAlignedTests(unittest.TestCase):
    def assert_code(self, code, a, b):
        with self.assertRaises(GridError) as raised:
            subtract_aligned(a, b)
        self.assertEqual(raised.exception.code, code)
        self.assertTrue(raised.exception.field)
        self.assertIn("Expected ", str(raised.exception))

    def test_fixture_through_public_api(self):
        cases = load_cases()
        self.assertEqual(len(cases), 40)  # all 37 original cases plus regressions
        self.assertEqual(len({c['id'] for c in cases}), len(cases))
        for case in cases:
            with self.subTest(case=case['id']):
                a, b = case['input']['a'], case['input']['b']
                before = copy.deepcopy((a, b))
                if 'error' in case['expected']:
                    self.assert_code(case['expected']['error'], a, b)
                else:
                    result = subtract_aligned(a, b)
                    expected = case['expected']['grid']
                    self.assertEqual(set(result), set(expected))
                    for key in expected.keys() - {'values'}:
                        self.assertEqual(result[key], expected[key])
                    self.assertEqual(len(result['values']), len(expected['values']))
                    for actual, wanted in zip(result['values'], expected['values']):
                        if wanted is None or wanted == 0:
                            self.assertEqual(actual, wanted)
                        else:
                            self.assertTrue(math.isfinite(actual))
                            self.assertLessEqual(abs(actual - wanted), 1e-12 * abs(wanted))
                self.assertEqual((a, b), before)

    def test_strict_json_distinguishes_overflow_null_and_tokens(self):
        self.assertEqual(json.loads('null', parse_constant=reject_constant), None)
        value = json.loads('1e309', parse_constant=reject_constant)
        self.assertTrue(math.isinf(value))
        for token in ('NaN', 'Infinity', '-Infinity'):
            with self.subTest(token=token), self.assertRaises(ValueError):
                json.loads(token, parse_constant=reject_constant)
        a, b = self.operands()
        for value in (value, float('nan'), -float('inf'), 10**400):
            for key in ('x', 'y', 'values'):
                bad = copy.deepcopy(b)
                bad[key][0] = value
                self.assert_code('invalid_number', a, bad)
        b['values'][0] = None
        self.assertIsNone(subtract_aligned(a, b)['values'][0])

    def operands(self):
        data = load_cases()[0]['input']
        return copy.deepcopy(data['a']), copy.deepcopy(data['b'])

    def test_validation_before_compatibility_and_a_before_b(self):
        a, b = self.operands()
        a['values'][0] = float('inf')
        b['shape'] = None
        self.assert_code('invalid_number', a, b)
        a, b = self.operands()
        a['crs'] = 'different'
        b['values'][1] = float('inf')
        self.assert_code('invalid_number', a, b)
        a, b = self.operands()
        a['values'][1] = None
        b['values'][1] = float('nan')
        self.assert_code('invalid_number', a, b)

    def test_compatibility_precedence(self):
        a, b = self.operands()
        b.update(shape=[3, 2], x=[100, 110], y=[200, 210, 220],
                 crs='different', coordinate_unit='ft', value_unit='ft')
        self.assert_code('shape_mismatch', a, b)
        a, b = self.operands()
        b.update(crs='different', coordinate_unit='ft', value_unit='ft',
                 x=[101, 111, 121], y=[201, 211])
        for field, code in (('crs', 'crs_mismatch'),
                            ('coordinate_unit', 'coordinate_unit_mismatch'),
                            ('value_unit', 'value_unit_mismatch'),
                            ('x', 'x_mismatch'), ('y', 'y_mismatch')):
            self.assert_code(code, a, b)
            b[field] = copy.deepcopy(a[field])
        subtract_aligned(a, b)

    def test_structure_types_and_result_ownership(self):
        a, b = self.operands()
        for key, values in {'shape': [None, [2], [2, -3], (2, 3)],
                            'x': [None],
                            'values': [[0] * 5],
                            'crs': [' EPSG:32620', 'EPSG:32620 ', None],
                            'value_unit': [' ', 1]}.items():
            for value in values:
                bad = copy.deepcopy(b)
                bad[key] = value
                self.assert_code('invalid_grid', a, bad)
        for key, value in (('x', [True, 110, 120]), ('y', [200, '210']), ('values', [False] * 6)):
            bad = copy.deepcopy(b)
            bad[key] = value
            self.assert_code('invalid_number', a, bad)
        for value in (None, [], 'grid'):
            self.assert_code('invalid_grid', value, b)
        result = subtract_aligned(a, b)
        for key in ('shape', 'x', 'y', 'values'):
            result[key][0] = -1
        self.assertEqual(a, self.operands()[0])
        self.assertEqual(b, self.operands()[1])

    def test_y_rounding_and_ulp_mismatch(self):
        a, b = self.operands()
        for grid in (a, b):
            grid.update(shape=[3, 1], x=[1000000],
                        y=[500000, 500000.1, 500000.2], values=[1, 2, 3])
        self.assertEqual(subtract_aligned(a, b)['values'], [0, 0, 0])
        b['y'] = [math.nextafter(y, math.inf) for y in b['y']]
        self.assert_code('y_mismatch', a, b)

    def test_rounding_bound_does_not_absorb_irregular_axes(self):
        a, b = self.operands()
        for axis in ([0, 1, 2.000001], [500000, 500000.10001, 500000.2],
                     [1e16, 1e16 + 2, 1e16 + 8]):
            for grid in (a, b):
                grid.update(shape=[1, 3], x=axis, y=[0], values=[1, 2, 3])
            self.assert_code('invalid_grid', a, b)


if __name__ == '__main__':
    unittest.main()
