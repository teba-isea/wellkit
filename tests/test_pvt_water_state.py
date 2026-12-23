import json
import math
from pathlib import Path
import unittest
from dataclasses import FrozenInstanceError
from wellkit._kernels.pvt.water_state import water_viscosity_kestin, liquid_state
from wellkit._kernels.pvt.water import WaterInputError
from wellkit._kernels.pvt.water_equilibrium import equilibrium_mccain_osif


class WaterStateTests(unittest.TestCase):
    def inputs(self):
        return dict(temperature_f=220, pressure_psia=4000, bubble_point_psia=2500,
                    salinity_weight_percent=10, salinity_basis='wt_percent_mccain_stock_density',
                    viscosity_basis='methane_free_nacl_surrogate')

    def test_synthetic_decimal_oracle(self):
        data=json.loads((Path(__file__).resolve().parents[1]/'specs/cases/pvt-water-state.json').read_text())
        for row in data['cases']:
            inputs={k:v for k,v in row.items() if k!='viscosity_cp'}
            self.assertAlmostEqual(water_viscosity_kestin(**inputs),float(row['viscosity_cp']),places=14)

    def test_primary_table_unit_and_polynomial_sanity(self):
        # Kestin 1981 p75 Tables1/2, microPa s converted to cP.
        # Rounding to 0.1 microPa s, rather than treating rounded data as exact.
        self.assertAlmostEqual(water_viscosity_kestin(temperature_c=100,pressure_mpa=10,nacl_molality=0),.2846,delta=.00006)
        self.assertAlmostEqual(water_viscosity_kestin(temperature_c=100,pressure_mpa=10,nacl_molality=.5),.3029,delta=.00006)

    def test_public_python_and_json_match_published_table(self):
        from wellkit import call, fluids
        from wellkit.serialize import dumps, loads

        # Kestin et al. (1981), Table 6, p. 77, rounded to 0.1 microPa s.
        inputs = dict(temperature_c=75, pressure_mpa=20, nacl_molality=2.5)
        direct = fluids.water_viscosity_kestin(**inputs)
        self.assertAlmostEqual(direct, 0.5089, delta=0.00005)
        response = call("fluids.water_viscosity_kestin", inputs)
        self.assertEqual(response["operation"]["contract"], 1)
        self.assertEqual(loads(dumps(direct)), direct)
        self.assertEqual(response["result"]["data"], direct)

    def test_pressure_effect_and_salt_zero_limit(self):
        for t in [20,80,110,150]:
            zero=water_viscosity_kestin(temperature_c=t,pressure_mpa=10,nacl_molality=0)
            near=water_viscosity_kestin(temperature_c=t,pressure_mpa=10,nacl_molality=1e-12)
            self.assertTrue(math.isclose(zero,near,rel_tol=1e-12))
        for t,direction in [(20,-1),(110,1)]:
            low=water_viscosity_kestin(temperature_c=t,pressure_mpa=1,nacl_molality=0)
            high=water_viscosity_kestin(temperature_c=t,pressure_mpa=30,nacl_molality=0)
            self.assertGreater(direction*(high-low),0)

    def test_composition_and_pressure_derivative(self):
        inputs=self.inputs();result=liquid_state(**inputs)
        eq=equilibrium_mccain_osif(**{k:v for k,v in inputs.items() if k!='viscosity_basis'})
        self.assertEqual(result.equilibrium,eq)
        self.assertTrue(math.isclose(result.nacl_molality,1000*.1/(58.44277*.9),rel_tol=1e-15))
        h=.1
        plus=liquid_state(**dict(inputs,pressure_psia=4000+h)).equilibrium
        minus=liquid_state(**dict(inputs,pressure_psia=4000-h)).equilibrium
        cw=-(math.log(plus.bw_rb_stb)-math.log(minus.bw_rb_stb))/(2*h)
        self.assertTrue(math.isclose(cw,result.liquid_compressibility_per_psi,rel_tol=1e-7))
        self.assertEqual(result.viscosity_basis,'methane_free_nacl_surrogate')
        with self.assertRaises(FrozenInstanceError): result.viscosity_cp=1

    def test_pb_right_continuity_and_below_rejected(self):
        args=self.inputs();pb=args['bubble_point_psia']
        at=liquid_state(**dict(args,pressure_psia=pb))
        right=liquid_state(**dict(args,pressure_psia=pb+1e-5))
        self.assertEqual(at.compressibility_side,'liquid_right_at_pb')
        self.assertAlmostEqual(at.equilibrium.bw_rb_stb,right.equilibrium.bw_rb_stb,places=9)
        self.assertAlmostEqual(at.viscosity_cp,right.viscosity_cp,places=8)
        self.assertAlmostEqual(at.liquid_compressibility_per_psi,right.liquid_compressibility_per_psi,places=12)
        with self.assertRaises(WaterInputError) as cm:
            liquid_state(**dict(args,pressure_psia=pb-1))
        self.assertEqual(cm.exception.code,'unsupported_regime')

    def test_domain_edges_and_errors(self):
        for t in [20,150]:
            for p in [1,30]:
                for m in [0,5.4]: self.assertGreater(water_viscosity_kestin(temperature_c=t,pressure_mpa=p,nacl_molality=m),0)
        defaults=dict(temperature_c=100,pressure_mpa=20,nacl_molality=1)
        for key,values in [('temperature_c',[19.99,150.01]),('pressure_mpa',[.0999,30.001]),('nacl_molality',[-.001,5.401])]:
            for value in values+[True,None,'1',float('nan'),float('inf'),10**1000]:
                with self.subTest(key=key,value=str(value)[:30]):
                    with self.assertRaises(WaterInputError): water_viscosity_kestin(**dict(defaults,**{key:value}))
        for changes in [dict(viscosity_basis='gas_saturated'),dict(salinity_basis='ppm'),
                        dict(salinity_weight_percent=26),dict(pressure_psia=10001),
                        dict(temperature_f=167),dict(bubble_point_psia=5001)]:
            with self.assertRaises(WaterInputError): liquid_state(**dict(self.inputs(),**changes))
if __name__ == '__main__': unittest.main()
