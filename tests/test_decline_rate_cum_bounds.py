"""Independent Decimal/noisy oracles for declared fixed-b rate/cumulative fits."""
import copy
from decimal import Decimal,ROUND_DOWN,localcontext
import json
import math
from pathlib import Path
import unittest

from wellkit._kernels.decline.classic_rate_cumulative_bounds import RateCumulativeError,fit_rate_cumulative

FIXTURE=Path(__file__).resolve().parents[1]/'specs/cases/decline-rate-cum-bounds.json'


def pairs(ns,qs): return [dict(cumulative_bbl=n,rate_bbl_day=q) for n,q in zip(ns,qs)]
def fit(data,b,origin=0):
    return fit_rate_cumulative(data,fixed_b=b,cumulative_origin_bbl=origin,rate_unit='bbl/d',cumulative_unit='bbl')

def oracle(data,b,origin=0):
    # Different formulation: regress unnormalized q**(1-b) or log(q),
    # entirely in Decimal. No normalized exp-minus-one or Fraction regression.
    with localcontext() as ctx:
        ctx.prec=120
        D=Decimal.from_float; db=D(float(b)); p=1-db
        xs=[D(float(row['cumulative_bbl']))-D(float(origin)) for row in data]
        qs=[D(float(row['rate_bbl_day'])) for row in data]
        ys=[q.ln() if p==0 else q**p for q in qs]
        mx=sum(xs)/len(xs); my=sum(ys)/len(ys)
        slope=sum((x-mx)*(y-my) for x,y in zip(xs,ys))/sum((x-mx)**2 for x in xs)
        a=my-slope*mx
        q0=a.exp() if p==0 else a**(1/p)
        d=-slope*q0 if p==0 else -slope*q0**db/p
        rates=[(a+slope*x).exp() if p==0 else (a+slope*x)**(1/p) for x in xs]
        ref=max(qs)
        denominator=1 if p==0 else p*ref**p
        loss=sum(((y-(a+slope*x))/denominator)**2 for x,y in zip(xs,ys))
        return float(q0),float(d),list(map(float,rates)),float(loss)


