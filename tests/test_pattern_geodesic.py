from dataclasses import replace
from importlib.util import find_spec
import json
import math
from pathlib import Path
import subprocess
import sys
import unittest

import petro_methods.patterns.geodesic as module
from petro_methods.patterns.geodesic import (
    GeographicMember, GeographicLibBackend, InverseGeodesic, GeodesicError,
    geodesic_pattern, WGS84_A, WGS84_F, HEMISPHERE_M2,
)

FIXTURE = Path(__file__).resolve().parents[1] / "specs/cases/pattern-geodesic.json"


class ProtocolBackend:
    """Protocol stub only: deliberately not a geodesic implementation."""
    a, f, name = WGS84_A, WGS84_F, "synthetic protocol stub"

    def __init__(self, area=12):
        self.area, self.area_calls, self.vertices = area, 0, None

    def inverse(self, lat1, lon1, lat2, lon2):
        return InverseGeodesic(1000*math.hypot(lat2-lat1, lon2-lon1),
                                math.degrees(math.atan2(lon2-lon1, lat2-lat1)))

    def polygon_area(self, vertices):
        self.area_calls += 1
        self.vertices = vertices
        return self.area


class GeodesicContractTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(FIXTURE.read_text())
        self.members = tuple(GeographicMember(*row) for row in self.data["members"])

    def pattern(self, members=None, backend=None, **options):
        return geodesic_pattern(self.members if members is None else members,
                                 backend=ProtocolBackend() if backend is None else backend,
                                 **dict({"center_role": "injector", "datum": "WGS84", "angular_unit": "degree"}, **options))

    def assertCode(self, code, operation, *args, **kwargs):
        with self.assertRaises(GeodesicError) as error:
            operation(*args, **kwargs)
        self.assertEqual(error.exception.code, code)

    def test_backend_injection_axes_ring_role_and_order(self):
        backend = ProtocolBackend()
        result = self.pattern(iter(self.members), backend)
        self.assertEqual(result.contour, tuple(map(tuple, self.data["contour"])))
        self.assertEqual(backend.vertices, result.contour[:-1])
        self.assertEqual((result.area_m2, result.center_id), (12, "C"))
        self.assertEqual([row.member_id for row in result.distances], ["C", "E", "N", "NE"])
        self.assertEqual([row.distance_m for row in result.distances], [0, 1000, 1000, 1000*math.sqrt(2)])
        self.assertEqual((result.datum, result.angular_unit, result.length_unit, result.area_unit),
                         ("WGS84", "degree", "m", "m2"))
        self.assertEqual(result, self.pattern(reversed(self.members)))
        self.assertEqual(result.unwrap_start, 0)

    def test_degenerate_single_coincident_equator_and_meridian(self):
        for members, expected in ((self.members[:1], ((0, 0),)),
                                  ((self.members[0], GeographicMember("same", "producer", 0, 0)), ((0, 0),)),
                                  ((self.members[0], self.members[1], GeographicMember("far", "producer", 0, 2)),
                                   ((0, 0), (0, 2))),
                                  ((self.members[0], self.members[-1], GeographicMember("far", "producer", 2, 0)),
                                   ((0, 0), (2, 0)))):
            backend = ProtocolBackend()
            result = self.pattern(members, backend)
            self.assertEqual(result.contour, expected)
            self.assertEqual(result.area_m2, 0)
            self.assertEqual(backend.area_calls, 0)

    def test_local_domain_antipodal_poles_and_hemisphere_result_guard(self):
        for latitude in (80.01, 89, 90, -90):
            self.assertCode("nonlocal_pattern", self.pattern,
                            [GeographicMember("C", "injector", latitude, 0)])
        self.assertCode("nonlocal_pattern", self.pattern,
                        [self.members[0], GeographicMember("far", "producer", 0, 2.01)])
        self.assertCode("ambiguous_unwrap", self.pattern,
                        [self.members[0], GeographicMember("opposite", "producer", 0, 180)])
        # A large/global ring is rejected before any polygon backend operation.
        backend = ProtocolBackend()
        self.assertCode("nonlocal_pattern", self.pattern,
                        [GeographicMember("C", "injector", -45, -80),
                         GeographicMember("a", "producer", -45, 80),
                         GeographicMember("b", "producer", 45, 80),
                         GeographicMember("c", "producer", 45, -80)], backend)
        self.assertEqual(backend.area_calls, 0)
        for area in (-1, math.nan, math.inf, HEMISPHERE_M2, HEMISPHERE_M2+1):
            self.assertCode("invalid_backend_result", self.pattern, backend=ProtocolBackend(area))

    def test_invalid_roles_coordinates_reference_and_backend_outputs(self):
        for value in (True, None, "0", math.nan, math.inf, 10**1000):
            self.assertCode("invalid_coordinate", GeographicMember, "a", "r", value, 0)
        for lat, lon in ((91, 0), (0, 181), (-91, 0), (0, -181)):
            self.assertCode("invalid_coordinate", GeographicMember, "a", "r", lat, lon)
        self.assertEqual(GeographicMember("a", "r", 0, 180).longitude, -180)
        self.assertCode("invalid_identity", GeographicMember, " ", "r", 0, 0)
        self.assertCode("duplicate_member", self.pattern, self.members+self.members[:1])
        self.assertCode("ambiguous_center", self.pattern, [])
        self.assertCode("ambiguous_center", self.pattern, center_role="producer")
        self.assertCode("invalid_reference", self.pattern, datum="sphere")
        self.assertCode("invalid_reference", self.pattern, angular_unit="radian")
        self.assertCode("invalid_member", self.pattern, [None])
        self.assertCode("invalid_backend", self.pattern, backend=object())
        backend = ProtocolBackend()
        backend.a = 6371000
        self.assertCode("invalid_backend", self.pattern, backend=backend)
        for result in (None, InverseGeodesic(-1, 0), InverseGeodesic(math.nan, 0), InverseGeodesic(1, math.inf), InverseGeodesic(1, 181)):
            backend = ProtocolBackend()
            backend.inverse = lambda *args: result
            self.assertCode("invalid_backend_result", self.pattern, backend=backend)
        backend = ProtocolBackend()
        def broken(*args):
            raise RuntimeError("synthetic failure")
        backend.inverse = broken
        self.assertCode("backend_failure", self.pattern, backend=backend)
        with self.assertRaises(TypeError):
            geodesic_pattern(self.members, center_role="injector", datum="WGS84", angular_unit="degree")

    def test_import_and_explicit_missing_optional_dependency_in_isolated_process(self):
        script = '''
import importlib.abc, importlib.util, sys
class Blocker(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "geographiclib" or fullname.startswith("geographiclib."):
            raise ModuleNotFoundError("optional library deliberately unavailable", name=fullname)
sys.meta_path.insert(0, Blocker())
spec = importlib.util.spec_from_file_location("isolated_geodesic", sys.argv[1])
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
assert not any(k == "geographiclib" or k.startswith("geographiclib.") for k in sys.modules)
try:
    module.GeographicLibBackend()
except module.GeodesicError as error:
    assert error.code == "optional_backend_missing"
else:
    raise AssertionError("backend construction must require the optional dependency")
'''
        subprocess.run([sys.executable, "-I", "-c", script, module.__file__], check=True,
                        capture_output=True, text=True)


