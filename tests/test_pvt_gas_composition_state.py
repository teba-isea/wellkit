"""Installed public state API against a dimensional Decimal pressure/volume oracle."""
from dataclasses import FrozenInstanceError, replace
from decimal import Decimal as D, localcontext
import json
import math
from pathlib import Path
import unittest

from wellkit._kernels.pvt.gas_composition_eos import PRComponent, PRInteraction
from wellkit._kernels.pvt.gas_composition_state import (
    ComponentMolarMass, GasCompositionStateError, gas_state_peng_robinson1976,
)

FIXTURE = Path(__file__).resolve().parents[1]/'specs/cases/pvt-gas-composition-state.json'


def oracle(rows, pairs, masses, pressure, temperature):
    # Independent dimensional p(v), bisection and derivative with respect to v.
    # Deliberately does not use a Z cubic or the production derivative.
    with localcontext() as ctx:
        ctx.prec = 90
        r, p, t = D('0.00831446261815324'), D(str(pressure)), D(str(temperature))
        ai, bi = {}, {}
        for row in rows:
            tc, pc, w = (D(str(getattr(row, key))) for key in (
                'critical_temperature_k', 'critical_pressure_kpa', 'acentric_factor'))
            k = D('.37464')+D('1.54226')*w-D('.26992')*w*w
            ai[row.name] = D('.45724')*(r*tc)**2/pc*(1+k*(1-(t/tc).sqrt()))**2
            bi[row.name] = D('.07780')*r*tc/pc
        kij = {frozenset((k.component_1, k.component_2)): D(str(k.kij)) for k in pairs}
        a = sum(D(str(i.mole_fraction))*D(str(j.mole_fraction))*(ai[i.name]*ai[j.name]).sqrt()*
                (1 if i is j else 1-kij[frozenset((i.name, j.name))]) for i in rows for j in rows)
        b = sum(D(str(i.mole_fraction))*bi[i.name] for i in rows)
        m = {item.name: D(str(item.molar_mass_g_mol)) for item in masses}
        mass = sum(D(str(i.mole_fraction))*m[i.name] for i in rows)
        def f(v):
            return r*t/(v-b)-a/(v*v+2*v*b-b*b)-p
        lo, hi = b*(1+D('1e-80')), max(r*t/p*10, b*10)
        assert f(lo) > 0 > f(hi)
        for _ in range(350):
            mid = (lo+hi)/2
            if f(mid) > 0:
                lo = mid
            else:
                hi = mid
        v = (lo+hi)/2
        dp_dv = -r*t/(v-b)**2 + a*(2*v+2*b)/(v*v+2*v*b-b*b)**2
        return dict(z_factor=p*v/(r*t), molar_volume_m3_mol=v,
                    molar_mass_g_mol=mass, density_kg_m3=mass/1000/v,
                    dz_dp_per_kpa=(v+p/dp_dv)/(r*t), cg_per_kpa=-1/(v*dp_dv))


class CompositionStateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = json.loads(FIXTURE.read_text())

    def data(self, index=1):
        case = self.fixture['cases'][index]
        return ([PRComponent(**r) for r in case['components']],
                [PRInteraction(**r) for r in case['interactions']],
                [ComponentMolarMass(**r) for r in case['molar_masses']],
                dict(pressure_kpa=case['pressure_kpa'], temperature_k=case['temperature_k'],
                     reference_pressure_kpa=case['reference_pressure_kpa'],
                     reference_temperature_k=case['reference_temperature_k'],
                     gas_phase_assumed=True, reference_gas_phase_assumed=True))

    def call(self, rows, pairs, masses, kw):
        return gas_state_peng_robinson1976(rows, interactions=pairs, molar_masses=masses, **kw)

    def test_fixture_dimensional_oracle_and_metadata(self):
        for i, case in enumerate(self.fixture['cases']):
            with self.subTest(case=case['id']):
                rows, pairs, masses, kw = self.data(i)
                state = self.call(rows, pairs, masses, kw)
                expected = oracle(rows, pairs, masses, kw['pressure_kpa'], kw['temperature_k'])
                ref = oracle(rows, pairs, masses, kw['reference_pressure_kpa'], kw['reference_temperature_k'])
                expected['reference_z_factor'] = ref['z_factor']
                expected['bg_m3_m3'] = expected['molar_volume_m3_mol']/ref['molar_volume_m3_mol']
                for field, value in expected.items():
                    actual = (state.reservoir.molar_volume_m3_mol if field == 'molar_volume_m3_mol'
                              else getattr(state, field))
                    self.assertAlmostEqual(actual/float(value), 1, delta=5e-12)
                    self.assertAlmostEqual(actual/float(case['expected'][field]), 1, delta=5e-12)
                self.assertEqual(state.reservoir.components, state.reference.components)
                self.assertEqual(state.reservoir.interactions, state.reference.interactions)
                self.assertEqual(state.reservoir.root_policy, 'unique_real_root')
                self.assertEqual(state.reference.root_policy, 'unique_real_root')
                self.assertEqual(state.molar_masses, tuple(sorted(masses, key=lambda r:r.name)))
                with self.assertRaises(FrozenInstanceError):
                    state.cg_per_kpa = 1

    def test_independent_decimal_five_point_derivatives(self):
        for i in range(len(self.fixture['cases'])):
            rows, pairs, masses, kw = self.data(i)
            state = self.call(rows, pairs, masses, kw)
            with localcontext() as ctx:
                ctx.prec = 85
                p, t = D(str(kw['pressure_kpa'])), kw['temperature_k']
                for h in (D('.001'), D('.0005')):
                    values = [oracle(rows, pairs, masses, p+j*h, t)['z_factor'] for j in (-2,-1,1,2)]
                    derivative = (values[0]-8*values[1]+8*values[2]-values[3])/(12*h)
                    self.assertAlmostEqual(state.dz_dp_per_kpa, float(derivative), delta=2e-15)
                    cg = 1/p-derivative/D(str(state.z_factor))
                    self.assertAlmostEqual(state.cg_per_kpa/float(cg), 1, delta=5e-12)

    def test_reference_is_solved_and_identity(self):
        rows, pairs, masses, kw = self.data(3)
        state = self.call(rows, pairs, masses, kw)
        self.assertNotEqual(state.reference_z_factor, 1)
        self.assertEqual(state.reference.pressure_kpa, kw['reference_pressure_kpa'])
        self.assertEqual(state.reference.temperature_k, kw['reference_temperature_k'])
        kw.update(reference_pressure_kpa=kw['pressure_kpa'], reference_temperature_k=kw['temperature_k'])
        same = self.call(rows, pairs, masses, kw)
        self.assertEqual(same.bg_m3_m3, 1)
        self.assertEqual(same.z_factor, same.reference_z_factor)

    def test_mass_only_scales_density_not_eos_or_cg(self):
        rows, pairs, masses, kw = self.data(3)
        state = self.call(rows, pairs, masses, kw)
        doubled = self.call(rows, pairs, [replace(m,molar_mass_g_mol=2*m.molar_mass_g_mol) for m in masses], kw)
        self.assertEqual(doubled.density_kg_m3, 2*state.density_kg_m3)
        self.assertEqual(doubled.molar_mass_g_mol, 2*state.molar_mass_g_mol)
        for field in ('reservoir','reference','cg_per_kpa','dz_dp_per_kpa','bg_m3_m3'):
            self.assertEqual(getattr(doubled,field),getattr(state,field))
        # 1000 factor: grams/mol converted to kilograms/mol.
        self.assertAlmostEqual(state.density_kg_m3*state.reservoir.molar_volume_m3_mol,
                               state.molar_mass_g_mol/1000)

    def test_order_and_generators(self):
        rows, pairs, masses, kw = self.data(3)
        expected = self.call(rows,pairs,masses,kw)
        self.assertEqual(expected, self.call(iter(reversed(rows)),iter(reversed(pairs)),iter(reversed(masses)),kw))

    def reject(self, code, field_prefix=None, *, rows=None, pairs=None, masses=None, **changes):
        r,p,m,kw = self.data()
        kw.update(changes)
        with self.assertRaises(GasCompositionStateError) as caught:
            self.call(r if rows is None else rows,p if pairs is None else pairs,m if masses is None else masses,kw)
        self.assertEqual(caught.exception.code,code)
        if field_prefix:
            self.assertTrue(caught.exception.field.startswith(field_prefix), caught.exception.field)

    def test_mass_rejections(self):
        _,_,m,_ = self.data()
        self.reject('molar_mass_names_mismatch',masses=[])
        self.reject('molar_mass_names_mismatch',masses=[replace(m[0],name='unknown')])
        self.reject('duplicate_molar_mass',masses=m+m)
        self.reject('invalid_molar_mass',masses=[{}])
        self.reject('invalid_collection',masses=4)
        for value in ('', ' ', None):
            self.reject('invalid_text',masses=[replace(m[0],source=value)])
        for value in (True, '16', math.nan, math.inf, 10**1000):
            self.reject('invalid_number',masses=[replace(m[0],molar_mass_g_mol=value)])
        for value in (0, -1):
            self.reject('invalid_domain',masses=[replace(m[0],molar_mass_g_mol=value)])
        self.reject('numeric_range',masses=[replace(m[0],molar_mass_g_mol=1e308)])

    def no_reference(self, code, **changes):
        """A reference state without a gas root leaves only Bg and itself unset."""
        rows, pairs, masses, kw = self.data()
        expected = self.call(rows, pairs, masses, kw)
        kw.update(changes)
        state = self.call(rows, pairs, masses, kw)
        self.assertIsNone(state.reference)
        self.assertIsNone(state.reference_z_factor)
        self.assertIsNone(state.bg_m3_m3)
        self.assertTrue(state.reference_unavailable_reason.startswith(code+': reference.'))
        self.assertEqual((state.reservoir, state.density_kg_m3, state.cg_per_kpa),
                         (expected.reservoir, expected.density_kg_m3, expected.cg_per_kpa))

    def test_state_and_reference_fail_independently(self):
        self.reject('gas_root_not_stable','reservoir.',temperature_k=150,pressure_kpa=1000)
        self.no_reference('gas_root_not_stable',reference_temperature_k=150,reference_pressure_kpa=1000)
        self.no_reference('ambiguous_root',reference_temperature_k=150,reference_pressure_kpa=1691.4303621557152)
        self.reject('invalid_domain','reference.',reference_pressure_kpa=1e-30)
        self.reject('invalid_number','reference.',reference_temperature_k=True)
        self.reject('gas_assumption_required','reference.',reference_gas_phase_assumed=False)
        self.reject('gas_assumption_required','reservoir.',gas_phase_assumed=False)
        self.reject('sum_not_one','reservoir.',rows=[replace(self.data()[0][0],mole_fraction=.99)])
        rows,pairs,masses,_=self.data(3)
        self.reject('missing_pair','reservoir.',rows=rows,pairs=[],masses=masses)

    def test_conditioning_guard_on_both_roots(self):
        # Decimal construction of PR's triple point, approached from above T.
        self.reject('ill_conditioned_root','reservoir.',
                    pressure_kpa=4499.641203962429, temperature_k=199.99614600608612)
        self.no_reference('ill_conditioned_root',
                          reference_pressure_kpa=4499.641203962429,
                          reference_temperature_k=199.99614600608612)

    def test_grid_and_near_conditioning_boundary(self):
        count = 0
        for i in (1,3):
            rows,pairs,masses,kw = self.data(i)
            for p in (10,100,1000,2500,4500,10000):
                for t in (150,200,300,450,600):
                    kw.update(pressure_kpa=p,temperature_k=t)
                    try:
                        state = self.call(rows,pairs,masses,kw)
                    except GasCompositionStateError as exc:
                        self.assertIn(exc.code,('invalid_domain','gas_root_not_stable',
                                              'ambiguous_root','ill_conditioned_root'))
                        continue
                    expected = oracle(rows,pairs,masses,p,t)
                    self.assertAlmostEqual(state.cg_per_kpa/float(expected['cg_per_kpa']),1,delta=2e-9)
                    self.assertAlmostEqual(state.dz_dp_per_kpa,float(expected['dz_dp_per_kpa']),delta=2e-12)
                    count += 1
        self.assertGreater(count,30)
        rows,pairs,masses,kw = self.data()
        kw.update(pressure_kpa=4499.641203962429,temperature_k=200.01414600608612)
        state = self.call(rows,pairs,masses,kw)
        expected = oracle(rows,pairs,masses,kw['pressure_kpa'],kw['temperature_k'])
        self.assertAlmostEqual(state.cg_per_kpa/float(expected['cg_per_kpa']),1,delta=2e-9)
        self.assertAlmostEqual(state.dz_dp_per_kpa/float(expected['dz_dp_per_kpa']),1,delta=2e-9)

    def test_zero_fraction_mass_is_required_and_retained(self):
        rows,pairs,masses,kw = self.data()
        pure = self.call(rows,pairs,masses,kw)
        rows.append(replace(rows[0],name='CO2',species_class='CO2',mole_fraction=0))
        pairs.append(PRInteraction('HC-A','CO2',0,'Explicit synthetic zero'))
        self.reject('molar_mass_names_mismatch',rows=rows,pairs=pairs,masses=masses)
        masses.append(ComponentMolarMass('CO2',44,'Synthetic mass'))
        mixture = self.call(rows,pairs,masses,kw)
        for field in ('molar_mass_g_mol','density_kg_m3','z_factor','cg_per_kpa','bg_m3_m3'):
            self.assertEqual(getattr(mixture,field),getattr(pure,field))
        self.assertEqual(len(mixture.molar_masses),2)

    def test_derivative_at_eos_pressure_envelope_edges(self):
        rows,pairs,masses,kw = self.data()
        # Analytic derivative needs no out-of-domain pressure probe.
        for b,t in ((1e-5,400),(0.5,300)):
            pressure = b*4500*(t/200)/.0778
            pressure = math.nextafter(pressure, math.inf if b == 1e-5 else 0)
            kw.update(pressure_kpa=pressure,temperature_k=t)
            state = self.call(rows,pairs,masses,kw)
            expected = oracle(rows,pairs,masses,pressure,t)
            self.assertAlmostEqual(state.cg_per_kpa/float(expected['cg_per_kpa']),1,delta=5e-12)
        self.reject('invalid_domain','reservoir.',pressure_kpa=0.99e-5*4500*2/.0778)

    def test_portable_rejections(self):
        for case in self.fixture['rejections']:
            with self.subTest(case=case['id']):
                self.reject(case['expected_code'],case['field_prefix'],**case['overrides'])


if __name__ == '__main__':
    unittest.main()
