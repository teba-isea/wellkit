import json
import math
from pathlib import Path
import unittest
from dataclasses import FrozenInstanceError

from petro_methods._kernels.pvt.gas_gravity import (
    GasGravityInputError, pseudocritical_mccain, pseudoreduced_mccain, bg_from_z,
)

FIXTURE = Path(__file__).resolve().parents[1] / 'specs/cases/pvt-gas-gravity.json'


class GasGravityTests(unittest.TestCase):
    def setUp(self):
        self.inputs = dict(gas_specific_gravity_air=.75, dry_hydrocarbon_gas=True,
                           pressure_psia=2500, temperature_rankine=640)

    def test_independent_fixture_through_public_apis(self):
        data = json.loads(FIXTURE.read_text())
        for case in data['cases']:
            inputs = case['inputs']
            critical = pseudocritical_mccain(gas_specific_gravity_air=inputs['gas_specific_gravity_air'],
                                             dry_hydrocarbon_gas=inputs['dry_hydrocarbon_gas'])
            reduced = pseudoreduced_mccain(**inputs)
            for result, fields in ((critical, ('pressure_psia','temperature_rankine')),
                                   (reduced, ('pressure_reduced','temperature_reduced'))):
                for field in fields:
                    with self.subTest(case=case['id'], field=field):
                        self.assertTrue(math.isclose(getattr(result,field), float(case['expected'][field]),
                                                    rel_tol=data['relative_tolerance']))

    def test_fixture_rejections(self):
        for case in json.loads(FIXTURE.read_text())['rejections']:
            with self.subTest(case=case['id']):
                with self.assertRaises(GasGravityInputError) as error:
                    pseudoreduced_mccain(**case['inputs'])
                self.assertEqual(error.exception.code,case['expected_error'])
                self.assertEqual(error.exception.field,case['expected_field'])

    def test_numeric_types_and_finiteness(self):
        for field in ('gas_specific_gravity_air','pressure_psia','temperature_rankine'):
            for value in (True,False,None,'1',[],math.nan,math.inf,-math.inf,10**400):
                with self.subTest(field=field,value=repr(value)):
                    with self.assertRaises(GasGravityInputError) as error:
                        pseudoreduced_mccain(**dict(self.inputs,**{field:value}))
                    self.assertEqual(error.exception.code,'INVALID_NUMBER')
                    self.assertEqual(error.exception.field,field)
        with self.assertRaises(GasGravityInputError) as error:
            pseudocritical_mccain(gas_specific_gravity_air=math.nan,dry_hydrocarbon_gas=True)
        self.assertEqual(error.exception.code,'INVALID_NUMBER')

    def test_gravity_boundaries_and_adjacent_floats(self):
        for value in (.6,1.6):
            self.assertGreater(pseudocritical_mccain(gas_specific_gravity_air=value,
                                                   dry_hydrocarbon_gas=True).pressure_psia,0)
        for value in (math.nextafter(.6,-math.inf),math.nextafter(1.6,math.inf)):
            with self.assertRaises(GasGravityInputError) as error:
                pseudocritical_mccain(gas_specific_gravity_air=value,dry_hydrocarbon_gas=True)
            self.assertEqual(error.exception.code,'OUTSIDE_DOMAIN')

    def test_composition_assertion_is_explicit_and_strict(self):
        for value in (False,1,'dry',None):
            with self.assertRaises(GasGravityInputError) as error:
                pseudocritical_mccain(gas_specific_gravity_air=.75,dry_hydrocarbon_gas=value)
            self.assertEqual(error.exception.code,'UNSUPPORTED_GAS')
        with self.assertRaises(TypeError):
            pseudocritical_mccain(gas_specific_gravity_air=.75)
        with self.assertRaises(TypeError):
            pseudoreduced_mccain(gas_specific_gravity_air=.75,dry_hydrocarbon_gas=True,
                                pressure_psig=2500,temperature_rankine=640)

    def test_absolute_state_positive_and_underflow(self):
        for field in ('pressure_psia','temperature_rankine'):
            for value in (0,-1):
                with self.assertRaises(GasGravityInputError) as error:
                    pseudoreduced_mccain(**dict(self.inputs,**{field:value}))
                self.assertEqual(error.exception.code,'OUTSIDE_DOMAIN')
            with self.assertRaises(GasGravityInputError) as error:
                pseudoreduced_mccain(**dict(self.inputs,**{field:5e-324}))
            self.assertEqual(error.exception.code,'UNREPRESENTABLE_RESULT')

    def test_ratios_scale_and_reconstruct_absolute_state(self):
        critical = pseudocritical_mccain(gas_specific_gravity_air=.75,dry_hydrocarbon_gas=True)
        reduced = pseudoreduced_mccain(**self.inputs)
        doubled = pseudoreduced_mccain(**dict(self.inputs,pressure_psia=5000,temperature_rankine=1280))
        self.assertEqual(doubled.pressure_reduced,2*reduced.pressure_reduced)
        self.assertEqual(doubled.temperature_reduced,2*reduced.temperature_reduced)
        self.assertAlmostEqual(reduced.pressure_reduced*critical.pressure_psia,2500)
        self.assertAlmostEqual(reduced.temperature_reduced*critical.temperature_rankine,640)
        with self.assertRaises(FrozenInstanceError):
            critical.pressure_psia=1

    def test_exact_synthetic_unity_case_and_printed_coefficient(self):
        # Hand arithmetic at gamma=1 separates the printed 131.0 from 131.07.
        critical = pseudocritical_mccain(gas_specific_gravity_air=1,dry_hydrocarbon_gas=True)
        self.assertAlmostEqual(critical.pressure_psia,622.2,places=12)
        self.assertAlmostEqual(critical.temperature_rankine,444.7,places=12)


