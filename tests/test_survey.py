import json
import unittest
from math import pi, radians
from pathlib import Path

import wellkit
from wellkit import rods, survey

CASE = json.loads((Path(__file__).parents[1] / "specs/cases/survey.json").read_text())


def make(stations, spacing=10000.0, **extra):
    return survey.Survey(tuple(survey.SurveyStation(*row[:3]) for row in stations), spacing, **extra)


def on_tubing(length, weight, contact, spacing=None, rod=1.0, tubing=8.5):
    return survey.RodOnTubing(rods.RodSection(length, rod, tubing, 1000, 0.97), weight, contact,
                              spacing)


def contact(well, string, motion="rotating", mu=0.25, load=10000.0):
    return survey.rod_contact(well, string, friction_coefficient=mu, axial_load_at_pump_lbf=load,
                              motion=motion)


def planar_build(step):
    """Vertical to 90 degrees at 10 deg/100 ft."""
    return make([[step * i, step * i / 10, 0] for i in range(int(900 / step) + 1)])


class Geometry(unittest.TestCase):
    def check_points(self, name):
        case = CASE[name]
        found = survey.positions(make(case["stations"]),
                                 depths_md_ft=[row[0] for row in case["points"]]).points
        for point, (md, tvd, north, east, inclination) in zip(found, case["points"]):
            for got, expected in ((point.tvd_ft, tvd), (point.north_ft, north),
                                  (point.east_ft, east), (point.inclination_deg, inclination)):
                self.assertAlmostEqual(got, expected, places=8, msg=f"{name} at {md}")

    def test_circular_arc_and_straight_hole(self):
        self.check_points("arc")
        self.check_points("straight")
        for row in survey.doglegs(make(CASE["arc"]["stations"])).intervals:
            self.assertAlmostEqual(row.dogleg_deg_per_100ft, 10, places=8)
        self.assertAlmostEqual(
            survey.doglegs(make(CASE["straight"]["stations"])).highest.dogleg_deg_per_100ft, 0)

    def test_published_survey(self):
        case = CASE["published_survey"]
        rows = case["rows"]
        well = make(rows, 200)
        points = survey.positions(well, depths_md_ft=[row[0] for row in rows]).points
        for point, row in zip(points, rows):
            for got, printed in zip((point.tvd_ft, point.north_ft, point.east_ft), row[3:6]):
                self.assertAlmostEqual(got, printed, delta=0.01, msg=f"at {row[0]} ft")
        profile = survey.doglegs(well)
        for interval, row in zip(profile.intervals, rows[1:]):
            # Angles printed to 0.1 degree do not fix the dogleg of a course under 10 ft.
            if interval.bottom_md_ft - interval.top_md_ft >= 10:
                self.assertAlmostEqual(interval.dogleg_deg_per_100ft, row[7], delta=0.02)
        top, bottom, severity = case["highest_dogleg"]
        self.assertEqual((profile.highest.top_md_ft, profile.highest.bottom_md_ft), (top, bottom))
        self.assertAlmostEqual(profile.highest.dogleg_deg_per_100ft, severity, delta=0.01)

    def test_north_crossing_is_a_small_turn(self):
        well = make([[0, 30, 359], [100, 30, 1]])
        self.assertAlmostEqual(survey.doglegs(well).highest.dogleg_deg_per_100ft, 1.0, places=3)

    def test_pump_seat(self):
        well = make([[0, 0, 0], [900, 0, 0], [1000, 8, 0], [1100, 8, 0]])
        inside = survey.pump_seat(well, top_md_ft=1010, bottom_md_ft=1060,
                                  max_dogleg_deg_per_100ft=1)
        self.assertTrue(inside.within_limit)
        across = survey.pump_seat(well, top_md_ft=990, bottom_md_ft=1060,
                                  max_dogleg_deg_per_100ft=1)
        self.assertFalse(across.within_limit)
        self.assertAlmostEqual(across.highest_dogleg_deg_per_100ft, 8)
        self.assertEqual((across.highest_top_md_ft, across.highest_bottom_md_ft), (900, 1000))


