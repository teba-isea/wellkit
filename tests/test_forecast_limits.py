import json
import math
from datetime import date, datetime
from pathlib import Path
import unittest

from petro_methods._kernels.decline.forecast_limits import forecast_to_limits as forecast
from petro_methods._kernels.decline.arps_monthly import Model as Exponential
from petro_methods._kernels.decline.arps_general import Arps as Model
from petro_methods._kernels.decline.arps_schedule import Schedule, Segment


class ForecastLimitsTests(unittest.TestCase):
    start=date(2024,2,1)
    horizon=date(2024,5,1)

    def close(self,a,b):
        self.assertTrue(math.isclose(a,b,rel_tol=3e-11,abs_tol=1e-9),(a,b))

    def schedule(self):
        return Schedule([
            Segment(self.start,date(2024,2,15),math.log(2)/14,0,'reset',120),
            Segment(date(2024,2,15),date(2024,3,1),1/15,1,'continuous'),
            Segment(date(2024,3,1),self.horizon,0,.5,'reset',90),
        ])

    def test_independent_analytic_fixtures(self):
        data=json.loads((Path(__file__).resolve().parents[1]/'specs/cases/forecast-limits.json').read_text())
        for case in data['cases']:
            model=(Schedule([Segment(**dict(item,start=date.fromisoformat(item['start']),
                                           stop=date.fromisoformat(item['stop'])))
                             for item in data['schedule_segments']]) if case['name']=='schedule' else
                   Exponential(self.start,case['q0_bbl_day'],case['decline_per_day']))
            result=forecast(model,start=self.start,horizon=self.horizon,**case['limits'])
            self.assertEqual(result.stop.isoformat(),case['stop'])
            self.close(result.volume_bbl,case['volume_bbl'])
            self.assertEqual(result.causes,tuple(case['causes']))

    def test_acceptance_schedule_stops_before_later_reset(self):
        model=self.schedule()
        result=forecast(model,start=self.start,horizon=self.horizon,minimum_rate_bbl_day=40)
        self.assertEqual(result.stop,datetime(2024,2,22,12))
        self.close(result.elapsed_days,21.5)
        self.close(result.volume_bbl,840/math.log(2)+900*math.log(1.5))
        self.close(result.volume_bbl,1576.7824316440774)
        self.close(result.rate_before_bbl_day,40)
        self.close(result.rate_after_bbl_day,40)
        self.assertEqual(len(result.rows),1)
        self.assertTrue(result.rows[0].partial_month)
        self.assertLess(result.volume_bbl,model.volume(self.start,date(2024,3,1)))
        self.assertNotAlmostEqual(result.volume_bbl,model.volume(self.start,date(2024,3,1))*21.5/29)
        # Later March reset cannot reactivate this definitive first cutoff.
        self.assertEqual(result.causes,('rate',))

    def test_downward_reset_reports_both_sides_without_misattributed_rate(self):
        model=Schedule([Segment(self.start,date(2024,3,1),0,0,'reset',100),
                        Segment(date(2024,3,1),self.horizon,0,0,'reset',20)])
        for horizon in [self.horizon,date(2024,3,1)]:
            result=forecast(model,start=self.start,horizon=horizon,minimum_rate_bbl_day=40,
                            time_limit=date(2024,3,1))
            self.assertEqual(result.stop,datetime(2024,3,1))
            self.assertIn('rate',result.causes);self.assertIn('time',result.causes)
            self.assertEqual(result.volume_bbl,2900)
            self.assertEqual(result.rate_before_bbl_day,100)
            self.assertEqual(result.rate_after_bbl_day,20)
            self.assertEqual(result.rows[-1].rate_bbl_day,100)
        result=forecast(model,start=self.start,horizon=date(2024,3,1),minimum_rate_bbl_day=40)
        self.assertEqual(result.causes,('rate','horizon'))

    def test_left_boundary_crossing_survives_upward_reset(self):
        model=Schedule([Segment(self.start,date(2024,3,1),math.log(2)/29,0,'reset',80),
                        Segment(date(2024,3,1),self.horizon,0,1,'reset',90)])
        result=forecast(model,start=self.start,horizon=self.horizon,minimum_rate_bbl_day=40)
        self.assertEqual(result.stop,datetime(2024,3,1))
        self.close(result.rate_before_bbl_day,40)
        self.assertEqual(result.rate_after_bbl_day,90)
        self.close(result.volume_bbl,40*29/math.log(2))

    def test_first_crossing_ties_and_explicit_history_basis(self):
        model=Exponential(self.start,10,0)
        result=forecast(model,start=self.start,horizon=self.horizon,time_limit=date(2024,2,11),
                        cumulative_limit_bbl=100,cumulative_basis='incremental')
        self.assertEqual(result.causes,('time','cumulative'))
        self.assertEqual(result.volume_bbl,100)
        self.assertIsNone(result.total_bbl)
        total=forecast(model,start=self.start,horizon=self.horizon,cumulative_limit_bbl=1100,
                       cumulative_basis='total',historical_bbl=1000)
        self.assertEqual(total.volume_bbl,100);self.assertEqual(total.total_bbl,1100)
        earlier=forecast(model,start=self.start,horizon=self.horizon,time_limit=date(2024,2,10),
                         cumulative_limit_bbl=100,cumulative_basis='incremental')
        self.assertEqual(earlier.causes,('time',));self.assertEqual(earlier.not_reached,('cumulative',))
        # Date tie on the harmonic segment, independently chosen q at day 8.
        tied=forecast(self.schedule(),start=self.start,horizon=self.horizon,
                      minimum_rate_bbl_day=900/23,time_limit=date(2024,2,23))
        self.assertEqual(tied.stop,datetime(2024,2,23))
        self.assertEqual(tied.causes,('rate','time'))
        triple=forecast(self.schedule(),start=self.start,horizon=self.horizon,
                        minimum_rate_bbl_day=900/23,time_limit=date(2024,2,23),
                        cumulative_limit_bbl=840/math.log(2)+900*math.log(23/15),
                        cumulative_basis='incremental')
        self.assertEqual(triple.causes,('rate','time','cumulative'))

    def test_initial_conditions_zero_limit_and_unreached_cases(self):
        model=Exponential(self.start,10,0)
        for kwargs,causes in [({'minimum_rate_bbl_day':10},('rate',)),
                              ({'minimum_rate_bbl_day':11},('rate',)),
                              ({'time_limit':date(2024,1,1)},('time',)),
                              ({'cumulative_limit_bbl':0,'cumulative_basis':'incremental'},('cumulative',)),
                              ({'cumulative_limit_bbl':5,'cumulative_basis':'total','historical_bbl':10},('cumulative',))]:
            result=forecast(model,start=self.start,horizon=self.horizon,**kwargs)
            self.assertEqual(result.elapsed_days,0);self.assertEqual(result.volume_bbl,0)
            self.assertEqual(result.rows,());self.assertIsNone(result.rate_before_bbl_day)
            self.assertEqual(result.causes,causes)
        result=forecast(model,start=self.start,horizon=self.horizon,minimum_rate_bbl_day=0,
                        time_limit=date(2025,1,1),cumulative_limit_bbl=1e6,cumulative_basis='incremental')
        self.assertEqual(result.causes,('horizon',))
        self.assertEqual(result.not_reached,('rate','time','cumulative'))
        exp=Exponential(self.start,100,.1)
        unreachable=forecast(exp,start=self.start,horizon=self.horizon,cumulative_limit_bbl=1000,
                             cumulative_basis='incremental')
        self.assertEqual(unreachable.not_reached,('cumulative',))
        # Separate logarithms can round these two rates to the same value.
        almost=forecast(Exponential(self.start,100,1e-20),start=self.start,horizon=self.horizon,
                        minimum_rate_bbl_day=math.nextafter(100,0))
        self.assertEqual(almost.causes,('horizon',))
        self.assertEqual(almost.not_reached,('rate',))

    def test_cumulative_cut_in_harmonic_and_constant_fraction_not_month_prorating(self):
        target=840/math.log(2)+900*math.log(1.5)
        result=forecast(self.schedule(),start=self.start,horizon=self.horizon,
                        cumulative_limit_bbl=target,cumulative_basis='incremental')
        self.assertEqual(result.stop,datetime(2024,2,22,12));self.close(result.volume_bbl,target)
        constant=forecast(Exponential(self.start,10,0),start=self.start,horizon=self.horizon,
                          cumulative_limit_bbl=305,cumulative_basis='incremental')
        self.assertEqual(constant.stop,datetime(2024,3,2,12))
        self.assertEqual([r.volume_bbl for r in constant.rows],[290,15])
        self.assertEqual([r.partial_month for r in constant.rows],[False,True])
        self.assertEqual(constant.rows[-1].cumulative_bbl,305)

    def test_partial_start_year_change_and_general_arps(self):
        model=Exponential(date(2024,1,1),10,0)
        result=forecast(model,start=date(2024,12,15),horizon=date(2025,2,1))
        self.assertEqual([r.volume_bbl for r in result.rows],[170,310])
        self.assertEqual([r.partial_month for r in result.rows],[True,False])
        hyper=forecast(Model(self.start,100,.02,.5),start=self.start,horizon=self.horizon,
                       minimum_rate_bbl_day=25)
        # Crossing t=100 lies outside 90-day horizon; no false monthly-row cut.
        self.assertEqual(hyper.causes,('horizon',))
        curve=Model(self.start,100,.02,.5)
        for limit in [dict(minimum_rate_bbl_day=6400/121),
                      dict(cumulative_limit_bbl=30000/11,cumulative_basis='incremental')]:
            cut=forecast(curve,start=self.start,horizon=self.horizon,**limit)
            self.assertEqual(cut.stop,datetime(2024,3,9,12))
            self.close(cut.volume_bbl,30000/11)

    def test_cutoffs_can_avoid_an_unrepresentable_uncut_volume(self):
        model=Exponential(self.start,1e308,0)
        result=forecast(model,start=self.start,horizon=self.horizon,
                        cumulative_limit_bbl=1e308,cumulative_basis='incremental')
        self.assertEqual(result.stop,datetime(2024,2,2))
        self.assertEqual(result.volume_bbl,1e308)
        immediate=forecast(model,start=self.start,horizon=self.horizon,time_limit=self.start,
                           cumulative_limit_bbl=1e308,cumulative_basis='incremental')
        self.assertEqual(immediate.elapsed_days,0)
        self.assertEqual(immediate.not_reached,('cumulative',))
        last=forecast(Exponential(date(9999,12,1),10,0),start=date(9999,12,1),horizon=date(9999,12,31))
        self.assertTrue(last.rows[0].partial_month)

    def test_invalid_inputs_and_range(self):
        model=Exponential(self.start,100,.01)
        base=dict(start=self.start,horizon=self.horizon)
        for options in [dict(minimum_rate_bbl_day=-1),dict(minimum_rate_bbl_day=True),
                        dict(cumulative_limit_bbl=10),dict(cumulative_basis='incremental'),
                        dict(cumulative_limit_bbl=10,cumulative_basis='total'),
                        dict(cumulative_limit_bbl=10,cumulative_basis='incremental',historical_bbl=1),
                        dict(cumulative_limit_bbl=float('nan'),cumulative_basis='incremental'),
                        dict(start=datetime(2024,2,1)),dict(horizon=self.start),dict(start=date(2023,1,1))]:
            with self.assertRaises(ValueError):forecast(model,**dict(base,**options))
        with self.assertRaises(ValueError):forecast(object(),**base)
        with self.assertRaises(ValueError):forecast(self.schedule(),start=self.start,horizon=date(2024,6,1))
        with self.assertRaises(ValueError):forecast(Exponential(self.start,100,1000),**base)
        with self.assertRaises(ValueError):forecast(Exponential(self.start,1e308,0),**base)
        with self.assertRaises(ValueError):forecast(model,**base,cumulative_limit_bbl=1e-300,cumulative_basis='incremental')


if __name__=='__main__':unittest.main()
