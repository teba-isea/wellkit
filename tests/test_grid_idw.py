"""Public IDW acceptance with synthetic constants and independent references."""
import copy
from decimal import Decimal, localcontext
import itertools
import json
import math
from pathlib import Path
import unittest

from wellkit._kernels.grid.idw import GridError, interpolate_idw

FIXTURE = Path(__file__).resolve().parents[1] / 'specs/cases/grid-idw.json'


def source(points):
    return dict(crs='SYNTHETIC:CARTESIAN', coordinate_unit='m', value_unit='u',
                samples=[dict(x=x,y=y,value=v) for x,y,v in points])


def grid(x=None, y=None):
    x = [0] if x is None else x
    y = [0] if y is None else y
    return dict(shape=[len(y),len(x)], x=x, y=y, values=[None]*(len(x)*len(y)),
                crs='SYNTHETIC:CARTESIAN', coordinate_unit='m', value_unit='u')


def reject_constant(token):
    raise ValueError(token)


class GridIDWTests(unittest.TestCase):
    def assert_code(self, code, a, b, **options):
        with self.assertRaises(GridError) as caught:
            interpolate_idw(a,b,**options)
        self.assertEqual(caught.exception.code, code)
        self.assertTrue(caught.exception.field)
        self.assertIn("Expected ", str(caught.exception))

    def test_fixture_public_api(self):
        cases = json.loads(FIXTURE.read_text(), parse_constant=reject_constant)['cases']
        self.assertEqual(len(cases),20)
        self.assertEqual(len({c['id'] for c in cases}),20)
        for case in cases:
            with self.subTest(case=case['id']):
                data=case['input']; a=data['source']; b=data['destination']; options=data['options']
                before=copy.deepcopy((a,b,options))
                if 'error' in case['expected']:
                    self.assert_code(case['expected']['error'],a,b,**options)
                else:
                    actual=interpolate_idw(a,b,**options); expected=case['expected']['grid']
                    self.assertEqual(actual.keys(),expected.keys())
                    for key in actual.keys()-{'values'}:
                        self.assertEqual(actual[key],expected[key])
                    self.assertEqual(len(actual['values']),len(expected['values']))
                    for value,wanted in zip(actual['values'],expected['values']):
                        if wanted is None or wanted == 0:
                            self.assertEqual(value,wanted)
                        else:
                            self.assertTrue(math.isfinite(value))
                            self.assertLessEqual(abs(value-wanted),1e-12*abs(wanted))
                    for key in ('shape','x','y','values'):
                        self.assertIsNot(actual[key],b[key])
                self.assertEqual((a,b,options),before)

    def test_permutations_and_radius_boundary(self):
        points=[(-1,0,10),(0,-1,20),(0,1,30),(1,0,100)]
        for order in itertools.permutations(points):
            self.assertEqual(interpolate_idw(source(order),grid(),max_neighbors=2)['values'],[15])
        a=source([(1,0,10),(2,0,20)])
        self.assertEqual(interpolate_idw(a,grid(),radius=math.nextafter(1,0))['values'],[None])
        self.assertEqual(interpolate_idw(a,grid(),radius=1)['values'],[10])
        self.assertEqual(interpolate_idw(a,grid(),radius=2,min_neighbors=2)['values'],[12])

    def test_extreme_distance_ratios_with_small_power(self):
        a=source([(5e-324,0,10),(1e308,0,20)])
        with localcontext() as context:
            context.prec=80
            power=Decimal.from_float(0.001)
            w=(Decimal.from_float(5e-324)/Decimal.from_float(1e308))**power
            wanted=float((Decimal(10)+20*w)/(1+w))
        actual=interpolate_idw(a,grid(),exponent=0.001)['values'][0]
        self.assertAlmostEqual(actual,wanted,places=12)
        # Underflowed distant weight still counts toward geometric support.
        self.assertEqual(interpolate_idw(a,grid(),exponent=1e308,min_neighbors=2)['values'],[10])
        self.assertEqual(interpolate_idw(source([(1e-200,0,10),(2e-200,0,20)]),grid())['values'],[12])
        self.assertEqual(interpolate_idw(source([(1e200,0,10),(2e200,0,20)]),grid())['values'],[12])

    def test_metadata_ownership_and_exact_sample(self):
        a=source([(500000.1,6000000,0),(500000.2,6000000,10)])
        b=grid([500000.1],[6000000]); b['values']=[999]
        before=copy.deepcopy((a,b))
        result=interpolate_idw(a,b,min_neighbors=99)
        self.assertEqual(result,dict(b,values=[0]))
        for key in ('shape','x','y','values'):
            result[key][0]=-1
        self.assertEqual((a,b),before)
        for key in ('crs','coordinate_unit','value_unit'):
            bad=copy.deepcopy(b); bad[key]='OTHER'
            self.assert_code(key+'_mismatch',a,bad)
        # No tolerance moves a destination center onto an exact sample.
        a=source([(0,0,1)])
        self.assertEqual(interpolate_idw(a,grid([5e-324]),radius=0)['values'],[None])

    def test_invalid_options(self):
        a=source([(0,0,1)]); b=grid()
        for key,values in {
            'exponent':[0,-1,True,'2',None], 'radius':[-1,True,'1'],
            'min_neighbors':[0,-1,True,1.0,None], 'max_neighbors':[0,-1,True,1.0],
        }.items():
            for value in values:
                with self.subTest(key=key,value=value):
                    code = 'invalid_options'
                    if key in ('exponent', 'radius') and type(value) not in (int, float):
                        code = 'invalid_number'
                    self.assert_code(code,a,b,**{key:value})
        self.assert_code('invalid_options',a,b,min_neighbors=3,max_neighbors=2)
        for key in ('exponent','radius'):
            for value in (float('nan'),float('inf'),10**400):
                self.assert_code('invalid_number',a,b,**{key:value})

    def test_invalid_samples_and_validation_precedence(self):
        a=source([(0,0,1)]); b=grid()
        for bad in (None,[],{},dict(a,extra=1),dict(a,samples=()),
                    dict(a,samples=[None]),dict(a,samples=[dict(x=0,y=0,value=1,extra=1)]),
                    dict(a,crs=' '),dict(a,coordinate_unit=1)):
            self.assert_code('invalid_samples',bad,b)
        for key in ('x','y','value'):
            for value in (None,True,'1'):
                bad=copy.deepcopy(a); bad['samples'][0][key]=value
                self.assert_code('invalid_number',bad,b)
            for value in (float('nan'),float('inf'),-float('inf'),10**400):
                bad=copy.deepcopy(a); bad['samples'][0][key]=value
                self.assert_code('invalid_number',bad,b,radius=0)
        # Validate every sample before duplicate checking, even beyond radius.
        bad=source([(0,0,1),(0,0,1),(100,100,float('inf'))])
        self.assert_code('invalid_number',bad,None)
        self.assert_code('duplicate_sample',source([(0,0,1),(-0.0,0,1)]),None)
        self.assert_code('invalid_grid',a,dict(b,values=[float('inf')],shape=[0,1]))
        self.assert_code('invalid_number',a,dict(b,values=[float('inf')]),exponent=-1)
        # Overflow cannot be concealed by exact hit, radius or missing support.
        bad=source([(-1e308,0,1),(1e308,0,2)])
        self.assert_code('numeric_range',bad,grid([-1e308]),radius=0,min_neighbors=99)


if __name__ == '__main__':
    unittest.main()