class RateCumFixedBTests(unittest.TestCase):
    def close(self,a,b,tolerance=2e-12):
        self.assertTrue(math.isfinite(a))
        self.assertLessEqual(abs(a-b),tolerance*abs(b) if b else 1e-25)

    def assert_code(self,code,data,b=1,**kwargs):
        args=dict(fixed_b=b,cumulative_origin_bbl=0,rate_unit='bbl/d',cumulative_unit='bbl');args.update(kwargs)
        with self.assertRaises(RateCumulativeError) as caught:
            fit_rate_cumulative(data,**args)
        self.assertEqual(caught.exception.code,code)

    def test_fixture_public_api(self):
        cases=json.loads(FIXTURE.read_text())['cases']
        self.assertEqual(len(cases),14)
        for case in cases:
            with self.subTest(case=case['id']):
                data=case['input'];before=copy.deepcopy(data)
                if 'error' in case['expected']:
                    with self.assertRaises(RateCumulativeError) as caught: fit_rate_cumulative(**data)
                    self.assertEqual(caught.exception.code,case['expected']['error'].lower())
                else:
                    actual=fit_rate_cumulative(**data)
                    for key,wanted in case['expected']['parameters'].items(): self.close(actual[key],wanted)
                    for q,row in zip(actual['fitted_rates_bbl_day'],data['pairs']): self.close(q,row['rate_bbl_day'])
                self.assertEqual(data,before)

    def test_independent_noisy_oracle_all_families(self):
        data=pairs([0,10,47,200],[100,95,71,30])
        for b in (0,.1,.25,.5,.8,.99,1):
            with self.subTest(b=b):
                expected=oracle(data,b);actual=fit(data,b)
                self.close(actual['q0_bbl_day'],expected[0])
                self.close(actual['decline_per_day'],expected[1])
                for a,w in zip(actual['fitted_rates_bbl_day'],expected[2]): self.close(a,w)
                self.close(actual['objective_value'],expected[3])
                self.assertEqual(actual['objective_unit'],'1')
                self.assertEqual(actual['transform_reference_rate_bbl_day'],100)

    def test_harmonic_limit_continuity_and_arps_identity(self):
        data=pairs([0,100,200,300],[64,32,16,8]);harmonic=fit(data,1)
        for b,tolerance in ((.999,3e-3),(.999999,3e-6),(math.nextafter(1,0),2e-12)):
            actual=fit(data,b)
            self.close(actual['q0_bbl_day'],harmonic['q0_bbl_day'],tolerance)
            self.close(actual['decline_per_day'],harmonic['decline_per_day'],tolerance)
        # Independent time elimination with high-precision data, then binary64
        # input: N=q0/D*log(1+D*t), q=q0/(1+D*t), harmonic.
        with localcontext() as ctx:
            ctx.prec=100
            q0=Decimal(100);d=Decimal('.02')
            rows=[]
            for t in (0,7,50,200):
                base=1+d*t
                rows.append(dict(cumulative_bbl=float(q0/d*base.ln()),rate_bbl_day=float(q0/base)))
        actual=fit(rows,1)
        self.close(actual['q0_bbl_day'],100)
        self.close(actual['decline_per_day'],.02)
        for row,pred in zip(rows,actual['fitted_rates_bbl_day']): self.close(pred,row['rate_bbl_day'])

    def test_extreme_rates_origin_and_parameter_scales(self):
        for b in (.1,.75,.999999,1):
            data=pairs([0,10000],[1e300,1e-300])
            result=fit(data,b)
            self.close(result['q0_bbl_day'],1e300)
            self.close(result['fitted_rates_bbl_day'][1],1e-300)
            self.assertTrue(result['decline_per_day']>0)
        data=pairs([0,1,2],[10,8,6])
        for b in (.25,.8,1):
            baseline=fit(data,b);origin=2**50
            shifted=fit(pairs([origin,origin+1,origin+2],[10,8,6]),b,origin)
            self.assertEqual(shifted['fitted_rates_bbl_day'],baseline['fitted_rates_bbl_day'])
            self.assertEqual(shifted['decline_per_day'],baseline['decline_per_day'])
        for value in (5e-324,1e308):
            result=fit(pairs([0,1],[value,value]),1)
            self.assertEqual(result['q0_bbl_day'],value)
            self.assertEqual(result['decline_per_day'],0)
        self.assert_code('unrepresentable_result',pairs([0,1e308],[2e-300,1e-300]),1)

    def test_exponential_and_half_cases_of_the_retired_classic_fit(self):
        # Cases ported from the retired b in {0, 1/2} module; the normalized
        # objective is the old sqrt-rate SSE scaled by 4/q_ref.
        exact=fit(pairs([0,2000,5000,7500],[100,64,25,6.25]),.5)
        self.assertEqual((exact['q0_bbl_day'],exact['decline_per_day'],exact['rate_sse']),(100,.02,0))
        self.assertEqual(exact['fitted_rates_bbl_day'],[100,64,25,6.25])
        exponential=fit(pairs([0,5000,7500],[100,50,25]),0)
        self.assertEqual((exponential['q0_bbl_day'],exponential['decline_per_day']),(100,.01))
        data=pairs([0,1,2],[100,64,49]);before=copy.deepcopy(data)
        new=fit(data,.5)
        self.close(new['q0_bbl_day'],3481/36)
        self.close(new['decline_per_day'],29.5)
        self.close(new['objective_value'],(1/6)/25)
        for b in (0,.5):
            original=fit(pairs([0,1,2],[10,8,6]),b);origin=2**50
            shifted=fit(pairs([origin,origin+1,origin+2],[10,8,6]),b,origin)
            self.assertEqual(shifted['decline_per_day'],original['decline_per_day'])
            for scale in (1e-100,1e100):
                self.close(fit(pairs([0,scale,2*scale],[10,8,6]),0)['decline_per_day']*scale,2)
            constant=fit(pairs([0,1],[4,4]),b)
            self.assertEqual((constant['q0_bbl_day'],constant['decline_per_day']),(4,0))
            self.assert_code('non_declining_fit',pairs([0,1],[1,4]),b)
            self.assert_code('non_positive_fit',pairs([0,1,2,3],[100,1,1,1]),b)
        tiny=fit(pairs([0,1],[5e-324,5e-324]),0)
        self.assertEqual((tiny['q0_bbl_day'],tiny['decline_per_day']),(5e-324,0))
        self.assert_code('non_finite_result',pairs([1e308,math.nextafter(1e308,math.inf)],[1e308,5e307]),0)
        new['fitted_rates_bbl_day'][0]=-1
        self.assertEqual(data,before)
        tiny=fit(pairs([0,1,2],[1e-300,9e-301,6e-301]),.8)
        self.assertTrue(any(tiny['residuals_bbl_day']))
        self.assertEqual(tiny['rate_sse'],0)
        self.assertTrue(tiny['diagnostic_underflow']['rate_sse'])
        baseline=fit(data,.8)
        with localcontext() as caller:
            caller.prec=7;caller.rounding=ROUND_DOWN;caller.Emax=9
            self.assertEqual(fit(data,.8),baseline)

    def test_validation_physical_limits_and_units(self):
        data=pairs([0,1],[2,1])
        for b in (-1,1.1): self.assert_code('unsupported_b',data,b)
        for b in (True,None,'1'): self.assert_code('invalid_input',data,b)
        for b in (float('inf'),float('nan')): self.assert_code('non_finite_input',data,b)
        self.assert_code('invalid_origin',data,cumulative_origin_bbl=-1)
        self.assert_code('invalid_domain',data,cumulative_origin_bbl=1)
        self.assert_code('invalid_domain',pairs([0,1],[1,0]))
        self.assert_code('degenerate_fit',pairs([1,1],[2,1]))
        self.assert_code('invalid_cumulative_order',pairs([1,0],[2,1]))
        self.assert_code('non_declining_fit',pairs([0,1],[1,2]),.9)
        for bad in (None,[],data[:1],data*513,[dict(data[0],extra=1),data[1]]): self.assert_code('invalid_pairs',bad)
        for key in ('cumulative_bbl','rate_bbl_day'):
            bad=copy.deepcopy(data);bad[0][key]=float('inf')
            self.assert_code('non_finite_input',bad)
            bad[0][key]=None;self.assert_code('invalid_input',bad)
        self.assert_code('unit_mismatch',None,rate_unit='bbl/month')