class Contact(unittest.TestCase):
    def test_straight_inclined_hole(self):
        case = CASE["straight"]
        want = case["contact"]
        well = make(case["stations"])
        string = (on_tubing(want["length_ft"], want["weight_lbf_per_ft"],
                            want["contact_diameter_in"], want["coupling_spacing_ft"]),)
        options = {"mu": want["friction_coefficient"], "load": want["axial_load_at_pump_lbf"]}
        turning = contact(well, string, **options)
        self.assertAlmostEqual(turning.highest_side_force_lbf_per_ft,
                               want["side_force_lbf_per_ft"])
        self.assertAlmostEqual(turning.highest_side_force_per_coupling_lbf,
                               25 * want["side_force_lbf_per_ft"])
        self.assertAlmostEqual(turning.contact_torque_lbf_ft, want["contact_torque_lbf_ft"])
        self.assertAlmostEqual(turning.surface_axial_load_lbf, want["rotating_surface_load_lbf"])
        for motion in ("pulling", "lowering"):
            moving = contact(well, string, motion, **options)
            self.assertAlmostEqual(moving.surface_axial_load_lbf, want[f"{motion}_surface_load_lbf"])
            self.assertEqual(moving.contact_torque_lbf_ft, 0)

    def test_capstan_limit_on_an_arc(self):
        want = CASE["capstan"]
        well, string = planar_build(1), (on_tubing(900, 1e-9, want["contact_diameter_in"]),)
        turning = contact(well, string)
        self.assertAlmostEqual(turning.total_side_force_lbf, want["total_side_force_lbf"], delta=0.01)
        self.assertAlmostEqual(turning.contact_torque_lbf_ft, want["contact_torque_lbf_ft"],
                               delta=0.001)
        for motion in ("pulling", "lowering"):
            self.assertAlmostEqual(contact(well, string, motion).surface_axial_load_lbf,
                                   want[f"{motion}_surface_load_lbf"], delta=2)

    def test_weight_relieves_the_tension_in_a_build(self):
        want = CASE["build_with_weight"]
        result = contact(planar_build(1), (on_tubing(900, want["weight_lbf_per_ft"], 2),),
                         load=want["axial_load_at_pump_lbf"])
        self.assertAlmostEqual(result.surface_axial_load_lbf, want["surface_load_lbf"], delta=0.1)
        self.assertAlmostEqual(result.total_side_force_lbf, want["total_side_force_lbf"], delta=2)

    def test_published_example(self):
        case = CASE["published_example"]
        printed = case["printed"]
        well = make(case["stations"])
        string = tuple(on_tubing(part["length_ft"],
                                 part["weight_in_air"] * case["buoyancy_factor"],
                                 part["contact_od_in"], rod=part["rod_od_in"])
                       for part in (case["pipe"], case["collar"]))
        pulling = contact(well, string, "pulling", load=0)
        turning = contact(well, string, load=0)
        tangent, collar = pulling.elements[-2:]
        for got, expected in (
                (collar.side_force_lbf, printed["collar_side_force_lbf"]),
                (collar.top_axial_load_lbf, printed["collar_top_tension_lbf"]),
                (tangent.side_force_lbf, printed["tangent_side_force_lbf"]),
                (tangent.top_axial_load_lbf, printed["tangent_top_tension_pulling_lbf"]),
                (turning.elements[-1].contact_torque_lbf_ft, printed["collar_torque_lbf_ft"]),
                (turning.elements[-2].contact_torque_lbf_ft, printed["tangent_torque_lbf_ft"]),
                (turning.surface_axial_load_lbf, printed["static_hookload_lbf"])):
            self.assertAlmostEqual(got / expected, 1, delta=0.001)
        # The page adds tension and weight in the build section, where they oppose: its totals
        # are higher. Its own check program gave a pull between the two.
        self.assertLess(pulling.surface_axial_load_lbf, printed["pulling_hookload_lbf"])
        self.assertAlmostEqual(pulling.surface_axial_load_lbf
                               / printed["landmark_pulling_hookload_lbf"], 1, delta=0.005)
        self.assertLess(turning.contact_torque_lbf_ft, printed["surface_torque_lbf_ft"])

    def test_sections_split_between_stations_and_join_rods(self):
        well = make([[0, 30, 0], [3000, 30, 0]])
        string = (on_tubing(1000.1, 3, 2), on_tubing(999.9, 2, 2))
        result = contact(well, string, load=0)
        self.assertEqual([e.bottom_md_ft for e in result.elements], [1000.1, 2000.0])
        self.assertAlmostEqual(result.total_side_force_lbf, 0.5 * (3 * 1000.1 + 2 * 999.9))
        torque = rods.rod_torque([part.section for part in string], hydraulic_torque_lbf_ft=500,
                                 pump_friction_torque_lbf_ft=100, speed_rpm=100)
        rods.rod_stress(rod_diameter_in=1.0, yield_strength_psi=85000,
                        torque_lbf_ft=torque.surface_torque_lbf_ft + result.contact_torque_lbf_ft,
                        axial_load_lbf=result.surface_axial_load_lbf)

    def test_lengths_that_round_past_the_last_station(self):
        string = (on_tubing(0.1, 3, 2), on_tubing(0.2, 3, 2))
        self.assertEqual(len(contact(make([[0, 0, 0], [0.3, 0, 0]]), string).elements), 2)

    def test_compression_is_flagged(self):
        result = contact(make([[0, 0, 0], [1000, 0, 0]]), (on_tubing(1000, 3, 2),), load=-5000)
        self.assertIn("string_in_compression", result.diagnostics)


