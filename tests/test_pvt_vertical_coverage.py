"""Cross-geometry contract: equal inventory area is not equal resistance."""
import json
import math
from dataclasses import asdict
from pathlib import Path
import unittest

from petro_methods._kernels.pvt.vertical_pss import VerticalPSS
from petro_methods._kernels.pvt.vertical_rectangle_pss import CenteredRectanglePSS,RectanglePSSError

FIXTURE=Path(__file__).resolve().parents[1]/'specs/cases/pvt-vertical-coverage.json'


class VerticalCoverageTests(unittest.TestCase):
    def test_distinct_resistance_common_closed_balance_and_analytic_forecast(self):
        data=json.loads(FIXTURE.read_text())
        models=[]
        for case in data['cases']:
            cls=VerticalPSS if case['name']=='disk_annulus' else CenteredRectanglePSS
            model=cls(**case['geometry']);before=asdict(model)
            self.assertAlmostEqual(model.geometric_resistance,case['expected_resistance'],delta=3e-14)
            self.assertAlmostEqual(model.productivity_m3_per_pa_s/case['expected_J'],1,delta=5e-14)
            if cls is VerticalPSS:
                area=math.pi*(model.drainage_radius_m**2-model.well_radius_m**2)
            else:area=model.area_m2
            self.assertAlmostEqual(area/data['area_m2'],1,delta=5e-15)
            states=model.forecast(case['times_s'],**data['model'])
            for state,expected in zip(states,case['expected_states']):
                self.assertAlmostEqual(state.average_pressure_pa/expected[0],1,delta=5e-14)
                self.assertAlmostEqual(state.rate_m3_per_s/expected[1],1,delta=5e-14)
                self.assertAlmostEqual(state.cumulative_m3,expected[2],delta=2e-12)
                self.assertAlmostEqual(state.cumulative_m3,1e-5*(3e7-state.average_pressure_pa),delta=1e-12)
            # Common inventory, but each independent J sets its own half time.
            half_time=1e-5*math.log(2)/model.productivity_m3_per_pa_s
            row=model.forecast([half_time],**data['model'])[0]
            self.assertAlmostEqual(row.average_pressure_pa,2e7,delta=1e-8)
            self.assertAlmostEqual(row.cumulative_m3,100,delta=1e-12)
            late=model.forecast([1e8],**data['model'])[0]
            self.assertEqual(late.average_pressure_pa,1e7)
            self.assertAlmostEqual(late.cumulative_m3,200,delta=1e-12)
            self.assertEqual(before,asdict(model))
            models.append(model)
        self.assertGreater(models[0].productivity_m3_per_pa_s,models[1].productivity_m3_per_pa_s)
        self.assertGreater(models[1].productivity_m3_per_pa_s,models[2].productivity_m3_per_pa_s)
        self.assertGreater(models[2].geometric_resistance-models[0].geometric_resistance,.8)

    def test_declared_centered_boundary_no_silent_offset_or_radius_substitution(self):
        data=json.loads(FIXTURE.read_text())
        for case in data['cases']:
            cls=VerticalPSS if case['name']=='disk_annulus' else CenteredRectanglePSS
            # Unsupported positions are rejected by constructors rather than ignored.
            for name in ('well_x_m','well_y_m'):
                with self.assertRaises(TypeError):cls(**(case['geometry']|{name:1}))
        rectangle=data['cases'][2]['geometry']
        model=CenteredRectanglePSS(**rectangle)
        swapped=CenteredRectanglePSS(**(rectangle|dict(side_x_m=rectangle['side_y_m'],side_y_m=rectangle['side_x_m'])))
        self.assertEqual(model.productivity_m3_per_pa_s,swapped.productivity_m3_per_pa_s)
        with self.assertRaisesRegex(RectanglePSSError,'unsupported_aspect_ratio'):
            CenteredRectanglePSS(**(rectangle|dict(side_y_m=2001)))
        with self.assertRaisesRegex(RectanglePSSError,'well_not_small'):
            CenteredRectanglePSS(**(rectangle|dict(well_radius_m=.501)))


if __name__=='__main__':
    unittest.main()
