"""Public API checks against a dimensional Decimal EOS solved independently."""
from dataclasses import FrozenInstanceError, replace
from decimal import Decimal as D, localcontext
import itertools
import json
import math
from pathlib import Path
import unittest

from petro_methods._kernels.pvt.gas_composition_eos import (
    GasCompositionEOSError, PRComponent, PRInteraction, gas_volume_peng_robinson1976,
)

FIXTURE = Path(__file__).resolve().parents[1]/'specs/cases/pvt-gas-composition-eos.json'


def decimal_volume(rows, interactions, pressure, temperature):
    # Dimensional equation p(v): no production root solver or cubic coefficients.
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
        kij = {frozenset((k.component_1, k.component_2)): D(str(k.kij)) for k in interactions}
        a = sum(D(str(i.mole_fraction))*D(str(j.mole_fraction))*(ai[i.name]*ai[j.name]).sqrt()*
                (1 if i is j else 1-kij[frozenset((i.name, j.name))]) for i in rows for j in rows)
        b = sum(D(str(i.mole_fraction))*bi[i.name] for i in rows)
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
        volume = (lo+hi)/2
        return float(p*volume/(r*t)), float(volume)


class PengRobinsonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = json.loads(FIXTURE.read_text())['cases']

    def data(self, index=1):
        c = self.cases[index]
        return ([PRComponent(**r) for r in c['components']],
                [PRInteraction(**p) for p in c['interactions']],
                dict(pressure_kpa=c['pressure_kpa'], temperature_k=c['temperature_k'],
                     gas_phase_assumed=True))

    def test_fixture_and_independent_dimensional_oracle(self):
        for i, case in enumerate(self.cases):
            with self.subTest(case=case['id']):
                rows, pairs, kw = self.data(i)
                result = gas_volume_peng_robinson1976(rows, interactions=pairs, **kw)
                z, volume = decimal_volume(rows, pairs, kw['pressure_kpa'], kw['temperature_k'])
                self.assertAlmostEqual(result.z_factor, z, delta=2e-13)
                self.assertAlmostEqual(result.molar_volume_m3_mol/volume, 1, delta=2e-13)
                for field, expected in case['expected'].items():
                    self.assertAlmostEqual(getattr(result, field)/float(expected), 1, delta=2e-13)
                self.assertEqual(result.root_policy, 'unique_real_root')
                with self.assertRaises(FrozenInstanceError):
                    result.z_factor = 1

    def test_permutation_and_reversed_pair_invariance(self):
        rows, pairs, kw = self.data(3)
        reference = gas_volume_peng_robinson1976(rows, interactions=pairs, **kw)
        reversed_pairs = [replace(p, component_1=p.component_2, component_2=p.component_1)
                          for p in reversed(pairs)]
        for permutation in itertools.permutations(rows):
            self.assertEqual(reference, gas_volume_peng_robinson1976(
                permutation, interactions=reversed_pairs, **kw))

    def test_zero_fraction_reduction_and_explicit_zero_pair(self):
        rows, _, kw = self.data()
        pure = gas_volume_peng_robinson1976(rows, interactions=[], **kw)
        zero = replace(rows[0], name='CO2', species_class='CO2', mole_fraction=0)
        pair = PRInteraction(rows[0].name, 'CO2', 0, 'synthetic zero explicitly chosen')
        mixture = gas_volume_peng_robinson1976(rows+[zero], interactions=[pair], **kw)
        self.assertEqual(pure.z_factor, mixture.z_factor)
        self.assertEqual(pure.molar_volume_m3_mol, mixture.molar_volume_m3_mol)

    def test_dilute_limit_and_explicit_reference_volume_ratio(self):
        dilute, _, kw = self.data(0)
        z = gas_volume_peng_robinson1976(dilute, interactions=[], **kw).z_factor
        self.assertLess(abs(z-1), .0001)
        rows, pairs, state = self.data(3)
        reservoir = gas_volume_peng_robinson1976(rows, interactions=pairs, **state)
        rows, pairs, state = self.data(4)
        reference = gas_volume_peng_robinson1976(rows, interactions=pairs, **state)
        # Explicit chosen reference, same composition; no Zsc=1 assumption.
        ratio = reservoir.molar_volume_m3_mol/reference.molar_volume_m3_mol
        z1, v1 = decimal_volume(rows, pairs, 2500, 450)
        z0, v0 = decimal_volume(rows, pairs, 100, 300)
        self.assertAlmostEqual(ratio, v1/v0, delta=2e-14)
        # Density algebra with an explicitly chosen synthetic mixture molar mass.
        mass_kg_mol = .022
        self.assertAlmostEqual(mass_kg_mol/reservoir.molar_volume_m3_mol,
                               mass_kg_mol/v1, delta=2e-11)
        self.assertNotEqual(z0, 1)

    def reject(self, code, rows=None, pairs=None, **changes):
        default_rows, default_pairs, kw = self.data()
        kw.update(changes)
        with self.assertRaises(GasCompositionEOSError) as caught:
            gas_volume_peng_robinson1976(default_rows if rows is None else rows,
                                        interactions=default_pairs if pairs is None else pairs, **kw)
        self.assertEqual(caught.exception.code, code)
        self.assertTrue(caught.exception.field)

    def test_portable_rejection_fixture(self):
        for case in json.loads(FIXTURE.read_text())['rejections']:
            with self.subTest(case=case['id']):
                self.assertEqual(case['base_case'], 'pure')
                self.reject(case['expected_code'], **case['overrides'])

    def test_reject_multiple_roots(self):
        self.reject('NON_UNIQUE_ROOT', pressure_kpa=1000, temperature_k=150)

    def test_spinodal_numeric_ambiguity(self):
        # Independent Decimal90 discriminant zero, HC-A at 150 K.
        self.reject('AMBIGUOUS_ROOT', temperature_k=150,
                    pressure_kpa=1691.4303621557152)
        self.reject('NON_UNIQUE_ROOT', temperature_k=150, pressure_kpa=1691.42)
        rows, pairs, kw = self.data()
        kw.update(temperature_k=150, pressure_kpa=1691.44)
        result = gas_volume_peng_robinson1976(rows, interactions=pairs, **kw)
        z, _ = decimal_volume(rows, pairs, kw['pressure_kpa'], kw['temperature_k'])
        self.assertAlmostEqual(result.z_factor, z, delta=2e-13)

    def test_pure_species_and_accepted_grid(self):
        checked = 0
        for index in (1, 3):
            rows, pairs, kw = self.data(index)
            for t in (150, 200, 300, 450, 600):
                for p in (10, 100, 1000, 2500, 4500, 10000):
                    kw.update(temperature_k=t, pressure_kpa=p)
                    try:
                        result = gas_volume_peng_robinson1976(rows, interactions=pairs, **kw)
                    except GasCompositionEOSError as exc:
                        self.assertIn(exc.code, ('OUTSIDE_DOMAIN', 'NON_UNIQUE_ROOT', 'AMBIGUOUS_ROOT'))
                        continue
                    z, volume = decimal_volume(rows, pairs, p, t)
                    self.assertAlmostEqual(result.z_factor, z, delta=2e-12)
                    self.assertAlmostEqual(result.molar_volume_m3_mol/volume, 1, delta=2e-12)
                    checked += 1
        self.assertGreater(checked, 30)
        rows, _, kw = self.data()
        for species in ('CO2', 'H2S', 'N2'):
            row = replace(rows[0], name=species, species_class=species)
            result = gas_volume_peng_robinson1976([row], interactions=[], **kw)
            z, _ = decimal_volume([row], [], kw['pressure_kpa'], kw['temperature_k'])
            self.assertAlmostEqual(result.z_factor, z, delta=2e-13)

    def test_reject_missing_and_duplicate_pairs(self):
        rows, pairs, kw = self.data(3)
        self.reject('MISSING_PAIR', rows, pairs[:-1])
        self.reject('DUPLICATE_PAIR', rows, pairs+[pairs[0]])
        self.reject('INVALID_PAIR', rows, pairs+[PRInteraction('alien', 'CO2', 0, 'test')])
        self.reject('INVALID_PAIR', pairs=[PRInteraction('HC-A', 'HC-A', 0, 'test')])

    def test_reject_bad_composition_and_traceability(self):
        rows, _, _ = self.data()
        self.reject('SUM_NOT_ONE', [replace(rows[0], mole_fraction=.99)])
        self.reject('SUM_NOT_ONE', [replace(rows[0], mole_fraction=0)])
        self.reject('DUPLICATE_COMPONENT', rows+rows)
        self.reject('INVALID_TEXT', [replace(rows[0], source='')])
        self.reject('SPECIES_MISMATCH', [replace(rows[0], name='H2S')])
        self.reject('UNSUPPORTED_SPECIES', [replace(rows[0], species_class='water')])
        self.reject('OUTSIDE_DOMAIN', [])
        self.reject('INVALID_COMPONENT', [object()])
        self.reject('INVALID_COLLECTION', 123)
        for field in ('mole_fraction', 'critical_temperature_k', 'critical_pressure_kpa', 'acentric_factor'):
            for val in (True, float('inf'), float('nan'), '1', 10**1000):
                with self.subTest(field=field, value=str(val)[:20]):
                    self.reject('INVALID_NUMBER', [replace(rows[0], **{field: val})])
        for field, val in [('mole_fraction', -1), ('critical_temperature_k', 0),
                           ('critical_pressure_kpa', -1), ('acentric_factor', .51)]:
            self.reject('OUTSIDE_DOMAIN', [replace(rows[0], **{field: val})])

    def test_reject_invalid_interactions(self):
        rows, pairs, _ = self.data(3)
        for bad, code in [(object(), 'INVALID_INTERACTION'),
                          (replace(pairs[0], source=' '), 'INVALID_TEXT'),
                          (replace(pairs[0], kij=math.nan), 'INVALID_NUMBER'),
                          (replace(pairs[0], kij=1.1), 'OUTSIDE_DOMAIN')]:
            self.reject(code, rows, [bad]+pairs[1:])

    def test_state_and_numerical_envelope(self):
        for value in (False, None, 1, 'gas'):
            self.reject('GAS_ASSUMPTION_REQUIRED', gas_phase_assumed=value)
        for field in ('pressure_kpa', 'temperature_k'):
            for value in (True, '1', math.nan, math.inf):
                self.reject('INVALID_NUMBER', **{field: value})
            for value in (0, -1):
                self.reject('OUTSIDE_DOMAIN', **{field: value})
        self.reject('OUTSIDE_DOMAIN', temperature_k=10000)
        self.reject('OUTSIDE_DOMAIN', pressure_kpa=1e-30)
        self.reject('OUTSIDE_DOMAIN', pressure_kpa=1e20)
        self.reject('OUTSIDE_DOMAIN', pressure_kpa=1e308, temperature_k=1e-308)


if __name__ == '__main__':
    unittest.main()
