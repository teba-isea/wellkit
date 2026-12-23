"""Off-mesh fits against an independent three-parameter numerical oracle."""
from fractions import Fraction as F
from datetime import date, timedelta
import json
import math
from pathlib import Path
import random
import unittest
from unittest import mock

from wellkit import decline
from wellkit._kernels.decline import classic_rate_time_refinement as refinement
from wellkit._kernels.decline.classic_rate_time_refinement import refine_rate_time

CASES = Path(__file__).resolve().parents[1] / "specs/cases/decline-rate-time-refinement.json"


def fit(pairs, **changes):
    options = dict(anchor=0,reference_rate=12,rate_bounds=(1,20),decline_bounds=(0,.5),
        b_bounds=(0,1),decline_steps=4,b_steps=4,profile_atol=1e-10,profile_rtol=0,
        missing="raise",starts=3,parameter_atol=1e-6,loss_atol=1e-16,loss_rtol=1e-12,
        ambiguity_distance=.02,max_iter=3000,max_evaluations=50000)
    return refine_rate_time(pairs, **(options | changes))


def left_to_right(values, start=0):
    """sum() as Python 3.11 adds floats: each partial sum rounds, so order matters."""
    for value in values:
        start = start + value
    return start


class RefinementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(CASES.read_text())

    def test_independent_numerical_fixture_exact_noisy_and_boundaries(self):
        for case in self.data["cases"]:
            with self.subTest(case["id"]):
                result = fit(iter(case["pairs"]), **{k: case[k] for k in
                             ("rate_bounds","decline_bounds","b_bounds")})
                self.assertTrue(result.converged, result.status)
                self.assertEqual(result.status, "converged")
                model, oracle = result.solution, case["oracle"]
                # Numerical reference is not a bitwise/uncertainty assertion.
                self.assertAlmostEqual(float(model.initial_rate),oracle["initial_rate"],delta=3e-4)
                self.assertAlmostEqual(float(model.decline),oracle["decline"],delta=3e-5)
                self.assertAlmostEqual(float(model.b),oracle["b"],delta=3e-4)
                self.assertAlmostEqual(float(model.loss),oracle["loss"],delta=2e-10)
                self.assertLessEqual(model.loss,result.grid.loss)
                self.assertTrue(all(run.status=="converged" for run in result.runs))
                self.assertTrue(all(run.final_step<=F(1e-6) for run in result.runs))
                self.assertEqual({run.region for run in result.runs},
                                 {"box","decline_lower","decline_upper","b_lower","b_upper"})

    def test_off_node_analytic_parameters_and_common_objective(self):
        pairs=self.data["cases"][0]["pairs"]
        result=fit(pairs)
        model=result.solution
        self.assertLess(model.loss,result.grid.loss/1000000)
        self.assertGreater(abs(float(model.b)-float(result.grid.b)),.01)
        self.assertAlmostEqual(float(model.initial_rate),12,delta=2e-5)
        self.assertAlmostEqual(float(model.decline),.22,delta=2e-6)
        self.assertAlmostEqual(float(model.b),.33,delta=2e-5)
        predicted=model.rates(t for t,q in pairs)
        error=sum(((q-p)/12)**2 for (t,q),p in zip(pairs,predicted))
        self.assertAlmostEqual(float(model.loss),error,delta=1e-16)
        self.assertIn("local_poll_convergence",result.diagnostics)

    def test_active_constraints_and_profiled_rate(self):
        cases={c["id"]:c for c in self.data["cases"]}
        for name,active in [("b_upper","b_upper"),("rate_upper","rate_upper"),
                            ("decline_upper","decline_upper")]:
            c=cases[name]
            result=fit(c["pairs"],**{k:c[k] for k in ("rate_bounds","decline_bounds","b_bounds")})
            self.assertIn(active,result.solution.active_constraints)
            self.assertIn("constraint_limited",result.diagnostics)
        pairs=cases["off_grid_exact"]["pairs"]
        result=fit(pairs,rate_bounds=(12,12))
        self.assertTrue(result.converged)
        self.assertEqual(result.solution.initial_rate,12)
        self.assertIn("rate_lower",result.solution.active_constraints)
        self.assertIn("rate_upper",result.solution.active_constraints)
        result=fit(pairs,decline_bounds=(.22,.22))
        self.assertTrue(result.converged)
        self.assertEqual(result.solution.decline,F(.22))

    def test_budget_exhaustion_never_exposes_solution(self):
        pairs=self.data["cases"][0]["pairs"]
        for options,status in [(dict(max_evaluations=1),"evaluation_limit"),
                               (dict(max_iter=1),"iteration_limit")]:
            result=fit(pairs,**options)
            self.assertFalse(result.converged)
            self.assertIsNone(result.solution)
            self.assertEqual(result.status,status)
            self.assertIn("no_converged_solution",result.diagnostics)
            self.assertIsNotNone(result.grid)  # explicitly still only the grid diagnostic

    def test_flat_zero_and_ambiguous_solutions(self):
        result=fit([(0,12),(1,12),(8,12)])
        self.assertTrue(result.converged)
        self.assertEqual((result.solution.decline,result.solution.loss),(0,0))
        self.assertIn("zero_decline_b_unidentified",result.diagnostics)
        self.assertIn("grid_flat_b_profile",result.diagnostics)
        self.assertIn("ambiguous_refined_solutions",result.diagnostics)
        result=fit([(0,0),(1,0),(8,0)],rate_bounds=(0,20))
        self.assertTrue(result.converged)
        self.assertEqual(result.solution.initial_rate,0)
        self.assertIn("zero_rate_unidentified",result.diagnostics)
        self.assertEqual(result.solution.rates([0,1,8]),(0,0,0))

    def test_point_order_never_changes_a_free_b_fit(self):
        pairs = self.data["cases"][1]["pairs"]
        start = date(2024, 1, 1)
        points = [decline.RatePoint(start + timedelta(days=int(t)), float(q)) for t, q in pairs]
        bounds = dict(reference_rate_bbl_day=12, rate_bounds_bbl_day=(1, 20),
                      decline_bounds_per_day=(0, .5), b_bounds=(0, 1))
        fits = (
            fit,
            lambda rows: decline.fit_rate_time(
                [points[pairs.index(row)] for row in rows], decline.RateTimeFreeB(**bounds),
                origin=start),
            lambda rows: decline.fit_late(
                [points[pairs.index(row)] for row in rows], decline.LateFreeB(**bounds),
                origin=start, bdf_since=start, bdf_until=points[-1].at,
                basis="empirical_arps_bdf"),
        )
        shuffled = random.Random(18)
        orders = [pairs[::-1], *(shuffled.sample(pairs, len(pairs)) for _ in range(4))]
        # Also with the float sums of Python 3.11, whatever interpreter runs this.
        with mock.patch.object(refinement, "sum", left_to_right, create=True):
            for run in fits:
                reference = run(pairs)
                for rows in orders:
                    self.assertEqual(run(rows), reference)

    def test_reproducibility_units_missing_and_api_limits(self):
        pairs=self.data["cases"][1]["pairs"]
        reference=fit(pairs)
        self.assertEqual(fit(pairs[::-1]),reference)
        self.assertEqual(fit(((value for value in row) for row in pairs)),reference)
        scaled=fit([(10**16+100*t,q) for t,q in pairs],anchor=10**16,decline_bounds=(0,.005))
        self.assertAlmostEqual(float(scaled.solution.decline)*100,float(reference.solution.decline),delta=1e-5)
        self.assertAlmostEqual(float(scaled.solution.b),float(reference.solution.b),delta=1e-4)
        missing=fit([*pairs,(None,1),(8,None)],missing="omit")
        self.assertEqual(missing.solution,reference.solution)
        self.assertEqual(missing.grid.omitted,2)
        self.assertEqual(reference.solution.rates([]),())
        with self.assertRaisesRegex(ValueError,"time_before_anchor"):
            reference.solution.rates([-1])
        with self.assertRaisesRegex(ValueError,"scaled_time_out_of_range"):
            reference.solution.rates([1e308])

    def test_validation_and_existing_domain(self):
        pairs=self.data["cases"][0]["pairs"]
        for changes in (dict(starts=0),dict(starts=True),dict(starts=21),dict(parameter_atol=0),
                        dict(parameter_atol=.5),dict(loss_atol=-1),dict(loss_rtol=-1),
                        dict(ambiguity_distance=0),dict(ambiguity_distance=2),dict(max_iter=0),
                        dict(max_evaluations=True),dict(parameter_atol=math.nan)):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                fit(pairs,**changes)
        with self.assertRaisesRegex(ValueError,"negative_rate"):
            fit([*pairs,(2,-1)])
        with self.assertRaisesRegex(ValueError,"unidentifiable_time_axis"):
            fit([(0,1),(0,2),(1,1)])


if __name__=="__main__":
    unittest.main()
