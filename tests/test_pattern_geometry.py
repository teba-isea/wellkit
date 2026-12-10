import json
from pathlib import Path
import unittest

from petro_methods._kernels.patterns.geometry import GeometryError, ProjectedMember, planar_geometry

FIXTURE = Path(__file__).resolve().parents[1] / "specs/cases/pattern-geometry.json"


class PatternGeometryTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(FIXTURE.read_text())
        self.members = [ProjectedMember(*row) for row in self.data["members"]]

    def geometry(self, members, **options):
        return planar_geometry(members, **dict(
            {"coordinate_space": "projected", "length_unit": "m", "center_role": "injector"},
            **options))

    def assertCode(self, code, operation, *args, **kwargs):
        with self.assertRaises(GeometryError) as error:
            operation(*args, **kwargs)
        self.assertEqual(error.exception.code, code)

    def test_portable_fixture_through_public_api(self):
        result = self.geometry(iter(self.members))
        self.assertEqual(result.contour, tuple(map(tuple, self.data["expected_contour"])))
        self.assertEqual(result.area, self.data["expected_area"])
        self.assertEqual(result.center_id, "C")
        self.assertEqual((result.length_unit, result.area_unit), ("m", "m2"))
        for row in result.distances:
            self.assertAlmostEqual(row.distance, self.data["expected_distances"][row.member_id])
        self.assertEqual([r.member_id for r in result.distances], sorted(self.data["expected_distances"]))
        self.assertEqual(result, self.geometry(reversed(self.members)))

    def test_triangle_closed_ccw_ring_and_analytic_area(self):
        result = self.geometry(self.members[:3])
        self.assertEqual(result.contour, ((0, 0), (4, 0), (0, 3), (0, 0)))
        self.assertEqual(result.area, 6)

    def test_degenerate_single_coincident_segment_and_collinear(self):
        for members, contour in [
            (self.members[:1], ((0, 0),)),
            ([self.members[0], self.members[-1]], ((0, 0),)),
            (self.members[:2], ((0, 0), (4, 0))),
            ([self.members[i] for i in (0, 1, 4)], ((0, 0), (4, 0))),
            ([ProjectedMember("a", "injector", -2, -2),
              ProjectedMember("b", "producer", 0, 0),
              ProjectedMember("c", "producer", 2, 2)], ((-2, -2), (2, 2))),
        ]:
            with self.subTest(contour=contour):
                result = self.geometry(members)
                self.assertEqual(result.contour, contour)
                self.assertEqual(result.area, 0)

    def test_translation_and_unit_scaling(self):
        base = self.geometry(self.members)
        shifted = self.geometry([ProjectedMember(r.member_id, r.role, r.x + 1e12, r.y - 1e12)
                                 for r in self.members])
        self.assertEqual(shifted.area, base.area)
        self.assertEqual(shifted.distances, base.distances)
        self.assertEqual(shifted.contour, tuple((x + 1e12, y - 1e12) for x, y in base.contour))
        for unit, scale in (("km", .001), ("ft", 1 / .3048)):
            scaled = self.geometry([ProjectedMember(r.member_id, r.role, r.x * scale, r.y * scale)
                                    for r in self.members], length_unit=unit)
            self.assertAlmostEqual(scaled.area, 12 * scale**2)
            for actual, original in zip(scaled.distances, base.distances):
                self.assertAlmostEqual(actual.distance, original.distance * scale)
            self.assertEqual((scaled.length_unit, scaled.area_unit), (unit, unit + "2"))
        # Unit declaration does not silently convert supplied numbers.
        self.assertEqual(self.geometry(self.members, length_unit="ft").area, 12)

    def test_center_is_explicit_and_never_inferred_from_symbols(self):
        self.assertCode("ambiguous_center", self.geometry, [])
        self.assertCode("ambiguous_center", self.geometry, self.members, center_role="missing")
        self.assertCode("ambiguous_center", self.geometry, self.members, center_role="producer")
        other = [ProjectedMember("p", "producer", 0, 0), ProjectedMember("i", "injector", 3, 4)]
        self.assertEqual(self.geometry(other, center_role="producer").center_id, "p")
        self.assertEqual([r.distance for r in self.geometry(other).distances], [0, 5])
        with self.assertRaises(TypeError):
            planar_geometry(other, coordinate_space="projected", length_unit="m")

    def test_invalid_inputs_and_nonfinite_results(self):
        for value in (True, None, "1", float("nan"), float("inf"), 10**1000):
            self.assertCode("invalid_coordinate", ProjectedMember, "a", "role", value, 0)
        for value in (None, "", " "):
            self.assertCode("invalid_identity", ProjectedMember, value, "r", 0, 0)
            self.assertCode("invalid_identity", ProjectedMember, "a", value, 0, 0)
        for space in (None, "WGS84", "geographic", "EPSG:4326"):
            self.assertCode("invalid_coordinate_space", self.geometry, self.members, coordinate_space=space)
        for unit in (None, "degrees", "rad", "", "meters"):
            self.assertCode("invalid_unit", self.geometry, self.members, length_unit=unit)
        self.assertCode("invalid_member", self.geometry, [{}])
        self.assertCode("invalid_member", self.geometry, None)
        self.assertCode("duplicate_member", self.geometry, self.members + self.members[:1])
        self.assertCode("nonfinite_result", self.geometry,
                        [ProjectedMember("a", "injector", -1e308, 0),
                         ProjectedMember("b", "producer", 1e308, 0)])
        self.assertCode("nonfinite_result", self.geometry,
                        [ProjectedMember("a", "injector", 0, 0),
                         ProjectedMember("b", "producer", 1e200, 0),
                         ProjectedMember("c", "producer", 0, 1e200)])
