"""Bounded ordinary kriging acceptance through the public installed API."""
import copy
from decimal import Decimal, localcontext
import itertools
import json
import math
from pathlib import Path
import unittest

from wellkit._kernels.grid.kriging import GridError, ordinary_kriging

FIXTURE=Path(__file__).resolve().parents[1]/'specs/cases/grid-ordinary-kriging.json'
LINEAR=dict(kind='linear',nugget=0,slope=1)
SPHERICAL=dict(kind='spherical',nugget=0,partial_sill=1,range=2)


def source(points):
    return dict(crs='SYNTHETIC:CARTESIAN',coordinate_unit='m',value_unit='u',
                samples=[dict(x=x,y=y,value=v) for x,y,v in points])


def grid(x=None,y=None):
    x=[0] if x is None else x; y=[0] if y is None else y
    return dict(shape=[len(y),len(x)],x=x,y=y,values=[None]*(len(x)*len(y)),
                crs='SYNTHETIC:CARTESIAN',coordinate_unit='m',value_unit='u')


def reject_constant(token):
    raise ValueError(token)


class OrdinaryKrigingTests(unittest.TestCase):
    def assert_code(self,code,a,b,model=LINEAR,**options):
        with self.assertRaises(GridError) as caught:
            ordinary_kriging(a,b,model,**options)
        self.assertEqual(caught.exception.code,code)

    def test_fixture_public_api(self):
        cases=json.loads(FIXTURE.read_text(),parse_constant=reject_constant)['cases']
        self.assertEqual(len(cases),20)
        self.assertEqual(len({c['id'] for c in cases}),20)
        for case in cases:
            with self.subTest(case=case['id']):
                data=case['input']; a=data['source']; b=data['destination']; model=data['model']; options=data['options']
                before=copy.deepcopy(data)
                if 'error' in case['expected']:
                    self.assert_code(case['expected']['error'],a,b,model,**options)
                else:
                    actual=ordinary_kriging(a,b,model,**options); expected=case['expected']['grid']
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
                self.assertEqual(data,before)

    def test_analytic_weights_constraint_and_residual(self):
        with localcontext() as ctx:
            ctx.prec=80
            r=Decimal(2).sqrt()
            wanted=float(10*(r-1)/(2*r-1))
        coords=[(-1,0),(1,0),(0,1)]
        self.assertAlmostEqual(ordinary_kriging(source([(x,y,v) for (x,y),v in zip(coords,[0,0,10])]),grid(),LINEAR)['values'][0],wanted,places=12)
        # Recover weights via basis-valued inputs and check the equations
        # independently, including sum(w)=1 and a common Lagrange multiplier.
        for model in (LINEAR,SPHERICAL):
            weights=[]
            for j in range(3):
                a=source([(x,y,float(i==j)) for i,(x,y) in enumerate(coords)])
                weights.append(ordinary_kriging(a,grid(),model)['values'][0])
            self.assertAlmostEqual(sum(weights),1,places=12)
            def gamma(h):
                if h==0: return 0
                if model['kind']=='linear': return h
                t=h/2
                return 1 if t>=1 else (3*t-t**3)/2
            multipliers=[gamma(math.hypot(x,y))-sum(w*gamma(math.hypot(x-qx,y-qy))
                           for w,(qx,qy) in zip(weights,coords)) for x,y in coords]
            self.assertLess(max(multipliers)-min(multipliers),1e-12)

    def test_nugget_jump_diagonal_and_spherical_cutoff(self):
        a=source([(0,0,0),(2,0,10)])
        for model in (dict(LINEAR,nugget=1),dict(SPHERICAL,nugget=1,partial_sill=2)):
            self.assertEqual(ordinary_kriging(a,grid(),model)['values'],[0])
            value=ordinary_kriging(a,grid([1e-10]),model)['values'][0]
            # Limit for q -> 0+ is 10*nugget/(2*gamma(2)), not zero.
            self.assertAlmostEqual(value,10/6,places=8)
        for q in (math.nextafter(4,0),4,math.nextafter(4,math.inf)):
            self.assertAlmostEqual(ordinary_kriging(a,grid([q]),SPHERICAL)['values'][0],5,places=12)
        self.assertAlmostEqual(ordinary_kriging(a,grid([3.5]),SPHERICAL)['values'][0],5.4296875,places=12)
        self.assertEqual(ordinary_kriging(a,grid([40]),SPHERICAL)['values'],[5])
        # Linear has no artificial cutoff/plateau: weights retain the closer
        # endpoint outside a collinear pair, unlike a saturated spherical model.
        self.assertAlmostEqual(ordinary_kriging(a,grid([40]),LINEAR)['values'][0],10,places=12)

    def test_scaling_constants_twelve_neighbors(self):
        for model in (LINEAR,SPHERICAL):
            for scale in (1e-100,1,1e100):
                m=dict(model)
                if m['kind']=='linear': m['slope']=1/scale
                else: m['range']=2*scale
                value=ordinary_kriging(source([(0,0,0),(2*scale,0,10)]),grid([.5*scale]),m)['values'][0]
                wanted=2.5 if m['kind']=='linear' else 2.265625
                self.assertAlmostEqual(value,wanted,places=12)
            for amplitude in (1e-300,1e300):
                m=dict(model)
                m['slope' if m['kind']=='linear' else 'partial_sill']=amplitude
                value=ordinary_kriging(source([(0,0,0),(2,0,10)]),grid([.5]),m)['values'][0]
                self.assertAlmostEqual(value,2.5 if m['kind']=='linear' else 2.265625,places=12)
            for magnitude in (0,1e-300,1e300):
                a=source([(x,y,magnitude) for y in range(3) for x in range(4)])
                value=ordinary_kriging(a,grid([.25],[.75]),model)['values'][0]
                self.assertTrue(math.isfinite(value))
                self.assertLessEqual(abs(value-magnitude),1e-12*abs(magnitude))

    def test_neighbors_metadata_and_ownership(self):
        points=[(1,0,100),(0,1,4),(-1,0,0)]
        for order in itertools.permutations(points):
            value=ordinary_kriging(source(order),grid(),dict(SPHERICAL,range=.5),max_neighbors=2)['values'][0]
            self.assertEqual(value,2)
        a=source([(-1,0,2),(1,0,6)]); b=grid(); before=copy.deepcopy((a,b,LINEAR))
        self.assertEqual(ordinary_kriging(a,b,LINEAR,radius=math.nextafter(1,0))['values'],[None])
        result=ordinary_kriging(a,b,LINEAR,radius=1)
        self.assertEqual(result,dict(b,values=[4]))
        for key in ('shape','x','y','values'): result[key][0]=-1
        self.assertEqual((a,b,LINEAR),before)
        for key in ('crs','coordinate_unit','value_unit'):
            bad=copy.deepcopy(b); bad[key]='OTHER'
            self.assert_code(key+'_mismatch',a,bad)
        a=source([(500000,6000000,-99999)])
        self.assertEqual(ordinary_kriging(a,grid([500000],[6000000]),LINEAR,radius=0)['values'],[-99999])
        self.assertEqual(ordinary_kriging(source([(0,0,0)]),grid([5e-324]),LINEAR,radius=0)['values'],[None])

    def test_negative_weights_and_output_overflow(self):
        with localcontext() as ctx:
            ctx.prec=80
            r=Decimal(2).sqrt()
            weight=(1+2*r-Decimal(5).sqrt())/(4-r)
            wanted=float(20*weight)
        a=source([(0,0,0),(1,0,10),(0,1,10)])
        value=ordinary_kriging(a,grid([2],[2]),LINEAR)['values'][0]
        self.assertGreater(value,10)  # Valid negative weights are not clipped.
        self.assertAlmostEqual(value,wanted,places=12)
        a=source([(0,0,-1.7e308),(1,0,1.7e308),(0,1,1.7e308)])
        self.assert_code('numeric_range',a,grid([2],[2]))

    def test_invalid_models_inputs_and_precedence(self):
        a=source([(0,0,1)]); b=grid()
        for model in (None,{},dict(LINEAR,extra=1),dict(LINEAR,slope=-1),dict(LINEAR,nugget=-1),
                      dict(LINEAR,slope=0),dict(SPHERICAL,range=0),
                      dict(SPHERICAL,partial_sill=-1),dict(SPHERICAL,kind='unknown')):
            self.assert_code('invalid_model',a,b,model)
        for model in (dict(LINEAR,slope=True),dict(LINEAR,slope=float('inf')),dict(SPHERICAL,range=10**400)):
            self.assert_code('invalid_number',a,b,model)
        self.assert_code('numeric_range',a,b,dict(SPHERICAL,nugget=1e308,partial_sill=1e308))
        for bad in (None,{},dict(a,samples=()),dict(a,crs=' '),dict(a,extra=1),dict(a,samples=[None]),
                    source([(i,0,1) for i in range(257)])):
            self.assert_code('invalid_samples',bad,b)
        for key in ('x','y','value'):
            for value in (None,True,'1'):
                bad=copy.deepcopy(a); bad['samples'][0][key]=value
                self.assert_code('invalid_number',bad,b)
            for value in (float('nan'),float('inf'),10**400):
                bad=copy.deepcopy(a); bad['samples'][0][key]=value
                self.assert_code('invalid_number',bad,b)
        self.assert_code('duplicate_sample',source([(0,0,1),(-0.0,0,2)]),None)
        self.assert_code('invalid_number',source([(0,0,1),(0,0,1),(1,1,float('inf'))]),None)
        self.assert_code('invalid_grid',a,dict(b,extra=1),None)
        for options in (dict(radius=-1),dict(min_neighbors=1),
                        dict(max_neighbors=13),dict(max_neighbors=2.0),dict(min_neighbors=3,max_neighbors=2)):
            self.assert_code('invalid_options',a,b,**options)
        self.assert_code('invalid_number',a,b,radius=True)
        self.assert_code('invalid_number',a,b,min_neighbors=True)
        self.assert_code('invalid_number',a,b,radius=float('inf'))
        self.assert_code('numeric_range',source([(-1e308,0,0),(1e308,0,1)]),grid([-1e308]),radius=0)
