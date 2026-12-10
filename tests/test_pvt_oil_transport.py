"""Independent oil transport oracles and thermodynamic branch identities."""
import copy
import json
import math
from pathlib import Path
import unittest

from petro_methods._kernels.pvt.oil_transport import OilEquilibriumError,oil_transport
from petro_methods._kernels.pvt.oil_equilibrium import bubblepoint_pressure,oil_equilibrium

FIXTURE=Path(__file__).resolve().parents[1]/'specs/cases/pvt-oil-transport.json'


def fluid():
    return dict(fluid_kind='black_oil',temperature_f=150,stock_tank_api=35,gas_specific_gravity=.75,
                solution_gor_at_bubblepoint_scf_stb=600,standard_pressure_psia=14.65,standard_temperature_f=60,
                units=dict(pressure='psia',temperature='degF',solution_gor='scf/STB',formation_volume_factor='RB/STB',gas_gravity='air=1',oil_gravity='API',compressibility='1/psi'))

def state(f,p):
    pb=bubblepoint_pressure(f)
    if p<pb:return oil_transport(f,pressure_psia=p,phase='saturated_oil_with_free_gas',gas_formation_volume_factor_rb_scf=.002,gas_fvf_unit='RB/scf')
    return oil_transport(f,pressure_psia=p,phase='bubblepoint' if p==pb else 'undersaturated_oil')


