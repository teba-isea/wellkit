"""Synthetic high-precision oracles for the visually verified oil equations."""
import copy
from decimal import Decimal,localcontext
import json
import math
from pathlib import Path
import unittest

from petro_methods._kernels.pvt.oil_equilibrium import OilEquilibriumError,bubblepoint_pressure,oil_equilibrium

FIXTURE=Path(__file__).resolve().parents[1]/'specs/cases/pvt-oil-equilibrium.json'


def base_fluid():
    return dict(fluid_kind='black_oil',temperature_f=180,stock_tank_api=35,gas_specific_gravity=.75,
                solution_gor_at_bubblepoint_scf_stb=600,standard_pressure_psia=14.65,standard_temperature_f=60,
                units=dict(pressure='psia',temperature='degF',solution_gor='scf/STB',formation_volume_factor='RB/STB',gas_gravity='air=1',oil_gravity='API',compressibility='1/psi'))


class OilEquilibriumTests(unittest.TestCase):
    def close(self,a,b):
        self.assertTrue(math.isfinite(a))
        self.assertLessEqual(abs(a-b),2e-12*abs(b))

    def assert_code(self,code,fn,*args,**kwargs):
        with self.assertRaises(OilEquilibriumError) as caught:fn(*args,**kwargs)
        self.assertEqual(caught.exception.code,code)

    def test_fixture_public_api(self):
        cases=json.loads(FIXTURE.read_text())['cases'];self.assertEqual(len(cases),12)
        for case in cases:
            with self.subTest(case=case['id']):
                args=case['input'];before=copy.deepcopy(args)
                fn=bubblepoint_pressure if case['operation']=='bubblepoint' else oil_equilibrium
                if 'error' in case['expected']:self.assert_code(case['expected']['error'],fn,**args)
                else:
                    actual=fn(**args)
                    if case['operation']=='bubblepoint':actual=dict(bubblepoint_pressure_psia=actual)
                    for key,wanted in case['expected']['values'].items():self.close(actual[key],wanted)
                    if case['operation']=='equilibrium':
                        self.assertEqual(actual['units'],args['fluid']['units'])
                        self.assertEqual(actual['phase'],args['phase'])
                        self.assertEqual(actual['pressure_psia'],args['pressure_psia'])
                        self.assertEqual(actual['standard_conditions'],dict(pressure_psia=14.65,temperature_f=60))
                self.assertEqual(args,before)

    def test_independent_decimal_pressure_inverse_and_bo(self):
        f=base_fluid()
        # Invert Pb to a prescribed Rs independently in Decimal and use that
        # pressure in the public API; no implementation helper supplies oracle Rs.
        for wanted_rs in (100,300,550):
            with localcontext() as context:
                context.prec=100;D=Decimal
                t=D(180);api=D(35);g=D('.75');go=D('141.5')/(D('131.5')+api)
                exponent=D('.00091')*t-D('.0125')*api
                pressure=D('18.2')*((D(wanted_rs)/g)**D('.83')*D(10)**exponent-D('1.4'))
                z=D(wanted_rs)*(g/go).sqrt()+D('1.25')*t
                wanted_bo=D('.9759')+D('.000120')*z**D('1.2')
            result=oil_equilibrium(f,pressure_psia=float(pressure),phase='saturated_oil_with_free_gas')
            self.close(result['solution_gor_scf_stb'],wanted_rs)
            self.close(result['formation_volume_factor_rb_stb'],float(wanted_bo))

    def test_pb_boundary_continuity_and_above_pb_branch(self):
        f=base_fluid();pb=bubblepoint_pressure(f)
        at=oil_equilibrium(f,pressure_psia=pb,phase='bubblepoint')
        self.assertEqual(at['solution_gor_scf_stb'],600)
        below=oil_equilibrium(f,pressure_psia=math.nextafter(pb,0),phase='saturated_oil_with_free_gas')
        above=oil_equilibrium(f,pressure_psia=math.nextafter(pb,math.inf),phase='undersaturated_oil',above_pb_compressibility_per_psi=1e-5)
        for state in (below,above):
            self.close(state['solution_gor_scf_stb'],600)
            self.close(state['formation_volume_factor_rb_stb'],at['formation_volume_factor_rb_stb'])
        self.assert_code('PHASE_MISMATCH',oil_equilibrium,f,pressure_psia=math.nextafter(pb,math.inf),phase='bubblepoint')
        higher=oil_equilibrium(f,pressure_psia=pb+1000,phase='undersaturated_oil',above_pb_compressibility_per_psi=2e-5)
        self.assertEqual(higher['solution_gor_scf_stb'],600)
        self.close(higher['formation_volume_factor_rb_stb']/at['formation_volume_factor_rb_stb'],math.exp(-.02))
        self.assertLess(higher['formation_volume_factor_rb_stb'],at['formation_volume_factor_rb_stb'])
        low=oil_equilibrium(f,pressure_psia=1000,phase='saturated_oil_with_free_gas')
        self.assertLess(low['solution_gor_scf_stb'],600)
        self.assertLess(low['formation_volume_factor_rb_stb'],at['formation_volume_factor_rb_stb'])

    def test_explicit_units_standard_conditions_and_no_mutation(self):
        f=base_fluid();before=copy.deepcopy(f)
        result=oil_equilibrium(f,pressure_psia=1000,phase='saturated_oil_with_free_gas')
        result['units']['pressure']='psig';result['standard_conditions']['pressure_psia']=0
        self.assertEqual(f,before)
        for field,value in (('pressure','psig'),('temperature','degR'),('solution_gor','m3/m3'),('compressibility','1/kPa')):
            bad=copy.deepcopy(f);bad['units'][field]=value
            self.assert_code('UNIT_MISMATCH',bubblepoint_pressure,bad)
        for field,value in (('standard_pressure_psia',14.7),('standard_pressure_psia',0),('standard_temperature_f',68)):
            self.assert_code('STANDARD_CONDITION_MISMATCH',bubblepoint_pressure,dict(f,**{field:value}))
        self.assert_code('UNSUPPORTED_FLUID',bubblepoint_pressure,dict(f,fluid_kind='volatile_oil'))

    def test_domain_finiteness_and_no_hidden_input(self):
        f=base_fluid()
        for field,value in (('temperature_f',99),('temperature_f',math.nextafter(325,math.inf)),
                            ('stock_tank_api',16.4),('stock_tank_api',45),('gas_specific_gravity',.58),
                            ('gas_specific_gravity',.96),('solution_gor_at_bubblepoint_scf_stb',0),
                            ('solution_gor_at_bubblepoint_scf_stb',1426)):
            self.assert_code('OUTSIDE_DOMAIN',bubblepoint_pressure,dict(f,**{field:value}))
        # Joint input window also requires correlated Pb inside the pressure window.
        self.assert_code('OUTSIDE_DOMAIN',bubblepoint_pressure,dict(f,temperature_f=325,stock_tank_api=16.5,gas_specific_gravity=.59,solution_gor_at_bubblepoint_scf_stb=1425))
        for key in ('temperature_f','stock_tank_api','gas_specific_gravity','solution_gor_at_bubblepoint_scf_stb'):
            for value in (float('nan'),float('inf'),10**400):self.assert_code('NON_FINITE_INPUT',bubblepoint_pressure,dict(f,**{key:value}))
            for value in (None,True,'1'):self.assert_code('INVALID_NUMBER',bubblepoint_pressure,dict(f,**{key:value}))
        for p in (0,129,7001):self.assert_code('OUTSIDE_DOMAIN',oil_equilibrium,f,pressure_psia=p,phase='saturated_oil_with_free_gas')
        self.assert_code('NON_FINITE_INPUT',oil_equilibrium,f,pressure_psia=1000,phase='saturated_oil_with_free_gas',above_pb_compressibility_per_psi=float('inf'))
        for co in (-1,.0011):self.assert_code('OUTSIDE_DOMAIN',oil_equilibrium,f,pressure_psia=4000,phase='undersaturated_oil',above_pb_compressibility_per_psi=co)
        for bad in (None,{},dict(f,extra=1)):
            self.assert_code('INVALID_FLUID',bubblepoint_pressure,bad)
