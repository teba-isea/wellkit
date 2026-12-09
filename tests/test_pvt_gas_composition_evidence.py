"""Sparse external density comparisons; no fitted model or network dependency."""
from decimal import Decimal as D, localcontext
import json
from pathlib import Path
import unittest

from petro_methods.pvt.gas_composition_eos import PRComponent, PRInteraction
from petro_methods.pvt.gas_composition_state import ComponentMolarMass, gas_state_peng_robinson1976

FIXTURE = Path(__file__).resolve().parents[1]/'specs/cases/pvt-gas-composition-evidence.json'


def compare_point(fixture, point):
    """Exercise the accepted public state entry point with explicit inputs."""
    rows, masses = [], []
    for name, fraction in point['mole_fractions'].items():
        params = fixture['parameters'][name]
        rows.append(PRComponent(name, 'hydrocarbon' if name == 'CH4' else name,
                                float(fraction), params['critical_temperature_k'],
                                params['critical_pressure_kpa'], params['acentric_factor'],
                                params['source']))
        masses.append(ComponentMolarMass(name, params['molar_mass_g_mol'], params['source']))
    names = sorted(point['mole_fractions'])
    pair = PRInteraction(*names, fixture['kij'], fixture['interaction_source'])
    return gas_state_peng_robinson1976(
        rows, interactions=[pair], molar_masses=masses,
        pressure_kpa=float(point['pressure_kpa']), temperature_k=float(point['temperature_k']),
        reference_pressure_kpa=fixture['reference_pressure_kpa'],
        reference_temperature_k=fixture['reference_temperature_k'],
        gas_phase_assumed=True, reference_gas_phase_assumed=True,
    )


class CompositionEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = json.loads(FIXTURE.read_text())

    def test_published_checkpoints_and_frozen_comparison(self):
        for point in self.fixture['points']:
            with self.subTest(point=point['id']):
                state = compare_point(self.fixture,point)
                # Numerical regression tolerance, not experimental acceptance.
                self.assertAlmostEqual(state.density_kg_m3, point['pr_density_kg_m3'], delta=2e-10)
                self.assertAlmostEqual(state.z_factor, point['pr_z_factor'], delta=2e-13)
                with localcontext() as ctx:
                    ctx.prec = 50
                    deviation = 100*(D(str(state.density_kg_m3))/D(point['density_kg_m3'])-1)
                    self.assertAlmostEqual(float(deviation), point['density_deviation_percent'], delta=2e-10)
                    # Experimental-derived Z uses measured density plus explicit M.
                    z_from_density = (D(point['pressure_kpa'])*D(str(state.molar_mass_g_mol))/1000 /
                                      (D(point['density_kg_m3'])*D('0.00831446261815324')*
                                       D(point['temperature_k'])))
                    self.assertAlmostEqual(state.z_factor/float(z_from_density),
                                           float(D(point['density_kg_m3'])/D(str(state.density_kg_m3))),
                                           delta=2e-13)
                self.assertEqual(state.reservoir.root_policy,'unique_real_root')
                self.assertEqual(state.reference.root_policy,'unique_real_root')
                self.assertNotEqual(state.reference_z_factor,1)

    def test_experimental_provenance_units_and_composition(self):
        self.assertEqual(len(self.fixture['points']),8)
        self.assertEqual(self.fixture['kij'],0)
        self.assertEqual({p['source_doi'] for p in self.fixture['points']},
                         {'10.1016/j.jct.2005.10.004','10.1021/acs.jced.8b00433',
                          '10.1016/j.fluid.2016.08.002'})
        ids = set()
        for point in self.fixture['points']:
            self.assertNotIn(point['id'],ids)
            ids.add(point['id'])
            self.assertEqual(point['phase'],'Gas')
            self.assertEqual(sum(D(y) for y in point['mole_fractions'].values()),D(1))
            self.assertEqual(len(point['xml_sha256']),64)
            self.assertTrue(point['thermoml_xml'].endswith(point['source_doi']+'.xml'))
            self.assertGreater(point['numvalues_index_1based'],0)
            self.assertGreater(D(point['expanded_uncertainty_kg_m3']),0)

    def test_model_discrepancies_are_not_experimental_agreement(self):
        points = self.fixture['points']
        outside = [p for p in points if abs(p['pr_density_kg_m3']-float(p['density_kg_m3'])) >
                   float(p['expanded_uncertainty_kg_m3'])]
        self.assertEqual(len(outside),7)
        self.assertLess(min(p['density_deviation_percent'] for p in points),-6)
        self.assertGreater(max(p['density_deviation_percent'] for p in points),4)
        # The data compare density only; no experimental Cg, Bg or viscosity
        # agreement may be inferred from numerical EOS consistency.
        for point in points:
            self.assertNotIn('experimental_cg',point)
            self.assertNotIn('experimental_viscosity',point)


if __name__ == '__main__':
    unittest.main()
