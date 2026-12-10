import json
import math
from datetime import date, datetime
from pathlib import Path
import unittest

from petro_methods._kernels.decline.anchoring import (
    AnchoringError, reanchor, scale_to_rate, scale_to_monthly_volume,
)
from petro_methods._kernels.decline.arps_monthly import Model as Exponential, MonthlyVolume, forecast
from petro_methods._kernels.decline.arps_general import Arps as General
from petro_methods._kernels.decline.duong import Duong


class AnchoringTests(unittest.TestCase):
    def close(self,actual,expected):
        self.assertTrue(math.isclose(actual,expected,rel_tol=3e-12,abs_tol=1e-10),(actual,expected))

    def fixture(self):
        return json.loads((Path(__file__).resolve().parents[1]/'specs/cases/anchoring.json').read_text())

    def source(self,case):
        args=(date(2024,2,1),case['q0_bbl_day'],case['decline_per_day'])
        return Exponential(*args) if case['name']=='exponential' else General(*args,case['b'])

    def test_fixture_rate_volume_and_projection_entry_point(self):
        for case in self.fixture()['cases']:
            model=self.source(case)
            at,stop=date(2024,3,1),date(2024,4,1)
            shifted=reanchor(model,at=at)
            self.assertIs(type(shifted),type(model))
            self.assertEqual(shifted.anchor,at)
            self.close(shifted.q0_bbl_day,case['new_q0_bbl_day'])
            self.close(shifted.decline_per_day,case['new_decline_per_day'])
            self.close(shifted.volume(at,stop),case['march_volume_bbl'])
            self.close(shifted.rate(stop),case['march_close_bbl_day'])
            rows=forecast(shifted,as_of=date(2024,2,29),months=1)
            self.assertEqual(rows[0].volume_bbl,0)
            self.assertEqual(rows[1].month_end,date(2024,3,31))
            self.close(rows[1].volume_bbl,case['march_volume_bbl'])

    def test_future_curve_identity_and_instantaneous_decline(self):
        for b in [0,1e-12,.5,1-1e-12,1]:
            model=General(date(2024,2,1),128,.02,b)
            shifted=reanchor(model,at=date(2024,2,15))
            shifted_again=reanchor(shifted,at=date(2024,3,7))
            direct=reanchor(model,at=date(2024,3,7))
            self.close(shifted_again.q0_bbl_day,direct.q0_bbl_day)
            self.close(shifted_again.decline_per_day,direct.decline_per_day)
            for a,z in [(date(2024,2,15),date(2024,3,1)),(date(2024,12,1),date(2025,1,1))]:
                self.close(model.rate(a),shifted.rate(a))
                self.close(model.volume(a,z),shifted.volume(a,z))
                old_t=(a-model.anchor).days;new_t=(a-shifted.anchor).days
                self.close(model.decline_per_day/(1+b*model.decline_per_day*old_t),
                           shifted.decline_per_day/(1+b*shifted.decline_per_day*new_t))

    def test_explicit_rate_scaling_changes_forecast_and_preserves_shape(self):
        for case in self.fixture()['cases']:
            model=self.source(case)
            before=repr(model)
            at,stop=date(2024,3,1),date(2024,4,1)
            result=scale_to_rate(model,at=at,rate_bbl_day=200)
            self.assertEqual(result.q0_bbl_day,200)
            self.close(result.decline_per_day,case['new_decline_per_day'])
            self.close(result.volume(at,stop),case['rate_scaled_march_volume_bbl'])
            factor=200/model.rate(at)
            self.close(result.rate(stop),factor*model.rate(stop))
            self.assertEqual(repr(model),before)

    def test_monthly_observation_is_integral_not_instantaneous_rate(self):
        for case in self.fixture()['cases']:
            source=self.source(case)
            observed=MonthlyVolume(date(2024,3,1),1500)
            original=(repr(source),repr(observed))
            result=scale_to_monthly_volume(source,observation=observed)
            self.close(result.q0_bbl_day,case['volume_scaled_q0_bbl_day'])
            self.close(result.volume(date(2024,3,1),date(2024,4,1)),1500)
            self.assertNotAlmostEqual(result.q0_bbl_day,1500/31)
            self.assertEqual((repr(source),repr(observed)),original)
            self.close(forecast(result,as_of=date(2024,2,29),months=1)[1].volume_bbl,1500)
            with self.assertRaises(AnchoringError):scale_to_rate(source,at=date(2024,3,1),rate_bbl_day=observed)
            with self.assertRaises(AnchoringError):scale_to_monthly_volume(source,observation=1500)

    def test_constant_zero_duration_and_missing_observations(self):
        for model in [Exponential(date(2024,2,1),10,0),General(date(2024,2,1),10,0,1)]:
            shifted=reanchor(model,at=date(2025,1,1))
            self.assertEqual(shifted.q0_bbl_day,10)
            self.assertEqual(shifted.decline_per_day,0)
            self.assertEqual(reanchor(model,at=model.anchor),model)
            observed=MonthlyVolume(date(2024,2,1),290)
            self.close(scale_to_monthly_volume(model,observation=observed).q0_bbl_day,10)
            for value in [0,-1,None,True,float('nan'),float('inf'),'10']:
                with self.assertRaises(AnchoringError):scale_to_rate(model,at=model.anchor,rate_bbl_day=value)
                with self.assertRaises(AnchoringError):scale_to_monthly_volume(model,observation=MonthlyVolume(date(2024,2,1),value))
            with self.assertRaises(AnchoringError):scale_to_monthly_volume(model,observation=None)

    def test_dates_completeness_and_unsupported_models(self):
        model=Exponential(date(2024,2,1),100,.01)
        for at in [date(2024,1,31),datetime(2024,2,1),'2024-02-01']:
            with self.assertRaises(AnchoringError):reanchor(model,at=at)
        for obs in [MonthlyVolume(date(2024,2,2),1),MonthlyVolume(datetime(2024,2,1),1),
                    MonthlyVolume(date(2024,2,1),1,False),MonthlyVolume(date(9999,12,1),1)]:
            with self.assertRaises(AnchoringError):scale_to_monthly_volume(model,observation=obs)
        with self.assertRaises(AnchoringError):reanchor(Duong(date(2024,1,1),date(2024,2,1),100,2,1.4),at=date(2024,3,1))
        # Month-end labels remain forecast labels, not rate timestamps.
        with self.assertRaises(ValueError):forecast(reanchor(model,at=date(2024,3,1)),as_of=date(2024,1,31),months=1)

    def test_explicit_numeric_range_failures(self):
        model=Exponential(date(2024,2,1),100,1000)
        with self.assertRaises(AnchoringError) as caught:reanchor(model,at=date(2024,2,2))
        self.assertEqual(caught.exception.code,'numeric_range')
        with self.assertRaises(AnchoringError) as caught:
            reanchor(General(date(2024,2,1),100,1e308,1),at=date(2024,3,1))
        self.assertEqual(caught.exception.code,'numeric_range')
        with self.assertRaises(AnchoringError) as caught:
            scale_to_monthly_volume(Exponential(date(2024,2,1),100,1e308),
                                    observation=MonthlyVolume(date(2024,2,1),1e308))
        self.assertEqual(caught.exception.code,'numeric_range')


if __name__=='__main__':unittest.main()
