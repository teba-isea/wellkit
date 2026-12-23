import json
import math
from pathlib import Path
import unittest

from wellkit._kernels.pvt.gas_transport import (
    GasTransportInputError, density_from_z, viscosity_lee1966, cg_from_z_derivative,
)
from wellkit._kernels.pvt.gas_gravity import pseudoreduced_mccain
from wellkit._kernels.pvt.gas_z import z_kareem

FIXTURE=Path(__file__).resolve().parents[1]/'specs/cases/pvt-gas-transport.json'
METHODS={'density':density_from_z,'viscosity':viscosity_lee1966,'cg':cg_from_z_derivative}
EXPECTED={'density':'expected_lbm_ft3','viscosity':'expected_cp','cg':'expected_per_psi'}


class GasTransportTests(unittest.TestCase):
    def setUp(self):
        self.data=json.loads(FIXTURE.read_text())

    def test_independent_decimal_fixture(self):
        for operation,method in METHODS.items():
            for case in self.data[operation]:
                with self.subTest(operation=operation,case=case['id']):
                    self.assertTrue(math.isclose(method(**case['inputs']),float(case[EXPECTED[operation]]),
                                                rel_tol=self.data['relative_tolerance']))

    def test_fixture_rejections(self):
        for case in self.data['rejections']:
            with self.subTest(case=case['id']):
                with self.assertRaises(GasTransportInputError) as error:
                    METHODS[case['operation']](**case['inputs'])
                self.assertEqual(error.exception.code,case['expected_error'])
                self.assertEqual(error.exception.field,case['expected_field'])

    def test_numbers_finiteness_required_fields_and_assertions(self):
        for operation,method in METHODS.items():
            inputs=self.data[operation][0]['inputs']
            for field in inputs:
                if field=='dry_sweet_hydrocarbon_gas':
                    continue
                for value in (True,None,'1',[],math.nan,math.inf,-math.inf,10**400):
                    with self.subTest(operation=operation,field=field,value=repr(value)):
                        with self.assertRaises(GasTransportInputError) as error:
                            method(**dict(inputs,**{field:value}))
                        self.assertEqual(error.exception.code,'invalid_number')
                        self.assertEqual(error.exception.field,field)
                omitted=dict(inputs);del omitted[field]
                with self.assertRaises(TypeError):
                    method(**omitted)
            for value in (False,1,None,'sweet'):
                with self.assertRaises(GasTransportInputError) as error:
                    method(**dict(inputs,dry_sweet_hydrocarbon_gas=value))
                self.assertEqual(error.exception.code,'unsupported_gas')

    def test_viscosity_bounds_and_adjacent_float_rejections(self):
        inputs=self.data['viscosity'][2]['inputs']
        for field,low,high in (('pressure_psia',100.,8000.),('temperature_rankine',559.67,799.67),
                               ('molar_mass_g_mol',16.6,22.31)):
            for value in (low,high):
                self.assertGreater(viscosity_lee1966(**dict(inputs,**{field:value})),0)
            for value in (math.nextafter(low,-math.inf),math.nextafter(high,math.inf)):
                with self.assertRaises(GasTransportInputError) as error:
                    viscosity_lee1966(**dict(inputs,**{field:value}))
                self.assertEqual(error.exception.code,'invalid_domain')
                self.assertEqual(error.exception.field,field)
        for density in (.001,.366):
            self.assertGreater(viscosity_lee1966(**dict(inputs,density_g_cm3=density)),0)
        with self.assertRaises(GasTransportInputError):
            viscosity_lee1966(**dict(inputs,density_g_cm3=0.))

    def test_density_gas_law_and_no_gravity_substitution(self):
        inputs=self.data['density'][0]['inputs']
        rho=density_from_z(**inputs)
        self.assertAlmostEqual(rho*inputs['z_factor']*10.732*inputs['temperature_rankine'],
                               inputs['pressure_psia']*inputs['molar_mass_g_mol'],places=9)
        self.assertEqual(density_from_z(**dict(inputs,molar_mass_g_mol=43.5)),2*rho)
        with self.assertRaises(TypeError):
            density_from_z(pressure_psia=2500,temperature_rankine=640,z_factor=.85,
                           gas_specific_gravity_air=.75,dry_sweet_hydrocarbon_gas=True)

    def test_nonpositive_and_unrepresentable_density(self):
        inputs=self.data['density'][0]['inputs']
        for field in ('pressure_psia','temperature_rankine','z_factor','molar_mass_g_mol'):
            for value in (0,-1):
                with self.assertRaises(GasTransportInputError):
                    density_from_z(**dict(inputs,**{field:value}))
        for changes in (dict(pressure_psia=1e308,z_factor=5e-324),
                        dict(pressure_psia=5e-324,temperature_rankine=1e308)):
            with self.assertRaises(GasTransportInputError) as error:
                density_from_z(**dict(inputs,**changes))
            self.assertEqual(error.exception.code,'numeric_range')

    def test_cg_isothermal_volume_derivative_for_synthetic_linear_z(self):
        # At fixed T and composition, Z=1+a*p implies V proportional to 1/p+a.
        a=.0001;p=2500.;z=1+a*p
        actual=cg_from_z_derivative(pressure_psia=p,z_factor=z,dz_dp_per_psi=a,
                                    dry_sweet_hydrocarbon_gas=True)
        self.assertAlmostEqual(actual,1/(p*(1+a*p)),places=16)
        h=.1
        volume=lambda pressure:(1+a*pressure)/pressure
        independent=-(volume(p+h)-volume(p-h))/(2*h*volume(p))
        self.assertTrue(math.isclose(actual,independent,rel_tol=2e-9))
        self.assertEqual(cg_from_z_derivative(pressure_psia=2000,z_factor=.9,dz_dp_per_psi=0,
                                             dry_sweet_hydrocarbon_gas=True),.0005)

    def test_cg_stability_and_absolute_pressure(self):
        for derivative in (.0005,.0006):
            with self.assertRaises(GasTransportInputError) as error:
                cg_from_z_derivative(pressure_psia=2000,z_factor=1,dz_dp_per_psi=derivative,
                                     dry_sweet_hydrocarbon_gas=True)
            self.assertEqual(error.exception.code,'nonpositive_compressibility')
        with self.assertRaises(GasTransportInputError) as error:
            cg_from_z_derivative(pressure_psia=5e-324,z_factor=1,dz_dp_per_psi=0,
                                 dry_sweet_hydrocarbon_gas=True)
        self.assertEqual(error.exception.code,'numeric_range')

    def test_viscosity_uses_imposed_density_and_original_micropoise_units(self):
        inputs=self.data['viscosity'][2]['inputs']
        t=650.;mass=22.;rho=.08
        k=(9.4+.02*mass)*t**1.5/(209+19*mass+t)
        x=3.5+986/t+.01*mass;y=2.4-.2*x
        micropoise=k*math.exp(x*rho**y)
        self.assertAlmostEqual(viscosity_lee1966(**inputs)*10000,micropoise,places=10)
        self.assertGreater(viscosity_lee1966(**dict(inputs,density_g_cm3=.16)),
                           viscosity_lee1966(**inputs))
        # Pressure is a range check, not an implicit second density predictor.
        self.assertEqual(viscosity_lee1966(**dict(inputs,pressure_psia=3000)),
                         viscosity_lee1966(**inputs))

    def test_explicit_chain_from_gravity_with_mass_and_density_units(self):
        state=pseudoreduced_mccain(gas_specific_gravity_air=.75,pressure_psia=2500,
                                  temperature_rankine=640,dry_hydrocarbon_gas=True)
        z=z_kareem(pressure_reduced=state.pressure_reduced,
                   temperature_reduced=state.temperature_reduced,dry_hydrocarbon_gas=True)
        # Chosen air molar mass=29 g/mol explicitly; no module silently picks it.
        mass=.75*29
        rho=density_from_z(pressure_psia=2500,temperature_rankine=640,z_factor=z,
                           molar_mass_g_mol=mass,dry_sweet_hydrocarbon_gas=True)
        rho_g_cm3=rho*.45359237/(.3048**3)/1000
        mu=viscosity_lee1966(pressure_psia=2500,temperature_rankine=640,molar_mass_g_mol=mass,
                            density_g_cm3=rho_g_cm3,dry_sweet_hydrocarbon_gas=True)
        expected=self.data['explicit_composition']
        for actual,field in ((rho,'expected_lbm_ft3'),(rho_g_cm3,'expected_g_cm3'),(mu,'expected_cp')):
            self.assertTrue(math.isclose(actual,float(expected[field]),rel_tol=1e-11))


if __name__=='__main__':
    unittest.main()
