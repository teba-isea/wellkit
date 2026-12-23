import json
import math
from dataclasses import FrozenInstanceError
from pathlib import Path
import unittest

from wellkit._kernels.pvt.aquifer_finite_sealed import (
    SealedAnnulusError, sealed_annulus_response,
)


class SealedAnnulusTests(unittest.TestCase):
    def fixture(self):
        return json.loads((Path(__file__).resolve().parents[1]/
                           'specs/cases/pvt-aquifer-finite-sealed.json').read_text())

    def test_independent_laplace_references_through_public_batch_api(self):
        cases=self.fixture()['cases']
        for radius in [1.5,2,3]:
            for mode in ['pressure_step','constant_rate']:
                selected=[r for r in cases if r['radius_ratio']==radius and r['mode']==mode]
                result=sealed_annulus_response([r['time_D'] for r in selected],
                                               radius_ratio=radius,mode=mode)
                self.assertGreaterEqual(result.cells,128)
                self.assertLessEqual(result.cells,1024)
                self.assertLessEqual(result.modes,128)
                for actual,expected in zip(result.samples,selected):
                    value=float(expected['response_D'])
                    self.assertLessEqual(abs(actual.response_D-value),3e-5+1e-5*abs(value))
                    self.assertLessEqual(abs(actual.response_D-value),
                                         result.mesh_change_D+2*result.spectral_tail_bound_D+1e-9)

    def test_mesh_refinement_tolerance_and_budget_rejection(self):
        for mode in ['pressure_step','constant_rate']:
            loose=sealed_annulus_response([.001,.1,1],radius_ratio=2,mode=mode,atol=1e-4,rtol=0)
            tight=sealed_annulus_response([.001,.1,1],radius_ratio=2,mode=mode,atol=1e-5,rtol=0)
            self.assertGreater(tight.cells,loose.cells)
            self.assertLess(tight.mesh_change_D,loose.mesh_change_D)
            for a,b in zip(loose.samples,tight.samples):
                self.assertLess(abs(a.response_D-b.response_D),1e-4)
            with self.assertRaises(SealedAnnulusError) as caught:
                sealed_annulus_response([.001],radius_ratio=3,mode=mode,atol=1e-10,
                                        rtol=0,max_cells=128)
            self.assertEqual(caught.exception.code,'mesh_not_converged')
            with self.assertRaises(SealedAnnulusError) as caught:
                sealed_annulus_response([.001],radius_ratio=3,mode=mode,max_modes=1)
            self.assertEqual(caught.exception.code,'spectral_not_converged')

    def test_capacity_late_slope_and_independently_integrated_intercept(self):
        for radius in [1.5,2,3]:
            C=(radius*radius-1)/2
            wd=sealed_annulus_response([0,.1,1,10,80],radius_ratio=radius,mode='pressure_step')
            self.assertEqual(wd.quantity,'cumulative_influx_D')
            self.assertEqual(wd.capacity_D,C)
            values=[r.response_D for r in wd.samples]
            self.assertEqual(values,sorted(values))
            self.assertTrue(all(0<=v<=C for v in values))
            self.assertAlmostEqual(values[-1],C,places=10)
            rate=sealed_annulus_response([20,40,80],radius_ratio=radius,mode='constant_rate')
            self.assertEqual(rate.quantity,'pressure_drop_D')
            self.assertAlmostEqual((rate.samples[-1].response_D-rate.samples[0].response_D)/60,
                                   1/C,places=10)
            # Average of the independent late spatial profile; no closed intercept formula.
            n=2000;h=(radius-1)/n;A=radius*radius-1
            integrand=[]
            for i in range(n+1):
                r=1+i*h
                profile=(r*r-1)/(2*A)-radius*radius/A*math.log(r)
                integrand.append(r*profile*(1 if i in (0,n) else 4 if i%2 else 2))
            intercept=-h*math.fsum(integrand)/(3*C)
            self.assertAlmostEqual(rate.rate_late_intercept_D,intercept,places=11)
            self.assertEqual(rate.rate_late_slope_D,1/C)
            for row in rate.samples:
                self.assertAlmostEqual(row.mean_drawdown_D*C,row.time_D,places=12)
                self.assertLessEqual(abs(row.response_D-row.time_D/C-intercept),
                                     rate.mesh_change_D+2*rate.spectral_tail_bound_D+1e-9)
            for row in wd.samples:
                self.assertAlmostEqual(row.mean_drawdown_D*C,row.response_D,places=12)

    def test_direct_time_domain_mass_conservation(self):
        # Independent explicit flux stepping, with no spectral/eigen helpers.
        radius=2.;n=40;dr=(radius-1)/n;dt=1e-5;steps=1000
        centers=[1+(i+.5)*dr for i in range(n)]
        masses=[dr*r for r in centers]
        conductances=[1/math.log(centers[i+1]/centers[i]) for i in range(n-1)]
        for mode in ['pressure_step','constant_rate']:
            field=[0.]*n;integrated_flux=0.
            for _ in range(steps):
                net=[0.]*n
                for i,g in enumerate(conductances):
                    flux=g*(field[i+1]-field[i])
                    net[i]+=flux;net[i+1]-=flux
                influx=(1-field[0])/math.log(centers[0]) if mode=='pressure_step' else 1.
                net[0]+=influx;integrated_flux+=dt*influx
                field=[u+dt*f/m for u,f,m in zip(field,net,masses)]
            inventory=math.fsum(m*u for m,u in zip(masses,field))
            self.assertAlmostEqual(inventory,integrated_flux,places=12)
            result=sealed_annulus_response([steps*dt],radius_ratio=radius,mode=mode)
            if mode=='pressure_step':
                self.assertLess(abs(inventory-result.samples[0].response_D),.001)
            else:
                self.assertAlmostEqual(inventory,steps*dt,places=12)
                boundary=field[0]+math.log(centers[0])
                self.assertLess(abs(boundary-result.samples[0].response_D),.001)

    def test_early_flat_boundary_limit_and_distinct_modes(self):
        errors={}
        for mode in ['pressure_step','constant_rate']:
            result=sealed_annulus_response([.1,.01,.001],radius_ratio=3,mode=mode)
            errors[mode]=[abs(row.response_D/(2*math.sqrt(row.time_D/math.pi))-1)
                          for row in result.samples]
            self.assertGreater(errors[mode][0],errors[mode][1])
            self.assertGreater(errors[mode][1],errors[mode][2])
            self.assertLess(errors[mode][-1],.015)
        wd=sealed_annulus_response([.1,10],radius_ratio=2,mode='pressure_step')
        rate=sealed_annulus_response([.1,10],radius_ratio=2,mode='constant_rate')
        self.assertGreater(wd.samples[0].response_D,rate.samples[0].response_D)
        self.assertGreater(rate.samples[-1].response_D,wd.samples[-1].response_D)
        self.assertNotEqual(wd.quantity,rate.quantity)

    def test_order_duplicates_zero_empty_immutability_and_no_mutation(self):
        times=[1,0,.1,1];before=times[:]
        result=sealed_annulus_response(times,radius_ratio=2,mode='pressure_step')
        self.assertEqual(times,before)
        self.assertEqual([r.time_D for r in result.samples],times)
        self.assertEqual(result.samples[0],result.samples[-1])
        self.assertEqual(result.samples[1].response_D,0)
        self.assertEqual(result.samples[1].mean_drawdown_D,0)
        with self.assertRaises(FrozenInstanceError):result.cells=1
        with self.assertRaises(FrozenInstanceError):result.samples[0].response_D=0
        empty=sealed_annulus_response([],radius_ratio=2,mode='constant_rate')
        self.assertEqual(empty.samples,())
        self.assertEqual(empty.cells,0)
        self.assertEqual(sealed_annulus_response([0,0],radius_ratio=2,
                         mode='constant_rate').samples[0].response_D,0)

    def test_validation_no_other_boundary_or_dimensional_inference(self):
        base=dict(radius_ratio=2,mode='pressure_step')
        for bad in [True,None,'2',float('nan'),float('inf'),10**400]:
            with self.subTest(radius=bad),self.assertRaises(SealedAnnulusError) as caught:
                sealed_annulus_response([1],**dict(base,radius_ratio=bad))
            self.assertEqual(caught.exception.code,'invalid_number')
        for bad in [1,math.nextafter(1.5,0),math.nextafter(3,4),1e300]:
            with self.assertRaises(SealedAnnulusError) as caught:
                sealed_annulus_response([1],**dict(base,radius_ratio=bad))
            self.assertEqual(caught.exception.code,'invalid_domain')
        for bad in [-1,math.nextafter(.001,0),math.nextafter(100,101),1e300]:
            with self.assertRaises(SealedAnnulusError) as caught:
                sealed_annulus_response([bad],**base)
            self.assertEqual(caught.exception.code,'invalid_domain')
        for bad in [True,None,'1',float('nan'),float('inf'),10**400]:
            with self.assertRaises(SealedAnnulusError) as caught:
                sealed_annulus_response([bad],**base)
            self.assertEqual(caught.exception.code,'invalid_number')
        for mode in ['fixed_outer_pressure','infinite','rate','',None]:
            with self.assertRaises(SealedAnnulusError) as caught:
                sealed_annulus_response([1],radius_ratio=2,mode=mode)
            self.assertEqual(caught.exception.code,'unsupported_inner_boundary')
        for kwargs in [dict(atol=0),dict(atol=1e-20),dict(rtol=-1),dict(rtol=.01)]:
            with self.assertRaises(SealedAnnulusError) as caught:
                sealed_annulus_response([1],**base,**kwargs)
            self.assertEqual(caught.exception.code,'invalid_tolerance')
        for kwargs in [dict(atol=float('inf')),dict(rtol=True)]:
            with self.assertRaises(SealedAnnulusError) as caught:
                sealed_annulus_response([1],**base,**kwargs)
            self.assertEqual(caught.exception.code,'invalid_number')
        for kwargs in [dict(max_cells=True),dict(max_cells=127),dict(max_cells=2048),
                       dict(max_modes=0),dict(max_modes=129),dict(max_modes=True)]:
            with self.assertRaises(SealedAnnulusError) as caught:
                sealed_annulus_response([1],**base,**kwargs)
            self.assertEqual(caught.exception.code,'invalid_budget')
        with self.assertRaises(TypeError):
            sealed_annulus_response([1],**base,outer_boundary='open')


if __name__=='__main__':
    unittest.main()