@unittest.skipUnless(find_spec("geographiclib") is not None, "optional GeographicLib not installed")
class GeographicLibIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(FIXTURE.read_text())
        self.members = tuple(GeographicMember(*row) for row in self.data["members"])
        self.backend = GeographicLibBackend()

    def pattern(self, members=None):
        return geodesic_pattern(self.members if members is None else members, backend=self.backend,
                                 center_role="injector", datum="WGS84", angular_unit="degree")

    def test_real_fixture_analytic_equator_and_area_reference(self):
        result = self.pattern()
        self.assertEqual(result.contour, tuple(map(tuple, self.data["contour"])))
        self.assertAlmostEqual(result.area_m2, self.data["area_m2_reference"], delta=.01)
        east = next(row.distance_m for row in result.distances if row.member_id == "E")
        self.assertAlmostEqual(east, WGS84_A*math.pi/180, delta=1e-8)
        self.assertAlmostEqual(east, self.data["equator_distance_m"], delta=1e-8)
        self.assertEqual(result, self.pattern(reversed(self.members)))
        self.assertTrue(result.backend_name.startswith("GeographicLib "))
        from geographiclib.geodesic import Geodesic
        self.assertAlmostEqual(HEMISPHERE_M2, Geodesic.WGS84.Polygon().area0/2, delta=1)

    def test_antimeridian_unwrap_and_longitude_translation(self):
        shifted = tuple(replace(row, longitude=(row.longitude+179.5 if row.longitude == 0 else -179.5))
                        for row in self.members)
        result = self.pattern(shifted)
        self.assertEqual(result.unwrap_start, 179.5)
        self.assertEqual(result.contour, ((0, 179.5), (0, 180.5), (1, 180.5), (1, 179.5), (0, 179.5)))
        self.assertAlmostEqual(result.area_m2, self.pattern().area_m2, delta=.01)
        for a, b in zip(result.distances, self.pattern().distances):
            self.assertAlmostEqual(a.distance_m, b.distance_m, delta=1e-8)
        self.assertEqual(result, self.pattern(reversed(shifted)))
        tiny = self.pattern([GeographicMember("C", "injector", 0, 179.9999),
                             GeographicMember("near", "producer", 0, -179.9999)])
        self.assertAlmostEqual(tiny.distances[1].distance_m, WGS84_A*math.radians(.0002), delta=1e-7)
        coincident = self.pattern([GeographicMember("C", "injector", 0, 180),
                                   GeographicMember("same", "producer", 0, -180)])
        self.assertEqual(len(coincident.contour), 1)
        self.assertEqual(coincident.area_m2, 0)
        self.assertTrue(all(row.distance_m == 0 for row in coincident.distances))

    def test_geodesic_collinearity_is_not_latitude_chart_collinearity(self):
        latitude_line = [GeographicMember("C", "injector", 1, 0),
                         GeographicMember("mid", "producer", 1, 1),
                         GeographicMember("end", "producer", 1, 2)]
        result = self.pattern(latitude_line)
        self.assertEqual(len(result.contour), 4)
        self.assertGreater(result.area_m2, 0)
        for points in ((GeographicMember("C", "injector", 0, 0), GeographicMember("mid", "r", 0, 1),
                        GeographicMember("end", "r", 0, 2)),
                       (GeographicMember("C", "injector", 0, 0), GeographicMember("mid", "r", 1, 0),
                        GeographicMember("end", "r", 2, 0))):
            self.assertEqual(self.pattern(points).area_m2, 0)
            self.assertEqual(len(self.pattern(points).contour), 2)

    def test_backend_nearly_opposite_documented_reference_but_pattern_rejects_global_domain(self):
        # Public GeographicLib official inverse example, not a local-pattern fixture.
        inverse = self.backend.inverse(-41.32, 174.81, 40.96, -5.50)
        self.assertAlmostEqual(inverse.distance_m, 19959679.26735382, delta=1e-8)
        with self.assertRaises(GeodesicError) as error:
            self.pattern([GeographicMember("C", "injector", -41.32, 174.81),
                          GeographicMember("other", "r", 40.96, -5.50)])
        self.assertEqual(error.exception.code, "nonlocal_pattern")

    def test_area_against_independent_surface_integral_on_backend_geodesic_edges(self):
        from geographiclib.geodesic import Geodesic
        earth = Geodesic.WGS84
        a, f = WGS84_A, WGS84_F
        e2, e = f*(2-f), math.sqrt(f*(2-f))
        # Antiderivative of the exact WGS84 surface-area density with respect to latitude.
        def primitive(latitude):
            u = math.sin(math.radians(latitude))
            return a*a*(1-e2)/2*(u/(1-e2*u*u)+math.atanh(e*u)/e)
        contour = self.pattern().contour
        expected = self.pattern().area_m2
        errors = []
        for count in (256, 512, 1024):
            terms = []
            for first, last in zip(contour, contour[1:]):
                line = earth.InverseLine(*first, *last)
                samples = [line.Position(line.s13*i/count) for i in range(count+1)]
                for left, right in zip(samples, samples[1:]):
                    terms.append((primitive(left["lat2"])+primitive(right["lat2"]))/2 *
                                 math.radians(right["lon2"]-left["lon2"]))
            integral = -math.fsum(terms)
            errors.append(abs(integral-expected))
        self.assertTrue(all(b < a for a, b in zip(errors, errors[1:])))
        self.assertLess(errors[-1], 1)
