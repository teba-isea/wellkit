import json
import math
from dataclasses import FrozenInstanceError
from pathlib import Path
import unittest

from petro_methods._kernels.pvt.water_equilibrium import equilibrium_mccain_osif
from petro_methods._kernels.pvt.water import (WaterInputError, volumetrics_mccain,
    solution_gas_mccain, compressibility_above_bubble_point_osif, viscosity_mccain)


class WaterEquilibriumTests(unittest.TestCase):
    def inputs(self):
        return dict(temperature_f=220,pressure_psia=7000,salinity_weight_percent=10,
                    bubble_point_psia=3000,salinity_basis='wt_percent_mccain_stock_density')

    def close(self,a,b,rel=3e-12):
        self.assertTrue(math.isclose(a,b,rel_tol=rel,abs_tol=1e-13),(a,b))

    def test_independent_decimal_fixture_both_regimes(self):
        data=json.loads((Path(__file__).resolve().parents[1]/'specs/cases/pvt-water-equilibrium.json').read_text())
        for case in data['cases']:
            result=equilibrium_mccain_osif(**case['inputs'])
            for name in ['bw_rb_stb','density_lbm_ft3','stock_tank_density_lbm_ft3','rsw_scf_stb','salinity_mg_l']:
                self.close(getattr(result,name),float(case[name]))
            self.assertEqual(result.regime,case['regime'])
            self.assertEqual(result.standard_temperature_f,60)
            self.assertEqual(result.standard_pressure_psia,14.65)
            self.assertEqual(result.bw_model,'integrated_osif_eq59_from_pb' if result.regime=='undersaturated' else 'mccain_eq49_at_pressure')

    def test_boundary_continuity_and_dissolved_gas_inventory(self):
        inputs=self.inputs();pb=inputs['bubble_point_psia']
        boundary=equilibrium_mccain_osif(**dict(inputs,pressure_psia=pb))
        below=equilibrium_mccain_osif(**dict(inputs,pressure_psia=math.nextafter(pb,-math.inf)))
        above=equilibrium_mccain_osif(**dict(inputs,pressure_psia=math.nextafter(pb,math.inf)))
        for name in ['bw_rb_stb','density_lbm_ft3','rsw_scf_stb']:
            self.close(getattr(below,name),getattr(boundary,name))
            self.close(getattr(above,name),getattr(boundary,name))
        self.assertEqual(boundary.regime,'gas_saturated')
        self.assertEqual(above.regime,'undersaturated')
        high=equilibrium_mccain_osif(**inputs)
        self.assertEqual(boundary.rsw_scf_stb,high.rsw_scf_stb)
        self.assertLess(high.bw_rb_stb,boundary.bw_rb_stb)
        self.assertGreater(high.density_lbm_ft3,boundary.density_lbm_ft3)
        for result in [below,boundary,above,high]:
            self.close(result.bw_rb_stb*result.density_lbm_ft3,result.stock_tank_density_lbm_ft3)

    def test_saturated_branch_reuses_public_correlations(self):
        inputs=dict(self.inputs(),pressure_psia=2000)
        result=equilibrium_mccain_osif(**inputs)
        original=volumetrics_mccain(temperature_f=220,pressure_psia=2000,
                                    salinity_weight_percent=10,gas_saturated=True)
        self.assertEqual(result.bw_rb_stb,original.bw_rb_stb)
        self.assertEqual(result.density_lbm_ft3,original.density_lbm_ft3)
        self.assertEqual(result.rsw_scf_stb,solution_gas_mccain(temperature_f=220,pressure_psia=2000,
                          salinity_weight_percent=10,bubble_point_psia=3000))

    def test_osif_derivative_and_independent_numerical_integration(self):
        inputs=self.inputs();h=.25
        plus=equilibrium_mccain_osif(**dict(inputs,pressure_psia=7000+h))
        minus=equilibrium_mccain_osif(**dict(inputs,pressure_psia=7000-h))
        current=equilibrium_mccain_osif(**inputs)
        cw=compressibility_above_bubble_point_osif(temperature_f=220,pressure_psia=7000,
              salinity_mg_l=current.salinity_mg_l,bubble_point_psia=3000)
        self.close(-(math.log(plus.bw_rb_stb)-math.log(minus.bw_rb_stb))/(2*h),cw,rel=1e-7)
        self.close((math.log(plus.density_lbm_ft3)-math.log(minus.density_lbm_ft3))/(2*h),cw,rel=1e-7)
        # Independent composite Simpson integration of the printed denominator,
        # not the production log1p/Cw(Pb) antiderivative.
        count=1000;step=4000/count
        integral=step/3*math.fsum((1 if i in (0,count) else 4 if i%2 else 2)/
                   (7.033*(3000+i*step)+.5415*current.salinity_mg_l-537*220+403300)
                   for i in range(count+1))
        at=equilibrium_mccain_osif(**dict(inputs,pressure_psia=3000))
        self.close(current.bw_rb_stb/at.bw_rb_stb,math.exp(-integral))

    def test_salinity_conversion_is_explicit_stock_density_based(self):
        inputs=self.inputs();result=equilibrium_mccain_osif(**inputs)
        # Independent exact-definition conversion via kg/m3 and wt fraction:
        # rho[lbm/ft3]*0.45359237/(0.3048^3) * w *1000 = mg/L.
        expected=result.stock_tank_density_lbm_ft3*.45359237/(.3048**3)*.10*1000
        self.close(result.salinity_mg_l,expected)
        self.assertNotAlmostEqual(result.salinity_mg_l,100000)
        with self.assertRaises(WaterInputError) as caught:
            equilibrium_mccain_osif(**dict(inputs,salinity_weight_percent=26))
        self.assertEqual(caught.exception.field,'converted_salinity_mg_l')
        with self.assertRaises(WaterInputError) as caught:
            equilibrium_mccain_osif(**dict(inputs,salinity_basis='ppm_or_mg_l'))
        self.assertEqual(caught.exception.code,'UNSUPPORTED_SALINITY_BASIS')

    def test_domains_and_no_viscosity_extrapolation_or_external_cw(self):
        inputs=self.inputs()
        for field,lo,hi in [('temperature_f',200.,250.),('pressure_psia',1000.,10000.),('bubble_point_psia',1000.,5000.)]:
            for value in [lo,hi]:self.assertGreater(equilibrium_mccain_osif(**dict(inputs,**{field:value})).bw_rb_stb,0)
            for value in [math.nextafter(lo,-math.inf),math.nextafter(hi,math.inf)]:
                with self.assertRaises(WaterInputError) as caught:equilibrium_mccain_osif(**dict(inputs,**{field:value}))
                self.assertEqual(caught.exception.code,'OUTSIDE_DOMAIN')
        for field in ['temperature_f','pressure_psia','salinity_weight_percent','bubble_point_psia']:
            for value in [None,True,'100',math.inf,math.nan,10**400]:
                with self.assertRaises(WaterInputError) as caught:equilibrium_mccain_osif(**dict(inputs,**{field:value}))
                self.assertEqual(caught.exception.code,'INVALID_NUMBER')
        for value in [-1,27]:
            with self.assertRaises(WaterInputError):equilibrium_mccain_osif(**dict(inputs,salinity_weight_percent=value))
        with self.assertRaises(TypeError):equilibrium_mccain_osif(**dict(inputs,external_cw_per_psi=3e-6))
        # Accepted Osif-equilibrium temperature cannot be passed off as an
        # accepted viscosity state: existing viscosity contract stops at167 F.
        with self.assertRaises(WaterInputError) as caught:
            viscosity_mccain(temperature_f=220,pressure_psia=7000,salinity_weight_percent=10,bubble_point_psia=3000)
        self.assertEqual(caught.exception.field,'temperature_f')
        with self.assertRaises(FrozenInstanceError):equilibrium_mccain_osif(**inputs).bw_rb_stb=1


if __name__=='__main__':unittest.main()
