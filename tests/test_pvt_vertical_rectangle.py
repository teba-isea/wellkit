"""Published table, independent Neumann heat kernel, and public tank composition."""
from dataclasses import FrozenInstanceError
import json
import math
from pathlib import Path
import unittest

from petro_methods._kernels.pvt.vertical_rectangle_pss import CenteredRectanglePSS, RectanglePSSError
from petro_methods._kernels.pvt.pss_material_balance import pss_material_balance

CASES=Path(__file__).resolve().parents[1]/"specs/cases/pvt-vertical-rectangle.json"


def model(**changes):
    options=dict(permeability_m2=1e-12,thickness_m=10,viscosity_pa_s=.001,
        well_radius_m=.1,side_x_m=1000,side_y_m=2000,skin=1,
        context="closed_rectangle_centered_line_source_single_phase_pss",
        permeability_unit="m2",length_unit="m",viscosity_unit="Pa*s")
    return CenteredRectanglePSS(**(options|changes))


def heat_kernel_shape(aspect):
    # Regularize Neumann Green's diagonal, independently of the CA coth series.
    def series(coefficient):
        result=0.0
        n=1
        while True:
            term=2*math.exp(-coefficient*n*n)
            result+=term
            if term<1e-18:return result
            n+=1
    def integrand(t):
        if t<.05:
            x,y=series(1/(4*t)),series(aspect*aspect/(4*t))
            return (-math.expm1(-t)+x+y+x*y)/(4*math.pi*t)-1/aspect
        x,y=series(4*math.pi**2*t),series(4*math.pi**2*t/aspect**2)
        return (x+y+x*y)/aspect-math.exp(-t)/(4*math.pi*t)
    low,high=-20,math.log(40)
    n=8192
    h=(high-low)/n
    def transformed(u):
        t=math.exp(u)
        return integrand(t)*t
    integral=h/3*math.fsum((1 if i in (0,n) else 4 if i%2 else 2)*transformed(low+i*h)
                            for i in range(n+1))
    integral+=(1/(4*math.pi)-1/aspect)*math.exp(low)
    euler=.5772156649015328606
    regular=math.log(2)-euler+2*math.pi*integral
    return math.exp(math.log(4*aspect)-euler-2*regular)


class RectangleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.data=json.loads(CASES.read_text())

    def test_independent_high_precision_fixture_and_published_table(self):
        for c in self.data["cases"]:
            m=model(side_y_m=1000*c["aspect_ratio"])
            self.assertAlmostEqual(m.dietz_shape_factor,c["shape_factor"],delta=4e-13)
            self.assertAlmostEqual(m.geometric_resistance,c["geometric_resistance"],delta=2e-14)
            self.assertTrue(math.isclose(m.productivity_m3_per_pa_s,c["productivity_m3_per_pa_s"],rel_tol=3e-14))
        table=self.data["published_table"]
        for c in table["cases"]:
            actual=model(side_y_m=1000*c["aspect_ratio"]).dietz_shape_factor
            self.assertAlmostEqual(actual,c["shape_factor"],delta=table["absolute_tolerance"])

    def test_independent_standard_library_green_function_quadrature(self):
        for aspect in (1,1.5,2,4):
            actual=model(side_y_m=1000*aspect).dietz_shape_factor
            self.assertAlmostEqual(actual,heat_kernel_shape(aspect),delta=2e-8)

    def test_area_radius_convention_orientation_and_scale(self):
        m=model()
        self.assertEqual(m.area_m2,2e6)
        self.assertEqual(m.aspect_ratio,2)
        self.assertAlmostEqual(m.equal_area_radius_m,math.sqrt(m.area_m2/math.pi),delta=1e-12)
        rotated=model(side_x_m=2000,side_y_m=1000)
        for key in ("area_m2","dietz_shape_factor","geometric_resistance","productivity_m3_per_pa_s"):
            self.assertEqual(getattr(m,key),getattr(rotated,key))
        scaled=model(side_x_m=10000,side_y_m=20000,well_radius_m=1)
        self.assertAlmostEqual(scaled.geometric_resistance,m.geometric_resistance,delta=1e-14)
        square=model(side_x_m=1000,side_y_m=1000)
        elongated=model(side_x_m=500,side_y_m=2000)
        self.assertEqual(square.area_m2,elongated.area_m2)
        self.assertEqual(square.equal_area_radius_m,elongated.equal_area_radius_m)
        self.assertGreater(elongated.geometric_resistance,square.geometric_resistance)
        self.assertLess(elongated.productivity_m3_per_pa_s,square.productivity_m3_per_pa_s)
        expected=.5*math.log(square.dietz_shape_factor/elongated.dietz_shape_factor)
        self.assertAlmostEqual(elongated.geometric_resistance-square.geometric_resistance,expected,delta=2e-14)

    def test_public_59_forecast_and_conservation(self):
        m=model()
        times=[0,500,1000,500]
        options=dict(initial_pressure_pa=3e7,bottomhole_pressure_pa=1e7,storage_m3_per_pa=1e-5,
                     pressure_unit="Pa",volume_unit="m3",time_unit="s")
        actual=m.forecast(iter(times),**options)
        expected=pss_material_balance(times,productivity_m3_per_pa_s=m.productivity_m3_per_pa_s,**options)
        self.assertEqual(actual,expected)
        self.assertEqual(actual[1],actual[3])
        for state in actual:
            self.assertAlmostEqual(state.cumulative_m3,1e-5*(3e7-state.average_pressure_pa),delta=1e-12)
        half_time=1e-5*math.log(2)/m.productivity_m3_per_pa_s
        half,=m.forecast([half_time],**options)
        self.assertAlmostEqual(half.average_pressure_pa,2e7,delta=1e-7)
        self.assertAlmostEqual(half.cumulative_m3,100,delta=1e-12)
        self.assertEqual(m.forecast([],**options),())
        with self.assertRaises(ValueError):m.forecast([1],**(options|dict(storage_m3_per_pa=0)))
        with self.assertRaises(ValueError):m.forecast([1],**(options|dict(volume_unit="stb")))
        with self.assertRaises(FrozenInstanceError):m.skin=2

    def test_parameter_effects_range_and_rejection(self):
        m=model()
        self.assertAlmostEqual(model(permeability_m2=2e-12).productivity_m3_per_pa_s/m.productivity_m3_per_pa_s,2)
        self.assertAlmostEqual(model(viscosity_pa_s=.002).productivity_m3_per_pa_s/m.productivity_m3_per_pa_s,.5)
        self.assertGreater(model(skin=-1).productivity_m3_per_pa_s,m.productivity_m3_per_pa_s)
        with self.assertRaisesRegex(RectanglePSSError,"nonpositive_resistance"):
            model(skin=-100)
        with self.assertRaisesRegex(RectanglePSSError,"unsupported_aspect_ratio"):
            model(side_y_m=4001)
        with self.assertRaisesRegex(RectanglePSSError,"well_not_small"):
            model(well_radius_m=2)
        for changes in (dict(side_x_m=1e200,side_y_m=2e200),
                        dict(side_x_m=1e-200,side_y_m=2e-200,well_radius_m=1e-204)):
            with self.assertRaisesRegex(RectanglePSSError,"area_range"):model(**changes)
        # Product k*h exceeds float, but final productivity remains finite.
        self.assertTrue(math.isfinite(model(permeability_m2=1e308,thickness_m=10,viscosity_pa_s=1e308)
                                      .productivity_m3_per_pa_s))
        with self.assertRaisesRegex(RectanglePSSError,"productivity_range"):
            model(permeability_m2=1e-308,thickness_m=1e-308)
        for key in ("permeability_m2","thickness_m","viscosity_pa_s","well_radius_m","side_x_m","side_y_m"):
            for bad in (0,-1,True,"1",math.inf,math.nan,None):
                with self.subTest(key=key,bad=str(bad)),self.assertRaises(RectanglePSSError):model(**{key:bad})
        for changes in (dict(context="steady_rectangle"),dict(length_unit="ft"),dict(viscosity_unit="cP"),
                        dict(skin=True),dict(skin=math.nan)):
            with self.assertRaises(RectanglePSSError):model(**changes)


if __name__=="__main__":unittest.main()
