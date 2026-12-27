import json
import math
from pathlib import Path
import unittest

from wellkit._kernels.pvt.gas_z import GasZInputError, z_kareem
from wellkit._kernels.pvt.gas_gravity import (
    pseudoreduced_mccain, bg_from_z,
)

FIXTURE = Path(__file__).resolve().parents[1] / 'specs/cases/pvt-gas-explicit-z.json'


class KareemZTests(unittest.TestCase):
    def setUp(self):
        self.inputs = dict(pressure_reduced=3,temperature_reduced=1.6,dry_hydrocarbon_gas=True)

    def test_independent_decimal_fixture(self):
        data=json.loads(FIXTURE.read_text())
        for case in data['cases']:
            with self.subTest(case=case['id']):
                self.assertTrue(math.isclose(z_kareem(**case['inputs']),float(case['expected_z']),
                                            rel_tol=data['relative_tolerance']))

    def test_fixture_rejections(self):
        for case in json.loads(FIXTURE.read_text())['rejections']:
            with self.subTest(case=case['id']):
                with self.assertRaises(GasZInputError) as error:
                    z_kareem(**case['inputs'])
                self.assertEqual(error.exception.code,case['expected_error'])
                self.assertEqual(error.exception.field,case['expected_field'])

    def test_domain_extremes_and_adjacent_floats(self):
        for field,low,high in (('pressure_reduced',5e-3,15.),('temperature_reduced',1.15,3.)):
            for value in (low,high):
                self.assertGreater(z_kareem(**dict(self.inputs,**{field:value})),0)
            below=0. if field=='pressure_reduced' else math.nextafter(low,-math.inf)
            for value in (below,math.nextafter(high,math.inf)):
                with self.assertRaises(GasZInputError) as error:
                    z_kareem(**dict(self.inputs,**{field:value}))
                self.assertEqual(error.exception.code,'invalid_domain')
                self.assertEqual(error.exception.field,field)

    def test_invalid_types_finiteness_and_assertion(self):
        for field in ('pressure_reduced','temperature_reduced'):
            for value in (True,None,'1',[],math.nan,math.inf,-math.inf,10**400):
                with self.assertRaises(GasZInputError) as error:
                    z_kareem(**dict(self.inputs,**{field:value}))
                self.assertEqual(error.exception.code,'invalid_number')
                self.assertEqual(error.exception.field,field)
        for value in (False,1,None,'dry'):
            with self.assertRaises(GasZInputError) as error:
                z_kareem(**dict(self.inputs,dry_hydrocarbon_gas=value))
            self.assertEqual(error.exception.code,'unsupported_gas')
        with self.assertRaises(TypeError):
            z_kareem(pressure_reduced=3,temperature_reduced=1.6)
        with self.assertRaises(TypeError):
            z_kareem(pressure_psia=2000,temperature_rankine=610,dry_hydrocarbon_gas=True)

    def test_published_curve_readings_and_example_discrepancy(self):
        # Figure 4, p.486: approximate readings, not digitized experimental data.
        self.assertAlmostEqual(z_kareem(pressure_reduced=3,temperature_reduced=1.15,
                                       dry_hydrocarbon_gas=True),.47,delta=.02)
        self.assertAlmostEqual(z_kareem(pressure_reduced=15,temperature_reduced=3,
                                       dry_hydrocarbon_gas=True),1.32,delta=.02)
        value=z_kareem(pressure_reduced=3.0153,temperature_reduced=1.6155,
                       dry_hydrocarbon_gas=True)
        # Figure 10 approximate z=.83 is consistent; the printed .8242 is not
        # reproducible at four decimal places with Table 3 / equations 14–15.
        self.assertAlmostEqual(value,.83,delta=.005)
        self.assertGreater(abs(value-.8242),.001)

    def test_representative_grid_is_finite_positive(self):
        for i in range(38):
            tr=1.15+1.85*i/37
            for j in range(75):
                pr=.2+14.8*j/74
                value=z_kareem(pressure_reduced=pr,temperature_reduced=tr,dry_hydrocarbon_gas=True)
                self.assertTrue(math.isfinite(value) and value>0,(pr,tr,value))

    def test_explicit_composition_with_gravity_and_bg(self):
        data=json.loads(FIXTURE.read_text())
        case=data['explicit_composition']; inputs=case['inputs']
        reduced=pseudoreduced_mccain(
            gas_specific_gravity_air=inputs['gas_specific_gravity_air'],
            pressure_psia=inputs['pressure_psia'],temperature_rankine=inputs['temperature_rankine'],
            dry_hydrocarbon_gas=inputs['dry_hydrocarbon_gas'])
        z=z_kareem(pressure_reduced=reduced.pressure_reduced,
                   temperature_reduced=reduced.temperature_reduced,dry_hydrocarbon_gas=True)
        result=bg_from_z(pressure_psia=inputs['pressure_psia'],
                         temperature_rankine=inputs['temperature_rankine'],z_factor=z,
                         standard_pressure_psia=inputs['standard_pressure_psia'],
                         standard_temperature_rankine=inputs['standard_temperature_rankine'],
                         standard_z_factor=inputs['standard_z_factor'],dry_hydrocarbon_gas=True)
        self.assertTrue(math.isclose(z,float(case['expected_z']),rel_tol=data['relative_tolerance']))
        self.assertTrue(math.isclose(result.bg_rb_scf,float(case['expected_bg_rb_scf']),
                                    rel_tol=data['relative_tolerance']))
        # The standard state is outside this correlation, so Zsc remains imposed.
        standard=pseudoreduced_mccain(gas_specific_gravity_air=.75,dry_hydrocarbon_gas=True,
                                     pressure_psia=14.65,temperature_rankine=519.67)
        self.assertAlmostEqual(z_kareem(pressure_reduced=standard.pressure_reduced,
                     temperature_reduced=standard.temperature_reduced,dry_hydrocarbon_gas=True),
                     1,delta=.01)
        with self.assertRaises(TypeError):
            bg_from_z(pressure_psia=2500,temperature_rankine=640,z_factor=z,
                      standard_pressure_psia=14.65,standard_temperature_rankine=519.67,
                      dry_hydrocarbon_gas=True)


if __name__=='__main__':
    unittest.main()
