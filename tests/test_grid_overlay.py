import copy
import json
import math
from pathlib import Path
import unittest

from petro_methods._kernels.grid.overlay import overlay_polygons
from petro_methods._kernels.grid.subtract_aligned import GridError
from petro_methods._kernels.grid.coverage import coverage_integral
from petro_methods._kernels.grid.polygon_mask import polygon_area

FIXTURE = Path(__file__).resolve().parents[1] / 'specs/cases/grid-overlay.json'
OPS = ('intersection', 'union', 'difference', 'symmetric_difference')


def polygon(rings):
    return dict(rings=rings, crs='synthetic-cartesian', coordinate_unit='m')


def box(x0, y0, x1, y1):
    return polygon([[[x0,y0],[x1,y0],[x1,y1],[x0,y1],[x0,y0]]])


def area(parts):
    return sum(polygon_area(p) for p in parts)


def signed(ring):
    return sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(ring,ring[1:])) / 2


def coverage_totals(reports):
    has_coverage = any(r['has_coverage'] for r in reports)
    return (sum(r['covered_area'] for r in reports),
            sum(r['integral'] for r in reports if r['has_coverage']) if has_coverage else None,
            has_coverage)


class OverlayTests(unittest.TestCase):
    def test_portable_rings_and_area_oracles(self):
        data = json.loads(FIXTURE.read_text())
        for case in data['cases']:
            with self.subTest(case=case['id']):
                result = overlay_polygons(polygon(data['polygons'][case['left']]),
                                          polygon(data['polygons'][case['right']]), operation=case['operation'])
                self.assertEqual([p['rings'] for p in result], case['expected'])
                self.assertEqual(area(result), case['area'])
                for part in result:
                    self.assertEqual(part['crs'], data['crs'])
                    self.assertEqual(part['coordinate_unit'], data['coordinate_unit'])
                    self.assertGreater(signed(part['rings'][0]), 0)
                    self.assertTrue(all(signed(r) < 0 for r in part['rings'][1:]))

    def test_documented_domain_acceptance_matrix_all_operations(self):
        data = json.loads(FIXTURE.read_text())
        for case in data['acceptance_matrix']:
            a,b = [polygon(data['polygons'][key]) for key in (case['left'],case['right'])]
            for operation, expected in case['expected'].items():
                with self.subTest(case=case['id'],operation=operation):
                    parts = overlay_polygons(a,b,operation=operation)
                    self.assertEqual(area(parts),expected['area'])
                    self.assertEqual(len(parts),expected['parts'])
                    self.assertEqual(sum(len(p['rings'])-1 for p in parts),expected['holes'])
                    for part in parts:
                        self.assertGreater(polygon_area(part),0)
                        self.assertGreater(signed(part['rings'][0]),0)
                        self.assertTrue(all(signed(r)<0 for r in part['rings'][1:]))
                    if operation != 'difference':
                        self.assertEqual(parts,overlay_polygons(b,a,operation=operation))

    def test_split_components_and_both_hole_rings_manually(self):
        a,b = box(0,0,6,4),box(2,-1,4,5)
        self.assertEqual(overlay_polygons(a,b,operation='difference'),
                         (box(0,0,2,4),box(4,0,6,4)))
        left = box(0,0,6,4)
        right = copy.deepcopy(left)
        left['rings'].append([[1,1],[2,1],[2,3],[1,3],[1,1]])
        right['rings'].append([[4,1],[5,1],[5,3],[4,3],[4,1]])
        expected = box(0,0,6,4)
        expected['rings'] += [[[1,1],[1,3],[2,3],[2,1],[1,1]],
                             [[4,1],[4,3],[5,3],[5,1],[4,1]]]
        self.assertEqual(overlay_polygons(left,right,operation='intersection'),(expected,))
        self.assertEqual(overlay_polygons(left,right,operation='difference'),(box(4,1,5,3),))
        self.assertEqual(overlay_polygons(left,right,operation='symmetric_difference'),
                         (box(1,1,2,3),box(4,1,5,3)))

    def test_public_coverage_composition_by_parts_and_cell(self):
        data = json.loads(FIXTURE.read_text())
        case = data['coverage_composition']
        grid = case['grid']
        original = copy.deepcopy(grid)
        a,b = [polygon(data['polygons'][key]) for key in (case['left'],case['right'])]
        for operation, expected in case['expected'].items():
            with self.subTest(operation=operation):
                parts = overlay_polygons(a,b,operation=operation)
                reports = [coverage_integral(grid,p,x_edges=case['x_edges'],y_edges=case['y_edges']) for p in parts]
                self.assertEqual(area(parts),expected['geometric_area'])
                self.assertEqual(coverage_totals(reports),(expected['covered_area'],expected['integral'],True))
                for report in reports:
                    self.assertEqual(report['area_unit'],{'coordinate_unit':'m','power':2})
                    self.assertEqual(report['integral_unit'],{'value_unit':'synthetic-u','coordinate_unit':'m','coordinate_power':2})
                valid_cell_areas = []
                for j in range(2):
                    for i in range(3):
                        cell = copy.deepcopy(grid)
                        cell.update(shape=[1,1],x=[i+.5],y=[j+.5],values=[grid['values'][3*j+i]])
                        values = [coverage_integral(cell,p,x_edges=[i,i+1],y_edges=[j,j+1]) for p in parts]
                        valid_cell_areas.append(sum(r['covered_area'] for r in values))
                self.assertEqual(valid_cell_areas,expected['valid_cell_areas'])
                self.assertEqual(sum(valid_cell_areas),expected['covered_area'])
                # All unknown means no integral, rather than an invented zero.
                unknown = copy.deepcopy(grid)
                unknown['values']=[None]*6
                reports = [coverage_integral(unknown,p,x_edges=case['x_edges'],y_edges=case['y_edges']) for p in parts]
                self.assertTrue(all(r['covered_area']==0 and r['integral'] is None and not r['has_coverage'] for r in reports))
                self.assertEqual(coverage_totals(reports),(0,None,False))
                # Known zeros retain the same coverage and a measured zero integral.
                zero = copy.deepcopy(grid)
                zero['values']=[None if v is None else 0 for v in grid['values']]
                reports = [coverage_integral(zero,p,x_edges=case['x_edges'],y_edges=case['y_edges']) for p in parts]
                self.assertEqual(coverage_totals(reports),(expected['covered_area'],0,True))
        self.assertEqual(grid,original)
        # Empty geometric result composes to no reports/coverage, with no call on an invalid empty polygon.
        self.assertEqual(overlay_polygons(a,a,operation='difference'),())
        self.assertEqual(coverage_totals([]),(0,None,False))

    def test_set_area_identities_commutativity_and_containment(self):
        data = json.loads(FIXTURE.read_text())
        for names in [('A','B'), ('L','clip'), ('donut','right'), ('triangle','square')]:
            a,b = [polygon(data['polygons'][key]) for key in names]
            results = {op: overlay_polygons(a,b,operation=op) for op in OPS}
            aa,bb = polygon_area(a),polygon_area(b)
            intersection = area(results['intersection'])
            self.assertLessEqual(intersection, min(aa,bb))
            self.assertGreaterEqual(area(results['union']), max(aa,bb))
            self.assertEqual(area(results['union']), aa+bb-intersection)
            self.assertEqual(area(results['difference']), aa-intersection)
            self.assertEqual(area(results['symmetric_difference']), aa+bb-2*intersection)
            for op in ('intersection','union','symmetric_difference'):
                self.assertEqual(results[op], overlay_polygons(b,a,operation=op))
            for p in results['intersection']:
                self.assertEqual(overlay_polygons(p,a,operation='difference'), ())
                self.assertEqual(overlay_polygons(p,b,operation='difference'), ())

    def test_disjoint_contained_identical_and_created_holes(self):
        a,b = box(0,0,4,4),box(1,1,3,3)
        result = overlay_polygons(a,b,operation='difference')
        self.assertEqual(result, (polygon([a['rings'][0], [[1,1],[1,3],[3,3],[3,1],[1,1]]]),))
        self.assertEqual(area(result), 12)
        self.assertEqual(overlay_polygons(b,a,operation='difference'), ())
        self.assertEqual(overlay_polygons(a,a,operation='symmetric_difference'), ())
        self.assertEqual(overlay_polygons(a,a,operation='difference'), ())
        self.assertEqual(overlay_polygons(a,a,operation='intersection'), (a,))
        far = box(10,10,12,12)
        self.assertEqual(overlay_polygons(a,far,operation='intersection'), ())
        self.assertEqual(overlay_polygons(a,far,operation='union'), (a,far))
        # A polygon wholly within a hole does not intersect the filled region.
        self.assertEqual(overlay_polygons(result[0],box(1.5,1.5,2.5,2.5),operation='intersection'), ())
        self.assertEqual(len(overlay_polygons(result[0],box(1.5,1.5,2.5,2.5),operation='union')), 2)

    def test_shared_edge_vertex_and_tangent_hole_rejection(self):
        a = box(0,0,1,1)
        for b in (box(1,0,2,1),box(1,1,2,2)):
            self.assertEqual(overlay_polygons(a,b,operation='intersection'), ())
            self.assertEqual(overlay_polygons(a,b,operation='difference'), (a,))
            self.assertEqual(area(overlay_polygons(a,b,operation='union')), 2)
        self.assertEqual(len(overlay_polygons(a,box(1,1,2,2),operation='union')), 2)
        self.assertEqual(overlay_polygons(a,box(1,0,2,1),operation='union'), (box(0,0,2,1),))
        with self.assertRaises(GridError) as caught:
            overlay_polygons(box(0,0,4,4),polygon([[[0,2],[1,1],[1,3],[0,2]]]),operation='difference')
        self.assertEqual(caught.exception.code,'UNSUPPORTED_TOPOLOGY')

    def test_ring_order_orientation_no_mutation_and_result_ownership(self):
        a,b = box(0,0,2,2),box(1,1,3,3)
        original = copy.deepcopy((a,b))
        expected = {op:overlay_polygons(a,b,operation=op) for op in OPS}
        changed = copy.deepcopy(a)
        vertices = changed['rings'][0][:-1]
        vertices = list(reversed(vertices[2:]+vertices[:2]))
        changed['rings'][0] = vertices + vertices[:1]
        for op in OPS:
            self.assertEqual(expected[op],overlay_polygons(changed,b,operation=op))
        self.assertEqual((a,b),original)
        result = overlay_polygons(a,a,operation='union')
        result[0]['rings'][0][0][0] = -100
        self.assertEqual((a,b),original)

    def test_fractional_intersections_and_precision_failure(self):
        # Convex clipping of y >= 0 against a triangle gives rational thirds.
        triangle = polygon([[[0,-1],[2,2],[0,2],[0,-1]]])
        result = overlay_polygons(triangle,box(-1,0,3,3),operation='intersection')
        self.assertEqual(result[0]['rings'][0],[[0,0],[2/3,0],[2,2],[0,2],[0,0]])
        self.assertAlmostEqual(area(result),8/3,delta=1e-15)
        base = 2**52
        thin = polygon([[[base-4,-1],[base+4,1],[base+4,1+1e-12],[base-4,-1]]])
        with self.assertRaises(GridError) as caught:
            overlay_polygons(box(base,0,base+4,1),thin,operation='intersection')
        self.assertEqual(caught.exception.code,'TOPOLOGY_ROUNDING')
        # Distinct adjacent-float rectangles remain distinct; no epsilon snapping.
        left = box(0,0,1,1)
        right = box(math.nextafter(1,math.inf),0,2,1)
        self.assertEqual(len(overlay_polygons(left,right,operation='union')),2)

    def test_dyadic_scaling_invariance_and_extreme_areas(self):
        a,b = box(0,0,2,2),box(1,1,3,3)
        for scale in (2.0**500, 2.0**-500):
            def scaled(p):
                return polygon([[[x*scale,y*scale] for x,y in ring] for ring in p['rings']])
            for operation in OPS:
                expected = overlay_polygons(a,b,operation=operation)
                result = overlay_polygons(scaled(a),scaled(b),operation=operation)
                self.assertEqual(result,tuple(scaled(p) for p in expected))
                self.assertEqual(area(result), area(expected)*scale*scale)

    def test_input_validation_labels_and_limits(self):
        a=box(0,0,1,1)
        for op in ('xor',None,1,[]):
            with self.assertRaises(GridError) as caught:
                overlay_polygons(a,a,operation=op)
            self.assertEqual(caught.exception.code,'INVALID_OPERATION')
        for label in ('crs','coordinate_unit'):
            b=copy.deepcopy(a)
            b[label]='different'
            with self.assertRaises(GridError) as caught:
                overlay_polygons(a,b,operation='intersection')
            self.assertEqual(caught.exception.code,label.upper()+'_MISMATCH')
        bad = polygon([[[0,0],[1,1],[0,1],[1,0],[0,0]]])
        with self.assertRaises(ValueError):
            overlay_polygons(a,bad,operation='union')
        for coordinate in (math.nan, math.inf, True):
            bad=copy.deepcopy(a)
            bad['rings'][0][1][0]=coordinate
            with self.assertRaises(ValueError):
                overlay_polygons(a,bad,operation='intersection')
        # More than 64 corners in a simple regular ring exceeds the public input bound.
        bad=polygon([[[math.cos(i/65*2*math.pi),math.sin(i/65*2*math.pi)] for i in range(65)]])
        bad['rings'][0].append(bad['rings'][0][0])
        with self.assertRaises(ValueError):
            overlay_polygons(a,bad,operation='intersection')

    def test_output_size_and_area_bounds(self):
        def regular(phase):
            points = [[math.cos((i+phase)*2*math.pi/33),math.sin((i+phase)*2*math.pi/33)]
                      for i in range(33)]
            return polygon([points+points[:1]])
        with self.assertRaises(GridError) as caught:
            overlay_polygons(regular(0),regular(.5),operation='union')
        self.assertEqual(caught.exception.code,'OUTPUT_LIMIT')
        with self.assertRaises(GridError) as caught:
            overlay_polygons(box(-1e308,0,0,1),box(0,0,1e308,1),operation='union')
        self.assertEqual(caught.exception.code,'OUTPUT_AREA_RANGE')


if __name__ == '__main__':
    unittest.main()
