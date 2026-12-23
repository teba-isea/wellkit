"""Independent conservation/time oracles and constant public-API reductions."""
from decimal import Decimal, localcontext
import json
import math
from pathlib import Path
import unittest

from wellkit import WellkitError
from wellkit._kernels.pvt.pss_variable import ConstitutivePoint, variable_pss
from wellkit._kernels.pvt.pss_material_balance import pss_material_balance
from wellkit._kernels.pvt.pressure_schedule import (
    PressureInterval, ScheduleUnits, evaluate_pressure_schedule,
)

CASES=Path(__file__).resolve().parents[1]/"specs/cases/pvt-pss-variable.json"


def evaluate(times, **changes):
    options=dict(table=[ConstitutivePoint(100,.02,.001),ConstitutivePoint(200,.03,.0018),
                        ConstitutivePoint(400,.05,.004)],initial_pressure_pa=350,
        bottomhole_pressure_pa=50,inventory_reference_pressure_pa=100,volume_basis="reservoir",
        pressure_unit="Pa",volume_unit="m3",time_unit="s",time_atol_s=1e-10,time_rtol=1e-11,
        pressure_atol_pa=1e-8,pressure_rtol=1e-11,max_evaluations=30000,max_depth=20,max_iter=100)
    return variable_pss(times,**(options|changes))


class VariablePSSTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads(CASES.read_text())

    def test_high_precision_independent_pressure_integral_fixture(self):
        c=self.data
        times=[v["time_s"] for v in c["expected"]]
        result=evaluate(iter(times),table=[ConstitutivePoint(*row) for row in c["table"]])
        self.assertEqual(result.method,"log_head_quadrature")
        for actual,expected in zip(result.states,c["expected"]):
            self.assertEqual(actual.time_s,expected["time_s"])
            self.assertAlmostEqual(actual.average_pressure_pa,expected["pressure_pa"],delta=5e-8)
            self.assertAlmostEqual(actual.rate_m3_per_s,expected["rate_m3_per_s"],delta=2e-9)
            self.assertAlmostEqual(actual.cumulative_m3,expected["cumulative_m3"],delta=5e-9)
            self.assertAlmostEqual(actual.inventory_m3,expected["inventory_m3"],delta=5e-9)
            self.assertLessEqual(actual.estimated_time_error_s,1e-10+1e-11*actual.time_s)
            self.assertAlmostEqual(actual.inventory_m3+actual.cumulative_m3,8.125,delta=2e-14)
        self.assertTrue(all(a.average_pressure_pa>b.average_pressure_pa for a,b in zip(result.states,result.states[1:])))
        self.assertTrue(all(a.cumulative_m3<b.cumulative_m3 for a,b in zip(result.states,result.states[1:])))

    def test_manufactured_both_varying_exact_time_and_inventory(self):
        c=self.data["manufactured"]
        table=[ConstitutivePoint(*row) for row in c["table"]]
        times=[0,1,2,4]
        result=evaluate(times,table=table,initial_pressure_pa=4,bottomhole_pressure_pa=0,
                        inventory_reference_pressure_pa=0)
        with localcontext() as context:
            context.prec=70
            for state,t in zip(result.states,times):
                p=Decimal(4)*(-Decimal(t)/2).exp()
                inventory=p+p*p/2
                rate=(1+p)*p/2
                self.assertAlmostEqual(state.average_pressure_pa,float(p),delta=2e-8)
                self.assertAlmostEqual(state.rate_m3_per_s,float(rate),delta=5e-8)
                self.assertAlmostEqual(state.inventory_m3,float(inventory),delta=5e-8)
                self.assertAlmostEqual(state.cumulative_m3,float(12-inventory),delta=5e-8)
        # N is the integral of S(p), not S(current)*the pressure drop.
        state=result.states[2]
        wrong=(1+state.average_pressure_pa)*(4-state.average_pressure_pa)
        self.assertGreater(abs(state.cumulative_m3-wrong),1)

    def test_variable_storage_constant_productivity_analytic_elapsed(self):
        # S=1+p, J=1, pwf=0 => t=4-p+ln(4/p), inventory=p+p²/2.
        times=[4-p+math.log(4/p) for p in (3,2,1)]
        result=evaluate(times,table=[ConstitutivePoint(0,1,1),ConstitutivePoint(4,5,1)],
                        initial_pressure_pa=4,bottomhole_pressure_pa=0,inventory_reference_pressure_pa=0)
        for state,p in zip(result.states,(3,2,1)):
            self.assertAlmostEqual(state.average_pressure_pa,p,delta=2e-8)
            self.assertAlmostEqual(state.cumulative_m3,12-(p+p*p/2),delta=5e-8)

    def test_exact_constant_reduction_to_public_59_and_schedule_65(self):
        times=[0,1,5]
        table=[ConstitutivePoint(100,.03,.001),ConstitutivePoint(400,.03,.001)]
        result=evaluate(times,table=table)
        self.assertEqual(result.method,"constant_public_api")
        reference=pss_material_balance(times,initial_pressure_pa=350,bottomhole_pressure_pa=50,
            storage_m3_per_pa=.03,productivity_m3_per_pa_s=.001,
            pressure_unit="Pa",volume_unit="m3",time_unit="s")
        schedule=evaluate_pressure_schedule(initial_pressure=350,storage=.03,productivity=.001,
            intervals=[PressureInterval(0,5,50,50)],kind="step",
            queries=[(t,"left" if t==5 else "right") for t in times],flow_mode="production_only",
            units=ScheduleUnits("m3","s","Pa"))
        for actual,old,sched in zip(result.states,reference,schedule.states):
            self.assertEqual(actual.average_pressure_pa,old.average_pressure_pa)
            self.assertEqual(actual.rate_m3_per_s,old.rate_m3_per_s)
            self.assertEqual(actual.cumulative_m3,old.cumulative_m3)
            self.assertAlmostEqual(actual.average_pressure_pa,sched.reservoir_pressure,delta=1e-12)
            self.assertAlmostEqual(actual.cumulative_m3,sched.cumulative,delta=1e-14)

    def test_reference_gauge_change_preserves_production(self):
        first=evaluate([2,8])
        shifted=evaluate([2,8],inventory_reference_pressure_pa=200)
        for a,b in zip(first.states,shifted.states):
            self.assertEqual(a.average_pressure_pa,b.average_pressure_pa)
            self.assertEqual(a.rate_m3_per_s,b.rate_m3_per_s)
            self.assertEqual(a.cumulative_m3,b.cumulative_m3)
            self.assertAlmostEqual(a.inventory_m3-b.inventory_m3,2.5,delta=1e-14)

    def test_table_and_numeric_bounds_never_extend(self):
        for times,changes,status in [([0,1000],{},"outside_table"),
            ([10000],dict(table=[ConstitutivePoint(0,1,.5),ConstitutivePoint(4,5,2.5)],
                          initial_pressure_pa=4,bottomhole_pressure_pa=0,inventory_reference_pressure_pa=0),"time_domain_limit"),
            ([1],dict(time_atol_s=1e-50,time_rtol=0,pressure_atol_pa=1e-50,pressure_rtol=0),"unattainable_tolerance")]:
            self.assert_rejected(status,times,**changes)
        # Even an unrepresentably small departure from a table-floor initial
        # pressure is outside; rounded exported pressure must not hide it.
        self.assert_rejected("outside_table",[1e-300],
            table=[ConstitutivePoint(350,.03,.001),ConstitutivePoint(400,.03,.001)],
            inventory_reference_pressure_pa=350)
        with self.assertRaisesRegex(ValueError,"pressure_outside_table"):
            evaluate([0],initial_pressure_pa=500)
        with self.assertRaisesRegex(ValueError,"pressure_outside_table"):
            evaluate([0],inventory_reference_pressure_pa=0)

    def assert_rejected(self,code,times,**changes):
        with self.assertRaises(WellkitError) as caught:
            evaluate(times,**changes)
        self.assertEqual(caught.exception.code,code)
        return caught.exception

    def test_convergence_and_budget_failure_no_partial_states(self):
        for name,code,field in (("max_evaluations","evaluation_limit","options.max_evaluations"),
                                ("max_depth","quadrature_limit","options.max_depth"),
                                ("max_iter","root_limit","options.max_iter")):
            error=self.assert_rejected(code,[0,8],**{name:1})
            self.assertEqual(error.field,field)
            self.assertEqual(error.context,{"time_s":8.0,"limit":1})
            self.assertIn(field,str(error))
        coarse=evaluate([8],time_atol_s=1e-6,time_rtol=1e-8,pressure_atol_pa=1e-4)
        fine=evaluate([8])
        self.assertLessEqual(coarse.states[0].estimated_time_error_s,1e-6+8e-8)
        self.assertLessEqual(fine.states[0].estimated_time_error_s,1e-10+8e-11)

    def test_many_times_reuse_the_integral_inside_the_default_budget(self):
        # S=1+p, J=1, pwf=0 => t=4-p+ln(4/p). 200 requests share one integral.
        table=[ConstitutivePoint(0,1,1),ConstitutivePoint(4,5,1)]
        pressures=[4-i*.015 for i in range(1,201)]
        times=[4-p+math.log(4/p) for p in pressures]
        options=dict(table=table,initial_pressure_pa=4,bottomhole_pressure_pa=0,
                     inventory_reference_pressure_pa=0)
        result=evaluate(times,**options)
        self.assertLess(result.evaluations,5000)
        for state,p in zip(result.states,pressures):
            self.assertAlmostEqual(state.average_pressure_pa,p,delta=2e-8)
        # The request order does not change any state.
        self.assertEqual(evaluate(times[::-1],**options).states,result.states[::-1])

    def test_large_pressure_scaling_of_explicit_effective_coefficients(self):
        baseline=evaluate([2,8])
        scale=1e6
        table=[ConstitutivePoint(p*scale,s/scale,j/scale)
               for p,s,j in self.data["table"]]
        enlarged=evaluate([2,8],table=table,initial_pressure_pa=350*scale,
                          bottomhole_pressure_pa=50*scale,inventory_reference_pressure_pa=100*scale,
                          pressure_atol_pa=1e-2)
        for a,b in zip(baseline.states,enlarged.states):
            self.assertAlmostEqual(b.average_pressure_pa/scale,a.average_pressure_pa,delta=5e-8)
            self.assertAlmostEqual(b.cumulative_m3,a.cumulative_m3,delta=5e-9)
            self.assertAlmostEqual(b.rate_m3_per_s,a.rate_m3_per_s,delta=2e-9)

    def test_equilibrium_duplicates_and_input_validation(self):
        equilibrium=evaluate([0,1,1000],bottomhole_pressure_pa=350)
        self.assertTrue(all(s.average_pressure_pa==350 and s.rate_m3_per_s==s.cumulative_m3==0 for s in equilibrium.states))
        repeated=evaluate([8,2,8])
        self.assertEqual(repeated.states[0],repeated.states[-1])
        self.assertEqual(evaluate([]).states,())
        for table in ([],[ConstitutivePoint(100,1,1)],
                      [ConstitutivePoint(200,1,1),ConstitutivePoint(100,1,1)],
                      [ConstitutivePoint(100,1,1),ConstitutivePoint(100,2,2)]):
            with self.assertRaises(ValueError):evaluate([0],table=table)
        for args in ((0,0,1),(0,1,0),(-1,1,1),(1,-1,1)):
            with self.assertRaises(ValueError):ConstitutivePoint(*args)
        for changes in (dict(volume_basis="stock_tank"),dict(pressure_unit="psi"),dict(volume_unit="stb"),
                        dict(bottomhole_pressure_pa=400),dict(bottomhole_pressure_pa=-1),
                        dict(time_atol_s=0),dict(pressure_rtol=-1),dict(max_iter=True),dict(max_depth=41)):
            with self.assertRaises(ValueError):evaluate([0],**changes)
        for bad in (None,True,"1",math.nan,math.inf,-math.inf,10**1000):
            with self.assertRaises(ValueError):ConstitutivePoint(100,bad,1)
            with self.assertRaises(ValueError):evaluate([bad])
        with self.assertRaisesRegex(ValueError,"invalid_time"):evaluate([-1])


if __name__=="__main__":unittest.main()