class GasBgFromZTests(unittest.TestCase):
    def setUp(self):
        self.inputs = dict(pressure_psia=2400, temperature_rankine=600, z_factor=.8,
                           standard_pressure_psia=15, standard_temperature_rankine=500,
                           standard_z_factor=1, dry_hydrocarbon_gas=True)

    def test_independent_decimal_fixture(self):
        data = json.loads(FIXTURE.read_text())['bg_from_z']
        for case in data['cases']:
            result = bg_from_z(**case['inputs'])
            with self.subTest(case=case['id']):
                self.assertTrue(math.isclose(result.bg_rcf_scf,float(case['expected_bg_rcf_scf']),
                                            rel_tol=data['relative_tolerance']))
                self.assertTrue(math.isclose(result.bg_rb_scf,float(case['expected_bg_rb_scf']),
                                            rel_tol=data['relative_tolerance']))
                for field in ('standard_pressure_psia','standard_temperature_rankine','standard_z_factor'):
                    self.assertEqual(getattr(result,field),case['inputs'][field])

    def test_fixture_rejections(self):
        for case in json.loads(FIXTURE.read_text())['bg_from_z']['rejections']:
            with self.subTest(case=case['id']):
                with self.assertRaises(GasGravityInputError) as error:
                    bg_from_z(**case['inputs'])
                self.assertEqual(error.exception.code,case['expected_error'])
                self.assertEqual(error.exception.field,case['expected_field'])

    def test_every_numeric_input_is_explicit_positive_and_finite(self):
        for field in self.inputs:
            if field == 'dry_hydrocarbon_gas':
                continue
            for value in (True,None,'1',math.inf,-math.inf,math.nan,10**400):
                with self.subTest(field=field,value=repr(value)):
                    with self.assertRaises(GasGravityInputError) as error:
                        bg_from_z(**dict(self.inputs,**{field:value}))
                    self.assertEqual(error.exception.code,'INVALID_NUMBER')
                    self.assertEqual(error.exception.field,field)
            for value in (0,-1):
                with self.assertRaises(GasGravityInputError) as error:
                    bg_from_z(**dict(self.inputs,**{field:value}))
                self.assertEqual(error.exception.code,'OUTSIDE_DOMAIN')
            omitted = dict(self.inputs)
            del omitted[field]
            with self.assertRaises(TypeError):
                bg_from_z(**omitted)

    def test_gas_assertion_and_units_not_inferred(self):
        for value in (False,1,None,'dry'):
            with self.assertRaises(GasGravityInputError) as error:
                bg_from_z(**dict(self.inputs,dry_hydrocarbon_gas=value))
            self.assertEqual(error.exception.code,'UNSUPPORTED_GAS')
        with self.assertRaises(TypeError):
            bg_from_z(**dict(self.inputs,pressure_psig=2400))

    def test_hand_calculation_and_barrel_units(self):
        result = bg_from_z(**self.inputs)
        # .8 * (600/500) * (15/2400) = .006 reservoir ft³/scf.
        self.assertAlmostEqual(result.bg_rcf_scf,.006,places=16)
        self.assertAlmostEqual(result.bg_rb_scf,.006*1728/(42*231),places=16)
        self.assertAlmostEqual(result.bg_rb_scf*(539/96),result.bg_rcf_scf,places=16)
        with self.assertRaises(FrozenInstanceError):
            result.standard_z_factor = .99

    def test_standard_z_and_reference_changes_are_not_ignored(self):
        base = bg_from_z(**self.inputs).bg_rcf_scf
        changed_z = bg_from_z(**dict(self.inputs,standard_z_factor=.98)).bg_rcf_scf
        changed_p = bg_from_z(**dict(self.inputs,standard_pressure_psia=30)).bg_rcf_scf
        changed_t = bg_from_z(**dict(self.inputs,standard_temperature_rankine=1000)).bg_rcf_scf
        self.assertAlmostEqual(changed_z,base/.98,places=15)
        self.assertAlmostEqual(changed_p,2*base,places=15)
        self.assertAlmostEqual(changed_t,base/2,places=15)

    def test_same_state_and_cancellable_extreme_products(self):
        result = bg_from_z(pressure_psia=1e300,temperature_rankine=1e300,z_factor=1,
                           standard_pressure_psia=1e300,standard_temperature_rankine=1e300,
                           standard_z_factor=1,dry_hydrocarbon_gas=True)
        self.assertAlmostEqual(result.bg_rcf_scf,1,places=15)
        self.assertAlmostEqual(result.bg_rb_scf,96/539,places=15)

    def test_unrepresentable_ratios_are_rejected(self):
        for changes,field in ((dict(pressure_psia=5e-324,temperature_rankine=1e308),'bg_rcf_scf'),
                              (dict(pressure_psia=1e308,standard_pressure_psia=5e-324),'bg_rcf_scf'),
                              (dict(pressure_psia=1,temperature_rankine=5e-324,z_factor=1,
                                    standard_pressure_psia=1,standard_temperature_rankine=1),'bg_rb_scf')):
            with self.subTest(changes=changes):
                with self.assertRaises(GasGravityInputError) as error:
                    bg_from_z(**dict(self.inputs,**changes))
                self.assertEqual(error.exception.code,'UNREPRESENTABLE_RESULT')
                self.assertEqual(error.exception.field,field)


if __name__ == '__main__':
    unittest.main()
