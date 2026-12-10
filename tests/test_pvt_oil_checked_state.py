"""Public checked oil state: numerical oracles, provenance guards and Pb sides."""
import copy
from dataclasses import FrozenInstanceError, replace
import json
import math
from pathlib import Path
import unittest
from unittest.mock import patch

from petro_methods._kernels.pvt.gas_gravity import FreeGasVolumeFactor
from petro_methods._kernels.pvt.oil_checked_state import checked_oil_state
from petro_methods._kernels.pvt.oil_equilibrium import OilEquilibriumError, bubblepoint_pressure
from petro_methods._kernels.pvt.oil_transport import oil_transport

FIXTURE = Path(__file__).resolve().parents[1] / 'specs/cases/pvt-oil-checked-state.json'


def fluid():
    return json.loads(FIXTURE.read_text())['cases'][4]['fluid']


def gas(p, t=150):
    return FreeGasVolumeFactor(bg_rb_scf=.003, pressure_psia=p, temperature_f=t,
                           standard_pressure_psia=14.65, standard_temperature_f=60)


def fixture_gas(record):
    return FreeGasVolumeFactor(bg_rb_scf=record['value'], pressure_psia=record['pressure_psia'],
                           temperature_f=record['temperature_f'],
                           standard_pressure_psia=record['standard_pressure_psia'],
                           standard_temperature_f=record['standard_temperature_f'])


def state(p, f=None):
    f = fluid() if f is None else f
    pb = bubblepoint_pressure(f)
    phase = 'saturated_oil_with_free_gas' if p < pb else 'bubblepoint' if p == pb else 'undersaturated_oil'
    return checked_oil_state(f, pressure_psia=p, phase=phase,
                             gas_volume_factor=gas(p, f['temperature_f']) if p < pb else None)


