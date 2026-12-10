import json
import math
from datetime import date, datetime
from pathlib import Path
import unittest

from petro_methods._kernels.decline.arps_schedule import Segment, Schedule, forecast
from petro_methods._kernels.decline.arps_general import Arps as Model
from petro_methods._kernels.decline.anchoring import reanchor


class ArpsScheduleTests(unittest.TestCase):
    def close(self,actual,expected):
        self.assertTrue(math.isclose(actual,expected,rel_tol=3e-12,abs_tol=1e-10),(actual,expected))

    def case(self):
        return json.loads((Path(__file__).resolve().parents[1]/'specs/cases/arps-schedule.json').read_text())

    def schedule(self,data):
        return Schedule([Segment(**dict(s,start=date.fromisoformat(s['start']),
                                        stop=date.fromisoformat(s['stop']))) for s in data['segments']])

    def test_analytic_fixture_through_forecast(self):
        data=self.case();schedule=self.schedule(data)
        rows=forecast(schedule,as_of=date.fromisoformat(data['as_of']),months=data['months'])
        self.assertEqual(len(rows),len(data['rows']))
        for actual,expected in zip(rows,data['rows']):
            self.assertEqual(actual.month_end.isoformat(),expected['month_end'])
            for key in ['volume_bbl','cumulative_bbl','rate_bbl_day']:
                self.close(getattr(actual,key),expected[key])
        self.close(schedule.volume(schedule.start,schedule.stop),rows[-1].cumulative_bbl)

    def test_partition_same_curve_uses_public_reanchoring(self):
        dates=[date(2024,2,1),date(2024,2,15),date(2024,3,7),date(2024,6,1)]
        for b,d in [(0,.02),(1e-12,.02),(.5,.02),(1-1e-12,.02),(1,.02),(.5,0)]:
            original=Model(dates[0],128,d,b)
            segments=[]
            for i,(a,z) in enumerate(zip(dates,dates[1:])):
                local=reanchor(original,at=a)
                segments.append(Segment(a,z,local.decline_per_day,b,
                                        'reset' if i==0 else 'continuous',128 if i==0 else None))
            schedule=Schedule(segments)
            for at in dates:
                self.close(schedule.rate(at),original.rate(at))
            self.close(schedule.volume(dates[0],dates[-1]),original.volume(dates[0],dates[-1]))
            rows=forecast(schedule,as_of=date(2024,1,31),months=4)
            expected=forecast(original,as_of=date(2024,1,31),months=4)
            for actual,oracle in zip(rows,expected):
                for key in ['volume_bbl','cumulative_bbl','rate_bbl_day']:
                    self.close(getattr(actual,key),getattr(oracle,key))

    def test_continuity_only_preserves_rate_new_D_and_b_are_local(self):
        schedule=self.schedule(self.case())
        boundary=date(2024,2,15)
        self.close(schedule.rate(boundary),60)
        self.close(schedule.rate(date(2024,2,16)),60/(1+1/15))
        # Previous exponential would instead be 60*exp(-ln(2)/14).
        self.assertNotAlmostEqual(schedule.rate(date(2024,2,16)),60*math.exp(-math.log(2)/14))
        self.close(schedule.volume(schedule.start,schedule.stop),
                   schedule.volume(schedule.start,boundary)+schedule.volume(boundary,schedule.stop))

    def test_reset_boundary_and_close_labels_are_right_continuous(self):
        schedule=self.schedule(self.case())
        self.close(schedule.rate(date(2024,3,1)),90)
        # February contains 14 exponential + 15 harmonic days. Its close rate
        # is the reset at March 1; the harmonic left limit is 30, not a volume.
        previous=Model(date(2024,2,15),60,1/15,1)
        self.close(previous.rate(date(2024,3,1)),30)
        rows=forecast(schedule,as_of=date(2024,2,29),months=1)
        self.assertEqual(rows[0].volume_bbl,0)
        self.assertEqual(rows[0].cumulative_bbl,0)
        self.assertEqual(rows[0].rate_bbl_day,90)
        self.assertEqual(rows[1].volume_bbl,2790)
        self.assertEqual(rows[1].cumulative_bbl,2790)
        self.assertEqual(schedule.rate(schedule.stop),90)
        self.assertEqual(len(forecast(schedule,as_of=date(2024,4,30),months=0)),1)
        with self.assertRaises(ValueError):forecast(schedule,as_of=date(2024,4,30),months=1)

    def test_midmonth_reset_volume_no_double_counting(self):
        boundary=date(2024,2,20)
        schedule=Schedule([Segment(date(2024,2,1),boundary,0,0,'reset',10),
                           Segment(boundary,date(2024,3,1),0,1,'reset',100)])
        self.assertEqual(schedule.rate(boundary),100)
        self.assertEqual(schedule.volume(date(2024,2,1),boundary),190)
        self.assertEqual(schedule.volume(boundary,date(2024,3,1)),1000)
        self.assertEqual(forecast(schedule,as_of=date(2024,1,31),months=1)[1].volume_bbl,1190)

    def test_year_boundary_and_immutable_snapshot(self):
        segments=[Segment(date(2024,12,1),date(2025,1,15),0,.5,'reset',10),
                  Segment(date(2025,1,15),date(2025,2,1),0,1,'continuous')]
        schedule=Schedule(segments)
        segments.clear()
        rows=forecast(schedule,as_of=date(2024,11,30),months=2)
        self.assertEqual([r.volume_bbl for r in rows],[0,310,310])
        self.assertEqual(rows[-1].cumulative_bbl,620)
        self.assertIsInstance(schedule.segments,tuple)

    def test_rejects_gaps_overlaps_unordered_and_missing_initial_rate(self):
        first=Segment(date(2024,2,1),date(2024,3,1),0,0,'reset',10)
        for second in [Segment(date(2024,3,2),date(2024,4,1),0,0,'continuous'),
                       Segment(date(2024,2,28),date(2024,4,1),0,0,'continuous')]:
            with self.assertRaises(ValueError):Schedule([first,second])
            with self.assertRaises(ValueError):Schedule([second,first])
        for segments in [[],None,[first,object()],
                         [Segment(date(2024,2,1),date(2024,3,1),0,0,'continuous')]]:
            with self.assertRaises(ValueError):Schedule(segments)

    def test_segment_parameter_and_date_validation(self):
        defaults=dict(start=date(2024,2,1),stop=date(2024,3,1),decline_per_day=.01,b=.5,mode='reset',q0_bbl_day=100)
        for changes in [dict(stop=date(2024,2,1)),dict(start=datetime(2024,2,1)),dict(start='2024-02-01'),
                        dict(decline_per_day=-1),dict(decline_per_day=float('inf')),dict(b=1.1),dict(b=True),
                        dict(b=float('nan')),dict(q0_bbl_day=0),dict(q0_bbl_day=None),dict(q0_bbl_day='100'),
                        dict(mode='implicit'),dict(mode='continuous')]:
            with self.assertRaises(ValueError):Segment(**dict(defaults,**changes))

    def test_coverage_and_numerical_failures_are_explicit(self):
        schedule=self.schedule(self.case())
        for at in [date(2024,1,31),date(2024,5,2),datetime(2024,2,1)]:
            with self.assertRaises(ValueError):schedule.rate(at)
        for a,z in [(schedule.start,schedule.start),(date(2024,1,31),date(2024,3,1)),
                    (date(2024,3,1),date(2024,5,2))]:
            with self.assertRaises(ValueError):schedule.volume(a,z)
        with self.assertRaises(ValueError):forecast(schedule,as_of=date(2024,2,15),months=1)
        with self.assertRaises(ValueError):forecast(schedule,as_of=date(2024,1,31),months=True)
        partial=Schedule([Segment(date(2024,2,1),date(2024,2,20),0,0,'reset',10)])
        with self.assertRaises(ValueError):forecast(partial,as_of=date(2024,1,31),months=1)
        with self.assertRaises(ValueError):
            Schedule([Segment(date(2024,2,1),date(2024,2,2),1000,0,'reset',100),
                      Segment(date(2024,2,2),date(2024,3,1),0,0,'continuous')])
        with self.assertRaises(ValueError):
            Schedule([Segment(date(2024,2,1),date(2024,3,1),0,0,'reset',1e308)]).volume(date(2024,2,1),date(2024,3,1))


if __name__=='__main__':unittest.main()
