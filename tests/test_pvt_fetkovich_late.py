import json
import math
from dataclasses import FrozenInstanceError, replace
from datetime import date, datetime, timedelta
from decimal import Decimal, localcontext
from pathlib import Path
import unittest

from petro_methods._kernels.decline.arps_general import Arps as ArpsModel
from petro_methods._kernels.pvt.fetkovich_late import (
    FetkovichError, LateBDF, fit_late, late_from_match,
)

FIXTURE = Path(__file__).resolve().parents[1] / "specs/cases/fetkovich-late.json"


class FetkovichLateTests(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads(FIXTURE.read_text())

    def model(self, case):
        return LateBDF(date.fromisoformat(case['origin']), date.fromisoformat(case['bdf_since']),
                         case['rate_scale_bbl_day'], case['decline_scale_per_day'], case['b'], case['basis'])

    def fit(self, case, **kwargs):
        options = dict(origin=date.fromisoformat(case['origin']),
                       bdf_since=date.fromisoformat(case['bdf_since']), b=case['b'], basis=case['basis'],
                       reference_rate_bbl_day=128, rate_bounds_bbl_day=(1, 1000),
                       decline_bounds_per_day=(0, .1))
        observations = [(date.fromisoformat(t), q) for t, q in case['observations']]
        return fit_late(observations, **(options | kwargs))

    def test_fixture_rate_integral_dimensionless_and_fixed_b_fit(self):
        for case in self.fixture['cases']:
            with self.subTest(case=case['id']):
                model = self.model(case)
                fitted = self.fit(case)
                self.assertAlmostEqual(fitted.model.rate_scale_bbl_day/model.rate_scale_bbl_day, 1, delta=2e-12)
                self.assertAlmostEqual(fitted.model.decline_scale_per_day/model.decline_scale_per_day, 1, delta=2e-12)
                self.assertEqual(fitted.transformed_fit.count, len(case['observations']))
                self.assertIn('b_fixed_not_identified', fitted.diagnostics)
                self.assertLess(fitted.rate_sse_bbl2_day2, 1e-20)
                for at, expected in case['observations']:
                    at = date.fromisoformat(at)
                    self.assertAlmostEqual(model.rate(at)/expected, 1, delta=1e-14)
                    td, qd = model.dimensionless(at)
                    self.assertEqual(td, model.decline_scale_per_day*(at-model.origin).days)
                    self.assertAlmostEqual(qd*model.rate_scale_bbl_day/expected, 1, delta=1e-14)
                start, stop = map(date.fromisoformat, (case['volume_start'], case['volume_stop']))
                self.assertAlmostEqual(model.volume(start, stop)/case['expected_volume_bbl'], 1, delta=1e-14)

    def test_physical_bdf_oracle_with_declared_inputs_and_match_scales(self):
        p = self.fixture['physical_bdf']
        origin, since, at = map(date.fromisoformat, (p['origin'], p['bdf_since'], p['at']))
        model = late_from_match(origin=origin, bdf_since=since, at=at, rate_bbl_day=p['rate_bbl_day'],
                           t_dd=p['t_dd'], q_dd=p['q_dd'], b=0, basis='single_phase_constant_pwf')
        # Independent linear storage + constant productivity balance, not Arps.
        storage, productivity = p['storage_bbl_psi'], p['productivity_bbl_day_psi']
        drawdown = p['initial_pressure_psia']-p['constant_pwf_psia']
        self.assertAlmostEqual(model.rate_scale_bbl_day, productivity*drawdown, delta=1e-11)
        self.assertAlmostEqual(model.decline_scale_per_day, productivity/storage, delta=1e-16)
        with localcontext() as ctx:
            ctx.prec = 70
            d = Decimal(productivity)/Decimal(storage)
            def pressure(day):
                return Decimal(p['constant_pwf_psia'])+Decimal(drawdown)*(-d*day).exp()
            for days in (10, 30, 100, 200):
                expected = Decimal(productivity)*(pressure(days)-Decimal(p['constant_pwf_psia']))
                self.assertAlmostEqual(model.rate(origin+timedelta(days=days))/float(expected), 1, delta=1e-14)
            expected_volume = Decimal(storage)*(pressure(10)-pressure(100))
            self.assertAlmostEqual(model.volume(since, at)/float(expected_volume), 1, delta=1e-14)
        with self.assertRaises(FrozenInstanceError):
            model.b = 1

    def test_match_point_changes_preserve_same_decline_and_reject_wrong_curve(self):
        model = self.model(self.fixture['cases'][1])
        for days in (10, 40, 80):
            at = model.origin+timedelta(days=days)
            td, qd = model.dimensionless(at)
            matched = late_from_match(origin=model.origin, bdf_since=model.bdf_since, at=at,
                                 rate_bbl_day=model.rate(at), t_dd=td, q_dd=qd, b=model.b, basis=model.basis)
            self.assertAlmostEqual(matched.rate_scale_bbl_day/model.rate_scale_bbl_day, 1, delta=1e-14)
            self.assertAlmostEqual(matched.decline_scale_per_day/model.decline_scale_per_day, 1, delta=1e-14)
        options=dict(origin=model.origin,bdf_since=model.bdf_since,at=model.bdf_since,
                     rate_bbl_day=50,t_dd=1,q_dd=.5,b=0,basis=model.basis)
        for update, code in [({},'inconsistent_match'),({'q_dd':2},'inconsistent_match'),
                             ({'t_dd':0},'positive_required'),({'q_dd':0},'positive_required'),
                             ({'at':model.origin,'bdf_since':model.origin},'positive_match_elapsed_required')]:
            with self.subTest(update=update), self.assertRaisesRegex(FetkovichError, code):
                late_from_match(**(options|update))

    def test_fit_noisy_exponential_against_independent_decimal_regression(self):
        case = self.fixture['cases'][0]
        origin = date.fromisoformat(case['origin'])
        pairs=[(origin+timedelta(days=t),q) for t,q in [(20,60),(40,30),(60,18)]]
        result=fit_late(pairs,origin=origin,bdf_since=pairs[0][0],b=0,basis='single_phase_constant_pwf',
                        reference_rate_bbl_day=128,rate_bounds_bbl_day=(128,128),decline_bounds_per_day=(0,.1))
        with localcontext() as ctx:
            ctx.prec=70
            expected=-sum(Decimal(t)*(Decimal(q)/128).ln() for t,q in [(20,60),(40,30),(60,18)])/Decimal(5600)
        self.assertAlmostEqual(result.model.decline_scale_per_day,float(expected),delta=2e-16)
        self.assertIn('rate_upper', result.diagnostics)
        self.assertGreater(result.rate_sse_bbl2_day2,0)

    def test_public_arps_composition_limits_and_calendar_additivity(self):
        origin=date(2024,2,1)
        for b in (0,1e-12,.5,1):
            model=LateBDF(origin,origin,120,.02,b,'empirical_arps_bdf')
            direct=ArpsModel(origin,120,.02,b)
            self.assertEqual(model.rate(origin+timedelta(days=29)),direct.rate(date(2024,3,1)))
            self.assertEqual(model.volume(origin,date(2024,3,1)),direct.volume(origin,date(2024,3,1)))
            split=model.volume(origin,date(2024,3,1))+model.volume(date(2024,3,1),date(2024,4,1))
            self.assertAlmostEqual(split/model.volume(origin,date(2024,4,1)),1,delta=1e-14)
        exp_model=LateBDF(origin,origin,120,.02,0,'empirical_arps_bdf')
        tiny=replace(exp_model,b=1e-12)
        self.assertAlmostEqual(tiny.rate(date(2024,4,1))/exp_model.rate(date(2024,4,1)),1,delta=1e-11)
        self.assertEqual(exp_model.dimensionless(origin),(0,1))

    def test_bdf_window_and_rejections(self):
        model=self.model(self.fixture['cases'][0])
        for call in [lambda:model.rate(model.origin),lambda:model.dimensionless(model.origin),
                     lambda:model.volume(model.origin,model.bdf_since)]:
            with self.assertRaisesRegex(FetkovichError,'outside_declared_bdf'): call()
        for changes,code in [({'b':1.1},'invalid_b'),({'b':-1},'invalid_b'),
                             ({'basis':'radial_transient'},'invalid_basis'),
                             ({'b':.5},'single_phase_requires_exponential'),
                             ({'bdf_since':date(2023,1,1)},'bdf_before_origin'),
                             ({'origin':datetime(2024,2,1)},'date_required')]:
            with self.subTest(changes=changes),self.assertRaisesRegex(FetkovichError,code): replace(model,**changes)
        for value in (None,True,'1',float('nan'),float('inf'),10**1000):
            for field in ('b','rate_scale_bbl_day','decline_scale_per_day'):
                with self.subTest(value=type(value),field=field),self.assertRaisesRegex(FetkovichError,'invalid_number'):
                    replace(model,**{field:value})
        for field in ('rate_scale_bbl_day','decline_scale_per_day'):
            for value in (0,-1):
                with self.assertRaisesRegex(FetkovichError,'positive_required'): replace(model,**{field:value})
        with self.assertRaisesRegex(FetkovichError,'invalid_interval'): model.volume(model.bdf_since,model.bdf_since)

    def test_fit_contract_order_bounds_and_no_identifiable_time_scale(self):
        case=self.fixture['cases'][1]
        reverse=dict(case,observations=list(reversed(case['observations'])))
        self.assertEqual(self.fit(case),self.fit(reverse))
        for observations,code in [(case['observations'][:2],'insufficient_points'),
                                  ([case['observations'][0]]*3,'duplicate_date'),
                                  ([[row[0],0] for row in case['observations']],'positive_required')]:
            with self.assertRaisesRegex(FetkovichError,code): self.fit(dict(case,observations=observations))
        with self.assertRaisesRegex(FetkovichError,'unsupported_fit_b'): self.fit(case,b=1e-12)
        with self.assertRaisesRegex(FetkovichError,'outside_declared_bdf'): self.fit(case,bdf_since=date(2025,1,1))
        constant=dict(case,observations=[[t,10] for t,q in case['observations']])
        with self.assertRaisesRegex(FetkovichError,'zero_decline_no_time_scale'):
            self.fit(constant,b=0,decline_bounds_per_day=(0,0))
        with self.assertRaisesRegex(ValueError,'invalid_bounds'): self.fit(case,rate_bounds_bbl_day=(-1,10))

    def test_numeric_range_failures_are_not_zero_production(self):
        at=date(2024,1,1)
        huge=LateBDF(at,at,1,1e308,0,'empirical_arps_bdf')
        for call in [lambda:huge.rate(at+timedelta(days=1)),lambda:huge.dimensionless(at+timedelta(days=2)),
                     lambda:huge.volume(at+timedelta(days=1),at+timedelta(days=2))]:
            with self.assertRaisesRegex(FetkovichError,'numeric_range'): call()
        tiny=LateBDF(at,at,5e-324,1,0,'empirical_arps_bdf')
        with self.assertRaisesRegex(FetkovichError,'numeric_range'): tiny.rate(at+timedelta(days=10))
        huge_q=LateBDF(at,at,1e308,.01,0,'empirical_arps_bdf')
        with self.assertRaisesRegex(FetkovichError,'numeric_range'): huge_q.volume(at,at+timedelta(days=10))


if __name__ == '__main__':
    unittest.main()
