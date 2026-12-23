"""Analytic schedule API, independent forcing/RK4 oracles and public PSS parity."""
import json
import math
from pathlib import Path
import unittest

from wellkit._kernels.pvt.pressure_schedule import (
    PressureInterval, ScheduleUnits, evaluate_pressure_schedule,
)
from wellkit._kernels.pvt.pss_material_balance import pss_material_balance

CASES=Path(__file__).resolve().parents[1]/"specs/cases/pvt-pressure-schedules.json"
SI=ScheduleUnits("m3","s","Pa")


def evaluate(intervals, queries, **changes):
    options=dict(initial_pressure=200,storage=10,productivity=2,kind="step",
                 flow_mode="production_only",units=SI)
    return evaluate_pressure_schedule(intervals=intervals,queries=queries,**(options|changes))


class PressureScheduleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads(CASES.read_text())

    def assertClose(self, actual, expected):
        self.assertTrue(math.isclose(actual,expected,rel_tol=3e-13,abs_tol=2e-11),(actual,expected))

    def test_si_fixture_independent_direct_affine_solution(self):
        for c in self.data["cases"]:
            intervals=[PressureInterval(*row) for row in c["intervals"]]
            result=evaluate(intervals,iter(c["queries"]),**{key:c[key] for key in
                            ("initial_pressure","storage","productivity","kind","flow_mode")})
            self.assertEqual(result.units,SI)
            for state, expected in zip(result.states,c["expected"]):
                self.assertEqual((state.time,state.side),(expected["time"],expected["side"]))
                for key in ("flowing_pressure","reservoir_pressure","rate","cumulative"):
                    self.assertClose(getattr(state,key),expected[key])
                self.assertClose(state.cumulative,c["storage"]*state.pressure_drop)
                self.assertClose(state.pressure_drop,c["initial_pressure"]-state.reservoir_pressure)

    def test_constant_against_merged_public_material_balance_api(self):
        times=[0,1,3,5]
        schedule=evaluate([PressureInterval(0,5,100,100)],
                          [(t,"left" if t==5 else "right") for t in times])
        reference=pss_material_balance(times,initial_pressure_pa=200,bottomhole_pressure_pa=100,
             storage_m3_per_pa=10,productivity_m3_per_pa_s=2,
             pressure_unit="Pa",volume_unit="m3",time_unit="s")
        for state,old in zip(schedule.states,reference):
            self.assertClose(state.reservoir_pressure,old.average_pressure_pa)
            self.assertClose(state.rate,old.rate_m3_per_s)
            self.assertClose(state.cumulative,old.cumulative_m3)
        self.assertEqual([state.time for state in schedule.states],times)

    def test_jump_sides_reservoir_continuity_and_rate_jump(self):
        intervals=[PressureInterval(0,5,100,100),PressureInterval(5,10,50,50)]
        left,right=evaluate(intervals,[(5,"left"),(5,"right")]).states
        self.assertEqual(left.reservoir_pressure,right.reservoir_pressure)
        self.assertEqual(left.cumulative,right.cumulative)
        self.assertEqual(left.flowing_pressure,100)
        self.assertEqual(right.flowing_pressure,50)
        self.assertClose(right.rate-left.rate,2*50)
        intervals=[PressureInterval(0,2,100,180),PressureInterval(2,5,150,120)]
        left,right=evaluate(intervals,[(2,"left"),(2,"right")],kind="linear",initial_pressure=300,
                            storage=4,productivity=1).states
        self.assertEqual(left.reservoir_pressure,right.reservoir_pressure)
        self.assertEqual(left.cumulative,right.cumulative)
        self.assertClose(right.rate-left.rate,30)

    def test_linear_independent_rk4_and_m_zero_reduction(self):
        # Integrate p' and cumulative'=q separately with RK4; no analytic phi functions.
        p,cumulative=300.0,0.0
        s,j,stop,steps=4,1,2,2000
        h=stop/steps
        def derivative(t,p):
            q=j*(p-(100+40*t))
            return -q/s,q
        for i in range(steps):
            t=i*h
            k1,v1=derivative(t,p)
            k2,v2=derivative(t+h/2,p+h*k1/2)
            k3,v3=derivative(t+h/2,p+h*k2/2)
            k4,v4=derivative(t+h,p+h*k3)
            p+=h*(k1+2*k2+2*k3+k4)/6
            cumulative+=h*(v1+2*v2+2*v3+v4)/6
        state=evaluate([PressureInterval(0,2,100,180)],[(2,"left")],kind="linear",
                       initial_pressure=300,storage=s,productivity=j).states[0]
        self.assertAlmostEqual(state.reservoir_pressure,p,delta=2e-10)
        self.assertAlmostEqual(state.cumulative,cumulative,delta=2e-9)
        intervals=[PressureInterval(0,2,100,100),PressureInterval(2,5,80,80)]
        queries=[(0,"right"),(2,"left"),(2,"right"),(5,"left")]
        self.assertEqual(evaluate(intervals,queries),evaluate(intervals,queries,kind="linear"))

    def test_constant_trend_and_segment_partition_invariance(self):
        states=evaluate([PressureInterval(0,5,100,100)],[(t,"right") for t in [0,1,2,4]]).states
        self.assertTrue(all(a.reservoir_pressure>b.reservoir_pressure for a,b in zip(states,states[1:])))
        self.assertTrue(all(a.cumulative<b.cumulative for a,b in zip(states,states[1:])))
        steady=evaluate([PressureInterval(0,5,100,100)],[(0,"right"),(5,"left")],initial_pressure=100).states
        self.assertTrue(all(x.rate==x.cumulative==0 and x.reservoir_pressure==100 for x in steady))
        one=evaluate([PressureInterval(0,5,100,50)],[(5,"left")],kind="linear").states[0]
        split=evaluate([PressureInterval(0,2,100,80),PressureInterval(2,5,80,50)],
                       [(5,"left")],kind="linear").states[0]
        for key in ("reservoir_pressure","rate","cumulative","pressure_drop"):
            self.assertClose(getattr(one,key),getattr(split,key))

    def test_signed_flow_and_reject_negative_differential_whole_schedule(self):
        intervals=[PressureInterval(0,5,100,200)]
        state=evaluate(intervals,[(5,"left")],kind="linear",initial_pressure=150,flow_mode="signed").states[0]
        self.assertLess(state.rate,0)
        self.assertLess(state.cumulative,0)
        self.assertGreater(state.reservoir_pressure,150)
        with self.assertRaisesRegex(ValueError,"negative_differential"):
            evaluate(intervals,[(0,"right")],kind="linear",initial_pressure=150)
        with self.assertRaisesRegex(ValueError,"negative_differential"):
            evaluate([PressureInterval(0,1,250,250)],[],initial_pressure=200)
        # Rejection includes the right side of a jump even with no query there.
        with self.assertRaisesRegex(ValueError,"negative_differential"):
            evaluate([PressureInterval(0,1,100,100),PressureInterval(1,2,300,300)],[(0,"right")])

    def test_si_and_explicit_psi_units_equivalence(self):
        conversion=6894.757293168
        psi=evaluate([PressureInterval(0,5,100,100)],[(5,"left")],
                     units=ScheduleUnits("m3","s","psia")).states[0]
        si=evaluate([PressureInterval(0,5,100*conversion,100*conversion)],[(5,"left")],
                    initial_pressure=200*conversion,storage=10/conversion,productivity=2/conversion).states[0]
        self.assertClose(si.reservoir_pressure/conversion,psi.reservoir_pressure)
        self.assertClose(si.rate,psi.rate)
        self.assertClose(si.cumulative,psi.cumulative)

    def test_extreme_scaled_time_cancellation_and_rejection(self):
        # Tiny pressure drop remains available even if displayed absolute p rounds unchanged.
        state=evaluate([PressureInterval(0,1e-308,0,0)],[(1e-308,"left")],initial_pressure=1,
                       storage=1e308,productivity=1e308).states[0]
        self.assertEqual(state.reservoir_pressure,1)
        self.assertClose(state.cumulative,1)
        self.assertEqual(state.pressure_drop,1e-308)
        state=evaluate([PressureInterval(0,1e-8,1e308,1e308)],[(1e-8,"left")],initial_pressure=0,
                       storage=1e308,productivity=1e-300,flow_mode="signed").states[0]
        self.assertEqual(state.reservoir_pressure,1e-308)
        self.assertEqual(state.cumulative,-1)
        self.assertEqual(state.rate,-1e8)
        large=10**100
        state=evaluate([PressureInterval(0,1,large,large)],[(0,"right")],initial_pressure=large+1,
                       storage=1,productivity=1).states[0]
        self.assertEqual(state.rate,1)
        with self.assertRaisesRegex(ValueError,"scaled_duration_out_of_range"):
            evaluate([PressureInterval(0,1,0,0)],[],storage=1,productivity=1e308)
        for kwargs in (dict(initial_pressure=1e308,storage=1,productivity=1e308),):
            with self.assertRaisesRegex(ValueError,"result_out_of_range"):
                evaluate([PressureInterval(0,1e-308,0,0)],[(0,"right")],**kwargs)
        with self.assertRaisesRegex(ValueError,"result_out_of_range"):
            evaluate([PressureInterval(0,1000,0,0)],[(1000,"left")],initial_pressure=1,storage=1,productivity=1)

    def test_domains_order_query_repetition_and_validation(self):
        intervals=[PressureInterval(0,1,100,100)]
        requested=[(.5,"right"),(0,"right"),(.5,"left"),(.5,"right")]
        result=evaluate(intervals,iter(requested))
        self.assertEqual([x.side for x in result.states],[x[1] for x in requested])
        self.assertEqual(result.states[0],result.states[-1])
        for query,error in [((0,"left"),"undefined_endpoint_side"),((1,"right"),"undefined_endpoint_side"),
                            ((2,"left"),"query_outside_schedule"),((.5,"middle"),"invalid_side")]:
            with self.assertRaisesRegex(ValueError,error):
                evaluate(intervals,[query])
        for data in ([],[object()],[PressureInterval(0,1,100,100),PressureInterval(2,3,100,100)]):
            with self.assertRaises(ValueError):
                evaluate(data,[])
        with self.assertRaisesRegex(ValueError,"nonconstant_step"):
            evaluate([PressureInterval(0,1,100,50)],[])
        for values in ((0,0,1,1),(1,0,1,1),(0,1,-1,1)):
            with self.assertRaises(ValueError):
                PressureInterval(*values)
        for changes in (dict(storage=0),dict(productivity=-1),dict(initial_pressure=-1),
                        dict(kind="spline"),dict(flow_mode="clip"),dict(units=None)):
            with self.assertRaises(ValueError):
                evaluate(intervals,[],**changes)
        for bad in (True,"1",None,math.nan,math.inf,-math.inf,10**1000):
            with self.assertRaises(ValueError):
                evaluate(intervals,[],storage=bad)
            with self.assertRaises(ValueError):
                PressureInterval(0,1,bad,100)
        # A zero J leaves the tank pressure unchanged and produces nothing.
        still=evaluate(intervals,[(1,"left")],productivity=0).states[0]
        self.assertEqual((still.rate,still.cumulative),(0,0))
        for values in (("","s","Pa"),("m3","day","Pa"),("m3","s","psi")):
            with self.assertRaises(ValueError):
                ScheduleUnits(*values)


if __name__=="__main__":
    unittest.main()