class Rejections(unittest.TestCase):
    def refuse(self, code, call):
        with self.assertRaises(wellkit.WellkitError) as caught:
            call()
        self.assertEqual(caught.exception.code, code)

    def test_surveys(self):
        for code, rows, spacing in (
                ("survey_not_ordered", [[0, 0, 0], [200, 10, 90], [100, 20, 90]], 500),
                ("survey_not_ordered", [[0, 0, 0], [100, 10, 90], [100, 20, 90]], 500),
                ("survey_gap", [[0, 0, 0], [100, 10, 90], [700, 20, 90]], 500),
                ("survey_without_surface", [[50, 0, 0], [100, 10, 90]], 500),
                ("survey_angles_look_like_radians",
                 [[0, 0, 0], [100, radians(60), pi]], 500),
                ("invalid_survey", [[0, 0, 0]], 500),
                ("invalid_survey", [[0, 0, 0], [100, 181, 0]], 500),
                ("invalid_survey", [[0, 0, 0], [100, 180, 0]], 500)):
            with self.subTest(code=code, rows=rows):
                self.refuse(code, lambda: make(rows, spacing))
        make([[0, 0, 0], [100, 2, 3]], confirm_degrees=True)

    def test_calls(self):
        well = make([[0, 0, 0], [1000, 30, 0]])
        string = (on_tubing(900, 3, 2),)
        self.refuse("depth_outside_survey",
                    lambda: survey.positions(well, depths_md_ft=[1001]))
        self.refuse("depth_outside_survey", lambda: contact(well, (on_tubing(1001, 3, 2),)))
        self.refuse("invalid_friction_coefficient", lambda: contact(well, string, mu=-0.1))
        self.refuse("invalid_motion", lambda: contact(well, string, "drilling"))
        self.refuse("invalid_depth", lambda: survey.pump_seat(
            well, top_md_ft=500, bottom_md_ft=500, max_dogleg_deg_per_100ft=1))
        self.refuse("rod_not_inside_tubing", lambda: on_tubing(900, 3, 8.5))
        self.refuse("invalid_rod_diameter", lambda: on_tubing(900, 3, 0.5))
        self.refuse("invalid_weight", lambda: on_tubing(900, 0, 2))

    def test_call_route(self):
        well = make([[0, 0, 0], [100, 10, 0]])
        response = wellkit.call("survey.positions", {"survey": wellkit.to_dict(well),
                                                     "depths_md_ft": [50]})
        self.assertTrue(response["ok"], response)


if __name__ == "__main__":
    unittest.main()
