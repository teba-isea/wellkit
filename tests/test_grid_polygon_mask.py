"""Synthetic polygon area and center-mask acceptance through public APIs."""
import copy
import json
import math
from pathlib import Path
import unittest

from petro_methods._kernels.grid.polygon_mask import GridError, mask_polygon, polygon_area

FIXTURE=Path(__file__).resolve().parents[1]/'specs/cases/grid-polygon-mask-area.json'


def rect(a,b,c,d):
    return [[a,b],[c,b],[c,d],[a,d],[a,b]]


def polygon(rings):
    return dict(rings=rings,crs='SYNTHETIC:CARTESIAN',coordinate_unit='m')


def grid(x=None,y=None,values=None):
    x=[0] if x is None else x; y=[0] if y is None else y
    values=[1]*(len(x)*len(y)) if values is None else values
    return dict(shape=[len(y),len(x)],x=x,y=y,values=values,
                crs='SYNTHETIC:CARTESIAN',coordinate_unit='m',value_unit='u')


def reject_constant(token):
    raise ValueError(token)


class PolygonMaskAreaTests(unittest.TestCase):
    def assert_code(self,code,fn,*args):
        with self.assertRaises(GridError) as caught:
            fn(*args)
        self.assertEqual(caught.exception.code,code)

    def test_fixture_public_api(self):
        cases=json.loads(FIXTURE.read_text(),parse_constant=reject_constant)['cases']
        self.assertEqual(len(cases),17)
        self.assertEqual(len({c['id'] for c in cases}),17)
        for case in cases:
            with self.subTest(case=case['id']):
                data=case['input']; before=copy.deepcopy(data)
                fn=polygon_area if case['operation']=='area' else mask_polygon
                args=[data['polygon']] if case['operation']=='area' else [data['grid'],data['polygon']]
                if 'error' in case['expected']:
                    self.assert_code(case['expected']['error'],fn,*args)
                else:
                    actual=fn(*args)
                    self.assertEqual(actual,case['expected'][case['operation'] if case['operation']=='area' else 'grid'])
                self.assertEqual(data,before)

    def test_ring_direction_start_and_hole_order_invariance(self):
        rings=[rect(0,0,10,10),rect(1,1,2,2),rect(5,5,7,7)]
        g=grid([0,1,2,3,4,5,6,7,8,9,10],[1])
        expected=mask_polygon(g,polygon(rings))
        for reverse_outer in (False,True):
            for reverse_holes in (False,True):
                for swap in (False,True):
                    transformed=[]
                    for i,ring in enumerate(rings):
                        points=ring[:-1]
                        reverse=reverse_outer if i==0 else reverse_holes
                        if reverse: points=points[::-1]
                        points=points[1:]+points[:1]
                        transformed.append(points+[points[0]])
                    if swap: transformed=[transformed[0],transformed[2],transformed[1]]
                    self.assertEqual(polygon_area(polygon(transformed)),95)
                    self.assertEqual(mask_polygon(g,polygon(transformed)),expected)

    def test_no_tolerance_at_boundary(self):
        p=polygon([rect(0,0,4,4),rect(1,1,3,3)])
        for x,wanted in ((0,1),(math.nextafter(0,-1),None),(1,None),
                         (math.nextafter(1,0),1),(math.nextafter(1,2),None),
                         (3,None),(math.nextafter(3,4),1),(4,1),(math.nextafter(4,5),None)):
            self.assertEqual(mask_polygon(grid([x],[2]),p)['values'],[wanted])
        # A concave vertex is on the exterior boundary; the notch is outside.
        p=polygon([[[0,0],[3,0],[3,1],[1,1],[1,3],[0,3],[0,0]]])
        self.assertEqual(mask_polygon(grid([1,2,3],[1,2,3]),p)['values'],[1,1,1,1,None,None,1,None,None])

    def test_exact_translation_and_extreme_aspect_ratios(self):
        for origin,step in ((2**50,1),(2**500,2**450)):
            p=polygon([rect(origin,origin,origin+step,origin+step)])
            self.assertEqual(polygon_area(p),float(step*step))
            g=grid([origin],[origin],[0])
            self.assertEqual(mask_polygon(g,p),g)
        # Intermediate float products or coordinate differences would overflow,
        # although the exact area is finite. Predicates do not need those floats.
        p=polygon([rect(-1e308,0,1e308,1e-308)])
        self.assertAlmostEqual(polygon_area(p),2,places=14)
        self.assertEqual(mask_polygon(grid([0],[0]),p)['values'],[1])
        p=polygon([rect(0,0,5e-324,1)])
        self.assertEqual(polygon_area(p),5e-324)
        self.assertEqual(mask_polygon(grid([0],[.5]),p)['values'],[1])
        size=2**500; gap=2**449
        p=polygon([rect(0,0,size,size),rect(gap,gap,size-gap,size-gap)])
        self.assertEqual(polygon_area(p),float(4*gap*(size-gap)))
        # Mask classification remains well-defined if float area cannot represent it.
        for p in (polygon([rect(-1e308,-1e308,1e308,1e308)]),
                  polygon([rect(0,0,1e-200,1e-200)])):
            self.assertEqual(mask_polygon(grid(),p)['values'],[1])

    def test_metadata_ownership_and_all_values_validation(self):
        p=polygon([rect(0,0,2,2)]); g=grid([0,1,2],[1],[0,None,-99999])
        before=copy.deepcopy((g,p)); actual=mask_polygon(g,p)
        self.assertEqual(actual,g)
        for key in ('shape','x','y','values'):
            self.assertIsNot(actual[key],g[key]); actual[key][0]=-1
        self.assertEqual((g,p),before)
        for key in ('crs','coordinate_unit'):
            bad=copy.deepcopy(p); bad[key]='OTHER'
            self.assert_code(key.upper()+'_MISMATCH',mask_polygon,g,bad)
        # An invalid value outside the polygon is rejected, not masked away.
        self.assert_code('NON_FINITE_INPUT',mask_polygon,grid([100],[100],[float('inf')]),p)

    def test_topology_rejections_and_allowed_collinear_vertices(self):
        outer=rect(0,0,10,10)
        bad_rings=[
            [[[0,0],[1,0],[2,0],[0,0]]],
            [[[0,0],[2,0],[1,0],[1,1],[0,1],[0,0]]],
            [[[0,0],[2,0],[2,2],[1,1],[0,2],[1,1],[0,0]]],
            [outer,rect(1,1,3,3),rect(3,2,4,4)],
            [outer,rect(1,1,3,3),rect(3,3,4,4)],
            [outer,rect(1,1,3,3),rect(1,1,3,3)],
            [outer,rect(9,9,11,11)],
            [rect(1,1,3,3),outer],
        ]
        for rings in bad_rings:
            with self.subTest(rings=rings):
                self.assert_code('INVALID_POLYGON',polygon_area,polygon(rings))
                self.assert_code('INVALID_POLYGON',mask_polygon,grid(),polygon(rings))
        p=polygon([[[0,0],[1,0],[2,0],[2,1],[0,1],[0,0]]])
        self.assertEqual(polygon_area(p),2)

    def test_structure_types_finiteness_and_precedence(self):
        p=polygon([rect(0,0,1,1)])
        for bad in (None,{},dict(p,extra=1),dict(p,rings=()),dict(p,rings=[]),dict(p,crs=' '),
                    dict(p,rings=[[[0,0],[1,0],[1,1],[0,1]]]),dict(p,rings=[[(0,0)]*4]),
                    dict(p,rings=[rect(0,0,1,1)]*10)):
            self.assert_code('INVALID_POLYGON',polygon_area,bad)
        # Resource bounds are checked before an invalid topology can be expensive.
        self.assert_code('INVALID_POLYGON',polygon_area,polygon([[[i,0] for i in range(65)]+[[0,0]]]))
        for value,code in ((True,'INVALID_POLYGON'),('0','INVALID_POLYGON'),(None,'INVALID_POLYGON'),
                           (float('nan'),'NON_FINITE_INPUT'),(float('inf'),'NON_FINITE_INPUT'),(10**400,'NON_FINITE_INPUT')):
            bad=copy.deepcopy(p); bad['rings'][0][0][0]=value
            self.assert_code(code,polygon_area,bad)
        self.assert_code('INVALID_GRID',mask_polygon,None,None)
        bad=copy.deepcopy(p); bad['rings'][0][2][0]=float('inf'); bad['rings'][0][1]=bad['rings'][0][0]
        self.assert_code('NON_FINITE_INPUT',polygon_area,bad)
        self.assert_code('NON_FINITE_RESULT',polygon_area,polygon([rect(-1e308,-1e308,1e308,1e308)]))
        self.assert_code('UNREPRESENTABLE_AREA',polygon_area,polygon([rect(0,0,1e-200,1e-200)]))
