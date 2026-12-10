from dataclasses import replace, FrozenInstanceError
import json
import math
from pathlib import Path
import unittest
from petro_methods._kernels.pvt.water import WaterInputError, solution_gas_mccain
from petro_methods._kernels.pvt.water_state import liquid_state
from petro_methods._kernels.pvt.gas_gravity import FreeGasVolumeFactor
from petro_methods._kernels.pvt.water_effective_state import effective_state


class WaterEffectiveTests(unittest.TestCase):
    def inputs(self, p=2000):
        return dict(temperature_f=220, pressure_psia=p, bubble_point_psia=3000,
                    salinity_weight_percent=10, salinity_basis='wt_percent_mccain_stock_density',
                    viscosity_basis='methane_free_nacl_surrogate',
                    gas_volume_factor=self.bg(p) if p<3000 else None)

    def bg(self, p):
        return FreeGasVolumeFactor(bg_rb_scf=.0012,pressure_psia=p,temperature_f=220,
                               standard_pressure_psia=14.65,standard_temperature_f=60)

    def test_independent_fixture_both_sides_and_boundary(self):
        data=json.loads((Path(__file__).resolve().parents[1]/'specs/cases/pvt-water-effective-state.json').read_text())
        for case in data['cases']:
            args=dict(case['inputs'],salinity_basis='wt_percent_mccain_stock_density',viscosity_basis='methane_free_nacl_surrogate')
            bg=None if case['bg_rb_scf'] is None else replace(self.bg(args['pressure_psia']),bg_rb_scf=case['bg_rb_scf'],temperature_f=args['temperature_f'])
            result=effective_state(**args,gas_volume_factor=bg)
            for field,expected in case['expected'].items():
                actual=getattr(result,field) if hasattr(result,field) else getattr(result.equilibrium,field)
                self.assertTrue(math.isclose(actual,float(expected),rel_tol=2e-12),(field,actual,expected))
            self.assertEqual(result.bubble_point_psia,args['bubble_point_psia'])
            self.assertEqual(result.equilibrium.standard_pressure_psia,14.65)
            self.assertEqual(result.equilibrium.standard_temperature_f,60)

    def test_gas_term_units_and_scaling(self):
        args=self.inputs();r=effective_state(**args)
        h=.25
        gasargs={k:args[k] for k in ['temperature_f','pressure_psia','salinity_weight_percent','bubble_point_psia']}
        slope=(solution_gas_mccain(**dict(gasargs,pressure_psia=2000+h))-
               solution_gas_mccain(**dict(gasargs,pressure_psia=2000-h)))/(2*h)
        term=r.compressibility_per_psi-r.liquid_compressibility_per_psi
        self.assertTrue(math.isclose(term,args['gas_volume_factor'].bg_rb_scf/r.equilibrium.bw_rb_stb*slope,rel_tol=1e-10))
        double=effective_state(**dict(args,gas_volume_factor=replace(args['gas_volume_factor'],bg_rb_scf=.0024)))
        self.assertTrue(math.isclose(double.compressibility_per_psi-double.liquid_compressibility_per_psi,2*term,rel_tol=1e-14))
        # RB/scf / (RB/STB) * scf/STB/psi = 1/psi; SI conversion cancels
        # both barrel/ft3 volumes and the psi derivative scaling.
        barrel=.158987294928;cuft=.3048**3;psi=.45359237*9.80665/.0254**2
        si=(.0012*barrel/cuft)/r.equilibrium.bw_rb_stb*(slope*cuft/barrel/psi)
        self.assertTrue(math.isclose(si,term/psi,rel_tol=1e-10))

    def test_pb_has_separate_kinds_no_forced_cw_continuity(self):
        left=effective_state(**self.inputs(3000-1e-5))
        at=effective_state(**self.inputs(3000))
        right=effective_state(**self.inputs(3000+1e-5))
        self.assertEqual(left.compressibility_kind,'effective_below_pb')
        self.assertEqual(at.compressibility_kind,'liquid_right_at_pb')
        self.assertEqual(right.compressibility_kind,'liquid_above_pb')
        self.assertGreater(left.compressibility_per_psi,at.compressibility_per_psi)
        for name in ['bw_rb_stb','density_lbm_ft3','rsw_scf_stb']:
            self.assertTrue(math.isclose(getattr(left.equilibrium,name),getattr(at.equilibrium,name),rel_tol=1e-8))
            self.assertTrue(math.isclose(getattr(right.equilibrium,name),getattr(at.equilibrium,name),rel_tol=1e-8))
        self.assertAlmostEqual(at.compressibility_per_psi,right.compressibility_per_psi,places=12)
        # Effective Cw is not -d(log saturated Bw)/dp.
        r1=effective_state(**self.inputs(2000-.1));r2=effective_state(**self.inputs(2000+.1))
        derivative=-(math.log(r2.equilibrium.bw_rb_stb)-math.log(r1.equilibrium.bw_rb_stb))/.2
        self.assertFalse(math.isclose(derivative,r1.compressibility_per_psi,rel_tol=.01))

    def test_joint_interval_and_previous_liquid_api_preserved(self):
        # Nonempty full interval T=200..250 F, p/Pb=1000..4000 psia,
        # S=0..15 wt%; all lie inside Kestin, Rsw, Bw and Osif bounds.
        for t in [200,225,250]:
            for s in [0,7.5,15]:
                for p in [1000,2500,4000]:
                    args=dict(self.inputs(p),temperature_f=t,salinity_weight_percent=s,bubble_point_psia=4000,
                              gas_volume_factor=replace(self.bg(p),temperature_f=t) if p<4000 else None)
                    result=effective_state(**args)
                    self.assertGreater(result.viscosity_cp,0)
                    self.assertLessEqual(result.equilibrium.salinity_mg_l,200000)
        args=self.inputs(4000); result=effective_state(**args)
        old=liquid_state(**{k:v for k,v in args.items() if k!='gas_volume_factor'})
        self.assertEqual(result.equilibrium,old.equilibrium)
        self.assertEqual(result.viscosity_cp,old.viscosity_cp)
        self.assertEqual(result.compressibility_per_psi,old.liquid_compressibility_per_psi)
        with self.assertRaises(FrozenInstanceError): result.viscosity_cp=1

    def test_reject_missing_wrong_base_units_state_and_nonfinite(self):
        args=self.inputs();bg=args['gas_volume_factor']
        bad=[None,.0012,replace(bg,standard_temperature_f=59),
             replace(bg,standard_pressure_psia=14.7),replace(bg,pressure_psia=2001),
             replace(bg,temperature_f=221)]
        for field in ['bg_rb_scf','temperature_f','pressure_psia','standard_temperature_f','standard_pressure_psia']:
            for value in [True,None,'1',float('nan'),float('inf'),10**1000]: bad.append(replace(bg,**{field:value}))
        for value in [0,-1]: bad.append(replace(bg,bg_rb_scf=value))
        for value in bad:
            with self.assertRaises(WaterInputError): effective_state(**dict(args,gas_volume_factor=value))
        for change in [dict(viscosity_basis=None),dict(salinity_basis='ppm'),dict(temperature_f=199),
                       dict(pressure_psia=999),dict(pressure_psia=4500),dict(bubble_point_psia=4500),
                       dict(salinity_weight_percent=26),dict(temperature_f=True),dict(bubble_point_psia=float('nan'))]:
            with self.assertRaises(WaterInputError): effective_state(**dict(args,**change))
        for p in [3000,4000]:
            with self.assertRaises(WaterInputError): effective_state(**dict(self.inputs(p),gas_volume_factor=self.bg(p)))


if __name__=='__main__': unittest.main()
