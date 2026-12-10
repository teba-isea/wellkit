import json
import math
from dataclasses import FrozenInstanceError,replace
from decimal import Decimal as D,localcontext
from pathlib import Path
import unittest
from petro_methods._kernels.pvt.dilute_gas_mixture_viscosity import DiluteComponent,DiluteViscosityError,binary_dilute_viscosity
from petro_methods._kernels.pvt.first_density_gas_viscosity import binary_first_density_viscosity

FIXTURE=Path(__file__).resolve().parents[1]/'specs/cases/pvt-first-density-gas-viscosity.json'

class FirstDensityTests(unittest.TestCase):
 def setUp(self):
  self.data=json.loads(FIXTURE.read_text());self.rows=[DiluteComponent(**r) for r in self.data['components']];self.opts=self.data['options']
 def call(self,rho=100,rows=None,**kw):
  return binary_first_density_viscosity(self.rows if rows is None else rows,molar_density_mol_m3=rho,**(self.opts|kw))
 def test_independent_coefficient_and_matrix_derivative(self):
  for case in self.data['cases']:
   r=self.call(case['density_mol_m3'])
   self.assertAlmostEqual(r.viscosity_pa_s/float(case['viscosity_pa_s']),1,delta=3e-14)
   self.assertAlmostEqual(r.first_density_coefficient_pa_s_m3_per_mol/float(self.data['oracle']['eta1']),1,delta=3e-14)
   self.assertAlmostEqual(r.viscosity_pa_s,r.zero_density_viscosity_pa_s+r.density_correction_pa_s,delta=1e-20)
  with localcontext() as ctx:
   ctx.prec=70;o=self.data['oracle'];H=[[D(v) for v in row] for row in o['H']];Hp=[[D(v) for v in row] for row in o['Hp']];yp=list(map(D,o['yp']))
   def full(density):
    a,b,c=H[0][0]+Hp[0][0]*density,H[0][1]+Hp[0][1]*density,H[1][1]+Hp[1][1]*density
    x,y=D('.25')+yp[0]*density,D('.75')+yp[1]*density
    return (x*x*c+y*y*a-2*x*y*b)/(a*c-b*b)
   h=D('.001');der=(full(-2*h)-8*full(-h)+8*full(h)-full(2*h))/(12*h)
  self.assertAlmostEqual(self.call().first_density_coefficient_pa_s_m3_per_mol/float(der),1,delta=3e-14)
  r=self.call(0);opts={k:self.opts[k] for k in ('interaction_viscosity_pa_s','cross_section_ratio','temperature_k','temperature_unit','molar_mass_unit','viscosity_unit','composition_basis')}
  self.assertEqual(r.viscosity_pa_s,binary_dilute_viscosity(self.rows,regime='zero_density_limit',**opts).viscosity_pa_s)
 def test_pure_signed_slope_scaling_and_no_mutation(self):
  before=list(self.rows),dict(self.opts)
  r=self.call();self.assertEqual((self.rows,self.opts),before)
  self.assertEqual(r.viscosity_pa_s,self.call(rows=reversed(self.rows),contact_diameters_m=self.opts['contact_diameters_m'][::-1],co_volumes_m3_per_mol=[6e-5,4e-5,5e-5]).viscosity_pa_s)
  pure=self.call(rows=[replace(self.rows[0],mole_fraction=1),replace(self.rows[1],mole_fraction=0)])
  chi=5*math.pi*6.02214076e23*(2e-10)**3/12
  expected=1e-5*(.8*4e-5-chi)
  self.assertAlmostEqual(pure.first_density_coefficient_pa_s_m3_per_mol/expected,1,delta=3e-14)
  negative=self.call(co_volumes_m3_per_mol=[1e-9]*3)
  self.assertLess(negative.density_correction_pa_s,0)
  self.assertGreater(negative.viscosity_pa_s,0)
  for scale in (1e-80,1e80):
   rows=[replace(row,viscosity_pa_s=row.viscosity_pa_s*scale) for row in self.rows]
   other=self.call(rows=rows,interaction_viscosity_pa_s=1.5e-5*scale)
   self.assertAlmostEqual(other.viscosity_pa_s/(scale*r.viscosity_pa_s),1,delta=3e-14)
  with self.assertRaises(FrozenInstanceError):r.viscosity_pa_s=0
 def test_public_PR_chain_uses_molar_density_at_same_temperature(self):
  from petro_methods._kernels.pvt.gas_composition_eos import PRComponent,PRInteraction
  from petro_methods._kernels.pvt.gas_composition_state import ComponentMolarMass,gas_state_peng_robinson1976
  components=[PRComponent('CO2','CO2',.25,300,7000,.2,'Synthetic test'),PRComponent('N2','N2',.75,125,3400,.04,'Synthetic test')]
  masses=[ComponentMolarMass('CO2',44,'Synthetic test'),ComponentMolarMass('N2',28,'Synthetic test')]
  results=[]
  rows=[DiluteComponent('CO2',.25,.044,1e-5),DiluteComponent('N2',.75,.028,2e-5)]
  for p in (100,500):
   state=gas_state_peng_robinson1976(components,interactions=[PRInteraction('CO2','N2',.02,'Explicit synthetic pair')],molar_masses=masses,pressure_kpa=p,temperature_k=350,reference_pressure_kpa=100,reference_temperature_k=350,gas_phase_assumed=True,reference_gas_phase_assumed=True)
   density=1/state.reservoir.molar_volume_m3_mol
   self.assertAlmostEqual(density,state.density_kg_m3/(state.molar_mass_g_mol/1000),delta=1e-12)
   results.append(self.call(density,rows=rows))
  a,b=results
  self.assertEqual(a.first_density_coefficient_pa_s_m3_per_mol,b.first_density_coefficient_pa_s_m3_per_mol)
  self.assertGreater(b.viscosity_pa_s,a.viscosity_pa_s)
  self.assertAlmostEqual((b.viscosity_pa_s-a.viscosity_pa_s)/(b.molar_density_mol_m3-a.molar_density_mol_m3)/a.first_density_coefficient_pa_s_m3_per_mol,1,delta=1e-12)

 def test_errors_units_bounds_and_representability(self):
  for rho in (-1,300.0001,True,math.nan,math.inf,'1'):
   with self.assertRaises(DiluteViscosityError):self.call(rho)
  for field,values in [('contact_diameters_m',[None,[],[1],[0,1],[True,1],[1,math.inf]]),('co_volumes_m3_per_mol',[None,[],[1,1],[0,1,1],[-1,1,1],[1,1,'1']])]:
   for value in values:
    with self.assertRaises(DiluteViscosityError):self.call(**{field:value})
  for key,val in [('density_unit','kg/m3'),('diameter_unit','nm'),('co_volume_unit','cm3/mol'),('regime','dense'),('temperature_unit','C')]:
   with self.assertRaises(DiluteViscosityError):self.call(**{key:val})
  with self.assertRaisesRegex(DiluteViscosityError,'nonpositive_viscosity'):self.call(contact_diameters_m=[1,1])
  with self.assertRaisesRegex(DiluteViscosityError,'viscosity_range'):self.call(rows=[replace(r,viscosity_pa_s=1e100) for r in self.rows],interaction_viscosity_pa_s=1e100,co_volumes_m3_per_mol=[1e308]*3)
  with self.assertRaises(TypeError):self.call(pressure_kpa=1000)
  with self.assertRaises(DiluteViscosityError):self.call(rows=[self.rows[0]])

if __name__=='__main__':unittest.main()
