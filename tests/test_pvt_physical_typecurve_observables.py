import json
import math
from dataclasses import FrozenInstanceError, asdict
from decimal import Decimal as D, localcontext
from pathlib import Path
import unittest

from petro_methods._kernels.pvt.physical_typecurve_fit import PhysicalFitError, RateObservation, fit_storage
from petro_methods._kernels.pvt.physical_typecurve_joint_fit import fit_productivity_storage
from petro_methods._kernels.pvt.physical_typecurve_observables import (
    PressureObservation, CumulativeObservation, fit_pressure_storage,
    fit_cumulative_productivity_storage)
from petro_methods._kernels.pvt.vertical_pss import VerticalPSS

FIXTURE=Path(__file__).resolve().parents[1]/'specs/cases/pvt-physical-typecurve-observables.json'


class ObservableFitTests(unittest.TestCase):
    def setUp(self):
        self.data=json.loads(FIXTURE.read_text())
        self.j=self.data['true_productivity_m3_per_pa_s']
        self.s=self.data['true_storage_m3_per_pa']
        self.pgeom=VerticalPSS(**self.data['pressure_geometry'])
        self.cgeom=VerticalPSS(**self.data['geometry'])
        self.prows=[PressureObservation(*r) for r in self.data['pressure_observations']]
        self.crows=[CumulativeObservation(*r) for r in self.data['cumulative_observations']]
        self.common={k:self.data[k] for k in ('initial_pressure_pa','bottomhole_pressure_pa',
                    'storage_bounds','fit_start_s','fit_stop_s')}
        self.common.update(self.data['units'])

    def pressure(self, rows=None, **kw):
        opt=self.common|dict(geometry=self.pgeom,pressure_basis='absolute_reservoir_average')|kw
        return fit_pressure_storage(self.prows if rows is None else rows,**opt)

    def cumulative(self, rows=None, **kw):
        opt=self.common|dict(geometry=self.cgeom,productivity_bounds=self.data['productivity_bounds'],
                            productivity_unit='m3/(Pa*s)',volume_basis='reservoir_reference',
                            cumulative_origin='model_time_zero')|kw
        return fit_cumulative_productivity_storage(self.crows if rows is None else rows,**opt)

    def check_forecast(self, result):
        for i,state in enumerate(result.forecast([0]+[r.time_s for r in result.observations])):
            self.assertAlmostEqual(state.average_pressure_pa,1e7+1e7/2**i,delta=.01)
            self.assertAlmostEqual(state.cumulative_m3,20*(1-1/2**i),delta=1e-7)
            self.assertAlmostEqual(state.rate_m3_per_s/(self.j*1e7/2**i),1,delta=2e-9)
            self.assertAlmostEqual(state.cumulative_m3,result.storage_m3_per_pa*(2e7-state.average_pressure_pa),delta=1e-12)
        self.assertEqual(result.modeled_states,result.forecast([r.time_s for r in result.observations]))

    def test_pressure_exact_inverse_fixed_J_and_nonidentifiability(self):
        before=list(self.prows),asdict(self.pgeom)
        fit=self.pressure(iter(self.prows))
        first=self.prows[0]
        inverse=-self.j*first.time_s/math.log((first.average_pressure_pa-1e7)/1e7)
        self.assertAlmostEqual(fit.storage_m3_per_pa/inverse,1,delta=2e-9)
        self.assertEqual(fit.fitted_parameters,('S',))
        self.assertIs(fit.geometry,self.pgeom)
        self.assertIsNone(fit.productivity_bounds)
        self.assertEqual(fit.residual_unit,'Pa')
        self.assertEqual(fit.sse_unit,'Pa2')
        self.assertEqual(fit.excluded_count,4)
        self.assertTrue(fit.informative)
        self.assertEqual(fit.status,'interior')
        self.assertEqual(fit,self.pressure(reversed(self.prows)))
        self.assertEqual(before,(self.prows,asdict(self.pgeom)))
        self.check_forecast(fit)
        # Pressure data cannot distinguish a common scaling of J and S.
        scaled_geom=VerticalPSS(**(self.data['pressure_geometry']|{'permeability_m2':4e-13}))
        other=self.pressure(geometry=scaled_geom,storage_bounds=(self.s,self.s*8))
        self.assertAlmostEqual(other.storage_m3_per_pa/fit.storage_m3_per_pa,2,delta=2e-9)
        for a,b in zip(fit.modeled_states,other.modeled_states):
            self.assertAlmostEqual(a.average_pressure_pa,b.average_pressure_pa,delta=1e-7)
            self.assertAlmostEqual(b.cumulative_m3/a.cumulative_m3,2,delta=2e-9)
        with self.assertRaises(TypeError):
            self.pressure(productivity_bounds=self.data['productivity_bounds'])
        with self.assertRaises(FrozenInstanceError):
            fit.storage_m3_per_pa=0

    def test_cumulative_exact_two_sample_inverse_and_preserved_rate_APIs(self):
        before=list(self.crows),asdict(self.cgeom)
        fit=self.cumulative()
        n1,n2=self.crows[:2]
        e=n2.cumulative_m3/n1.cumulative_m3-1
        decay=-math.log(e)/n1.time_s
        storage=n1.cumulative_m3/(1e7*(1-e))
        self.assertAlmostEqual(fit.storage_m3_per_pa/storage,1,delta=2e-9)
        self.assertAlmostEqual(fit.productivity_m3_per_pa_s/(storage*decay),1,delta=2e-9)
        self.assertAlmostEqual(fit.geometry.permeability_m2/2e-13,1,delta=2e-9)
        self.assertEqual(fit.fitted_parameters,('J','S'))
        self.assertEqual(fit.residual_unit,'m3')
        self.assertEqual(fit.sse_unit,'m6')
        self.assertEqual(fit.excluded_count,4)
        self.assertTrue(fit.informative)
        self.assertEqual(fit.active_bounds,())
        self.assertEqual(fit,self.cumulative(reversed(self.crows)))
        self.assertEqual(before,(self.crows,asdict(self.cgeom)))
        self.check_forecast(fit)
        a,b=asdict(fit.geometry),asdict(self.cgeom)
        for key in ('permeability_m2','productivity_m3_per_pa_s'):
            a.pop(key);b.pop(key)
        self.assertEqual(a,b)
        rates=[RateObservation(r.time_s,self.j*1e7*math.exp(-self.j*r.time_s/self.s)) for r in self.crows[:6]]
        opts={k:v for k,v in self.common.items() if k!='storage_bounds'}
        opts.update(rate_unit='m3/s')
        one=fit_storage(rates,geometry=fit.geometry,bounds_m3_per_pa=self.data['storage_bounds'],**opts)
        joint=fit_productivity_storage(rates,geometry=self.cgeom,storage_bounds=self.data['storage_bounds'],
              productivity_bounds=self.data['productivity_bounds'],productivity_unit='m3/(Pa*s)',**opts)
        self.assertAlmostEqual(one.storage_m3_per_pa/self.s,1,delta=2e-9)
        self.assertAlmostEqual(joint.storage_m3_per_pa/self.s,1,delta=2e-9)

    def test_pressure_noisy_independent_decimal_stationarity(self):
        rows=[PressureObservation(r.time_s,r.average_pressure_pa+noise)
              for r,noise in zip(self.prows,self.data['pressure_noise_pa'])]
        fit=self.pressure(rows)
        with localcontext() as ctx:
            ctx.prec=70
            j=D.from_float(self.pgeom.productivity_m3_per_pa_s)
            def profile(s):
                total=D(0);sse=D(0)
                for r in rows:
                    x=j*D.from_float(r.time_s)/s
                    p=D('1e7')+D('1e7')*(-x).exp()
                    residual=p-D.from_float(r.average_pressure_pa)
                    total+=residual*D('1e7')*(-x).exp()*x
                    sse+=residual**2
                return total,sse
            low,high=D('1.6e-6'),D('2.4e-6')
            self.assertLess(profile(low)[0],0);self.assertGreater(profile(high)[0],0)
            for _ in range(120):
                mid=(low+high)/2
                if profile(mid)[0]<0:low=mid
                else:high=mid
            expected=(low+high)/2
            sse=profile(expected)[1]
        self.assertAlmostEqual(fit.storage_m3_per_pa/float(expected),1,delta=5e-8)
        self.assertAlmostEqual(fit.sse/float(sse),1,delta=2e-11)
        self.assertAlmostEqual(fit.sse,sum(r*r for r in fit.residuals),delta=1e-6)
        self.assertAlmostEqual(fit.rmse,math.sqrt(fit.sse/6),delta=1e-10)

    def test_cumulative_noisy_independent_decimal_profile_oracle(self):
        rows=[CumulativeObservation(r.time_s,r.cumulative_m3+noise)
              for r,noise in zip(self.crows,self.data['cumulative_noise_m3'])]
        fit=self.cumulative(rows)
        with localcontext() as ctx:
            ctx.prec=70
            t=[D.from_float(r.time_s) for r in rows]
            y=[D.from_float(r.cumulative_m3) for r in rows]
            def profile(decay):
                e=[(-decay*v).exp() for v in t]
                g=[1-v for v in e]
                capacity=sum(v*w for v,w in zip(y,g))/sum(v*v for v in g)
                modeled=[capacity*v for v in g]
                derivative=sum((a-b)*capacity*v*w for a,b,v,w in zip(modeled,y,t,e))
                sse=sum((a-b)**2 for a,b in zip(modeled,y))
                return derivative,capacity,sse
            low,high=D.from_float(self.j/self.s)*D('.8'),D.from_float(self.j/self.s)*D('1.2')
            self.assertLess(profile(low)[0],0);self.assertGreater(profile(high)[0],0)
            for _ in range(120):
                mid=(low+high)/2
                if profile(mid)[0]<0:low=mid
                else:high=mid
            decay=(low+high)/2
            _,capacity,sse=profile(decay)
            storage=capacity/D('1e7');j=decay*storage
        self.assertAlmostEqual(fit.storage_m3_per_pa/float(storage),1,delta=5e-8)
        self.assertAlmostEqual(fit.productivity_m3_per_pa_s/float(j),1,delta=5e-8)
        self.assertAlmostEqual(fit.sse/float(sse),1,delta=2e-11)
        self.assertAlmostEqual(fit.sse,sum(r*r for r in fit.residuals),delta=1e-16)
        # Independent direct rectangular enumeration instead of profiled amplitude.
        for ij in range(21):
            j=self.j*math.exp(math.log(.5)+ij*math.log(4)/20)
            for ix in range(21):
                s=self.s*math.exp(math.log(.5)+ix*math.log(4)/20)
                cost=sum((s*1e7*(-math.expm1(-j*r.time_s/s))-r.cumulative_m3)**2 for r in rows)
                self.assertGreaterEqual(cost+1e-12,fit.sse)

    def test_noisy_forecasts_conservation_and_representable_extremes(self):
        p=self.pressure([PressureObservation(r.time_s,r.average_pressure_pa+n)
                         for r,n in zip(self.prows,self.data['pressure_noise_pa'])])
        c=self.cumulative([CumulativeObservation(r.time_s,r.cumulative_m3+n)
                           for r,n in zip(self.crows,self.data['cumulative_noise_m3'])])
        for fit in (p,c):
            for state in fit.forecast([0,100,1000,10000]):
                decay=fit.productivity_m3_per_pa_s/fit.storage_m3_per_pa
                expected=fit.storage_m3_per_pa*1e7*(-math.expm1(-decay*state.time_s))
                self.assertAlmostEqual(state.cumulative_m3,expected,delta=1e-12)
                self.assertAlmostEqual(state.cumulative_m3,
                    fit.storage_m3_per_pa*(2e7-state.average_pressure_pa),delta=1e-12)
                self.assertAlmostEqual(state.rate_m3_per_s,
                    fit.productivity_m3_per_pa_s*1e7*math.exp(-decay*state.time_s),delta=1e-17)
        for j,storage in [(1e-100,1e-90),(1e100,1e105)]:
            times=[storage/j*x for x in (.3,.7,1.2,2.)]
            rows=[CumulativeObservation(t,storage*1e7*(-math.expm1(-j*t/storage))) for t in times]
            result=self.cumulative(rows,productivity_bounds=(j/2,j*2),storage_bounds=(storage/2,storage*2),
                                   fit_start_s=0,fit_stop_s=times[-1]*1.1)
            self.assertAlmostEqual(result.productivity_m3_per_pa_s/j,1,delta=5e-8)
            self.assertAlmostEqual(result.storage_m3_per_pa/storage,1,delta=5e-8)
            self.assertTrue(math.isfinite(result.sse))
            self.assertTrue(result.informative)
        # Original-unit squared metrics must not silently overflow or underflow.
        for capacity,observed in [(1e200,1e200),(1e-200,1e-200)]:
            storage=capacity/1e7; j=storage
            rows=[CumulativeObservation(t,observed) for t in (.5,1,1.5,2)]
            with self.assertRaisesRegex(PhysicalFitError,'metric_range'):
                self.cumulative(rows,productivity_bounds=(j/2,j*2),storage_bounds=(storage/2,storage*2),
                                fit_start_s=0,fit_stop_s=3)

    def test_active_bounds_zero_and_weak_identification(self):
        for bounds,name in [((self.s*1.3,self.s*2),'S_lower'),((self.s/2,self.s*.8),'S_upper')]:
            fit=self.pressure(storage_bounds=bounds)
            self.assertEqual(fit.active_bounds,(name,))
            self.assertEqual(fit.status,'active_bounds')
        for kwargs,name in [({'productivity_bounds':(self.j*1.2,self.j*2)},'J_lower'),
                            ({'productivity_bounds':(self.j/2,self.j*.8)},'J_upper'),
                            ({'storage_bounds':(self.s*1.3,self.s*2)},'S_lower'),
                            ({'storage_bounds':(self.s/2,self.s*.8)},'S_upper')]:
            fit=self.cumulative(**kwargs)
            self.assertEqual(fit.active_bounds,(name,))
            self.assertEqual(fit.status,'active_bounds')
        p=self.pressure([PressureObservation(t,0) for t in (1,2,3)],fit_start_s=0,fit_stop_s=4)
        c=self.cumulative([CumulativeObservation(t,0) for t in (1,2,3,4)],fit_start_s=0,fit_stop_s=5)
        self.assertEqual(len(p.observations),3);self.assertEqual(len(c.observations),4)
        for times in [(1e-10,2e-10,3e-10,4e-10),(1000,1000.00001,1000.00002,1000.00003),(30000,31000,32000,33000)]:
            rows=[CumulativeObservation(t,self.s*1e7*(-math.expm1(-self.j*t/self.s))) for t in times]
            fit=self.cumulative(rows,fit_start_s=0,fit_stop_s=times[-1]+1,
                                productivity_bounds=(self.j*.9,self.j*1.1),storage_bounds=(self.s*.9,self.s*1.1))
            self.assertFalse(fit.informative)
            self.assertEqual(fit.status,'weak_identification')
        for times in [(1e-10,2e-10,3e-10),(30000,31000,32000)]:
            rows=[PressureObservation(t,1e7+1e7*math.exp(-self.j*t/self.s)) for t in times]
            fit=self.pressure(rows,fit_start_s=0,fit_stop_s=times[-1]+1,
                              storage_bounds=(self.s*.9,self.s*1.1))
            self.assertFalse(fit.informative)
        # Finite-difference sensitivity matrix independent of implementation formulas.
        for fit in (self.pressure(),self.cumulative()):
            columns=[]
            for parameter in fit.fitted_parameters:
                col=[]
                for r in fit.observations:
                    def predict(sign):
                        j=fit.productivity_m3_per_pa_s*math.exp(sign*1e-5 if parameter=='J' else 0)
                        s=fit.storage_m3_per_pa*math.exp(sign*1e-5 if parameter=='S' else 0)
                        if fit.observable=='cumulative_m3':return s*1e7*(-math.expm1(-j*r.time_s/s))
                        return 1e7+1e7*math.exp(-j*r.time_s/s)
                    col.append((predict(1)-predict(-1))/(2e-5*fit.diagnostic_scale))
                columns.append(col)
            if len(columns)==1:expected=math.sqrt(sum(v*v for v in columns[0])/6)
            else:
                a,b=columns;aa=sum(v*v for v in a)/6;bb=sum(v*v for v in b)/6;ab=sum(x*y for x,y in zip(a,b))/6
                expected=math.sqrt((aa+bb-math.sqrt((aa-bb)**2+4*ab*ab))/2)
            self.assertAlmostEqual(fit.relative_sensitivity_min/expected,1,delta=2e-8)

    def test_selection_units_basis_validation_and_limits(self):
        for call,rows,cls in [(self.pressure,self.prows,PressureObservation),(self.cumulative,self.crows,CumulativeObservation)]:
            with self.subTest(call=call.__name__):
                fit=call(fit_start_s=rows[0].time_s,fit_stop_s=rows[4].time_s)
                self.assertEqual(fit.observations,tuple(rows[:4]))
                for key,value in [('volume_unit','STB'),('pressure_unit','bar'),('time_unit','day'),('storage_unit','m3/bar')]:
                    with self.assertRaisesRegex(PhysicalFitError,'unsupported_units'):call(**{key:value})
                for bounds in [None,[],[1],(0,1),(-1,2),(1,1),(2,1),(True,2),(1,math.inf),('1',2)]:
                    with self.assertRaisesRegex(PhysicalFitError,'invalid_bounds'):call(storage_bounds=bounds)
                for row,code in [(None,'invalid_observation'),(cls(0,1),'invalid_time'),(cls(math.inf,1,False),'invalid_time'),
                                 (cls(1,-1,False),'invalid_value'),(cls(1,True),'invalid_value'),
                                 (cls(1,math.nan),'invalid_value'),(cls(1,1,1),'invalid_selection')]:
                    with self.assertRaisesRegex(PhysicalFitError,code):call([row])
                for kwargs,code in [(dict(geometry=object()),'unsupported_geometry'),(dict(initial_pressure_pa=1e7),'invalid_pressure'),
                                    (dict(bottomhole_pressure_pa=-1),'invalid_pressure'),(dict(fit_start_s=-1),'invalid_window'),
                                    (dict(fit_stop_s=1),'invalid_window')]:
                    with self.assertRaisesRegex(PhysicalFitError,code):call(**kwargs)
                with self.assertRaisesRegex(PhysicalFitError,'duplicate_time'):call(rows+[cls(rows[0].time_s,None,False)])
                with self.assertRaisesRegex(PhysicalFitError,'insufficient_observations'):call(rows[:2])
                with self.assertRaisesRegex(PhysicalFitError,'history_limit'):
                    call([cls(t,0) for t in range(1,1026)],fit_start_s=0,fit_stop_s=1026)
                with self.assertRaisesRegex(PhysicalFitError,'numerical_domain'):call(storage_bounds=(1e-300,1e-299))
                with self.assertRaisesRegex(PhysicalFitError,'numerical_domain'):
                    call([cls(t,1e308) for t in (1,2,3,4)],fit_start_s=0,fit_stop_s=5)
        with self.assertRaisesRegex(PhysicalFitError,'unsupported_basis'):self.pressure(pressure_basis='well_bottom')
        with self.assertRaisesRegex(PhysicalFitError,'unsupported_basis'):self.cumulative(volume_basis='surface')
        with self.assertRaisesRegex(PhysicalFitError,'unsupported_basis'):self.cumulative(cumulative_origin='interval')
        with self.assertRaisesRegex(PhysicalFitError,'unsupported_units'):self.cumulative(productivity_unit='m3/(bar*day)')
        with self.assertRaisesRegex(PhysicalFitError,'invalid_observation'):self.pressure(self.crows)
        with self.assertRaisesRegex(PhysicalFitError,'invalid_observation'):self.cumulative(self.prows)
        with self.assertRaisesRegex(PhysicalFitError,'numerical_domain'):
            self.pressure(initial_pressure_pa=1e7+.000001)
        with self.assertRaisesRegex(PhysicalFitError,'invalid_bounds'):self.cumulative(productivity_bounds=(0,1))


if __name__=='__main__':
    unittest.main()
