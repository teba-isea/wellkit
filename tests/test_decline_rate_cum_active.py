"""Analytic active-bound oracles, distinct from post-fit parameter clipping."""
import copy
from decimal import Decimal,localcontext
import json
import math
from pathlib import Path
import unittest

from petro_methods._kernels.decline.classic_rate_cumulative_active import RateCumulativeError,fit_rate_cumulative
from petro_methods._kernels.decline.classic_rate_cumulative_bounds import fit_rate_cumulative as free_fit

FIXTURE=Path(__file__).resolve().parents[1]/'specs/cases/decline-rate-cum-active.json'


def pairs(ns,qs): return [dict(cumulative_bbl=n,rate_bbl_day=q) for n,q in zip(ns,qs)]
def call(data,b=0,qbounds=None,dbounds=None,floor=.1,origin=0):
    return fit_rate_cumulative(data,fixed_b=b,cumulative_origin_bbl=origin,rate_unit='bbl/d',cumulative_unit='bbl',
                              q0_bounds_bbl_day=[1,1000] if qbounds is None else qbounds,
                              decline_bounds_per_day=dbounds,minimum_fitted_rate_bbl_day=floor)


class RateCumActiveTests(unittest.TestCase):
    def close(self,a,b):
        self.assertTrue(math.isfinite(a))
        self.assertLessEqual(abs(a-b),2e-12*abs(b) if b else 1e-25)

    def test_fixture_public_api(self):
        cases=json.loads(FIXTURE.read_text())['cases']
        self.assertEqual(len(cases),12)
        for case in cases:
            with self.subTest(case=case['id']):
                data=case['input'];before=copy.deepcopy(data)
                if 'error' in case['expected']:
                    with self.assertRaises(RateCumulativeError) as caught: fit_rate_cumulative(**data)
                    self.assertEqual(caught.exception.code,case['expected']['error'])
                else:
                    result=fit_rate_cumulative(**data);expected=case['expected']
                    for key in ('q0_bbl_day','decline_per_day'): self.close(result[key],expected[key])
                    for actual,wanted in zip(result['fitted_rates_bbl_day'],expected['fitted_rates_bbl_day']): self.close(actual,wanted)
                    self.assertEqual(set(result['active_constraints']),set(expected['active_constraints']))
                    self.assertEqual(result['solver'],'exact_convex_active_set')
                    self.assertTrue(all(q>=data['minimum_fitted_rate_bbl_day'] for q in result['fitted_rates_bbl_day']))
                self.assertEqual(data,before)

    def test_active_solution_beats_clipping_in_two_families(self):
        data=pairs([0,1,2],[10,9,6]);result=call(data,qbounds=[1,9],dbounds=[0,3])
        # q0=9 active implies optimal D=sum x*(9-q)/sum x²=6/5.
        # Clipping free q0=31/3 to 9 but retaining D=2 gives SSE=6.
        self.close(result['rate_sse'],2.8)
        self.assertLess(result['rate_sse'],6)
        data=pairs([0,1,2],[100,64,49]);result=call(data,.5,[1,81])
        # sqrt(q0)=9 active, B=sum x*(9-sqrt(q))/sum x²=1;
        # D=2*A*B=18, rather than the clipped unconstrained D=29.5.
        self.close(result['decline_per_day'],18)
        self.close(result['objective_value'],.04)
        clipped_rates=[(9-29.5*x/18)**2 for x in (0,1,2)]
        clipped_loss=sum((math.sqrt(row['rate_bbl_day'])-math.sqrt(q))**2/25
                         for row,q in zip(data,clipped_rates))
        self.assertGreater(clipped_loss,result['objective_value'])

    def test_independent_fixed_q0_noisy_oracle_all_families(self):
        data=pairs([0,10,47,200],[100,95,71,30])
        for b in (.1,.5,.8,1):
            for upper in (.1,10):
                result=call(data,b,[80,80],[0,upper],floor=1)
                with localcontext() as context:
                    context.prec=120
                    D=Decimal.from_float;p=1-D(b);q0=Decimal(80)
                    xs=list(map(Decimal,[0,10,47,200]));qs=list(map(Decimal,[100,95,71,30]))
                    if p:
                        a=q0**p;ys=[q**p for q in qs]
                        slope=sum(x*(a-y) for x,y in zip(xs,ys))/sum(x*x for x in xs)
                        nominal=slope*q0**D(b)/p
                    else:
                        a=q0.ln();ys=[q.ln() for q in qs]
                        slope=sum(x*(a-y) for x,y in zip(xs,ys))/sum(x*x for x in xs)
                        nominal=slope*q0
                    # Exact one-dimensional quadratic minimization on a D interval.
                    nominal=min(D(upper),max(Decimal(0),nominal))
                    if p:
                        slope=p*nominal/q0**D(b)
                        expected=[(a-slope*x)**(1/p) for x in xs]
                    else:
                        expected=[(a-nominal*x/q0).exp() for x in xs]
                self.close(result['decline_per_day'],float(nominal))
                for actual,wanted in zip(result['fitted_rates_bbl_day'],expected): self.close(actual,float(wanted))

    def test_inactive_agrees_with_free_fit_and_continuity(self):
        data=pairs([0,10,47,200],[100,95,71,30])
        for b in (0,.25,.75,.999999,1):
            free=free_fit(data,fixed_b=b,cumulative_origin_bbl=0,rate_unit='bbl/d',cumulative_unit='bbl')
            bounded=call(data,b,[.01,10000],floor=.001)
            self.close(bounded['q0_bbl_day'],free['q0_bbl_day'])
            self.close(bounded['decline_per_day'],free['decline_per_day'])
            self.assertEqual(bounded['active_constraints'],[])
        harmonic=call(data,1,[80,80],[0,.1],floor=1)
        near=call(data,math.nextafter(1,0),[80,80],[0,.1],floor=1)
        for q,r in zip(harmonic['fitted_rates_bbl_day'],near['fitted_rates_bbl_day']): self.close(q,r)

    def test_fixed_boxes_empty_sets_and_floor_without_postprocessing(self):
        data=pairs([0,1,2],[10,8,1]);result=call(data,qbounds=[1,20],floor=3)
        self.close(result['q0_bbl_day'],10.6);self.close(result['decline_per_day'],3.8)
        self.assertEqual(result['fitted_rates_bbl_day'][-1],3)
        # Degenerate rectangle: a single feasible parameter pair is admissible.
        result=call(pairs([0,1],[9,7]),qbounds=[8,8],dbounds=[1,1],floor=1)
        self.assertEqual((result['q0_bbl_day'],result['decline_per_day']),(8,1))
        for kwargs in (dict(qbounds=[1,2],floor=3),dict(qbounds=[1,2],dbounds=[1,2],floor=1)):
            with self.assertRaises(RateCumulativeError) as caught: call(pairs([0,10],[2,1]),**kwargs)
            self.assertEqual(caught.exception.code,'INFEASIBLE_CONSTRAINTS')

    def test_validation_extremes_units_and_no_mutation(self):
        data=pairs([0,1,2],[10,9,6]);before=copy.deepcopy(data)
        origin=2**50
        shifted=call(pairs([origin,origin+1,origin+2],[10,9,6]),qbounds=[1,9],dbounds=[0,3],origin=origin)
        self.close(shifted['decline_per_day'],1.2)
        for b in (.5,1):
            for value in (5e-324,1e-300,1e300):
                result=call(pairs([0,1],[value,value]),b,[value,value],floor=value if value==5e-324 else value/10)
                self.assertEqual(result['q0_bbl_day'],value)
                self.assertEqual(result['decline_per_day'],0)
        result=call(data,qbounds=[1,9],dbounds=[0,3]);result['constraints']['q0_bounds_bbl_day'][0]=-1
        self.assertEqual(data,before)
        for kwargs in (dict(qbounds=[0,10]),dict(qbounds=[10,1]),dict(dbounds=[-1,2]),dict(floor=0)):
            with self.assertRaises(RateCumulativeError) as caught: call(data,**kwargs)
            self.assertEqual(caught.exception.code,'INVALID_CONSTRAINTS')
        with self.assertRaises(RateCumulativeError) as caught: call(data,.5,[1,100],[0,1])
        self.assertEqual(caught.exception.code,'UNSUPPORTED_CONSTRAINTS')
        bad=copy.deepcopy(data);bad[0]['rate_bbl_day']=float('inf')
        with self.assertRaises(RateCumulativeError) as caught: call(bad)
        self.assertEqual(caught.exception.code,'NON_FINITE_INPUT')
        with self.assertRaises(RateCumulativeError) as caught:
            fit_rate_cumulative(data,fixed_b=0,cumulative_origin_bbl=0,rate_unit='bbl/month',cumulative_unit='bbl',
                                q0_bounds_bbl_day=[1,9],minimum_fitted_rate_bbl_day=.1)
        self.assertEqual(caught.exception.code,'UNIT_MISMATCH')