class OilTransportTests(unittest.TestCase):
    def close(self,a,b,tol=3e-12):
        self.assertTrue(math.isfinite(a));self.assertLessEqual(abs(a-b),tol*abs(b))

    def assert_code(self,code,f,**args):
        with self.assertRaises(OilEquilibriumError) as caught:oil_transport(f,**args)
        self.assertEqual(caught.exception.code,code)

    def test_fixture_decimal_oracles_public_api(self):
        cases=json.loads(FIXTURE.read_text())['cases'];self.assertEqual(len(cases),12)
        for case in cases:
            with self.subTest(case=case['id']):
                args=case['input'];before=copy.deepcopy(args)
                if 'error' in case['expected']:
                    with self.assertRaises(OilEquilibriumError) as caught:oil_transport(**args)
                    self.assertEqual(caught.exception.code,case['expected']['error'])
                else:
                    actual=oil_transport(**args)
                    for key,wanted in case['expected']['values'].items():self.close(actual[key],wanted)
                    self.assertEqual(actual['phase'],args['phase'])
                    self.assertEqual(actual['units']['viscosity'],'cP')
                    self.assertEqual(actual['units']['compressibility'],'1/psi')
                self.assertEqual(args,before)

    def test_integrated_co_identity_and_not_local_co_times_delta(self):
        f=fluid();pb=bubblepoint_pressure(f);p=4000
        at=state(f,pb);actual=state(f,p)
        k=(-1433+5*600+17.2*150-1180*.75+12.61*35)/1e5
        self.close(actual['compressibility_per_psi'],k/p)
        self.close(actual['formation_volume_factor_rb_stb']/at['formation_volume_factor_rb_stb'],math.exp(-k*math.log(p/pb)))
        wrong=math.exp(-actual['compressibility_per_psi']*(p-pb))
        self.assertGreater(abs(wrong-actual['formation_volume_factor_rb_stb']/at['formation_volume_factor_rb_stb']),1e-4)
        h=.05
        derivative=(math.log(state(f,p+h)['formation_volume_factor_rb_stb'])-math.log(state(f,p-h)['formation_volume_factor_rb_stb']))/(2*h)
        self.close(-derivative,actual['compressibility_per_psi'],tol=2e-8)
        # Multiplicative integration identity between arbitrary above-Pb states.
        middle=state(f,3000)
        self.close(actual['formation_volume_factor_rb_stb']/middle['formation_volume_factor_rb_stb'],(3000/p)**k)

    def test_martin_balance_below_pb_without_false_liquid_derivative(self):
        f=fluid();p=1000;h=.01;actual=state(f,p)
        lower=oil_equilibrium(f,pressure_psia=p-h,phase='saturated_oil_with_free_gas')
        upper=oil_equilibrium(f,pressure_psia=p+h,phase='saturated_oil_with_free_gas')
        drs=(upper['solution_gor_scf_stb']-lower['solution_gor_scf_stb'])/(2*h)
        dbo=(upper['formation_volume_factor_rb_stb']-lower['formation_volume_factor_rb_stb'])/(2*h)
        expected=(.002*drs-dbo)/actual['formation_volume_factor_rb_stb']
        self.close(actual['compressibility_per_psi'],expected,tol=2e-8)
        # Bo grows below Pb; -dlogBo/dp alone would have the wrong sign.
        self.assertGreater(dbo,0);self.assertGreater(actual['compressibility_per_psi'],0)
        existing=oil_equilibrium(f,pressure_psia=p,phase='saturated_oil_with_free_gas')
        self.assertEqual(actual['formation_volume_factor_rb_stb'],existing['formation_volume_factor_rb_stb'])

    def test_bubblepoint_limits_and_viscosity_branches(self):
        f=fluid();pb=bubblepoint_pressure(f);at=state(f,pb)
        left=state(f,math.nextafter(pb,0));right=state(f,math.nextafter(pb,math.inf))
        for key in ('formation_volume_factor_rb_stb','live_oil_viscosity_cp','solution_gor_scf_stb'):
            self.close(left[key],at[key]);self.close(right[key],at[key])
        self.assertEqual(at['live_oil_viscosity_cp'],at['bubblepoint_viscosity_cp'])
        self.assertEqual(at['compressibility_branch'],'vazquez_beggs_right_limit_eq11')
        self.close(at['compressibility_per_psi'],right['compressibility_per_psi'])
        self.assertNotAlmostEqual(left['compressibility_per_psi'],at['compressibility_per_psi'],places=8)
        low=state(f,1000);high=state(f,4000)
        self.assertGreater(low['live_oil_viscosity_cp'],at['live_oil_viscosity_cp'])
        self.assertGreater(high['live_oil_viscosity_cp'],at['live_oil_viscosity_cp'])
        self.assertGreater(at['dead_oil_viscosity_cp'],at['live_oil_viscosity_cp'])
        self.assert_code('PHASE_MISMATCH',f,pressure_psia=math.nextafter(pb,math.inf),phase='bubblepoint')

    def test_units_domain_missing_inputs_and_no_mutation(self):
        f=fluid();before=copy.deepcopy(f);result=state(f,4000)
        result['units']['pressure']='psig';result['standard_conditions']['pressure_psia']=0
        self.assertEqual(f,before)
        bad=copy.deepcopy(f);bad['units']['pressure']='psig'
        self.assert_code('UNIT_MISMATCH',bad,pressure_psia=4000,phase='undersaturated_oil')
        for t in (99,math.nextafter(175,math.inf)):
            self.assert_code('OUTSIDE_DOMAIN',dict(f,temperature_f=t),pressure_psia=4000,phase='undersaturated_oil')
        for p in (129,5001):self.assert_code('OUTSIDE_DOMAIN',f,pressure_psia=p,phase='undersaturated_oil')
        for value in (float('inf'),float('nan'),10**400):
            self.assert_code('NON_FINITE_INPUT',f,pressure_psia=4000,phase='undersaturated_oil',gas_formation_volume_factor_rb_scf=value)
        for value in (0,-1,1.1):
            self.assert_code('OUTSIDE_DOMAIN',f,pressure_psia=1000,phase='saturated_oil_with_free_gas',gas_formation_volume_factor_rb_scf=value,gas_fvf_unit='RB/scf')
        for value in (None,True,'4000'):
            self.assert_code('INVALID_NUMBER',f,pressure_psia=value,phase='undersaturated_oil')
