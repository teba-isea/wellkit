import json
import math
from dataclasses import FrozenInstanceError
from fractions import Fraction
from pathlib import Path
import unittest

from petro_methods._kernels.pvt.fractured_rectangle_pss import (
    FracturedRectanglePSS, FracturedRectanglePSSError,
)
from petro_methods._kernels.pvt.fractured_linear_pss import FracturedLinearPSS
from petro_methods._kernels.pvt.pss_material_balance import MaterialBalanceError, pss_material_balance

from math import fsum, sqrt

def finite_volume(r,c,n):
    """Poisson quarter-rectangle plus a 1D fracture, no Fourier functions."""
    dx,dy=r/n,1/n
    count=n*n+n;edges=[];diag=[0.]*count;rhs=[dx*dy]*(n*n)+[0.]*n
    def edge(a,b,g):
        edges.append((a,b,g));diag[a]+=g;diag[b]+=g
    for j in range(n):
        for i in range(n):
            a=j*n+i
            if i+1<n:edge(a,a+1,dy/dx)
            if j+1<n:edge(a,a+n,dx/dy)
        edge(j*n,n*n+j,2*dy/dx)
        if j+1<n:edge(n*n+j,n*n+j+1,c/(2*dy))
    ground=c/dy;diag[n*n]+=ground
    def mat(v):
        out=[0.]*count
        for a,b,g in edges:
            flux=g*(v[a]-v[b]);out[a]+=flux;out[b]-=flux
        out[n*n]+=ground*v[n*n]
        return out
    x=[0.]*count;res=rhs[:];z=[v/d for v,d in zip(res,diag)];direction=z[:]
    rz=fsum(a*b for a,b in zip(res,z));norm=sqrt(fsum(v*v for v in rhs))
    for step in range(4*count):
        ad=mat(direction);alpha=rz/fsum(a*b for a,b in zip(direction,ad))
        x=[a+alpha*b for a,b in zip(x,direction)];res=[a-alpha*b for a,b in zip(res,ad)]
        if sqrt(fsum(v*v for v in res))<norm*1e-11:break
        z=[v/d for v,d in zip(res,diag)];new=fsum(a*b for a,b in zip(res,z));beta=new/rz
        direction=[a+beta*b for a,b in zip(z,direction)];rz=new
    else:raise AssertionError('no convergence')
    assert max(abs(a-b) for a,b in zip(mat(x),rhs))<1e-9
    return fsum(x[:n*n])/(n*n)/(4*r),step


