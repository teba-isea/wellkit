"""Acceptance of the bounded spline via its distributed public entry point."""
import copy
from decimal import Decimal, localcontext
import itertools
import json
import math
from pathlib import Path
import unittest

from wellkit._kernels.grid.thin_plate import GridError, interpolate_thin_plate

FIXTURE = Path(__file__).resolve().parents[1] / 'specs/cases/grid-thin-plate.json'


def source(points):
    return dict(crs='SYNTHETIC:CARTESIAN',coordinate_unit='m',value_unit='u',
                samples=[dict(x=x,y=y,value=v) for x,y,v in points])


def grid(x=None,y=None):
    x=[0] if x is None else x; y=[0] if y is None else y
    return dict(shape=[len(y),len(x)],x=x,y=y,values=[None]*(len(x)*len(y)),
                crs='SYNTHETIC:CARTESIAN',coordinate_unit='m',value_unit='u')


def reject_constant(token):
    raise ValueError(token)


class ThinPlateTests(unittest.TestCase):
    def assert_code(self,code,a,b,**options):
        with self.assertRaises(GridError) as caught:
            interpolate_thin_plate(a,b,**options)
        self.assertEqual(caught.exception.code,code)

    def test_fixture_public_api(self):
        cases=json.loads(FIXTURE.read_text(),parse_constant=reject_constant)['cases']
        self.assertEqual(len(cases),16)
        self.assertEqual(len({c['id'] for c in cases}),16)
        for case in cases:
            with self.subTest(case=case['id']):
                data=case['input']; a=data['source']; b=data['destination']; options=data['options']
                before=copy.deepcopy((a,b,options))
                if 'error' in case['expected']:
                    self.assert_code(case['expected']['error'],a,b,**options)
                else:
                    actual=interpolate_thin_plate(a,b,**options); expected=case['expected']['grid']
                    self.assertEqual(actual.keys(),expected.keys())
                    for key in actual.keys()-{'values'}:
                        self.assertEqual(actual[key],expected[key])
                    self.assertEqual(len(actual['values']),len(expected['values']))
                    for value,wanted in zip(actual['values'],expected['values']):
                        if wanted is None or wanted == 0:
                            self.assertEqual(value,wanted)
                        else:
                            self.assertTrue(math.isfinite(value))
                            self.assertLessEqual(abs(value-wanted),1e-10*abs(wanted))
                    for key in ('shape','x','y','values'):
                        self.assertIsNot(actual[key],b[key])
                self.assertEqual((a,b,options),before)

    def test_nonaffine_closed_form_and_translation_scale(self):
        # Side constraints force w=c*(1,-1,-1,1), c=1/(4*log(2)).
        # This independent closed form uses squared radii and Decimal logs;
        # it neither assembles nor solves the implementation's matrix.
        with localcontext() as context:
            context.prec=80
            D=Decimal
            wanted=float((D('.125')*D('.125').ln()-D('1.25')*D('.625').ln()
                          +D('1.125')*D('1.125').ln())/(8*D(2).ln()))
        for scale,ox,oy in ((1,0,0),(1e-100,0,0),(1e100,0,0),
                             (8,500000,6000000)):
            a=source([(ox+scale*x,oy+scale*y,v) for x,y,v in
                      ((0,0,0),(1,0,0),(0,1,0),(1,1,1))])
            b=grid([ox+scale*.25],[oy+scale*.25])
            self.assertAlmostEqual(interpolate_thin_plate(a,b)['values'][0],wanted,places=12)

    def test_affine_reproduction_overdetermined_and_large_values(self):
        coords=[(0,0),(2,0),(0,2),(2,2),(1,.5),(.5,1)]
        a=source([(x,y,5+2*x+3*y) for x,y in coords])
        b=grid([.25,.75,1.25],[.25,.75])
        result=interpolate_thin_plate(a,b)
        expected=[5+2*x+3*y for y in b['y'] for x in b['x']]
        for value,wanted in zip(result['values'],expected):
            self.assertAlmostEqual(value,wanted,places=11)
        a=source([(x,y,5+2*x+3*y) for y in range(3) for x in range(4)])
        self.assertAlmostEqual(interpolate_thin_plate(a,grid([.25],[.75]))['values'][0],7.75,places=11)
        for magnitude in (1e-300,1e300):
            a=source([(0,0,magnitude),(1,0,magnitude),(0,1,magnitude),(1,1,magnitude)])
            value=interpolate_thin_plate(a,grid([.5],[.5]))['values'][0]
            self.assertTrue(math.isfinite(value))
            self.assertLessEqual(abs(value-magnitude),1e-12*magnitude)

    def test_neighbor_policy_and_exact_sample(self):
        points=[(1,0,100),(0,1,3),(0,-1,1),(-1,0,0)]
        for permutation in itertools.permutations(points):
            self.assertAlmostEqual(interpolate_thin_plate(source(permutation),grid(),max_neighbors=3)['values'][0],2)
        a=source([(3,0,3),(0,3,3),(-3,0,-3)])
        self.assertEqual(interpolate_thin_plate(a,grid(),radius=math.nextafter(3,0))['values'],[None])
        self.assertEqual(interpolate_thin_plate(a,grid(),radius=3)['values'],[0])
        a=source([(0,0,-99999)])
        self.assertEqual(interpolate_thin_plate(a,grid(),radius=0)['values'],[-99999])
        self.assertEqual(interpolate_thin_plate(a,grid([5e-324]),radius=0)['values'],[None])

    def test_metadata_and_no_mutation(self):
        a=source([(0,0,1),(1,0,2),(0,1,3)]); b=grid([.25],[.25]); b['values']=[999]
        before=copy.deepcopy((a,b)); actual=interpolate_thin_plate(a,b)
        self.assertEqual(actual,dict(b,values=[1.75]))
        for key in ('shape','x','y','values'):
            actual[key][0]=-1
        self.assertEqual((a,b),before)
        for key in ('crs','coordinate_unit','value_unit'):
            bad=copy.deepcopy(b); bad[key]='OTHER'
            self.assert_code(key+'_mismatch',a,bad)

    def test_rejected_geometry_and_unreliable_evaluation(self):
        # Zero data does not mask a singular or nearly singular geometry.
        self.assert_code('singular_system',source([(0,0,0),(1,0,0),(2,0,0)]),grid([.5]))
        self.assert_code('unreliable_system',source([(0,0,0),(1,1e-10,0),(2,0,0)]),grid([.5]))
        self.assert_code('unreliable_system',source([(0,0,0),(1,1e-4,1),(2,0,2)]),grid([.5]))
        a=source([(0,0,0),(1,0,0),(0,1,0),(1,1,1)])
        self.assert_code('numeric_range',a,grid([1e308],[1e308]))
        self.assert_code('unreliable_system',a,grid([1e12],[1e12]))
        self.assert_code('numeric_range',source([(0,0,1e308),(1,0,-1e308),(0,1,0)]),grid([-2]))
        # A farther usable point does not silently expand the selected cup.
        self.assert_code('singular_system',source([(0,0,0),(1,0,1),(2,0,2),(10,1,3)]),
                         grid([.5]),max_neighbors=3)

    def test_invalid_inputs_and_precedence(self):
        a=source([(0,0,1)]); b=grid()
        for bad in (None,{},dict(a,extra=1),dict(a,samples=()),dict(a,crs=' '),
                    dict(a,samples=[None])):
            self.assert_code('invalid_samples',bad,b)
        self.assert_code('invalid_number',source([(0,0,None)]),b)
        self.assert_code('invalid_number',source([(True,0,1)]),b)
        self.assert_code('invalid_samples',source([(i,0,1) for i in range(257)]),b)
        for key in ('x','y','value'):
            for invalid in (float('nan'),float('inf'),10**400):
                bad=copy.deepcopy(a); bad['samples'][0][key]=invalid
                self.assert_code('invalid_number',bad,b,radius=0)
        self.assert_code('duplicate_sample',source([(0,0,1),(-0.0,0,2)]),None)
        self.assert_code('invalid_number',source([(0,0,1),(0,0,1),(1,1,float('inf'))]),None)
        for value in (0,2,13,3.0):
            self.assert_code('invalid_options',a,b,max_neighbors=value)
        for value in (True,None):
            self.assert_code('invalid_number',a,b,max_neighbors=value)
        self.assert_code('invalid_options',a,b,radius=-1)
        for value in (True,'1',float('inf'),float('nan'),10**400):
            self.assert_code('invalid_number',a,b,radius=value)
        self.assert_code('invalid_grid',a,dict(b,extra=1),max_neighbors=2)
        self.assert_code('invalid_number',a,dict(b,values=[float('inf')]),max_neighbors=2)
        self.assert_code('numeric_range',source([(-1e308,0,0),(1e308,0,1)]),grid([-1e308]),radius=0)


if __name__ == '__main__':
    unittest.main()
