"""Independent synthetic acceptance through the installed public API."""
import copy
from fractions import Fraction
import json
import math
from pathlib import Path
import unittest

from petro_methods._kernels.grid.subtract_aligned import GridError, subtract_aligned
from petro_methods._kernels.grid.resample import resample_bilinear

FIXTURE = Path(__file__).resolve().parents[1] / 'specs/cases/grid-bilinear-resample.json'


def reject_constant(token):
    raise ValueError(token)


def grid(x, y, values):
    return dict(shape=[len(y), len(x)], x=x, y=y, values=values,
                crs='SYNTHETIC:LOCAL', coordinate_unit='m', value_unit='m')


class GridBilinearResampleTests(unittest.TestCase):
    def assert_code(self, code, a, b):
        with self.assertRaises(GridError) as raised:
            resample_bilinear(a, b)
        self.assertEqual(raised.exception.code, code)

    def test_fixture_public_api_and_ownership(self):
        cases = json.loads(FIXTURE.read_text(), parse_constant=reject_constant)['cases']
        self.assertEqual(len(cases), 17)
        self.assertEqual(len({c['id'] for c in cases}), len(cases))
        for case in cases:
            with self.subTest(case=case['id']):
                a, b = case['input']['source'], case['input']['destination']
                before = copy.deepcopy((a, b))
                expected = case['expected']
                if 'error' in expected:
                    self.assert_code(expected['error'], a, b)
                else:
                    result = resample_bilinear(a, b)
                    self.assertEqual(result.keys(), expected['grid'].keys())
                    for key in result.keys() - {'values'}:
                        self.assertEqual(result[key], expected['grid'][key])
                    for actual, wanted in zip(result['values'], expected['grid']['values']):
                        if wanted is None or wanted == 0:
                            self.assertEqual(actual, wanted)
                        else:
                            self.assertTrue(math.isfinite(actual))
                            self.assertLessEqual(abs(actual-wanted), 1e-12*abs(wanted))
                    self.assertEqual(len(result['values']), len(b['values']))
                    for key in ('shape', 'x', 'y', 'values'):
                        self.assertIsNot(result[key], a[key])
                        self.assertIsNot(result[key], b[key])
                self.assertEqual((a, b), before)

    def test_no_tolerance_moves_centers(self):
        for axis in ('x', 'y'):
            a = grid([0,1], [0,1], [7,None,None,None])
            b = grid([0], [0], [None])
            b[axis][0] = math.nextafter(0, 1)
            self.assertEqual(resample_bilinear(a,b)['values'], [None])
            b[axis][0] = math.nextafter(0, -1)
            self.assertEqual(resample_bilinear(a,b)['values'], [None])
            b[axis][0] = 0
            self.assertEqual(resample_bilinear(a,b)['values'], [7])
        # A positive real weight remains support even when division underflows.
        a = grid([0,1e308],[0],[1,None])
        self.assertEqual(resample_bilinear(a,grid([5e-324],[0],[None]))['values'], [None])
        a = grid([0,1e308],[0],[None,1])
        self.assertEqual(resample_bilinear(a,grid([1],[0],[None]))['values'], [None])

    def test_actual_intervals_for_axes_with_accepted_rounding(self):
        for axis in ('x','y'):
            coords = [0, 1+2e-13, 2]
            a = grid(coords,[0],[0,100,0]) if axis == 'x' else grid([0],coords,[0,100,0])
            b = grid([1],[0],[None]) if axis == 'x' else grid([0],[1],[None])
            wanted = float(Fraction(100) / Fraction(coords[1]))
            actual = resample_bilinear(a,b)['values'][0]
            self.assertEqual(actual, wanted)
            self.assertNotEqual(actual, 100)

    def test_grid_lines_exclude_zero_weight_rows_and_columns(self):
        a = grid([0,2], [0,2], [2,6,None,None])
        self.assertEqual(resample_bilinear(a,grid([1],[0],[None]))['values'], [4])
        a = grid([0,2], [0,2], [2,None,6,None])
        self.assertEqual(resample_bilinear(a,grid([0],[1],[None]))['values'], [4])
        # Large origins preserve literal destination coordinates and metadata.
        a = grid([500000,500000.1,500000.2], [6000000], [0,10,20])
        b = grid([500000.1], [6000000], [999])
        result = resample_bilinear(a,b)
        self.assertEqual(result, dict(b, values=[10]))

    def test_shared_validation_unchanged(self):
        valid = grid([0,1,2],[0],[1,2,3])
        bads = [None, [], {}, dict(valid, extra=1)]
        for key, values in {
            'shape': [[True,3], [1,0], (1,3), [1]],
            'x': [(0,1,2), [0,0,2], [0,1,2.01], [False,1,2], [None,1,2]],
            'y': [[0,1], ['0']], 'values': [[0], [True,1,2]],
            'crs': ['', ' X', None], 'coordinate_unit': ['m '], 'value_unit': [1],
        }.items():
            bads.extend(dict(valid, **{key: value}) for value in values)
        for key in ('x','y','values'):
            for value in (float('nan'), float('inf'), -float('inf'), 10**400):
                bad = copy.deepcopy(valid); bad[key][0] = value; bads.append(bad)
        bads.append(grid([-1e308,1e308],[0],[1,2]))
        for bad in bads:
            with self.subTest(bad=bad):
                with self.assertRaises(GridError) as reference:
                    subtract_aligned(bad, valid)
                self.assert_code(reference.exception.code, bad, valid)
                self.assert_code(reference.exception.code, valid, bad)

    def test_validation_order_and_no_partial_output(self):
        a = grid([0],[0],[float('inf')]); b = None
        self.assert_code('NON_FINITE_INPUT', a,b)
        a = grid([0],[0],[None]); b = grid([100],[100],[float('inf')])
        b['crs'] = 'OTHER'
        self.assert_code('NON_FINITE_INPUT', a,b)
        b['values'] = [None]; b['coordinate_unit'] = 'ft'; b['value_unit'] = 'ft'
        self.assert_code('CRS_MISMATCH', a,b)
        b['crs'] = a['crs']
        self.assert_code('COORDINATE_UNIT_MISMATCH', a,b)
        b['coordinate_unit'] = a['coordinate_unit']
        self.assert_code('VALUE_UNIT_MISMATCH', a,b)


if __name__ == '__main__':
    unittest.main()