class CheckedOilStateTests(unittest.TestCase):
    def close(self, actual, expected, tol=3e-12):
        self.assertTrue(math.isfinite(actual))
        if expected == 0:
            self.assertEqual(actual, 0)
        else:
            self.assertLessEqual(abs(actual-expected), tol*abs(expected))

    def test_synthetic_fixture_and_existing_public_api_composition(self):
        cases = json.loads(FIXTURE.read_text())['cases']
        self.assertEqual(len(cases), 12)
        for case in cases:
            with self.subTest(case=case['id']):
                bg = fixture_gas(case['gas_volume_factor']) if case['gas_volume_factor'] else None
                args = dict(pressure_psia=case['pressure_psia'], phase=case['phase'])
                before = copy.deepcopy(case)
                actual = checked_oil_state(case['fluid'], gas_volume_factor=bg, **args)
                for key, expected in case['expected'].items():
                    self.close(actual[key], expected)
                previous = oil_transport(case['fluid'], **args, **(dict(gas_formation_volume_factor_rb_scf=bg.bg_rb_scf, gas_fvf_unit='RB/scf') if bg else {}))
                for key in previous:
                    if key != 'units':
                        self.assertEqual(actual[key], previous[key])
                self.assertEqual(case, before)
                self.assertEqual(actual['gas_volume_factor'], bg)
                self.assertEqual(actual['contract'], 'pvt-oil-checked-state/v1')

    def test_bg_rejected_before_using_transport(self):
        f = fluid()
        changes = [('pressure_psia', 1001, 'GAS_STATE_MISMATCH'),
                   ('pressure_psia', math.nextafter(1000, math.inf), 'GAS_STATE_MISMATCH'),
                   ('temperature_f', 151, 'GAS_STATE_MISMATCH'),
                   ('standard_pressure_psia', 14.7, 'STANDARD_CONDITION_MISMATCH'),
                   ('standard_temperature_f', 59, 'STANDARD_CONDITION_MISMATCH')]
        for field, value, code in changes:
            with self.subTest(field=field, value=value), patch('petro_methods._kernels.pvt.oil_checked_state.oil_transport') as backend:
                with self.assertRaises(OilEquilibriumError) as caught:
                    checked_oil_state(f, pressure_psia=1000, phase='saturated_oil_with_free_gas', gas_volume_factor=replace(gas(1000), **{field: value}))
                self.assertEqual(caught.exception.code, code)
                self.assertEqual(caught.exception.field, 'gas_volume_factor.'+field)
                backend.assert_not_called()
        for field in ('bg_rb_scf', 'pressure_psia', 'temperature_f', 'standard_pressure_psia', 'standard_temperature_f'):
            for value, code in [(True,'INVALID_NUMBER'), ('1000','INVALID_NUMBER'), (None,'INVALID_NUMBER'),
                                (float('nan'),'NON_FINITE_INPUT'), (float('inf'),'NON_FINITE_INPUT'), (10**400,'NON_FINITE_INPUT')]:
                with self.subTest(field=field, value=str(value)[:10]):
                    with self.assertRaises(OilEquilibriumError) as caught:
                        checked_oil_state(f, pressure_psia=1000, phase='saturated_oil_with_free_gas', gas_volume_factor=replace(gas(1000), **{field: value}))
                    self.assertEqual(caught.exception.code, code)
        for value in (0, -1, 1.001):
            with self.assertRaises(OilEquilibriumError) as caught:
                checked_oil_state(f, pressure_psia=1000, phase='saturated_oil_with_free_gas', gas_volume_factor=replace(gas(1000), bg_rb_scf=value))
            self.assertEqual(caught.exception.code, 'OUTSIDE_DOMAIN')

    def test_required_unused_phase_and_intersection_guards(self):
        f = fluid()
        for bg, code in [(None, 'MISSING_GAS_VOLUME_FACTOR'), (.003, 'INVALID_GAS_VOLUME_FACTOR'), ({}, 'INVALID_GAS_VOLUME_FACTOR')]:
            with self.assertRaises(OilEquilibriumError) as caught:
                checked_oil_state(f, pressure_psia=1000, phase='saturated_oil_with_free_gas', gas_volume_factor=bg)
            self.assertEqual(caught.exception.code, code)
        for p in (bubblepoint_pressure(f), 4000):
            with self.assertRaises(OilEquilibriumError) as caught:
                checked_oil_state(f, pressure_psia=p, phase='bubblepoint' if p==bubblepoint_pressure(f) else 'undersaturated_oil', gas_volume_factor=gas(p))
            self.assertEqual(caught.exception.code, 'UNUSED_GAS_VOLUME_FACTOR')
        for p in (129, 5001):
            with self.assertRaises(OilEquilibriumError) as caught:
                state(p)
            self.assertEqual(caught.exception.code, 'OUTSIDE_DOMAIN')
        for t in (99, 176):
            with self.assertRaises(OilEquilibriumError) as caught:
                state(4000, dict(f, temperature_f=t))
            self.assertEqual(caught.exception.code, 'OUTSIDE_DOMAIN')
        bad = copy.deepcopy(f); bad['units']['pressure'] = 'psig'
        with self.assertRaises(OilEquilibriumError):
            state(4000, bad)
        with self.assertRaises(OilEquilibriumError) as caught:
            checked_oil_state(f, pressure_psia=1000, phase='undersaturated_oil', gas_volume_factor=gas(1000))
        self.assertEqual(caught.exception.code, 'PHASE_MISMATCH')
        with self.assertRaises(OilEquilibriumError) as caught:
            checked_oil_state(f, pressure_psia=1000, phase='saturated_oil_with_free_gas', gas_volume_factor=replace(gas(1000), bg_rb_scf=1e-8))
        self.assertEqual(caught.exception.code, 'NON_POSITIVE_COMPRESSIBILITY')
        # A permitted fluid may have Pb above the joint operational window.
        with self.assertRaises(OilEquilibriumError) as caught:
            state(4000, dict(f, temperature_f=175, stock_tank_api=16.5, solution_gor_at_bubblepoint_scf_stb=1425))
        self.assertEqual(caught.exception.field, 'bubblepoint_pressure_psia')

    def test_crossing_pb_continuity_and_distinct_derivatives(self):
        f = fluid(); pb = bubblepoint_pressure(f)
        at = state(pb); left = state(math.nextafter(pb, 0)); right = state(math.nextafter(pb, math.inf))
        for key in ('solution_gor_scf_stb', 'formation_volume_factor_rb_stb', 'live_oil_viscosity_cp'):
            self.close(left[key], at[key]); self.close(right[key], at[key])
        self.assertEqual([s['derivative_side'] for s in (left, at, right)],
                         ['saturated_local', 'undersaturated_right_limit', 'undersaturated_local'])
        self.assertEqual(at['compressibility_definition'], 'negative_log_bo_derivative_fixed_rsb')
        self.assertEqual(left['compressibility_definition'], 'martin_effective_with_gas_release')
        self.assertGreater(left['compressibility_per_psi'], 0)
        self.assertLess(left['negative_log_bo_derivative_per_psi'], 0)
        self.assertNotAlmostEqual(left['compressibility_per_psi'], at['compressibility_per_psi'], places=8)
        self.close(at['compressibility_per_psi'], right['compressibility_per_psi'])
        self.assertEqual(at['solution_gor_derivative_scf_stb_per_psi'], 0)
        self.close(left['compressibility_per_psi'], (.003*left['solution_gor_derivative_scf_stb_per_psi']-left['formation_volume_factor_derivative_rb_stb_per_psi'])/left['formation_volume_factor_rb_stb'])
        for p in (1000, 4000):
            h=.01; row=state(p); lower=state(p-h); upper=state(p+h)
            self.close(row['formation_volume_factor_derivative_rb_stb_per_psi'], (upper['formation_volume_factor_rb_stb']-lower['formation_volume_factor_rb_stb'])/(2*h), 2e-8)
            self.close(row['solution_gor_derivative_scf_stb_per_psi'], (upper['solution_gor_scf_stb']-lower['solution_gor_scf_stb'])/(2*h), 2e-8)

    def test_external_value_is_used_without_eos_and_boundary_guards(self):
        f = fluid()
        low = state(1000)
        other = checked_oil_state(f, pressure_psia=1000, phase='saturated_oil_with_free_gas',
                                  gas_volume_factor=replace(gas(1000), bg_rb_scf=.004))
        self.assertEqual(other['gas_volume_factor'].bg_rb_scf, .004)
        self.close(other['compressibility_per_psi']-low['compressibility_per_psi'],
                   .001*low['solution_gor_derivative_scf_stb_per_psi']/low['formation_volume_factor_rb_stb'])
        for key in ('formation_volume_factor_rb_stb', 'solution_gor_scf_stb', 'live_oil_viscosity_cp'):
            self.assertEqual(low[key], other[key])
        for p in (130, 5000):
            self.assertGreater(state(p)['compressibility_per_psi'], 0)
        for p, code in [(True,'INVALID_NUMBER'), ('1000','INVALID_NUMBER'),
                        (float('inf'),'NON_FINITE_INPUT'), (10**400,'NON_FINITE_INPUT')]:
            with self.assertRaises(OilEquilibriumError) as caught:
                checked_oil_state(f, pressure_psia=p, phase='saturated_oil_with_free_gas', gas_volume_factor=gas(1000))
            self.assertEqual(caught.exception.code, code)
        with self.assertRaises(OilEquilibriumError) as caught:
            state(1000, dict(f, temperature_f=100, stock_tank_api=16.5,
                            gas_specific_gravity=.95, solution_gor_at_bubblepoint_scf_stb=20))
        self.assertEqual(caught.exception.code, 'NON_POSITIVE_COMPRESSIBILITY')
        self.assertEqual(caught.exception.field, 'vazquez_beggs_K')
        with self.assertRaises(OilEquilibriumError) as caught:
            state(1000, dict(f, standard_pressure_psia=14.7))
        self.assertEqual(caught.exception.code, 'STANDARD_CONDITION_MISMATCH')

    def test_no_aliasing_or_input_mutation(self):
        f = fluid(); before = copy.deepcopy(f); bg = gas(1000)
        a = checked_oil_state(f, pressure_psia=1000, phase='saturated_oil_with_free_gas', gas_volume_factor=bg)
        with self.assertRaises(FrozenInstanceError):
            bg.bg_rb_scf = .004
        a['units']['pressure']='psig'; a['standard_conditions']['pressure_psia']=0
        self.assertEqual(bg.bg_rb_scf, .003)
        self.assertEqual(f, before)
        self.assertEqual(state(1000)['gas_volume_factor'].bg_rb_scf, .003)
