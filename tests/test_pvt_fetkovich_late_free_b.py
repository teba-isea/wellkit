from dataclasses import FrozenInstanceError
from datetime import date, datetime, timedelta
from decimal import Decimal, localcontext
import json
import math
from pathlib import Path
import unittest

from petro_methods._kernels.pvt.fetkovich_late_free_b import fit_late_free_b, LateFreeBError
from petro_methods._kernels.pvt.fetkovich_late import FetkovichError, fit_late
from petro_methods._kernels.decline.arps_general import Model as ArpsModel

FIXTURE = Path(__file__).resolve().parents[1] / "specs/cases/fetkovich-late-free-b.json"


def decimal_rate(q, d, b, days):
    with localcontext() as context:
        context.prec = 80
        q, d, b, t = map(lambda value: Decimal(str(value)), (q, d, b, days))
        return q*(-d*t if b == 0 else -(1+b*d*t).ln()/b).exp()


class FetkovichLateFreeBTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(FIXTURE.read_text())
        cls.options = {key: cls.data[key] for key in (
            'reference_rate_bbl_day', 'rate_bounds_bbl_day', 'decline_bounds_per_day',
            'b_bounds', 'controls', 'b_sensitivity_floor', 'sensitivity_det_floor')}
        cls.options.update({key: date.fromisoformat(cls.data[key]) for key in ('origin','bdf_since','bdf_until')})
        cls.options['basis'] = 'empirical_arps_bdf'
        cls.rows = [[(date.fromisoformat(at), rate) for at, rate in case['observations']]
                    for case in cls.data['cases']]
        cls.results = [fit_late_free_b(rows, **cls.options) for rows in cls.rows]

    def fit(self, rows=None, **changes):
        return fit_late_free_b(self.rows[2] if rows is None else rows, **dict(self.options, **changes))

    def assertCode(self, code, operation, *args, **kwargs):
        with self.assertRaises(FetkovichError) as error:
            operation(*args, **kwargs)
        self.assertEqual(error.exception.code, code)

    def test_separate_decimal_oracles_for_zero_one_and_interior_b(self):
        for case, result, rows in zip(self.data['cases'], self.results, self.rows):
            with self.subTest(case=case['id']):
                self.assertEqual(result.status, 'converged')
                self.assertIsNotNone(result.model)
                self.assertEqual(result.identification, 'not_flagged')
                expected = case['expected']
                self.assertAlmostEqual(result.model.rate_scale_bbl_day, expected['q_i'], delta=.003)
                self.assertAlmostEqual(result.model.decline_scale_per_day, expected['D_i'], delta=2e-7)
                self.assertAlmostEqual(result.model.b, expected['b'], delta=3e-5)
                self.assertLess(result.rate_sse_bbl2_day2, 1e-5)
                self.assertEqual(result.model.origin, self.options['origin'])
                self.assertEqual(result.model.bdf_since, self.options['bdf_since'])
                self.assertEqual(result.bdf_until, self.options['bdf_until'])
                for at, rate in rows:
                    self.assertAlmostEqual(rate, float(decimal_rate(expected['q_i'], expected['D_i'], expected['b'],
                                                                    (at-self.options['origin']).days)), delta=1e-12)
        self.assertEqual(self.results[0].model.b, 0)
        self.assertEqual(self.results[1].model.b, 1)
        self.assertIn('b_lower', self.results[0].refinement.solution.active_constraints)
        self.assertIn('b_upper', self.results[1].refinement.solution.active_constraints)

    def test_common_objective_and_public_fixed_b_arps_composition(self):
        for index, result in enumerate(self.results):
            model = result.model
            arps = ArpsModel(model.origin, model.rate_scale_bbl_day, model.decline_scale_per_day, model.b)
            residuals = [(model.rate(at)-q)/self.options['reference_rate_bbl_day'] for at, q in self.rows[index]]
            score = math.fsum(value*value for value in residuals)
            self.assertAlmostEqual(score, float(result.refinement.solution.loss), delta=1e-15)
            self.assertAlmostEqual(score*1000**2, result.rate_sse_bbl2_day2, delta=1e-12)
            for at, q in self.rows[index]:
                self.assertEqual(model.rate(at), arps.rate(at))
            start, middle, stop = self.rows[index][0][0], self.rows[index][2][0], self.rows[index][-1][0]
            self.assertAlmostEqual(model.volume(start, middle)+model.volume(middle, stop), model.volume(start, stop), delta=1e-8)
            for point in result.refinement.grid.profile:
                candidate = ArpsModel(model.origin, float(point.initial_rate), float(point.decline), float(point.b))
                loss = math.fsum(((candidate.rate(at)-q)/1000)**2 for at, q in self.rows[index])
                self.assertAlmostEqual(loss, float(point.loss), delta=1e-15)
        for index, b in ((0, 0), (1, 1)):
            fixed = fit_late(self.rows[index], origin=self.options['origin'], bdf_since=self.options['bdf_since'],
                              b=b, basis='empirical_arps_bdf', reference_rate_bbl_day=1000,
                              rate_bounds_bbl_day=(500,2000), decline_bounds_per_day=(0,.04))
            self.assertAlmostEqual(self.results[index].model.rate_scale_bbl_day, fixed.model.rate_scale_bbl_day, delta=1e-8)
            self.assertAlmostEqual(self.results[index].model.decline_scale_per_day, fixed.model.decline_scale_per_day, delta=1e-12)

    def test_analytic_sensitivities_against_independent_decimal_differences(self):
        for result in self.results:
            model = result.model
            for row in result.sensitivity.rows:
                q, d, b = map(lambda x: Decimal(str(x)),
                               (model.rate_scale_bbl_day, model.decline_scale_per_day, model.b))
                days = (row.at-model.origin).days
                with localcontext() as context:
                    context.prec=80
                    h=Decimal('0.000001')
                    qplus=decimal_rate(q*h.exp(),d,b,days)
                    qminus=decimal_rate(q*(-h).exp(),d,b,days)
                    dplus=decimal_rate(q,d*h.exp(),b,days)
                    dminus=decimal_rate(q,d*(-h).exp(),b,days)
                    # Endpoint derivative is the smooth one-sided model limit;
                    # Decimal expression extends locally for this oracle only.
                    bplus=decimal_rate(q,d,b+h,days)
                    bminus=decimal_rate(q,d,b-h,days)
                    reference=[float((a-z)/(2*h*1000)) for a,z in
                               ((qplus,qminus),(dplus,dminus),(bplus,bminus))]
                for actual, expected in zip((row.d_log_rate_scale,row.d_log_decline_scale,row.d_b), reference):
                    self.assertAlmostEqual(actual, expected, delta=2e-9)
            self.assertGreater(result.sensitivity.normalized_gram_determinant, 0)

    def test_constant_short_window_and_tolerance_based_nonidentification(self):
        origin=self.options['origin']
        constant=[(origin+timedelta(days=t),1000) for t in (10,30,70,130)]
        result=self.fit(constant)
        self.assertEqual(result.status,'converged')
        self.assertEqual(result.identification,'undefined_time_scale')
        self.assertIsNone(result.model)
        self.assertIn('undefined_decline_time_scale',result.diagnostics)
        self.assertIn('zero_decline_b_unidentified',result.refinement.diagnostics)
        short=[(origin+timedelta(days=t),float(decimal_rate(1200,.0001,.4,t))) for t in (10,11,12,13)]
        result=self.fit(short,decline_bounds_per_day=(0,.001),b_sensitivity_floor=1e-4,
                        controls=dict(self.options['controls'],profile_atol=1e-8))
        self.assertEqual(result.status,'converged')
        self.assertEqual(result.identification,'weak')
        self.assertIn('weak_b_rate_sensitivity',result.diagnostics)
        self.assertIsNotNone(result.model)  # conditional candidate, explicitly weak
        deliberately_broad=self.fit(controls=dict(self.options['controls'],profile_atol=10))
        self.assertEqual(deliberately_broad.identification,'weak')
        self.assertIn('b_unresolved_on_declared_grid',deliberately_broad.diagnostics)

    def test_units_order_fixed_origin_translation_and_budget_status(self):
        result=self.results[2]
        self.assertEqual(result,self.fit(reversed(self.rows[2])))
        doubled=self.fit([(at,2*q) for at,q in self.rows[2]],reference_rate_bbl_day=2000,
                          rate_bounds_bbl_day=(1000,4000))
        self.assertEqual(doubled.refinement.solution.b,result.refinement.solution.b)
        self.assertEqual(doubled.refinement.solution.decline,result.refinement.solution.decline)
        self.assertEqual(doubled.refinement.solution.loss,result.refinement.solution.loss)
        self.assertEqual(doubled.model.rate_scale_bbl_day,2*result.model.rate_scale_bbl_day)
        self.assertEqual(doubled.rate_sse_bbl2_day2,4*result.rate_sse_bbl2_day2)
        shift=timedelta(days=100)
        moved=self.fit([(at+shift,q) for at,q in self.rows[2]],origin=self.options['origin']+shift,
                       bdf_since=self.options['bdf_since']+shift,bdf_until=self.options['bdf_until']+shift)
        self.assertEqual(moved.refinement.solution,result.refinement.solution)
        for controls, expected in ((dict(self.options['controls'],max_evaluations=1),'evaluation_limit'),
                                    (dict(self.options['controls'],max_iter=1),'iteration_limit')):
            exhausted=self.fit(controls=controls)
            self.assertEqual(exhausted.status,expected)
            self.assertEqual(exhausted.identification,'not_evaluated')
            self.assertIsNone(exhausted.model)
            self.assertIsNone(exhausted.refinement.solution)
        with self.assertRaises(FrozenInstanceError):
            result.model.b=.2

    def test_window_basis_and_input_rejections(self):
        origin=self.options['origin']
        self.assertCode('free_b_requires_empirical_bdf',self.fit,basis='single_phase_constant_pwf')
        self.assertCode('invalid_bdf_window',self.fit,bdf_until=origin)
        self.assertCode('outside_declared_bdf_window',self.fit,
                        self.rows[2]+[(self.options['bdf_until']+timedelta(days=1),100)])
        self.assertCode('outside_declared_bdf_window',self.fit,self.rows[2]+[(origin,100)])
        self.assertCode('date_required',self.fit,[(datetime(2024,2,1),100)]+self.rows[2])
        self.assertCode('duplicate_date',self.fit,self.rows[2]+self.rows[2][:1])
        self.assertCode('insufficient_points',self.fit,self.rows[2][:3])
        for value in (0,-1,None,True,math.nan,math.inf,'1'):
            code='positive_required' if value in (0,-1) and type(value) is int else 'invalid_number'
            self.assertCode(code,self.fit,[(self.rows[2][0][0],value)]+self.rows[2][1:])
        self.assertCode('invalid_controls',self.fit,controls={})
        self.assertCode('numeric_range',self.fit,reference_rate_bbl_day=5e-324)
        self.assertCode('invalid_bounds',self.fit,rate_bounds_bbl_day=(0,2000))
        self.assertCode('invalid_b_bounds',self.fit,b_bounds=(0,2))
        self.assertCode('invalid_b_bounds',self.fit,b_bounds=(.5,.5))
        self.assertCode('invalid_identification_threshold',self.fit,sensitivity_det_floor=0)
        self.assertCode('invalid_observation',self.fit,[None]*4)
        with self.assertRaisesRegex(ValueError,'scaled_time_out_of_range'):
            self.fit(decline_bounds_per_day=(0,10))
