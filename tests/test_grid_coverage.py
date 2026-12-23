"""Analytic fractional-cell coverage through the installed public entry point."""
import copy
import json
import math
from pathlib import Path
import unittest

from wellkit._kernels.grid.coverage import GridError, coverage_integral
from wellkit._kernels.grid.polygon_mask import polygon_area

FIXTURE=Path(__file__).resolve().parents[1]/'specs/cases/grid-coverage-integral.json'


def rect(a,b,c,d): return [[a,b],[c,b],[c,d],[a,d],[a,b]]
def polygon(rings): return dict(rings=rings,crs='SYNTHETIC:CARTESIAN',coordinate_unit='m')
def grid(x=None,y=None,values=None):
    x=[.5] if x is None else x; y=[.5] if y is None else y
    values=[1]*(len(x)*len(y)) if values is None else values
    return dict(shape=[len(y),len(x)],x=x,y=y,values=values,
                crs='SYNTHETIC:CARTESIAN',coordinate_unit='m',value_unit='u')


def reject_constant(token): raise ValueError(token)


class CoverageIntegralTests(unittest.TestCase):
    def assert_code(self,code,g,p,**edges):
        with self.assertRaises(GridError) as caught:
            coverage_integral(g,p,**edges)
        self.assertEqual(caught.exception.code,code)

    def test_fixture_public_api(self):
        cases=json.loads(FIXTURE.read_text(),parse_constant=reject_constant)['cases']
        self.assertEqual(len(cases),16)
        self.assertEqual(len({c['id'] for c in cases}),16)
        for case in cases:
            with self.subTest(case=case['id']):
                data=case['input']; before=copy.deepcopy(data)
                if 'error' in case['expected']:
                    self.assert_code(case['expected']['error'],data['grid'],data['polygon'],x_edges=data['x_edges'],y_edges=data['y_edges'])
                else:
                    result=coverage_integral(**data)
                    # Added after the fixtures: the rest of the polygon area.
                    whole=polygon_area(data['polygon'])
                    self.assertAlmostEqual(result.pop('uncovered_area')+result['covered_area'],whole,places=12)
                    self.assertEqual(result,case['expected']['result'])
                self.assertEqual(data,before)

    def test_orientation_start_holes_and_partition_additivity(self):
        rings=[rect(0,0,4,4),rect(.5,.5,1.5,1.5),rect(2,2,3,3)]
        g=grid([.5,1.5,2.5,3.5],[.5,1.5,2.5,3.5],[2]*16)
        edges=dict(x_edges=[0,1,2,3,4],y_edges=[0,1,2,3,4])
        baseline=coverage_integral(g,polygon(rings),**edges)
        self.assertEqual((baseline['covered_area'],baseline['integral']),(14,28))
        for reverse in (False,True):
            transformed=[]
            for ring in [rings[0],rings[2],rings[1]]:
                pts=ring[:-1]; pts=pts[2:]+pts[:2]
                if reverse: pts=pts[::-1]
                transformed.append(pts+[pts[0]])
            self.assertEqual(coverage_integral(g,polygon(transformed),**edges),baseline)
        # Same constant surface represented by one cell gives identical integrals.
        self.assertEqual(coverage_integral(grid([2],[2],[2]),polygon(rings),x_edges=[0,4],y_edges=[0,4]),baseline)

    def test_disconnected_concave_intersections_and_collinear_vertices(self):
        triangle=polygon([[[0,0],[3,0],[0,3],[0,0]]])
        result=coverage_integral(grid([2],[2],[6]),triangle,x_edges=[1,3],y_edges=[1,3])
        self.assertEqual((result['covered_area'],result['integral']),(.5,3))
        u=[[0,0],[1,0],[2,0],[3,0],[3,3],[2,3],[2,1],[1,1],[1,3],[0,3],[0,0]]
        for ring in (u,u[::-1]):
            result=coverage_integral(grid([1.5],[2.5],[5]),polygon([ring]),x_edges=[0,3],y_edges=[2,3])
            self.assertEqual((result['covered_area'],result['integral']),(2,10))
        # An orthogonal comb leaves three disconnected pieces inside one cell.
        comb=[[0,0],[5,0],[5,3],[4,3],[4,1],[3,1],[3,3],[2,3],[2,1],[1,1],[1,3],[0,3],[0,0]]
        result=coverage_integral(grid([2.5],[2.5],[3]),polygon([comb]),x_edges=[0,5],y_edges=[2,3])
        self.assertEqual((result['covered_area'],result['integral']),(3,9))

    def test_translation_extreme_magnitudes_and_singleton_edges(self):
        for origin,step in ((2**50,1),(2**500,2**450)):
            g=grid([origin+step],[origin+step],[2])
            p=polygon([rect(origin,origin,origin+step,origin+2*step)])
            result=coverage_integral(g,p,x_edges=[origin,origin+2*step],y_edges=[origin,origin+2*step])
            self.assertEqual(result['covered_area'],float(2*step*step))
            self.assertEqual(result['integral'],float(4*step*step))
        g=grid([0],[5e-309],[1]); p=polygon([rect(-1e308,0,1e308,1e-308)])
        result=coverage_integral(g,p,x_edges=[-1e308,1e308],y_edges=[0,1e-308])
        self.assertAlmostEqual(result['covered_area'],2,places=14)
        self.assertAlmostEqual(result['integral'],2,places=14)
        g=grid([0],[0],[1]); p=polygon([rect(-5e-324,-.5,5e-324,.5)])
        result=coverage_integral(g,p,x_edges=[-5e-324,5e-324],y_edges=[-.5,.5])
        self.assertEqual(result['covered_area'],1e-323)
        self.assertEqual(result['integral'],1e-323)
        self.assert_code('numeric_range',grid([0],[0],[1]),polygon([rect(-1e308,-1,1e308,1)]),x_edges=[-1e308,1e308],y_edges=[-1,1])

    def test_edge_geometry_and_rounding(self):
        p=polygon([rect(0,0,3,1)])
        for values in ([0],None,(0,1),[0,0],[1,0],[0,2]):
            self.assert_code('invalid_edges',grid(),p,x_edges=values,y_edges=[0,1])
        for value in (True,'0',None):
            self.assert_code('invalid_number',grid(),p,x_edges=[value,1],y_edges=[0,1])
        for value in (float('inf'),float('nan'),10**400):
            self.assert_code('invalid_number',grid(),p,x_edges=[0,value],y_edges=[0,1])
        self.assert_code('invalid_edges',grid([.5,1.5,2.5]),p,x_edges=[0,1,2,4],y_edges=[0,1])
        # Decimal-like centers are rounded midpoints of explicit actual edges.
        xs=[0,.1,.2,.3]
        centers=[(a+b)/2 for a,b in zip(xs,xs[1:])]
        result=coverage_integral(grid(centers),polygon([rect(0,0,.3,1)]),x_edges=xs,y_edges=[0,1])
        self.assertEqual(result['covered_area'],.3)
        # No tolerance moves a polygon boundary to the nearest grid line.
        p=polygon([rect(0,0,math.nextafter(1,0),1)])
        result=coverage_integral(grid(),p,x_edges=[0,1],y_edges=[0,1])
        self.assertEqual(result['covered_area'],math.nextafter(1,0))

    def test_metadata_units_no_mutation_and_invalid_hidden_inputs(self):
        g=grid(values=[0]); p=polygon([rect(0,0,1,1)]); xs=[0,1]; ys=[0,1]
        before=copy.deepcopy((g,p,xs,ys))
        actual=coverage_integral(g,p,x_edges=xs,y_edges=ys)
        self.assertEqual(actual['area_unit'],dict(coordinate_unit='m',power=2))
        self.assertEqual(actual['integral_unit'],dict(value_unit='u',coordinate_unit='m',coordinate_power=2))
        self.assertTrue(actual['has_coverage']); self.assertEqual(actual['integral'],0)
        actual['area_unit']['coordinate_unit']='OTHER'
        self.assertEqual((g,p,xs,ys),before)
        for key in ('crs','coordinate_unit'):
            bad=copy.deepcopy(p); bad[key]='OTHER'
            self.assert_code(key+'_mismatch',g,bad,x_edges=xs,y_edges=ys)
        self.assert_code('invalid_number',grid(values=[float('inf')]),polygon([rect(4,4,5,5)]),x_edges=xs,y_edges=ys)
        self.assert_code('invalid_polygon',grid(values=[None]),polygon([rect(0,0,2,2),rect(1,1,3,3)]),x_edges=xs,y_edges=ys)
        self.assert_code('invalid_grid',None,None,x_edges=None,y_edges=None)
        self.assert_code('unsupported_size',grid(list(range(1025)),[0],[None]*1025),p,x_edges=[],y_edges=[])
