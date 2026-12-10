"""One composition, distinct thermodynamic and zero-density transport contracts."""
import json
from dataclasses import fields,FrozenInstanceError
from fractions import Fraction
from pathlib import Path
import unittest

from petro_methods._kernels.pvt.gas_composition_eos import PRComponent,PRInteraction
from petro_methods._kernels.pvt.gas_composition_state import ComponentMolarMass,GasCompositionStateError,gas_state_peng_robinson1976
from petro_methods._kernels.pvt.dilute_gas_mixture_viscosity import DiluteComponent,DiluteViscosityError,binary_dilute_viscosity

FIXTURE=Path(__file__).resolve().parents[1]/'specs/cases/pvt-gas-composition-bounded-profile.json'


class BoundedGasProfileTests(unittest.TestCase):
    def test_independent_outputs_same_composition_distinct_regimes(self):
        d=json.loads(FIXTURE.read_text())
        rows=[PRComponent(**r) for r in d['components']]
        pairs=[PRInteraction(**r) for r in d['interactions']]
        masses=[ComponentMolarMass(**r) for r in d['molar_masses']]
        state=gas_state_peng_robinson1976(rows,interactions=pairs,molar_masses=masses,**d['state'])
        for field,expected in d['expected_state'].items():
            value=state.reservoir.molar_volume_m3_mol if field=='molar_volume_m3_mol' else getattr(state,field)
            self.assertAlmostEqual(value/float(expected),1,delta=5e-12)
        transport=d['transport']
        gas_rows=[DiluteComponent(r.name,r.mole_fraction,m.molar_mass_g_mol/1000,mu)
                  for r,m,mu in zip(rows,masses,transport['pure_viscosities_pa_s'])]
        kw=dict(interaction_viscosity_pa_s=transport['interaction_viscosity_pa_s'],cross_section_ratio=transport['cross_section_ratio'],
                temperature_k=transport['temperature_k'],temperature_unit='K',molar_mass_unit='kg/mol',
                viscosity_unit='Pa*s',composition_basis='mole_fraction',regime='zero_density_limit')
        mu0=binary_dilute_viscosity(gas_rows,**kw)
        expected=float(Fraction(transport['expected_rational_multiplier']))*transport['scale_pa_s']
        self.assertAlmostEqual(mu0.viscosity_pa_s/expected,1,delta=2e-15)
        self.assertEqual({r.name:r.mole_fraction for r in state.reservoir.components},
                         {r.name:r.mole_fraction for r in mu0.components})
        self.assertEqual(mu0.regime,'zero_density_limit')
        self.assertNotIn('viscosity_pa_s',{f.name for f in fields(state)})
        self.assertNotIn('pressure_kpa',{f.name for f in fields(mu0)})
        self.assertAlmostEqual(state.density_kg_m3*state.reservoir.molar_volume_m3_mol,state.molar_mass_g_mol/1000)
        self.assertAlmostEqual(state.bg_m3_m3,state.reservoir.molar_volume_m3_mol/state.reference.molar_volume_m3_mol)
        with self.assertRaises(FrozenInstanceError):state.viscosity_pa_s=mu0.viscosity_pa_s
        with self.assertRaises(TypeError):binary_dilute_viscosity(gas_rows,**kw,pressure_kpa=5000)
        with self.assertRaises(TypeError):gas_state_peng_robinson1976(rows,interactions=pairs,molar_masses=masses,
                                                                   **d['state'],viscosity_pa_s=mu0.viscosity_pa_s)
        with self.assertRaises(DiluteViscosityError):binary_dilute_viscosity(gas_rows,**(kw|dict(regime='dense_gas')))
        with self.assertRaises(GasCompositionStateError):gas_state_peng_robinson1976(rows,interactions=pairs,molar_masses=masses,
                                                                                  **(d['state']|dict(pressure_kpa=0)))
        with self.assertRaises(GasCompositionStateError):gas_state_peng_robinson1976(rows,interactions=[],molar_masses=masses,**d['state'])


if __name__=='__main__':unittest.main()
