"""Cross-contract synthetic checks through the three existing horizontal APIs."""
from decimal import Decimal as D, localcontext
import json
from pathlib import Path
import unittest

from wellkit._kernels.pvt.horizontal_pss import CenteredHorizontalPSS, HorizontalPSSError
from wellkit._kernels.pvt.horizontal_anisotropic_pss import (
    CenteredAnisotropicHorizontalPSS, AnisotropicHorizontalPSSError,
)
from wellkit._kernels.pvt.horizontal_partial_pss import CenteredPartialHorizontalPSS, PartialHorizontalPSSError

FIXTURE=Path(__file__).resolve().parents[1]/'specs/cases/pvt-horizontal-coverage.json'
APIS={'isotropic_full':CenteredHorizontalPSS,
      'anisotropic_full':CenteredAnisotropicHorizontalPSS,
      'isotropic_partial_case1':CenteredPartialHorizontalPSS}


def independent_state(api, inputs, closure, time):
    """Decimal85 original unsimplified geometry and closed-volume ODE solution.

    No production helper, simplified resistance, log1p skin or forecast call.
    """
    with localcontext() as ctx:
        ctx.prec=85
        def dec(v):
            return D.from_float(v) if type(v) is float else D(v)
        a,b,h,rw,mu,length=(dec(inputs[n]) for n in ('box_x_m','box_y_m','thickness_m',
                                                       'well_radius_m','viscosity_pa_s','well_length_m'))
        if api=='anisotropic_full':
            kx,kz=dec(inputs['permeability_x_m2']),dec(inputs['permeability_z_m2'])
        else:
            kx=kz=dec(inputs['permeability_m2'])
        u=a/h*(kz/kx).sqrt()
        ch=D('6.28')*u/12-u.ln()/2-D('1.088')
        d0=((a*h).sqrt()/rw).ln()+ch-D('.75')
        skin=D(0)
        if api=='isotropic_partial_case1':
            def f(x):
                if x<=1:return -x*(D('.145')+x.ln()-D('.137')*x*x)
                y=2-x
                return y*(D('.145')+y.ln()-D('.137')*y*y)
            skin=(b/length-1)*((h/rw).ln()-D('1.84'))
            skin+=2*b*b/(length*h)*(f(length/(2*b))+(f((2*b+length)/(2*b))-f((2*b-length)/(2*b)))/2)
        resistance=d0+skin
        pi=D('3.141592653589793238462643383279502884197169399375105820974944592307816406286')
        j=2*pi*(kx*kz).sqrt()*b/(mu*resistance)
        p0,pw,storage=(dec(closure[n]) for n in ('initial_pressure_pa','bottomhole_pressure_pa','storage_m3_per_pa'))
        remaining=(p0-pw)*(-j*dec(time)/storage).exp()
        return dict(total_resistance=resistance,productivity_m3_per_pa_s=j,
                    restricted_entry_skin=skin,average_pressure_pa=pw+remaining,
                    rate_m3_per_s=j*remaining,cumulative_m3=storage*((p0-pw)-remaining))


class HorizontalCoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture=json.loads(FIXTURE.read_text())

    def test_portable_fixture_independent_geometry_and_forecast(self):
        closure=self.fixture['closure']
        for case in self.fixture['cases']:
            with self.subTest(case=case['id']):
                original=json.dumps(case['inputs'],sort_keys=True)
                m=APIS[case['api']](**case['inputs'])
                states=m.forecast(self.fixture['times_s'],**closure,
                                  pressure_unit='Pa',volume_unit='m3',time_unit='s')
                for t,s,expected in zip(self.fixture['times_s'],states,case['expected']):
                    oracle=independent_state(case['api'],case['inputs'],closure,t)
                    for field in ('total_resistance','productivity_m3_per_pa_s'):
                        self.assertAlmostEqual(getattr(m,field)/float(oracle[field]),1,delta=4e-14)
                        self.assertAlmostEqual(getattr(m,field)/float(expected[field]),1,delta=4e-14)
                    if case['api']=='isotropic_partial_case1':
                        self.assertAlmostEqual(m.restricted_entry_skin,float(oracle['restricted_entry_skin']),delta=2e-14)
                    for field,tolerance in (('average_pressure_pa',1e-7),('rate_m3_per_s',1e-13),('cumulative_m3',1e-12)):
                        self.assertAlmostEqual(getattr(s,field),float(oracle[field]),delta=tolerance)
                        self.assertAlmostEqual(getattr(s,field),float(expected[field]),delta=tolerance)
                    self.assertAlmostEqual(s.cumulative_m3,closure['storage_m3_per_pa']*(closure['initial_pressure_pa']-s.average_pressure_pa),delta=1e-12)
                self.assertEqual(original,json.dumps(case['inputs'],sort_keys=True))

    def models(self):
        return {c['id']:APIS[c['api']](**c['inputs']) for c in self.fixture['cases']}

    def test_reductions_on_shared_domain(self):
        m=self.models()
        full=m['isotropic-full']
        for name in ('anisotropic-identity','partial-identity'):
            self.assertEqual(full.total_resistance,m[name].total_resistance)
            self.assertEqual(full.productivity_m3_per_pa_s,m[name].productivity_m3_per_pa_s)
            for t in self.fixture['times_s']:
                args=dict(**self.fixture['closure'],pressure_unit='Pa',volume_unit='m3',time_unit='s')
                self.assertEqual(full.forecast([t],**args),m[name].forecast([t],**args))

    def test_shape_scale_and_length_effects_are_separate(self):
        m=self.models()
        # The anisotropic shape case has the same geometric mean k as baseline.
        shape=m['anisotropic-shape']
        full=m['isotropic-full']
        self.assertAlmostEqual(shape.effective_permeability_m2/full.permeability_m2,1,delta=1e-15)
        self.assertLess(shape.total_resistance,full.total_resistance)
        self.assertGreater(shape.productivity_m3_per_pa_s,full.productivity_m3_per_pa_s)
        scaled=m['anisotropic-scale']
        self.assertEqual(shape.total_resistance,scaled.total_resistance)
        self.assertEqual(scaled.productivity_m3_per_pa_s,2*shape.productivity_m3_per_pa_s)
        self.assertGreater(m['partial-half'].restricted_entry_skin,m['partial-three-quarters'].restricted_entry_skin)
        self.assertLess(m['partial-half'].productivity_m3_per_pa_s,m['partial-three-quarters'].productivity_m3_per_pa_s)
        self.assertLess(m['partial-three-quarters'].productivity_m3_per_pa_s,full.productivity_m3_per_pa_s)

    def test_portable_rejections_and_no_automatic_case2(self):
        for case in self.fixture['rejections']:
            with self.subTest(case=case['id']):
                with self.assertRaises((HorizontalPSSError,AnisotropicHorizontalPSSError,PartialHorizontalPSSError)) as caught:
                    APIS[case['api']](**case['inputs'])
                self.assertEqual(caught.exception.code,case['expected_code'])
        # A complete well in the same long-Y box is supported, but the partial
        # constructor must reject this geometry instead of selecting Case2.
        full=next(c for c in self.fixture['cases'] if c['id']=='isotropic-full')
        inp={**full['inputs'],'box_x_m':100,'box_y_m':200,'well_length_m':200}
        self.assertGreater(CenteredHorizontalPSS(**inp).productivity_m3_per_pa_s,0)

    def test_anisotropy_and_partial_are_not_a_cartesian_product(self):
        partial=next(c for c in self.fixture['cases'] if c['id']=='partial-half')
        with self.assertRaises(TypeError):
            CenteredPartialHorizontalPSS(**partial['inputs'],permeability_x_m2=2e-13,permeability_z_m2=5e-14)
        anisotropic=next(c for c in self.fixture['cases'] if c['id']=='anisotropic-shape')
        changed={**anisotropic['inputs'],'well_length_m':100}
        with self.assertRaises(AnisotropicHorizontalPSSError) as caught:
            CenteredAnisotropicHorizontalPSS(**changed)
        self.assertEqual(caught.exception.code,'unsupported_penetration')


if __name__=='__main__':unittest.main()
