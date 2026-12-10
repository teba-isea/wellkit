"""Independent finite-profile reference, refinement and identification diagnostics."""
from decimal import Decimal as D, localcontext
from fractions import Fraction as F
import json
import math
from pathlib import Path
import unittest

from petro_methods._kernels.decline.classic_rate_time_free_b import fit_rate_time_free_b
from petro_methods._kernels.decline.classic_rate_time import fit_rate_time

CASES = Path(__file__).resolve().parents[1] / "specs/cases/decline-rate-time-free-b.json"


def fit(pairs, **changes):
    options = dict(anchor=0, reference_rate=12, rate_bounds=(1, 20), decline_bounds=(0, 0.5),
                   b_bounds=(0, 1), decline_steps=4, b_steps=4,
                   profile_atol=1e-12, profile_rtol=0, missing="raise")
    return fit_rate_time_free_b(pairs, **(options | changes))


def decimal_profile(pairs, steps):
    # Direct Decimal powers/exp, independent of log1p shape and Fraction profiling.
    with localcontext() as ctx:
        ctx.prec = 60
        profile = []
        for j in range(steps+1):
            b = D(j)/steps
            candidates = []
            for i in range(steps+1):
                decline = D(i)/(2*steps)
                shapes = [(-decline*D(str(t))).exp() if b == 0 else
                          (1+b*decline*D(str(t)))**(-1/b) for t, q in pairs]
                ys = [D(str(q))/12 for t, q in pairs]
                amplitude = max(D(1)/12, min(D(20)/12,
                                sum(y*g for y,g in zip(ys, shapes))/sum(g*g for g in shapes)))
                loss = sum((y-amplitude*g)**2 for y,g in zip(ys, shapes))
                candidates.append((loss, decline, amplitude*12))
            loss, decline, q0 = min(candidates)
            profile.append((b, decline, q0, loss))
        return profile


class FreeBTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(CASES.read_text())

    def assertClose(self, actual, expected):
        self.assertTrue(math.isclose(float(actual), float(expected), rel_tol=2e-12, abs_tol=1e-14), (actual, expected))

    def test_fixture_and_independent_decimal_profile(self):
        for c in self.data["cases"]:
            model = fit(iter(c["pairs"]), decline_steps=c["decline_steps"], b_steps=c["b_steps"])
            expected = c["best"]
            self.assertEqual(model.b, F(expected["b"]))
            self.assertEqual(model.decline, F(expected["decline"]))
            self.assertClose(model.initial_rate, expected["initial_rate"])
            self.assertClose(model.loss, expected["loss"])
            oracle = decimal_profile(c["pairs"], c["b_steps"])
            for point, reference, frozen in zip(model.profile, oracle, c["profile"]):
                b, decline, q0, loss = reference
                self.assertEqual(point.b, F(b))
                self.assertEqual(point.decline, F(decline))
                self.assertClose(point.initial_rate, q0)
                self.assertClose(point.loss, loss)
                self.assertClose(point.loss, frozen["loss"])
            self.assertEqual(model.grid_evaluations, (c["b_steps"]+1)*(c["decline_steps"]+1))
            self.assertEqual(model.count, 4)

    def test_profile_amplitude_is_projected_common_rate_error(self):
        c = self.data["cases"][1]
        model = fit(c["pairs"], decline_steps=8, b_steps=8)
        residual = sum(((q-p)/12)**2 for (t,q),p in zip(c["pairs"], model.rates(t for t,q in c["pairs"])))
        self.assertClose(model.loss, residual)
        self.assertEqual(model.b, F(1, 2))
        self.assertEqual(model.decline, F(1, 4))
        self.assertGreater(model.loss, 0)

    def test_explicit_resolution_refinement_not_continuous_certificate(self):
        pairs = [(t, 12/(1+0.3*0.22*t)**(1/0.3)) for t in [0, 1, 4, 8]]
        coarse = fit(pairs)
        refined = fit(pairs, decline_steps=8, b_steps=8)
        self.assertLessEqual(refined.loss, coarse.loss)
        self.assertEqual(coarse.b_step, F(1, 4))
        self.assertEqual(refined.b_step, F(1, 8))
        self.assertIn("grid_minimum_only", refined.diagnostics)
        self.assertGreater(refined.loss, 0)  # true parameters are off the mesh

    def test_boundaries_fixed_parameters_and_old_api(self):
        pairs = [(t, 12/(1+0.5*t)) for t in [0, 1, 4, 8]]
        model = fit(pairs)
        self.assertEqual((model.b, model.decline), (1, F(1, 2)))
        self.assertIn("b_upper", model.active_constraints)
        self.assertIn("decline_upper", model.active_constraints)
        self.assertIn("constraint_limited", model.diagnostics)
        pairs = self.data["cases"][0]["pairs"]
        restricted = fit(pairs, rate_bounds=(1, 10))
        self.assertEqual(restricted.initial_rate, 10)
        self.assertIn("rate_upper", restricted.active_constraints)
        self.assertGreaterEqual(restricted.loss, fit(pairs).loss)
        fixed = fit(pairs, rate_bounds=(12, 12), decline_bounds=(0.25, 0.25))
        self.assertEqual(fixed.initial_rate, 12)
        self.assertIn("rate_lower", fixed.active_constraints)
        self.assertIn("rate_upper", fixed.active_constraints)
        # Existing transformed fitting API remains callable and independent.
        old = fit_rate_time([(0,12),(1,6),(3,3)], anchor=0, b=1, reference_rate=12,
                            rate_bounds=(1,20), decline_bounds=(0,2), missing="raise")
        self.assertClose(old.initial_rate, 12)
        self.assertClose(old.decline, 1)

    def test_flat_and_zero_identification_diagnostics(self):
        model = fit([(0,12), (2,12), (8,12)])
        self.assertEqual((model.b, model.decline, model.loss), (0, 0, 0))
        for expected in ("zero_decline_b_unidentified", "flat_b_profile", "b_unresolved_at_tolerance"):
            self.assertIn(expected, model.diagnostics)
        self.assertEqual(model.near_b_bounds, (0, 1))
        model = fit([(0,0), (2,0), (8,0)], rate_bounds=(0,20))
        self.assertEqual((model.initial_rate, model.loss), (0,0))
        self.assertIn("zero_rate_unidentified", model.diagnostics)
        self.assertEqual(model.rates([0,1,4]), (0,0,0))

    def test_separated_profile_alternatives_are_not_confidence(self):
        rows = [(0,10), (1,8.46), (4,3.16), (8,1.54)]
        model = fit(rows, reference_rate=10, decline_bounds=(0,1), b_steps=8,
                    profile_atol=0.0193)
        self.assertIn("separated_b_alternatives", model.diagnostics)
        self.assertIn("b_unresolved_at_tolerance", model.diagnostics)
        self.assertNotIn("flat_b_profile", model.diagnostics)

    def test_units_missing_zero_and_reproducibility(self):
        pairs = self.data["cases"][1]["pairs"]
        reference = fit(pairs)
        self.assertEqual(fit(pairs[::-1]), reference)
        shifted = fit([(10**16+100*t,q) for t,q in pairs], anchor=10**16,
                      decline_bounds=(0,0.005))
        self.assertClose(shifted.decline*100, reference.decline)
        self.assertEqual(shifted.b, reference.b)
        scaled = fit([(t,q*1000) for t,q in pairs], reference_rate=12000, rate_bounds=(1000,20000))
        self.assertClose(scaled.loss, reference.loss)
        self.assertClose(scaled.initial_rate/1000, reference.initial_rate)
        missing = fit([*pairs,(None,1),(9,None)], missing="omit")
        self.assertEqual((missing.count,missing.omitted), (4,2))
        self.assertEqual(missing.profile, reference.profile)
        measured_zero = fit([(0,12),(2,0),(8,1)])
        self.assertEqual(measured_zero.count, 3)
        self.assertEqual(measured_zero.omitted, 0)

    def test_extremes_and_deliberate_domain_rejections(self):
        model = fit([(0,1e300),(1e300,5e299),(2e300,3e299)], reference_rate=1e300,
                    rate_bounds=(1e299,2e300), decline_bounds=(0,1e-300))
        self.assertGreater(model.initial_rate, 0)
        self.assertTrue(all(math.isfinite(q) for q in model.rates([0,1e300])))
        with self.assertRaisesRegex(ValueError,"scaled_time_out_of_range"):
            fit([(0,12),(1,5),(1000,1)], decline_bounds=(0,1))
        model = fit(self.data["cases"][0]["pairs"])
        with self.assertRaisesRegex(ValueError,"scaled_time_out_of_range"):
            model.rates([1e308])
        with self.assertRaisesRegex(ValueError,"time_before_anchor"):
            model.rates([-1])
        self.assertEqual(model.rates([]), ())

    def test_validation(self):
        rows = [(0,12),(1,6),(3,3)]
        for changes in (dict(reference_rate=0),dict(rate_bounds=(0,0)),dict(rate_bounds=(-1,2)),
                        dict(b_bounds=(0,2)),dict(b_bounds=(0.5,0.5)),dict(decline_bounds=(1,0)),
                        dict(b_steps=True),dict(decline_steps=0),dict(b_steps=501),
                        dict(b_steps=500,decline_steps=500),dict(profile_atol=-1),dict(profile_rtol=-1),
                        dict(missing="fill")):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                fit(rows, **changes)
        for data,error in [([],"insufficient_points"), ([(0,1),(1,1)],"insufficient_points"),
                            ([(0,1),(0,2),(1,1)],"unidentifiable_time_axis"),
                            ([*rows,(None,1)],"incomplete_pair"),([*rows,(1,-1)],"negative_rate"),
                            ([*rows,(-1,None)],"time_before_anchor")]:
            with self.assertRaisesRegex(ValueError,error):
                fit(data)
        for bad in (True,"1",math.nan,math.inf,-math.inf,10**1000):
            for pair in [(bad,None),(None,bad)]:
                with self.assertRaisesRegex(ValueError,"invalid_number"):
                    fit([*rows,pair],missing="omit")


if __name__ == "__main__":
    unittest.main()
