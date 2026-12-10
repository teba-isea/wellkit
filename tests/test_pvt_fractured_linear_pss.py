import json
import math
from dataclasses import FrozenInstanceError
from pathlib import Path
import unittest

from petro_methods._kernels.pvt.fractured_linear_pss import FracturedLinearPSS, FracturedLinearPSSError
from petro_methods._kernels.pvt.pss_material_balance import pss_material_balance, MaterialBalanceError


class FracturedLinearPSSTests(unittest.TestCase):
    def case(self):
        return json.loads((Path(__file__).resolve().parents[1]/'specs/cases/pvt-fractured-linear-pss.json').read_text())

    def close(self,a,b,rel=3e-12,absolute=1e-12):
        self.assertTrue(math.isclose(a,b,rel_tol=rel,abs_tol=absolute),(a,b))

    def test_independent_fixture_through_public_geometry_forecast(self):
        data=self.case();geometry=FracturedLinearPSS(**data['geometry'])
        for field in ['resistance_per_side_pa_s_per_m3','resistance_pa_s_per_m3','productivity_m3_per_pa_s']:
            self.close(getattr(geometry,field),data[field],absolute=0)
        states=geometry.forecast([s['time_s'] for s in data['states']],**data['tank'])
        for actual,expected in zip(states,data['states']):
            for field in ['average_pressure_pa','rate_m3_per_s','cumulative_m3']:
                self.close(getattr(actual,field),expected[field])
            self.close(actual.cumulative_m3,data['tank']['storage_m3_per_pa']*
                       (data['tank']['initial_pressure_pa']-actual.average_pressure_pa))
            self.close(actual.rate_m3_per_s,geometry.productivity_m3_per_pa_s*
                       (actual.average_pressure_pa-data['tank']['bottomhole_pressure_pa']))

    def test_independent_nested_profile_integration_and_two_faces(self):
        geometry=FracturedLinearPSS(**self.case()['geometry'])
        A,L,k,mu=geometry.area_per_side_m2,geometry.half_spacing_m,geometry.permeability_m2,geometry.viscosity_pa_s
        q_side,pf=.01,1e7
        n=600;dx=L/n
        # Independent numerical oracle: integrate the linearly falling flow
        # profile by trapezoids, then the resulting pressure field by Simpson.
        pressure=[pf]
        for i in range(n):
            flow_a=q_side*(1-i/n);flow_b=q_side*(1-(i+1)/n)
            pressure.append(pressure[-1]+mu/(k*A)*(flow_a+flow_b)*dx/2)
        average=dx/(3*L)*math.fsum(v*(1 if i in (0,n) else 4 if i%2 else 2)
                                  for i,v in enumerate(pressure))
        oracle_side=(average-pf)/q_side
        oracle_total=(average-pf)/(2*q_side)
        self.close(geometry.resistance_per_side_pa_s_per_m3,oracle_side,absolute=0)
        self.close(geometry.resistance_pa_s_per_m3,oracle_total,absolute=0)
        self.close(geometry.productivity_m3_per_pa_s,2*q_side/(average-pf),absolute=0)
        self.close(geometry.resistance_per_side_pa_s_per_m3,2*geometry.resistance_pa_s_per_m3,absolute=0)
        # Edge pressure is not average pressure: its resistance is 3/2 as large.
        self.close((pressure[-1]-pf)/(2*q_side),1.5*geometry.resistance_pa_s_per_m3,absolute=0)

    def test_exact_public_balance_composition_order_and_zero_head(self):
        data=self.case();geometry=FracturedLinearPSS(**data['geometry'])
        times=[1e6,0,1e6,1000];snapshot=times.copy()
        rows=geometry.forecast(times,**data['tank'])
        expected=pss_material_balance(times,productivity_m3_per_pa_s=geometry.productivity_m3_per_pa_s,**data['tank'])
        self.assertEqual(rows,expected);self.assertEqual(times,snapshot)
        self.assertEqual(rows[0],rows[2])
        self.assertEqual(geometry.forecast([],**data['tank']),())
        zero=dict(data['tank'],bottomhole_pressure_pa=data['tank']['initial_pressure_pa'])
        for state in geometry.forecast([0,1000,1e12],**zero):
            self.assertEqual(state.rate_m3_per_s,0);self.assertEqual(state.cumulative_m3,0)
            self.assertEqual(state.average_pressure_pa,zero['initial_pressure_pa'])

    def test_permeability_and_geometric_scaling_in_pressure_rate_and_N(self):
        data=self.case();base=FracturedLinearPSS(**data['geometry'])
        times=[0,1e4,2e5]
        twice=FracturedLinearPSS(**dict(data['geometry'],permeability_m2=2*base.permeability_m2))
        self.close(twice.productivity_m3_per_pa_s,2*base.productivity_m3_per_pa_s,absolute=0)
        faster=twice.forecast(times,**data['tank'])
        original=base.forecast([2*t for t in times],**data['tank'])
        for actual,expected in zip(faster,original):
            self.close(actual.average_pressure_pa,expected.average_pressure_pa)
            self.close(actual.cumulative_m3,expected.cumulative_m3)
            self.close(actual.rate_m3_per_s,2*expected.rate_m3_per_s)
        # Twice the area and explicitly twice the total S: unchanged J/S,
        # unchanged pressure evolution, twice rate and reservoir-volume output.
        larger=FracturedLinearPSS(**dict(data['geometry'],area_per_side_m2=2*base.area_per_side_m2))
        scaled_tank=dict(data['tank'],storage_m3_per_pa=2*data['tank']['storage_m3_per_pa'])
        for actual,expected in zip(larger.forecast(times,**scaled_tank),base.forecast(times,**data['tank'])):
            self.close(actual.average_pressure_pa,expected.average_pressure_pa)
            self.close(actual.rate_m3_per_s,2*expected.rate_m3_per_s)
            self.close(actual.cumulative_m3,2*expected.cumulative_m3)
        for field in ['half_spacing_m','viscosity_pa_s']:
            changed=FracturedLinearPSS(**dict(data['geometry'],**{field:2*getattr(base,field)}))
            self.close(changed.productivity_m3_per_pa_s,base.productivity_m3_per_pa_s/2,absolute=0)

    def test_validation_context_units_and_no_implicit_skin(self):
        params=self.case()['geometry']
        for field in ['permeability_m2','area_per_side_m2','half_spacing_m','viscosity_pa_s']:
            for value in [0,-1,None,True,'1',float('nan'),float('inf'),10**400]:
                with self.subTest(field=field,value=value), self.assertRaises(FracturedLinearPSSError) as caught:
                    FracturedLinearPSS(**dict(params,**{field:value}))
                self.assertEqual(caught.exception.code,'invalid_'+field)
        for changes,code in [(dict(context='finite_conductivity'),'unsupported_context'),
                             (dict(context='partial_rectangular_fracture'),'unsupported_context'),
                             (dict(context='multiple_fractures'),'unsupported_context'),
                             (dict(permeability_unit='mD'),'unsupported_units'),
                             (dict(area_unit='ft2'),'unsupported_units'),
                             (dict(length_unit='ft'),'unsupported_units'),
                             (dict(viscosity_unit='cP'),'unsupported_units')]:
            with self.assertRaises(FracturedLinearPSSError) as caught:FracturedLinearPSS(**dict(params,**changes))
            self.assertEqual(caught.exception.code,code)
        with self.assertRaises(TypeError):FracturedLinearPSS(**dict(params,skin=1))
        geometry=FracturedLinearPSS(**params)
        with self.assertRaises(FrozenInstanceError):geometry.area_per_side_m2=5

    def test_public_balance_errors_and_numerical_range(self):
        data=self.case();geometry=FracturedLinearPSS(**data['geometry'])
        for changes,code in [(dict(storage_m3_per_pa=0),'invalid_storage'),
                             (dict(bottomhole_pressure_pa=3e7),'invalid_pressure'),
                             (dict(volume_unit='STB'),'unsupported_units'),
                             (dict(time_unit='day'),'unsupported_units')]:
            with self.assertRaises(MaterialBalanceError) as caught:
                geometry.forecast([],**dict(data['tank'],**changes))
            self.assertEqual(caught.exception.code,code)
        with self.assertRaises(MaterialBalanceError):geometry.forecast([-1],**data['tank'])
        for params in [dict(permeability_m2=1e-300,area_per_side_m2=1e-300,half_spacing_m=1e300,viscosity_pa_s=1e300),
                       dict(permeability_m2=1e300,area_per_side_m2=1e300,half_spacing_m=1e-300,viscosity_pa_s=1e-300)]:
            with self.assertRaises(FracturedLinearPSSError) as caught:
                FracturedLinearPSS(**dict(data['geometry'],**params))
            self.assertIn(caught.exception.code,('resistance_range','productivity_range'))
        # Intermediate k*A and mu*L overflow, but their rational ratio is finite.
        balanced=FracturedLinearPSS(**dict(data['geometry'],permeability_m2=1e200,
                                         area_per_side_m2=1e200,half_spacing_m=1e200,viscosity_pa_s=1e200))
        self.close(balanced.resistance_pa_s_per_m3,1/6)
        self.close(balanced.productivity_m3_per_pa_s,6)
        self.assertEqual(balanced.forecast([0],**data['tank'])[0].rate_m3_per_s,6e7)


if __name__=='__main__':unittest.main()
