import json
import math
from dataclasses import FrozenInstanceError,replace
from fractions import Fraction as F
from pathlib import Path
import unittest

from wellkit._kernels.pvt.dilute_gas_mixture_viscosity import (
    DiluteComponent,DiluteViscosityError,binary_dilute_viscosity)

FIXTURE=Path(__file__).resolve().parents[1]/'specs/cases/pvt-dilute-gas-mixture-viscosity.json'


class DiluteMixtureTests(unittest.TestCase):
    def setUp(self):
        self.data=json.loads(FIXTURE.read_text())
        self.scale=self.data['viscosity_scale_pa_s']
        self.rows=[DiluteComponent('A',.25,.02,1e-5),DiluteComponent('B',.75,.04,2e-5)]
        self.kw=dict(interaction_viscosity_pa_s=1.5e-5,cross_section_ratio=1.,temperature_k=350,
                     temperature_unit='K',molar_mass_unit='kg/mol',viscosity_unit='Pa*s',
                     composition_basis='mole_fraction',regime='zero_density_limit')

    def call(self,rows=None,**kw):
        return binary_dilute_viscosity(self.rows if rows is None else rows,**(self.kw|kw))

    def test_independent_linear_system_and_synthetic_limits(self):
        for c in self.data['cases']:
            rows=[DiluteComponent(n,x,m,u*self.scale) for n,x,m,u in zip(
                  ('A','B'),c['fractions'],c['molar_masses_kg_per_mol'],c['pure_viscosity_multipliers'])]
            r=self.call(rows,interaction_viscosity_pa_s=c['interaction_viscosity_multiplier']*self.scale,
                        cross_section_ratio=c['cross_section_ratio'])
            if 'oracle_matrix_rationals_in_inverse_scale' in c:
                h=[[F(v) for v in row] for row in c['oracle_matrix_rationals_in_inverse_scale']]
                x,y=map(F,c['fractions'])
                # Solve H*z=y by forward elimination then back substitution;
                # y dot z is the bordered-determinant viscosity (source Eq.8).
                z2=(y-h[1][0]*x/h[0][0])/(h[1][1]-h[1][0]*h[0][1]/h[0][0])
                z1=(x-h[0][1]*z2)/h[0][0]
                expected=x*z1+y*z2
                self.assertEqual(expected,F(c['expected_viscosity_rational_multiplier']))
            else:
                expected=F(c['expected_viscosity_multiplier'])
            self.assertAlmostEqual(r.viscosity_pa_s/(float(expected)*self.scale),1,delta=2e-15)
        # Same hypothetical species, arbitrary labeling/splitting and interaction A*.
        for x in (.001,.2,.8,.999):
            for a in (.2,1,10):
                r=self.call([DiluteComponent('A',x,.03,3e-5),DiluteComponent('B',1-x,.03,3e-5)],
                            interaction_viscosity_pa_s=3e-5,cross_section_ratio=a)
                self.assertAlmostEqual(r.viscosity_pa_s/3e-5,1,delta=2e-15)

    def test_permutation_homogeneity_endpoints_and_no_mutation(self):
        before=list(self.rows)
        r=self.call(iter(self.rows))
        swapped=self.call(reversed(self.rows))
        self.assertEqual(r.viscosity_pa_s,swapped.viscosity_pa_s)
        self.assertEqual(self.rows,before)
        self.assertEqual(r.temperature_k,350)
        self.assertEqual(r.regime,'zero_density_limit')
        self.assertEqual(r.components,tuple(before))
        for factor in (1e-100,1e100):
            mass_scaled=[replace(row,molar_mass_kg_per_mol=row.molar_mass_kg_per_mol*factor) for row in self.rows]
            self.assertAlmostEqual(self.call(mass_scaled).viscosity_pa_s/r.viscosity_pa_s,1,delta=2e-15)
            mu_scaled=[replace(row,viscosity_pa_s=row.viscosity_pa_s*factor) for row in self.rows]
            result=self.call(mu_scaled,interaction_viscosity_pa_s=self.kw['interaction_viscosity_pa_s']*factor)
            self.assertAlmostEqual(result.viscosity_pa_s/(factor*r.viscosity_pa_s),1,delta=2e-15)
        for x,expected in ((1,1e-5),(0,2e-5)):
            rows=[replace(self.rows[0],mole_fraction=x),replace(self.rows[1],mole_fraction=1-x)]
            self.assertEqual(self.call(rows).viscosity_pa_s,expected)
        rows=[replace(self.rows[0],mole_fraction=1e-15),replace(self.rows[1],mole_fraction=1-1e-15)]
        self.assertAlmostEqual(self.call(rows).viscosity_pa_s/2e-5,1,delta=1e-13)
        with self.assertRaises(FrozenInstanceError):r.viscosity_pa_s=0
        with self.assertRaises(FrozenInstanceError):r.components[0].mole_fraction=0
        # Temperature records a caller-supplied state, no hidden property predictor.
        self.assertEqual(self.call(temperature_k=400).viscosity_pa_s,r.viscosity_pa_s)

    def test_extreme_finite_matrix_and_output_range(self):
        rows=[DiluteComponent('A',.5,1e-300,1e-250),DiluteComponent('B',.5,1e300,1e250)]
        r=self.call(rows,interaction_viscosity_pa_s=1e-200,cross_section_ratio=1e-200)
        self.assertTrue(math.isfinite(r.viscosity_pa_s));self.assertGreater(r.viscosity_pa_s,0)
        self.assertEqual(r.viscosity_pa_s,self.call(reversed(rows),interaction_viscosity_pa_s=1e-200,
                                                 cross_section_ratio=1e-200).viscosity_pa_s)
        # Extreme unequal masses can yield a formal mixture beyond float range.
        with self.assertRaisesRegex(DiluteViscosityError,'numeric_range'):
            self.call([DiluteComponent('A',.5,.02,1.7e308),DiluteComponent('B',.5,2.,1.7e308)],
                      interaction_viscosity_pa_s=1.7e308,cross_section_ratio=1)

    def test_explicit_units_basis_components_and_errors(self):
        for key,value,code in [('temperature_unit','C','unsupported_units'),('molar_mass_unit','g/mol','unsupported_units'),
                               ('viscosity_unit','cP','unsupported_units'),('composition_basis','mass_fraction','unsupported_basis'),
                               ('regime','moderate_pressure','unsupported_basis')]:
            with self.assertRaisesRegex(DiluteViscosityError,code):self.call(**{key:value})
        for key in ('temperature_k', 'interaction_viscosity_pa_s', 'cross_section_ratio'):
            for value in (0,-1,True,'1',math.nan,math.inf,10**1000):
                code = 'invalid_domain' if type(value) is int and value <= 0 else 'invalid_number'
                with self.subTest(key=key,value=str(value)[:20]),self.assertRaisesRegex(DiluteViscosityError,code):
                    self.call(**{key:value})
        for field in ('molar_mass_kg_per_mol', 'viscosity_pa_s'):
            for value in (0,-1,True,'1',math.inf):
                code = 'invalid_domain' if type(value) is int else 'invalid_number'
                with self.assertRaisesRegex(DiluteViscosityError,code):
                    self.call([replace(self.rows[0],**{field:value}),self.rows[1]])
        for value in (-.1,1.1,True,'1',math.nan):
            code = 'invalid_domain' if value in (-.1, 1.1) else 'invalid_number'
            with self.assertRaisesRegex(DiluteViscosityError,code):
                self.call([replace(self.rows[0],mole_fraction=value),self.rows[1]])
        for value in (None,'','  ',1):
            with self.assertRaisesRegex(DiluteViscosityError,'invalid_name'):
                self.call([replace(self.rows[0],name=value),self.rows[1]])
        with self.assertRaisesRegex(DiluteViscosityError,'duplicate_name'):
            self.call([replace(self.rows[0],name='B'),self.rows[1]])
        with self.assertRaisesRegex(DiluteViscosityError,'sum_not_one'):
            self.call([replace(self.rows[0],mole_fraction=.2),self.rows[1]])
        for rows in ([],self.rows[:1],self.rows+self.rows):
            with self.assertRaisesRegex(DiluteViscosityError,'binary_required'):self.call(rows)
        with self.assertRaisesRegex(DiluteViscosityError,'invalid_component'):self.call([None,None])
        with self.assertRaises(TypeError):self.call(pressure_pa=1e7)
        # An absent component is still validated, not used to hide bad properties.
        with self.assertRaisesRegex(DiluteViscosityError,'invalid_domain'):
            self.call([replace(self.rows[0],mole_fraction=0,viscosity_pa_s=-1),replace(self.rows[1],mole_fraction=1)])


if __name__=='__main__':unittest.main()
