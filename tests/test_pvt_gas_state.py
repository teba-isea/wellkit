from dataclasses import FrozenInstanceError
import json
import math
from pathlib import Path
import unittest
from unittest.mock import patch

from wellkit._kernels.pvt.gas_state import GasStateInputError, gas_state_from_gravity
from wellkit._kernels.pvt.gas_gravity import bg_from_z

FIXTURE=Path(__file__).resolve().parents[1]/'specs/cases/pvt-gas-state.json'


class GasStateTests(unittest.TestCase):
    def setUp(self):
        self.data=json.loads(FIXTURE.read_text())
        self.inputs=self.data['cases'][0]['inputs']

    def test_independent_high_precision_state_and_derivative_oracle(self):
        for case in self.data['cases']:
            with self.subTest(case=case['id']):
                state=gas_state_from_gravity(**case['inputs'])
                for field,expected in case['expected'].items():
                    self.assertTrue(math.isclose(getattr(state,field),float(expected),
                                                rel_tol=self.data['relative_tolerance'],
                                                abs_tol=self.data['derivative_absolute_tolerance_per_psi']
                                                if field=='dz_dp_per_psi' else 0),(field,getattr(state,field),expected))
                check=case['derivative_check']
                self.assertLess(float(check['difference_between_steps']),1e-15)
                self.assertEqual(state.standard_z_factor,.99)

    def test_fixture_rejections(self):
        for case in self.data['rejections']:
            with self.subTest(case=case['id']):
                with self.assertRaises(GasStateInputError) as error:
                    gas_state_from_gravity(**case['inputs'])
                self.assertEqual(error.exception.code,case['expected_error'])
                self.assertEqual(error.exception.field,case['expected_field'])

    def test_types_nonfinite_and_required_fields(self):
        for field in self.inputs:
            if field=='dry_sweet_hydrocarbon_gas':
                continue
            for value in (True,None,'1',[],math.nan,math.inf,-math.inf,10**400):
                with self.subTest(field=field,value=repr(value)):
                    with self.assertRaises(GasStateInputError) as error:
                        gas_state_from_gravity(**dict(self.inputs,**{field:value}))
                    self.assertEqual(error.exception.code,'invalid_number')
                    self.assertEqual(error.exception.field,field)
            for value in (0,-1):
                with self.assertRaises(GasStateInputError) as error:
                    gas_state_from_gravity(**dict(self.inputs,**{field:value}))
                self.assertEqual(error.exception.code,'invalid_domain')
            omitted=dict(self.inputs);del omitted[field]
            with self.assertRaises(TypeError):
                gas_state_from_gravity(**omitted)
        for value in (False,1,None,'sweet'):
            with self.assertRaises(GasStateInputError) as error:
                gas_state_from_gravity(**dict(self.inputs,dry_sweet_hydrocarbon_gas=value))
            self.assertEqual(error.exception.code,'unsupported_gas')

    def test_shared_boundaries_and_adjacent_floats(self):
        for field,lo,hi in (('air_molar_mass_g_mol',28.964,29.),):
            for value in (lo,hi):
                self.assertGreater(gas_state_from_gravity(**dict(self.inputs,**{field:value})).cg_per_psi,0)
            for value in (math.nextafter(lo,-math.inf),math.nextafter(hi,math.inf)):
                with self.assertRaises(GasStateInputError) as error:
                    gas_state_from_gravity(**dict(self.inputs,**{field:value}))
                self.assertEqual(error.exception.field,field)
    def test_outside_the_viscosity_data_the_state_has_no_viscosity(self):
        for changes,outside in (
                ({'temperature_rankine':559.66},('temperature_rankine',)),
                ({'temperature_rankine':799.68},('temperature_rankine',)),
                ({'pressure_psia':math.nextafter(8000,math.inf)},('pressure_psia',)),
                ({'gas_specific_gravity_air':16.59/29},('molar_mass_g_mol',)),
                ({'gas_specific_gravity_air':22.32/29},('molar_mass_g_mol',))):
            with self.subTest(changes=changes):
                state=gas_state_from_gravity(**dict(self.inputs,**changes))
                self.assertIsNone(state.viscosity_cp)
                self.assertEqual(state.viscosity_outside,outside)
                self.assertGreater(state.cg_per_psi,0)
        for changes in ({'temperature_rankine':559.67},{'temperature_rankine':799.67},
                        {'pressure_psia':8000},{'gas_specific_gravity_air':16.61/29},
                        {'gas_specific_gravity_air':22.30/29}):
            with self.subTest(changes=changes):
                state=gas_state_from_gravity(**dict(self.inputs,**changes))
                self.assertGreater(state.viscosity_cp,0)
                self.assertEqual(state.viscosity_outside,())

    def test_whole_sutton_and_kareem_domain_is_finite(self):
        for index in range(23):
            g=min(.57+index*.05,1.68)
            ppc=756.8-131*g-3.6*g*g
            tpc=169.2+349.5*g-74*g*g
            for tr in (1.1501,1.3,1.6,2.0,2.999):
                for pr in (.2001,1,3,6,10,14.999):
                    state=gas_state_from_gravity(**dict(self.inputs,gas_specific_gravity_air=g,
                        pressure_psia=pr*ppc,temperature_rankine=tr*tpc))
                    for field in ('z_factor','density_lbm_ft3','bg_rb_scf','cg_per_psi'):
                        value=getattr(state,field)
                        self.assertTrue(math.isfinite(value) and value>0,(g,tr,pr,field,value))

    def test_isothermal_derivative_matches_public_state_volume_differences(self):
        p=self.inputs['pressure_psia'];h=.1
        state=gas_state_from_gravity(**self.inputs)
        low=gas_state_from_gravity(**dict(self.inputs,pressure_psia=p-h))
        high=gas_state_from_gravity(**dict(self.inputs,pressure_psia=p+h))
        slope=(high.z_factor-low.z_factor)/(2*h)
        self.assertTrue(math.isclose(slope,state.dz_dp_per_psi,rel_tol=1e-8))
        volume=lambda s:s.z_factor*s.temperature_rankine/s.pressure_psia
        cg=-(volume(high)-volume(low))/(2*h*volume(state))
        self.assertTrue(math.isclose(cg,state.cg_per_psi,rel_tol=1e-8))

    def test_state_same_units_air_mass_and_standard_z_are_preserved(self):
        state=gas_state_from_gravity(**self.inputs)
        self.assertEqual(state.molar_mass_g_mol,.75*29)
        self.assertAlmostEqual(state.density_g_cm3,
                               state.density_lbm_ft3*.45359237/.3048**3/1000,places=15)
        self.assertAlmostEqual(state.cg_per_psi,1/state.pressure_psia-state.dz_dp_per_psi/state.z_factor,places=16)
        bg=bg_from_z(pressure_psia=state.pressure_psia,temperature_rankine=state.temperature_rankine,
                     z_factor=state.z_factor,standard_pressure_psia=14.65,
                     standard_temperature_rankine=519.67,standard_z_factor=.99,dry_hydrocarbon_gas=True)
        self.assertEqual(state.bg_rb_scf,bg.bg_rb_scf)
        altered=gas_state_from_gravity(**dict(self.inputs,standard_z_factor=1.02))
        self.assertNotEqual(altered.bg_rb_scf,state.bg_rb_scf)
        self.assertEqual(altered.viscosity_cp,state.viscosity_cp)
        other_air=gas_state_from_gravity(**dict(self.inputs,air_molar_mass_g_mol=28.964))
        self.assertEqual(other_air.z_factor,state.z_factor)
        self.assertNotEqual(other_air.density_lbm_ft3,state.density_lbm_ft3)
        with self.assertRaises(FrozenInstanceError):
            state.z_factor=1

    def test_derivative_model_drift_fails_closed(self):
        state=gas_state_from_gravity(**self.inputs)
        with patch('wellkit._kernels.pvt.gas_state.z_kareem',return_value=state.z_factor*1.001):
            with self.assertRaises(GasStateInputError) as error:
                gas_state_from_gravity(**self.inputs)
        self.assertEqual(error.exception.code,'derivative_model_mismatch')

    def test_representative_shared_domain_has_no_density_window(self):
        densities=[]
        for g in (.6,.7,.769):
            for t in (559.67,650,799.67):
                for p in (200,400,2000,5000,8000):
                    state=gas_state_from_gravity(**dict(self.inputs,gas_specific_gravity_air=g,
                                                       temperature_rankine=t,pressure_psia=p))
                    for field in ('z_factor','density_lbm_ft3','viscosity_cp','bg_rb_scf','cg_per_psi'):
                        self.assertTrue(math.isfinite(getattr(state,field)) and getattr(state,field)>0)
                    densities.append(state.density_g_cm3)
        # Outside the former 0.01-0.30 g/cm3 window on both sides.
        self.assertLess(min(densities),.01)
        self.assertGreater(max(densities),.3)


if __name__=='__main__':
    unittest.main()
