"""Independent analytic fits for explicit instantaneous rate/cumulative pairs."""
import copy
from decimal import Decimal, localcontext
import json
import math
from pathlib import Path
import unittest

from petro_methods._kernels.decline.classic_rate_cumulative import RateCumulativeError, fit_rate_cumulative

FIXTURE=Path(__file__).resolve().parents[1]/'specs/cases/decline-classic-rate-cumulative.json'


def pairs(ns,qs): return [dict(cumulative_bbl=n,rate_bbl_day=q) for n,q in zip(ns,qs)]
def fit(data,origin=0,b=0):
    return fit_rate_cumulative(data,cumulative_origin_bbl=origin,rate_unit='bbl/d',cumulative_unit='bbl',fixed_b=b)
def reject_constant(token): raise ValueError(token)


class ClassicRateCumulativeTests(unittest.TestCase):
    def assert_code(self,code,data,**kwargs):
        args=dict(cumulative_origin_bbl=0,rate_unit='bbl/d',cumulative_unit='bbl',fixed_b=0)
        args.update(kwargs)
        with self.assertRaises(RateCumulativeError) as caught:
            fit_rate_cumulative(data,**args)
        self.assertEqual(caught.exception.code,code)
        self.assertEqual(str(caught.exception),code)

    def test_fixture_public_api(self):
        cases=json.loads(FIXTURE.read_text(),parse_constant=reject_constant)['cases']
        self.assertEqual(len(cases),18)
        self.assertEqual(len({c['id'] for c in cases}),18)
        for case in cases:
            with self.subTest(case=case['id']):
                data=case['input']; before=copy.deepcopy(data)
                if 'error' in case['expected']:
                    with self.assertRaises(RateCumulativeError) as caught:
                        fit_rate_cumulative(**data)
                    self.assertEqual(caught.exception.code,case['expected']['error'])
                else:
                    result=fit_rate_cumulative(**data); expected=case['expected']['result']
                    self.assertEqual(result.keys(),expected.keys())
                    for key,wanted in expected.items():
                        actual=result[key]
                        if isinstance(wanted,list):
                            self.assertEqual(len(actual),len(wanted))
                            for a,b in zip(actual,wanted): self.compare_number(a,b)
                        elif type(wanted) in (int,float): self.compare_number(actual,wanted)
                        else: self.assertEqual(actual,wanted)
                self.assertEqual(data,before)

    def compare_number(self,actual,wanted):
        if wanted==0: self.assertEqual(actual,0)
        else:
            self.assertTrue(math.isfinite(actual))
            self.assertLessEqual(abs(actual-wanted),1e-12*abs(wanted))

    def test_arps_time_elimination_is_not_monthly_volume_fitting(self):
        # q(t)=100/(1+.01*t)^2, N(t)=10000*(1-1/(1+.01*t)).
        # Exact rational times chosen so sqrt(q) and cumulative are representable.
        data=pairs([0,2000,5000,7500],[100,64,25,6.25])
        result=fit(data,b=.5)
        self.assertEqual(result['q0_bbl_day'],100)
        self.assertEqual(result['decline_per_day'],.02)
        self.assertEqual(result['rate_sse'],0)
        self.assertEqual(result['fitted_rates_bbl_day'],[100,64,25,6.25])
        # For exponential q(t)=100 exp(-.01t), N=(100-q)/.01;
        # these rate/cumulative pairs identify D directly, without supplying time.
        result=fit(pairs([0,5000,7500],[100,50,25]))
        self.assertEqual(result['q0_bbl_day'],100)
        self.assertEqual(result['decline_per_day'],.01)
        for units in (dict(rate_unit='bbl/month'),dict(cumulative_unit='bbl/d')):
            self.assert_code('UNIT_MISMATCH',data,**units)

    def test_objectives_and_normal_equations_independently(self):
        # Decimal OLS normal-equation identities on a noisy exponential fit.
        data=pairs([0,1,2],[10,9,6]); result=fit(data)
        with localcontext() as context:
            context.prec=80
            a=Decimal(31)/3; d=Decimal(2)
            residual=[Decimal(q)-(a-d*Decimal(n)) for n,q in [(0,10),(1,9),(2,6)]]
            self.assertLess(abs(sum(residual)),Decimal('1e-77'))
            self.assertLess(abs(sum(Decimal(n)*r for n,r in enumerate(residual))),Decimal('1e-77'))
            self.compare_number(result['objective_value'],float(sum(r*r for r in residual)))
        half=fit(pairs([0,1,2],[100,64,49]),b=.5)
        self.assertEqual(half['objective'],'unweighted_sqrt_rate_sse')
        self.assertEqual(half['objective_unit'],'bbl/d')
        self.assertNotAlmostEqual(half['objective_value'],half['rate_sse'])
        self.compare_number(half['objective_value'],1/6)
        self.compare_number(half['q0_bbl_day'],3481/36)
        self.compare_number(half['decline_per_day'],29.5)

    def test_origin_translation_extremes_and_no_mutation(self):
        data=pairs([0,1,2],[10,8,6]); before=copy.deepcopy(data)
        original=fit(data)
        origin=2**50
        shifted=fit(pairs([origin,origin+1,origin+2],[10,8,6]),origin=origin)
        self.assertEqual(shifted['q0_bbl_day'],original['q0_bbl_day'])
        self.assertEqual(shifted['decline_per_day'],original['decline_per_day'])
        self.assertEqual(shifted['fitted_rates_bbl_day'],original['fitted_rates_bbl_day'])
        for scale in (1e-100,1e100):
            result=fit(pairs([0,scale,2*scale],[10,8,6]))
            self.compare_number(result['decline_per_day']*scale,2)
        tiny=fit(pairs([0,1],[5e-324,5e-324]))
        self.assertEqual(tiny['q0_bbl_day'],5e-324)
        self.assertEqual(tiny['decline_per_day'],0)
        original['fitted_rates_bbl_day'][0]=-1
        self.assertEqual(data,before)

    def test_physical_constraints_and_degenerate_cases(self):
        data=pairs([0,1],[2,1])
        for b in (.25,1,-1,2): self.assert_code('UNSUPPORTED_B',data,fixed_b=b)
        self.assert_code('INVALID_ORIGIN',data,cumulative_origin_bbl=-1)
        self.assert_code('INVALID_DOMAIN',data,cumulative_origin_bbl=1)
        self.assert_code('DEGENERATE_FIT',pairs([1,1],[2,1]))
        self.assert_code('INVALID_CUMULATIVE_ORDER',pairs([0,1,1],[3,2,1]))
        for b in (0,.5):
            self.assert_code('NON_DECLINING_FIT',pairs([0,1],[1,4]),fixed_b=b)
            self.assert_code('NON_POSITIVE_FIT',pairs([0,1,2,3],[100,1,1,1]),fixed_b=b)
            constant=fit(pairs([0,1],[4,4]),b=b)
            self.assertEqual((constant['q0_bbl_day'],constant['decline_per_day']),(4,0))
        self.assert_code('NON_FINITE_RESULT',pairs([1e308,math.nextafter(1e308,math.inf)],[1e308,5e307]))

    def test_types_finiteness_order_and_no_implicit_filtering(self):
        good=pairs([0,1],[2,1])
        for data in (None,(),[],good[:1],good*513,[dict(cumulative_bbl=0,rate_bbl_day=1,extra=1),good[1]]):
            self.assert_code('INVALID_PAIRS',data)
        for key in ('cumulative_bbl','rate_bbl_day'):
            for value in (None,True,'1'):
                bad=copy.deepcopy(good); bad[0][key]=value
                self.assert_code('INVALID_INPUT',bad)
            for value in (float('nan'),float('inf'),10**400):
                bad=copy.deepcopy(good); bad[0][key]=value
                self.assert_code('NON_FINITE_INPUT',bad)
        for kwargs in (dict(fixed_b=True),dict(cumulative_origin_bbl=None)):
            self.assert_code('INVALID_INPUT',good,**kwargs)
        for kwargs in (dict(fixed_b=float('inf')),dict(cumulative_origin_bbl=float('nan'))):
            self.assert_code('NON_FINITE_INPUT',good,**kwargs)
        self.assert_code('INVALID_DOMAIN',pairs([0,1],[0,1]))
        bad=pairs([1,1],[2,float('inf')])
        self.assert_code('NON_FINITE_INPUT',bad)  # before degeneracy or null filtering
        self.assert_code('UNIT_MISMATCH',None,rate_unit='bbl/month')
