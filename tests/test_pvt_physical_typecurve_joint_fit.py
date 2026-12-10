import json
import math
from dataclasses import FrozenInstanceError, asdict
from decimal import Decimal as D, localcontext
from pathlib import Path
import unittest

from petro_methods._kernels.pvt.physical_typecurve_fit import PhysicalFitError, RateObservation, fit_storage
from petro_methods._kernels.pvt.physical_typecurve_joint_fit import fit_productivity_storage
from petro_methods._kernels.pvt.vertical_pss import VerticalPSS

FIXTURE = Path(__file__).resolve().parents[1]/'specs/cases/pvt-physical-typecurve-joint-fit.json'


class JointFitTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(FIXTURE.read_text())
        self.geometry = VerticalPSS(**self.data['geometry'])
        self.j = self.data['true_productivity_m3_per_pa_s']
        self.s = self.data['true_storage_m3_per_pa']
        self.rows = [RateObservation(*r) for r in self.data['observations']]
        self.options = {k:self.data[k] for k in ('initial_pressure_pa','bottomhole_pressure_pa',
                        'productivity_bounds','storage_bounds','fit_start_s','fit_stop_s')}
        self.options.update(geometry=self.geometry, **self.data['units'])

    def call(self, rows=None, **kwargs):
        return fit_productivity_storage(self.rows if rows is None else rows, **(self.options|kwargs))

    def test_exact_independent_two_point_recovery_and_balance(self):
        before = asdict(self.geometry), list(self.rows)
        result = self.call(iter(self.rows))
        # Independent inverse from two exact exponential samples, no optimization.
        a,b = self.rows[:2]
        decay = math.log(a.rate_m3_per_s/b.rate_m3_per_s)/(b.time_s-a.time_s)
        j = a.rate_m3_per_s*math.exp(decay*a.time_s)/1e7
        self.assertAlmostEqual(result.productivity_m3_per_pa_s/j,1,delta=2e-9)
        self.assertAlmostEqual(result.storage_m3_per_pa/(j/decay),1,delta=2e-9)
        self.assertAlmostEqual(result.geometry.permeability_m2/2e-13,1,delta=2e-9)
        self.assertEqual(result.reference_geometry,self.geometry)
        dimensions = asdict(result.geometry)
        dimensions.pop('permeability_m2'); dimensions.pop('productivity_m3_per_pa_s')
        reference = asdict(self.geometry)
        reference.pop('permeability_m2'); reference.pop('productivity_m3_per_pa_s')
        self.assertEqual(dimensions,reference)
        self.assertEqual(before,(asdict(self.geometry),self.rows))
        self.assertEqual(result,self.call(reversed(self.rows)))
        self.assertEqual(result.excluded_count,4)
        self.assertEqual(len(result.observations),6)
        self.assertEqual(result.active_bounds,())
        self.assertEqual(result.status,'interior')
        self.assertTrue(result.informative)
        self.assertLess(result.sse_m6_per_s2,1e-23)
        times = [0]+[r.time_s for r in self.rows[:6]]
        states = result.forecast(times)
        for i,state in enumerate(states):
            self.assertAlmostEqual(state.rate_m3_per_s/(self.j*1e7/2**i),1,delta=2e-9)
            self.assertAlmostEqual(state.average_pressure_pa,1e7+1e7/2**i,delta=.01)
            self.assertAlmostEqual(state.cumulative_m3,20*(1-1/2**i),delta=1e-7)
            self.assertAlmostEqual(state.cumulative_m3,
                result.storage_m3_per_pa*(2e7-state.average_pressure_pa),delta=1e-12)
        self.assertEqual(tuple(states[1:]),result.modeled_states)
        self.assertEqual(result.forecast(times),result.geometry.forecast(times,initial_pressure_pa=2e7,
                         bottomhole_pressure_pa=1e7,storage_m3_per_pa=result.storage_m3_per_pa,
                         pressure_unit='Pa',volume_unit='m3',time_unit='s'))
        with self.assertRaises(FrozenInstanceError):
            result.storage_m3_per_pa = 0
        # Existing one-parameter entry point remains available and unchanged.
        one = fit_storage(self.rows,geometry=result.geometry,initial_pressure_pa=2e7,bottomhole_pressure_pa=1e7,
                          bounds_m3_per_pa=self.data['storage_bounds'],fit_start_s=1,
                          fit_stop_s=self.data['fit_stop_s'],pressure_unit='Pa',volume_unit='m3',time_unit='s',
                          rate_unit='m3/s',storage_unit='m3/Pa')
        self.assertAlmostEqual(one.storage_m3_per_pa/self.s,1,delta=2e-9)

    def test_noisy_independent_decimal_profile_stationary_oracle(self):
        rows = [RateObservation(r.time_s,r.rate_m3_per_s*f)
                for r,f in zip(self.rows,self.data['noise_multipliers'])]
        result = self.call(rows)
        with localcontext() as ctx:
            ctx.prec = 70
            t = [D.from_float(r.time_s) for r in rows]
            y = [D.from_float(r.rate_m3_per_s) for r in rows]
            def profile(lam):
                e = [(-lam*v).exp() for v in t]
                amplitude = sum(v*w for v,w in zip(y,e))/sum(v*v for v in e)
                q = [amplitude*v for v in e]
                # Stationarity after eliminating unconstrained linear amplitude.
                derivative = sum((a-b)*a*v for a,b,v in zip(q,y,t))
                return derivative, amplitude
            lo,hi = D.from_float(self.j/self.s)*D('.8'),D.from_float(self.j/self.s)*D('1.2')
            self.assertGreater(profile(lo)[0],0)
            self.assertLess(profile(hi)[0],0)
            for _ in range(130):
                mid = (lo+hi)/2
                if profile(mid)[0]>0:
                    lo=mid
                else:
                    hi=mid
            lam=(lo+hi)/2
            amplitude=profile(lam)[1]
            j=amplitude/D('1e7'); s=j/lam
            sse=sum((amplitude*(-lam*v).exp()-w)**2 for v,w in zip(t,y))
        self.assertAlmostEqual(result.productivity_m3_per_pa_s/float(j),1,delta=5e-8)
        self.assertAlmostEqual(result.storage_m3_per_pa/float(s),1,delta=5e-8)
        self.assertAlmostEqual(result.sse_m6_per_s2/float(sse),1,delta=2e-12)
        self.assertAlmostEqual(result.sse_m6_per_s2,sum(r*r for r in result.residuals_m3_per_s),delta=1e-22)
        self.assertAlmostEqual(result.rmse_m3_per_s,math.sqrt(result.sse_m6_per_s2/6),delta=1e-18)
        self.assertTrue(result.informative)
        # Separate two-dimensional rectangular enumeration, no profile reduction.
        for ij in range(21):
            candidate_j=self.j*math.exp(math.log(.5)+ij*math.log(4)/20)
            for ix in range(21):
                candidate_s=self.s*math.exp(math.log(.5)+ix*math.log(4)/20)
                cost=sum((candidate_j*1e7*math.exp(-candidate_j*r.time_s/candidate_s)
                          -r.rate_m3_per_s)**2 for r in rows)
                self.assertGreaterEqual(cost+1e-20,result.sse_m6_per_s2)

    def test_each_active_constraint_and_coupled_corners(self):
        for kwargs,name in [({'productivity_bounds':(1.2*self.j,2*self.j)},'J_lower'),
                            ({'productivity_bounds':(.5*self.j,.8*self.j)},'J_upper'),
                            ({'storage_bounds':(1.3*self.s,2*self.s)},'S_lower'),
                            ({'storage_bounds':(.5*self.s,.8*self.s)},'S_upper')]:
            with self.subTest(name=name):
                result = self.call(**kwargs)
                self.assertEqual(result.active_bounds,(name,))
                self.assertEqual(result.status,'active_bounds')
                self.assertGreater(result.sse_m6_per_s2,0)
                self.assertGreaterEqual(result.productivity_m3_per_pa_s,result.productivity_bounds[0]*(1-1e-14))
                self.assertLessEqual(result.productivity_m3_per_pa_s,result.productivity_bounds[1]*(1+1e-14))
                self.assertGreaterEqual(result.storage_m3_per_pa,result.storage_bounds[0])
                self.assertLessEqual(result.storage_m3_per_pa,result.storage_bounds[1])
        for rate,expected in [(1.,('J_upper','S_upper')),(0.,('J_lower','S_lower'))]:
            rows = [RateObservation(t,rate) for t in (1,2,3,4)]
            result = self.call(rows,fit_start_s=0,fit_stop_s=5)
            self.assertEqual(result.active_bounds,expected)
            self.assertEqual(len(result.observations),4)  # zero is a measurement

    def test_weak_early_narrow_and_late_windows_and_sensitivity_oracle(self):
        for times in [(1e-10,2e-10,3e-10,4e-10),(1000,1000.00001,1000.00002,1000.00003)]:
            rows = [RateObservation(t,self.j*1e7*math.exp(-self.j*t/self.s)) for t in times]
            result = self.call(rows,fit_start_s=0,fit_stop_s=times[-1]+1)
            self.assertFalse(result.informative)
            self.assertEqual(result.status,'weak_identification')
            self.assertLess(result.decay_span,1e-3)
        times=(18000,19000,20000,21000)
        rows=[RateObservation(t,self.j*1e7*math.exp(-self.j*t/self.s)) for t in times]
        result=self.call(rows,fit_start_s=0,fit_stop_s=22000,
                         productivity_bounds=(self.j*.9,self.j*1.1),storage_bounds=(self.s*.9,self.s*1.1))
        self.assertFalse(result.informative)
        self.assertEqual(result.status,'weak_identification')
        # Check singular-value diagnostics with a separate finite-difference Jacobian.
        result=self.call()
        eps=1e-5; scale=result.diagnostic_rate_scale_m3_per_s
        cols=[]
        for parameter in ('j','s'):
            values=[]
            for row in result.observations:
                def rate(sign):
                    j=result.productivity_m3_per_pa_s*math.exp(sign*eps if parameter=='j' else 0)
                    s=result.storage_m3_per_pa*math.exp(sign*eps if parameter=='s' else 0)
                    return j*1e7*math.exp(-j*row.time_s/s)
                values.append((rate(1)-rate(-1))/(2*eps*scale))
            cols.append(values)
        a,b=cols
        aa=sum(v*v for v in a)/6; bb=sum(v*v for v in b)/6; ab=sum(v*w for v,w in zip(a,b))/6
        eigmin=(aa+bb-math.sqrt((aa-bb)**2+4*ab*ab))/2
        self.assertAlmostEqual(result.relative_sensitivity_min/math.sqrt(eigmin),1,delta=2e-9)
        self.assertGreater(result.sensitivity_ratio,1e-4)

    def test_representable_small_and_large_physical_parameters(self):
        # Same dimensionless decay, explicitly different SI parameter values.
        for j,s in [(1e-100,1e-90),(1e100,1e105)]:
            times=[s/j*x for x in (.3,.7,1.2,2.)]
            rows=[RateObservation(t,j*1e7*math.exp(-j*t/s)) for t in times]
            result=self.call(rows,productivity_bounds=(j/2,j*2),storage_bounds=(s/2,s*2),
                             fit_start_s=0,fit_stop_s=times[-1]*1.1)
            self.assertAlmostEqual(result.productivity_m3_per_pa_s/j,1,delta=5e-8)
            self.assertAlmostEqual(result.storage_m3_per_pa/s,1,delta=5e-8)
            self.assertTrue(math.isfinite(result.sse_m6_per_s2))
            self.assertTrue(result.informative)

    def test_selection_units_domains_and_extreme_rejection(self):
        first,last=self.rows[0].time_s,self.rows[4].time_s
        result=self.call(fit_start_s=first,fit_stop_s=last)
        self.assertEqual(result.observations,tuple(self.rows[:4]))
        bad=[('geometry',object(),'unsupported_geometry'),('rate_unit','bbl/day','unsupported_units'),
             ('productivity_unit','m3/(bar*day)','unsupported_units'),('volume_unit','STB','unsupported_units'),
             ('initial_pressure_pa',1e7,'invalid_pressure'),('bottomhole_pressure_pa',-1,'invalid_pressure'),
             ('fit_start_s',-1,'invalid_window'),('fit_stop_s',1,'invalid_window')]
        for key,value,code in bad:
            with self.subTest(key=key),self.assertRaisesRegex(PhysicalFitError,code):
                self.call(**{key:value})
        for key in ('productivity_bounds','storage_bounds'):
            for value in (None,[],[1],(1,1),(2,1),(0,1),(-1,2),(True,2),(1,math.inf),('1',2)):
                with self.subTest(key=key,value=value),self.assertRaisesRegex(PhysicalFitError,'invalid_bounds'):
                    self.call(**{key:value})
        for row,code in [(None,'invalid_observation'),(RateObservation(0,1),'invalid_time'),
                         (RateObservation(math.inf,1,False),'invalid_time'),(RateObservation(1,-1,False),'invalid_rate'),
                         (RateObservation(1,math.nan),'invalid_rate'),(RateObservation(1,True),'invalid_rate'),
                         (RateObservation(1,1,1),'invalid_selection')]:
            with self.assertRaisesRegex(PhysicalFitError,code):
                self.call([row])
        with self.assertRaisesRegex(PhysicalFitError,'duplicate_time'):
            self.call(self.rows+[RateObservation(self.rows[0].time_s,None,False)])
        with self.assertRaisesRegex(PhysicalFitError,'insufficient_observations'):
            self.call(self.rows[:3])
        with self.assertRaisesRegex(PhysicalFitError,'history_limit'):
            self.call([RateObservation(i,0) for i in range(1,1026)],fit_start_s=0,fit_stop_s=1026)
        for kwargs in [dict(productivity_bounds=(1e-300,1e300)),dict(storage_bounds=(1e-300,1e-299)),
                       dict(productivity_bounds=(1e-200,2e-200),storage_bounds=(1e200,2e200))]:
            with self.assertRaisesRegex(PhysicalFitError,'numerical_domain'):
                self.call(**kwargs)
        with self.assertRaisesRegex(PhysicalFitError,'numerical_domain'):
            self.call([RateObservation(t,1e308) for t in (1,2,3,4)],fit_start_s=0,fit_stop_s=5)
        # Very large rate squared cannot be reported; never return inf SSE.
        huge_geometry=VerticalPSS(**(self.data['geometry']|{'permeability_m2':1e150}))
        with self.assertRaisesRegex(PhysicalFitError,'metric_range'):
            self.call([RateObservation(t,1e160) for t in (1e-160,2e-160,3e-160,4e-160)],
                      geometry=huge_geometry,productivity_bounds=(1e150,2e150),storage_bounds=(1,2),
                      fit_start_s=0,fit_stop_s=1e-159)


if __name__=='__main__':
    unittest.main()
