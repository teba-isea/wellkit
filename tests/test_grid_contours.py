import json
import math
from dataclasses import FrozenInstanceError
from pathlib import Path
import unittest

from wellkit._kernels.grid.contours import contours

FIXTURE = Path(__file__).resolve().parents[1] / 'specs/cases/grid-contours.json'


def segments(lines, transform=lambda point: point):
    return sorted(tuple(sorted((transform(a), transform(b))))
                  for line in lines for a, b in zip(line.points, line.points[1:]))


class ContourTests(unittest.TestCase):
    def call(self, values=None, **kwargs):
        return contours([[0,1],[0,1]] if values is None else values,
                        **({'x': [0,1], 'y': [0,1], 'levels': [.5]} | kwargs))

    def test_portable_manual_fixture(self):
        for case in json.loads(FIXTURE.read_text())['cases']:
            with self.subTest(case=case['id']):
                result = contours(case['values'], x=case['x'], y=case['y'],
                                  levels=case['levels'], saddle=case['saddle'])
                self.assertEqual([{'level': r.level, 'closed': r.closed,
                                   'points': [list(p) for p in r.points]} for r in result], case['expected'])

    def test_symmetries_and_complementary_saddle_policy(self):
        grid = [[0,3,0,1], [1,0,4,0], [0,2,0,2]]
        x, y = list(range(4)), list(range(3))
        for saddle in ('high', 'low'):
            original = contours(grid, x=x, y=y, levels=[1.5], saddle=saddle)
            transposed = contours(list(zip(*grid)), x=y, y=x, levels=[1.5], saddle=saddle)
            self.assertEqual(segments(original, lambda p: (p[1],p[0])), segments(transposed))
            reflected = contours([list(reversed(row)) for row in grid], x=x, y=y, levels=[1.5], saddle=saddle)
            self.assertEqual(segments(original, lambda p: (3-p[0],p[1])), segments(reflected))
            opposite = contours([[-v for v in row] for row in grid], x=x, y=y,
                                levels=[-1.5], saddle='low' if saddle == 'high' else 'high')
            self.assertEqual(segments(original), segments(opposite))

    def test_levels_order_axes_generated_and_immutability(self):
        grid = [[0,1,2]] * 3
        copy = [row[:] for row in grid]
        options = dict(x=(10+2*i for i in range(3)), y=(20+3*j for j in range(3)), levels=[1.5,.5])
        result = contours(iter(grid), **options)
        self.assertEqual([r.level for r in result], [.5,1.5])
        self.assertEqual(result[0].points, ((11,20),(11,23),(11,26)))
        self.assertEqual(result[1].points, ((13,20),(13,23),(13,26)))
        self.assertEqual(grid, copy)
        self.assertEqual(result, contours(grid, x=[10,12,14], y=[20,23,26], levels=[.5,1.5]))
        with self.assertRaises(FrozenInstanceError):
            result[0].closed = True
        # No inferred regular spacing: x=1 between irregular centers 0,4 is correct.
        self.assertEqual(self.call(x=[0,4], levels=[.25])[0].points, ((1,0),(1,1)))

    def test_no_data_no_bridges_and_no_manufactured_closure(self):
        for missing in (None, math.nan):
            self.assertEqual(self.call([[0,1],[missing,1]]), ())
            grid = [[0,1,2],[0,1,2],[missing,1,2],[0,1,2],[0,1,2]]
            result = contours(grid, x=[0,1,2], y=range(5), levels=[.5])
            self.assertEqual(len(result), 2)
            self.assertTrue(all(not line.closed for line in result))
            self.assertEqual(segments(result), [((.5,0),(.5,1)), ((.5,3),(.5,4))])
        island = [[0]*5 for _ in range(5)]
        island[2][2] = 2
        result = contours(island, x=range(5), y=range(5), levels=[1])
        self.assertTrue(result[0].closed)
        island[1][1] = None
        result = contours(island, x=range(5), y=range(5), levels=[1])
        self.assertTrue(result)
        self.assertTrue(all(not r.closed for r in result))
        self.assertEqual(self.call([[None,None],[None,None]]), ())
        self.assertEqual(self.call(levels=[-1,2]), ())
        self.assertEqual(self.call(levels=[]), ())

    def test_exact_vertices_plateaus_and_deterministic_degeneracy(self):
        # Collinear exact vertices remain one open line, without epsilon perturbation.
        grid = [[-1,0,1]] * 3
        line, = contours(grid, x=[0,1,2], y=[0,1,2], levels=[0])
        self.assertFalse(line.closed)
        self.assertEqual(line.points, ((1,0),(1,1),(1,2)))
        # Plateau is a high region; both sides below give two edge traces.
        grid = [[-1,0,0,-1]] * 2
        result = contours(grid, x=range(4), y=range(2), levels=[0])
        self.assertEqual([r.points for r in result], [((1,0),(1,1)), ((2,0),(2,1))])
        self.assertTrue(all(not r.closed for r in result))
        # Only an exact tangent point has no drawable line.
        self.assertEqual(self.call([[0,-1],[-1,-1]], levels=[0]), ())

    def test_numeric_extremes_and_resolution_rejection(self):
        line, = self.call([[-1e308,1e308]]*2, x=[-1e308,1e308], levels=[0])
        self.assertEqual(line.points, ((0,0),(0,1)))
        tiny = math.ulp(0.0)
        line, = self.call([[-tiny,tiny]]*2, levels=[0])
        self.assertEqual(line.points, ((.5,0),(.5,1)))
        with self.assertRaisesRegex(ValueError, 'coordinate_resolution'):
            self.call(x=[1,math.nextafter(1,math.inf)])
        with self.assertRaisesRegex(ValueError, 'coordinate_resolution'):
            self.call(x=[0,tiny])
        # Equality to a real endpoint remains allowed on an adjacent-float axis.
        result = self.call(x=[1,math.nextafter(1,math.inf)], levels=[1])
        self.assertEqual(result[0].points, ((math.nextafter(1,math.inf),0),
                                          (math.nextafter(1,math.inf),1)))

    def test_rejections(self):
        self.assertRaisesRegex(ValueError, 'invalid_saddle', self.call, saddle='center')
        self.assertRaisesRegex(ValueError, 'duplicate_level', self.call, levels=[1,1.0])
        for axis in ([], [0], [0,0], [1,0]):
            self.assertRaisesRegex(ValueError, 'invalid_axis', self.call, x=axis)
            self.assertRaisesRegex(ValueError, 'invalid_axis', self.call, y=axis)
        for invalid in (True, math.inf, math.nan, 10**1000):
            self.assertRaisesRegex(ValueError, 'invalid_number', self.call, x=[0,invalid])
            self.assertRaisesRegex(ValueError, 'invalid_number', self.call, y=[0,invalid])
        for invalid in (True, '1', math.inf, -math.inf, 10**1000):
            self.assertRaisesRegex(ValueError, 'invalid_number', self.call, values=[[0,1],[invalid,1]])
        for invalid in (None, True, '1', math.nan, math.inf, 10**1000):
            self.assertRaisesRegex(ValueError, 'invalid_number', self.call, levels=[invalid])
        for shape in ([], [[0,1]], [[0],[1]], [[0,1,2],[0,1,2]]):
            self.assertRaisesRegex(ValueError, 'invalid_shape', self.call, values=shape)


if __name__ == '__main__':
    unittest.main()
