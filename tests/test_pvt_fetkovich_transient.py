import json
import math
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
import unittest

from petro_methods._kernels.pvt.fetkovich_transient import (
    TransientError, RadialScales, radial_rate, interval_mean,
)

FIXTURE = Path(__file__).resolve().parents[1] / 'specs/cases/fetkovich-transient.json'


class FetkovichTransientTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(FIXTURE.read_text())

    def scales(self, **updates):
        inputs=dict(permeability_m2=1e-13,thickness_m=10,viscosity_pa_s=.001,
                    porosity=.2,total_compressibility_per_pa=1e-9,well_radius_m=.1,
                    initial_pressure_pa=2e7,flowing_pressure_pa=1e7,
                    formation_volume_factor=1.2,
                    context='homogeneous_single_phase_constant_pwf_infinite')
        return RadialScales(**(inputs|updates))

    def test_instantaneous_flux_against_independent_laplace_inversion(self):
        for row in self.data['rates']:
            with self.subTest(t_d=row['t_d']):
                result=radial_rate(row['t_d'])
                self.assertAlmostEqual(result.q_d/row['q_d'],1,delta=1e-8)
                self.assertGreater(result.q_d,0)
                self.assertGreater(result.evaluations,0)
                self.assertLess(result.quadrature_error_estimate,1e-8*result.q_d)
                self.assertLess(row['oracle_disagreement'],1e-25)
        self.assertAlmostEqual(radial_rate(1).q_d,.9837709416942201,delta=1e-9)

    def test_interval_mean_against_integrated_flux_laplace_oracle(self):
        for row in self.data['means']:
            with self.subTest(start=row['start_t_d'],stop=row['stop_t_d']):
                value=interval_mean(row['start_t_d'],row['stop_t_d'])
                self.assertAlmostEqual(value.mean_q_d/row['mean_q_d'],1,delta=1e-8)
                self.assertLess(row['oracle_disagreement'],1e-20)
                self.assertGreaterEqual(value.mean_q_d,radial_rate(row['stop_t_d']).q_d-1e-9)
                self.assertLessEqual(value.mean_q_d,radial_rate(row['start_t_d']).q_d+1e-9)
        self.assertGreater(abs(interval_mean(1,2).mean_q_d-radial_rate(1).q_d),.1)

    def test_diffusion_pde_oracle_mesh_and_outer_boundary_limit(self):
        for t in (1,10,100):
            rows=[r for r in self.data['pde_checks'] if r['t_d']==t and r['radius']==100]
            expected=radial_rate(t,relative_tolerance=1e-10).q_d
            errors=[abs(row['q_d']-expected) for row in rows]
            self.assertLess(errors[-1],errors[0]/10)
            self.assertLess(errors[-1],1e-7)
            outer=next(r for r in self.data['pde_checks'] if r['t_d']==t and r['radius']==200)
            self.assertAlmostEqual(outer['q_d'],expected,delta=1e-7)

    def test_si_forward_scales_flux_and_no_inversion(self):
        scales=self.scales()
        tau=.2*.001*1e-9*.1**2/1e-13
        qscale=2*math.pi*1e-13*10*1e7/(.001*1.2)
        self.assertAlmostEqual(scales.time_scale_s/tau,1,delta=1e-14)
        self.assertAlmostEqual(scales.surface_rate_scale_m3_s/qscale,1,delta=1e-14)
        for td in (1,10,100,1000):
            result=scales.rate(td*scales.time_scale_s)
            self.assertAlmostEqual(result.radial.t_d,td,delta=1e-10)
            self.assertAlmostEqual(result.surface_rate_m3_s/(qscale*radial_rate(td).q_d),1,delta=1e-14)
        # Forward physical scalings: rw changes tau, h changes rate, B only surface rate.
        self.assertEqual(replace(scales,well_radius_m=.2).time_scale_s,4*scales.time_scale_s)
        self.assertEqual(replace(scales,thickness_m=20).surface_rate_scale_m3_s,2*scales.surface_rate_scale_m3_s)
        self.assertEqual(replace(scales,formation_volume_factor=2.4).surface_rate_scale_m3_s,scales.surface_rate_scale_m3_s/2)
        self.assertEqual(replace(scales,permeability_m2=2e-13).time_scale_s,scales.time_scale_s/2)
        self.assertEqual(replace(scales,permeability_m2=2e-13).surface_rate_scale_m3_s,2*scales.surface_rate_scale_m3_s)
        with self.assertRaises(FrozenInstanceError): scales.porosity=.4

    def test_refinement_monotonicity_additivity_and_narrow_intervals(self):
        values=[radial_rate(t).q_d for t in (1,2,5,10,100,1000,1e6)]
        self.assertTrue(all(a>b for a,b in zip(values,values[1:])))
        for t in (1,10,1000,1e6):
            a=radial_rate(t,relative_tolerance=1e-6)
            b=radial_rate(t,relative_tolerance=1e-10)
            self.assertAlmostEqual(a.q_d/b.q_d,1,delta=1e-6)
            self.assertGreaterEqual(b.evaluations,a.evaluations)
        split=(9*interval_mean(1,10).mean_q_d+90*interval_mean(10,100).mean_q_d)/99
        self.assertAlmostEqual(split,interval_mean(1,100).mean_q_d,delta=1e-9)
        narrow=interval_mean(1,math.nextafter(1,math.inf)).mean_q_d
        self.assertAlmostEqual(narrow,radial_rate(1).q_d,delta=1e-12)
        with self.assertRaises(FrozenInstanceError): radial_rate(1).q_d=0

    def test_finite_well_radius_is_not_a_line_source_pressure_reciprocal(self):
        gamma=.5772156649015329
        approximate=lambda t:2/(math.log(4*t)-gamma)
        # This leading large-time logarithmic rate asymptote is not used by the API.
        self.assertGreater(approximate(1)/radial_rate(1).q_d,2)
        errors=[abs(approximate(t)/radial_rate(t).q_d-1) for t in (100,10000,1e6)]
        self.assertTrue(all(a>b for a,b in zip(errors,errors[1:])))
        self.assertLess(errors[-1],.01)

    def test_initial_time_domain_units_and_budget_rejections(self):
        for value in (0,-1,.999999,1e6+1,math.nextafter(1,-math.inf),math.nextafter(1e6,math.inf)):
            with self.subTest(value=value),self.assertRaisesRegex(TransientError,'outside_time_domain'):
                radial_rate(value)
        for value in (None,True,'1',float('nan'),float('inf'),10**1000):
            with self.assertRaisesRegex(TransientError,'invalid_number'): radial_rate(value)
        for pair in [(0,1),(1,1),(2,1),(1,1e6+1)]:
            with self.subTest(pair=pair),self.assertRaises(TransientError): interval_mean(*pair)
        for tol in (0,1e-12,.1):
            with self.assertRaisesRegex(TransientError,'invalid_tolerance'): radial_rate(1,relative_tolerance=tol)
        for budget in (0,63,100001,True,1.5):
            with self.assertRaisesRegex(TransientError,'invalid_budget'): radial_rate(1,max_evaluations=budget)
        with self.assertRaisesRegex(TransientError,'quadrature_not_converged'):
            radial_rate(1,relative_tolerance=1e-10,max_evaluations=64)
        with self.assertRaisesRegex(TransientError,'quadrature_not_converged'):
            interval_mean(1,2,max_evaluations=64)

    def test_physical_input_validation_and_range(self):
        for name in ('permeability_m2','thickness_m','viscosity_pa_s','porosity',
                     'total_compressibility_per_pa','well_radius_m','initial_pressure_pa',
                     'flowing_pressure_pa','formation_volume_factor'):
            for value in (0,-1):
                with self.subTest(name=name,value=value),self.assertRaisesRegex(TransientError,'positive_required'):
                    self.scales(**{name:value})
            with self.subTest(name=name),self.assertRaisesRegex(TransientError,'invalid_number'):
                self.scales(**{name:float('nan')})
        for update,code in [({'porosity':1.1},'invalid_porosity'),
                             ({'context':'finite_outer_reservoir'},'invalid_context'),
                             ({'flowing_pressure_pa':2e7},'positive_drawdown_required'),
                             ({'total_compressibility_per_pa':1e-6},'outside_linearized_drawdown'),
                             ({'well_radius_m':1e308},'numeric_range')]:
            with self.subTest(update=update),self.assertRaisesRegex(TransientError,code): self.scales(**update)
        scales=self.scales()
        with self.assertRaisesRegex(TransientError,'outside_time_domain'): scales.rate(scales.time_scale_s/2)
        with self.assertRaisesRegex(TransientError,'positive_required'): scales.rate(0)


if __name__=='__main__':
    unittest.main()
