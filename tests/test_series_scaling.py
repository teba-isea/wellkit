import json
import math
from dataclasses import FrozenInstanceError
from decimal import Decimal
from pathlib import Path
import unittest

from petro_methods._kernels.series.scaling import UnitConversion, convert_series, scale_series

FIXTURE = Path(__file__).resolve().parents[1] / 'specs/cases/series-scaling.json'


class ScalingTests(unittest.TestCase):
    def test_portable_fixture(self):
        data = json.loads(FIXTURE.read_text())
        for case in data['cases']:
            with self.subTest(case=case['id']):
                if 'source_unit' in case:
                    conversion = UnitConversion(case['source_unit'], case['target_unit'], case['factor'])
                    result = convert_series(iter(case['values']), source_unit=case['source_unit'], conversion=conversion)
                    self.assertEqual(result.unit, case['target_unit'])
                else:
                    result = scale_series(iter(case['values']), factor=case['factor'], unit=case['unit'])
                    self.assertEqual(result.unit, case['unit'])
                self.assertEqual(result.values, tuple(case['expected']))

    def test_round_trip_composition_linearity_and_no_mutation(self):
        values = [10, None, 0, -30]
        original = values[:]
        forward = convert_series(values, source_unit='A', conversion=UnitConversion('A', 'B', 8))
        reverse = convert_series(forward.values, source_unit=forward.unit, conversion=UnitConversion('B', 'A', 1/8))
        self.assertEqual(reverse.values, tuple(values))
        twice = scale_series(scale_series(values, factor=2, unit='A').values, factor=4, unit='A')
        self.assertEqual(forward.values, twice.values)
        self.assertEqual(scale_series([2+3], factor=8, unit='A').values[0], 2*8+3*8)
        self.assertEqual(values, original)
        self.assertEqual(scale_series([], factor=2, unit='A').values, ())
        with self.assertRaises(FrozenInstanceError):
            forward.unit = 'C'

    def test_unit_labels_match_exactly(self):
        conversion = UnitConversion('bbl', 'm3', 0.158987294928)
        for source in ('BBL', 'bbl ', ' bbl', 'm3'):
            with self.assertRaisesRegex(ValueError, 'source_unit_mismatch'):
                convert_series([1], source_unit=source, conversion=conversion)
        for unit in ('', ' ', None, 1):
            with self.assertRaisesRegex(ValueError, 'invalid_unit'):
                scale_series([], factor=1, unit=unit)
            with self.assertRaisesRegex(ValueError, 'invalid_unit'):
                UnitConversion(unit, 'B', 1)
            with self.assertRaisesRegex(ValueError, 'invalid_unit'):
                UnitConversion('A', unit, 1)
        with self.assertRaisesRegex(ValueError, 'invalid_conversion'):
            convert_series([], source_unit='A', conversion={'factor': 1})

    def test_numbers_factors_and_float_limits(self):
        for invalid in (True, '1', Decimal('1'), math.nan, math.inf, -math.inf, 10**1000):
            with self.assertRaisesRegex(ValueError, 'invalid_number'):
                scale_series([invalid], factor=1, unit='A')
            with self.assertRaisesRegex(ValueError, 'invalid_number'):
                scale_series([0], factor=invalid, unit='A')
            with self.assertRaisesRegex(ValueError, 'invalid_number'):
                UnitConversion('A', 'B', invalid)
        for factor in (0, -1):
            with self.assertRaisesRegex(ValueError, 'invalid_conversion_factor'):
                UnitConversion('A', 'B', factor)
        for value, factor in ((1e308, 2), (1e-300, 1e-300)):
            with self.assertRaisesRegex(ValueError, 'result_out_of_range'):
                scale_series([value], factor=factor, unit='A')
            with self.assertRaisesRegex(ValueError, 'result_out_of_range'):
                convert_series([value], source_unit='A', conversion=UnitConversion('A', 'B', factor))
        self.assertEqual(scale_series([1e308, 0, None], factor=0, unit='A').values, (0, 0, None))
        tiny = math.ulp(0.0)
        self.assertEqual(scale_series([tiny], factor=1, unit='A').values, (tiny,))
        self.assertAlmostEqual(scale_series([1e308], factor=1e-308, unit='A').values[0], 1, delta=1e-15)


if __name__ == '__main__':
    unittest.main()