class FracturedRectanglePSSTests(unittest.TestCase):
    def data(self):
        return json.loads((Path(__file__).resolve().parents[1]/
                           'specs/cases/pvt-fractured-rectangle-pss.json').read_text())

    def geometry(self, **changes):
        return FracturedRectanglePSS(**dict(self.data()['geometry'], **changes))

    def close(self, actual, expected, rel=3e-13, absolute=0):
        self.assertTrue(math.isclose(actual, expected, rel_tol=rel, abs_tol=absolute),
                        (actual, expected))

    def test_high_precision_integral_oracles_through_public_constructor(self):
        for case in self.data()['dimensionless_cases']:
            with self.subTest(case=case):
                r=float(case['aspect_ratio']);c=float(case['dimensionless_conductivity'])
                g=self.geometry(permeability_m2=1, fracture_conductivity_m3=c,
                                half_length_m=1, half_width_m=r, thickness_m=1,
                                viscosity_pa_s=1)
                self.close(g.dimensionless_resistance, float(case['dimensionless_resistance']))
                self.close(g.resistance_pa_s_per_m3, g.dimensionless_resistance)
                self.close(g.productivity_m3_per_pa_s, 1/g.resistance_pa_s_per_m3)
                self.assertEqual(g.aspect_ratio,r)
                self.assertEqual(g.dimensionless_conductivity,c)

    def test_independent_2d_matrix_1d_fracture_conservation_and_refinement(self):
        # Graph conductances solve Poisson + fracture Darcy conservation directly.
        # No spectral sums, special functions or production helpers in this oracle.
        for r,c in [(1,1),(.25,.1),(4,10)]:
            exact=self.geometry(permeability_m2=1,fracture_conductivity_m3=c,
                                half_width_m=r,half_length_m=1,thickness_m=1,
                                viscosity_pa_s=1).dimensionless_resistance
            values=[finite_volume(r,c,n)[0] for n in [12,24,48]]
            errors=[abs(v-exact) for v in values]
            self.assertLess(errors[1], .4*errors[0])
            self.assertLess(errors[2], .4*errors[1])
            # Largest error is the narrow, low-conductivity corner: report it,
            # rather than asserting many-digit agreement of a coarse PDE mesh.
            self.assertLess(errors[2], .011)

    def test_infinite_conductivity_limit_two_faces_two_wings_and_bounds(self):
        data=self.data()['geometry'];g=self.geometry()
        ideal=FracturedLinearPSS(
            permeability_m2=g.permeability_m2,
            area_per_side_m2=2*g.half_length_m*g.thickness_m,
            half_spacing_m=g.half_width_m, viscosity_pa_s=g.viscosity_pa_s,
            context='closed_equal_slabs_infinite_conductivity_linear_pss',
            permeability_unit='m2',area_unit='m2',length_unit='m',viscosity_unit='Pa*s')
        last=float('inf')
        for c in [.01,.1,1,10,100,1e6]:
            current=self.geometry(permeability_m2=1,thickness_m=1,viscosity_pa_s=1,
                                  half_width_m=1,half_length_m=1,fracture_conductivity_m3=c)
            b=current.dimensionless_resistance
            self.assertGreater(b,1/12)
            self.assertLess(b,1/12+1/(6*c))
            self.assertLess(b,last);last=b
        near=self.geometry(fracture_conductivity_m3=999999*data['permeability_m2']*data['half_length_m'])
        self.assertGreater(near.resistance_pa_s_per_m3,ideal.resistance_pa_s_per_m3)
        self.close(near.resistance_pa_s_per_m3,ideal.resistance_pa_s_per_m3,rel=2.1e-6)
        # Adding the resistance of a fracture fed uniformly is only an upper bound.
        upper=ideal.resistance_pa_s_per_m3+g.viscosity_pa_s*g.half_length_m/(6*g.fracture_conductivity_m3*g.thickness_m)
        self.assertGreater(upper-g.resistance_pa_s_per_m3,.1*g.resistance_pa_s_per_m3)

    def test_forecast_explicit_total_storage_half_life_and_public_composition(self):
        g=self.geometry();tank=self.data()['tank'];S=tank['storage_m3_per_pa']
        half=S*g.resistance_pa_s_per_m3*math.log(2)
        times=[half,0,half,2*half];snapshot=times.copy()
        states=g.forecast(times,**tank)
        self.assertEqual(times,snapshot)
        self.assertEqual(states,pss_material_balance(times,**tank,
                         productivity_m3_per_pa_s=g.productivity_m3_per_pa_s))
        self.assertEqual(states[0],states[2])
        self.close(states[0].average_pressure_pa,15e6)
        self.close(states[0].cumulative_m3,5000)
        self.close(states[0].rate_m3_per_s,5e6/g.resistance_pa_s_per_m3)
        self.close(states[-1].average_pressure_pa,12.5e6)
        self.close(states[-1].cumulative_m3,7500)
        self.assertEqual(g.forecast([],**tank),())
        for state in g.forecast([0,half,1e100],**dict(tank,bottomhole_pressure_pa=2e7)):
            self.assertEqual((state.average_pressure_pa,state.rate_m3_per_s,state.cumulative_m3),
                             (2e7,0,0))
        with self.assertRaises(MaterialBalanceError):
            g.forecast([-1],**tank)

    def test_scaling_preserves_shape_and_does_not_infer_storage(self):
        g=self.geometry();tank=self.data()['tank']
        # Scale k and kf*w together: c unchanged, J doubled.
        faster=self.geometry(permeability_m2=2*g.permeability_m2,
                             fracture_conductivity_m3=2*g.fracture_conductivity_m3)
        self.close(faster.productivity_m3_per_pa_s,2*g.productivity_m3_per_pa_s)
        # Scale all lengths and kf*w by 2 (kf fixed): r,c unchanged, J doubled.
        larger=self.geometry(half_width_m=2*g.half_width_m,
                             half_length_m=2*g.half_length_m,thickness_m=2*g.thickness_m,
                             fracture_conductivity_m3=2*g.fracture_conductivity_m3)
        self.close(larger.dimensionless_resistance,g.dimensionless_resistance)
        self.close(larger.productivity_m3_per_pa_s,2*g.productivity_m3_per_pa_s)
        # Storage is an explicit caller choice, not an automatic geometry change.
        for a,b in zip(larger.forecast([0,10000],**dict(tank,storage_m3_per_pa=2*tank['storage_m3_per_pa'])),
                       g.forecast([0,10000],**tank)):
            self.close(a.average_pressure_pa,b.average_pressure_pa)
            self.close(a.rate_m3_per_s,2*b.rate_m3_per_s)
            self.close(a.cumulative_m3,2*b.cumulative_m3,absolute=1e-15)
        self.close(self.geometry(viscosity_pa_s=2*g.viscosity_pa_s).resistance_pa_s_per_m3,
                   2*g.resistance_pa_s_per_m3)

    def test_validation_windows_metadata_immutability_and_excluded_contexts(self):
        for name in ['permeability_m2','fracture_conductivity_m3','half_width_m',
                     'half_length_m','thickness_m','viscosity_pa_s']:
            for bad in [0,-1,True,None,'1',float('inf'),float('nan'),10**400]:
                with self.subTest(name=name,bad=bad), self.assertRaises(FracturedRectanglePSSError) as caught:
                    self.geometry(**{name:bad})
                self.assertEqual(caught.exception.code,'invalid_'+name)
        for changes,code in [
            ({'context':'partial_penetration'},'unsupported_context'),
            ({'context':'bilinear_transient'},'unsupported_context'),
            ({'permeability_unit':'mD'},'unsupported_units'),
            ({'fracture_conductivity_unit':'mD*ft'},'unsupported_units'),
            ({'length_unit':'ft'},'unsupported_units'),
            ({'viscosity_unit':'cP'},'unsupported_units'),
        ]:
            with self.assertRaises(FracturedRectanglePSSError) as caught:self.geometry(**changes)
            self.assertEqual(caught.exception.code,code)
        for r in [math.nextafter(.25,0),math.nextafter(4,math.inf)]:
            with self.assertRaises(FracturedRectanglePSSError) as caught:
                self.geometry(half_width_m=r,half_length_m=1,permeability_m2=1,fracture_conductivity_m3=1)
            self.assertEqual(caught.exception.code,'aspect_window')
        for c in [math.nextafter(.01,0),math.nextafter(1e6,math.inf)]:
            with self.assertRaises(FracturedRectanglePSSError) as caught:
                self.geometry(half_width_m=1,half_length_m=1,permeability_m2=1,fracture_conductivity_m3=c)
            self.assertEqual(caught.exception.code,'conductivity_window')
        g=self.geometry();self.assertEqual(g.length_unit,'m')
        with self.assertRaises(FrozenInstanceError):g.half_length_m=20
        with self.assertRaises(TypeError):self.geometry(skin=1)

    def test_extreme_products_are_not_formed_as_float_intermediates(self):
        g=self.geometry(permeability_m2=1e-300,fracture_conductivity_m3=1,
                        half_length_m=1e300,half_width_m=1e300,
                        thickness_m=1e-300,viscosity_pa_s=1e-300)
        expected=float(Fraction(g.viscosity_pa_s)*Fraction(g.dimensionless_resistance)/
                       (Fraction(g.permeability_m2)*Fraction(g.thickness_m)))
        self.close(g.resistance_pa_s_per_m3,expected)
        self.close(g.resistance_pa_s_per_m3*g.productivity_m3_per_pa_s,1)
        for changes,code in [
            (dict(permeability_m2=1e-300,fracture_conductivity_m3=1e-300,
                  thickness_m=1e-300,viscosity_pa_s=1e300),'resistance_range'),
            (dict(permeability_m2=1e300,fracture_conductivity_m3=1e300,
                  thickness_m=1e300,viscosity_pa_s=1e-300),'resistance_range'),
            (dict(permeability_m2=1,fracture_conductivity_m3=1,
                  thickness_m=1e9,viscosity_pa_s=1e-300),'productivity_range'),
        ]:
            with self.assertRaises(FracturedRectanglePSSError) as caught:
                self.geometry(**dict(changes,half_width_m=1,half_length_m=1))
            self.assertEqual(caught.exception.code,code)


if __name__=='__main__':
    unittest.main()
