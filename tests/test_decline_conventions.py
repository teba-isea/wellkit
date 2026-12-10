import json
import math
from pathlib import Path
import unittest

from petro_methods._kernels.decline.conventions import (
    DeclineConventionError, effective_to_nominal, nominal_to_effective,
)


class DeclineConventionTests(unittest.TestCase):
    def close(self, actual, expected, rel_tol=1e-12):
        self.assertTrue(math.isclose(actual, expected, rel_tol=rel_tol, abs_tol=0),
                        (actual, expected))

    def test_interoperable_fixture(self):
        path = Path(__file__).resolve().parents[1] / "specs/cases/decline-conventions.json"
        data = json.loads(path.read_text())
        ids = [c["id"] for c in data["cases"] + data["rejections"]]
        self.assertEqual(len(ids), len(set(ids)))
        for c in data["cases"]:
            options = {k: c[k] for k in ("interval", "b", "convention", "effective_unit")}
            with self.subTest(id=c["id"]):
                self.close(nominal_to_effective(c["nominal"], **options), c["effective"])
                self.close(effective_to_nominal(c["effective"], **options), c["nominal"])
        operations = {"nominal_to_effective": nominal_to_effective,
                      "effective_to_nominal": effective_to_nominal}
        for c in data["rejections"]:
            with self.subTest(id=c["id"]), self.assertRaises(DeclineConventionError) as err:
                operations[c["operation"]](**c["input"])
            self.assertEqual(err.exception.code, c["error_code"])

    def test_round_trips(self):
        for b in (0, 1e-320, 1e-12, 0.25, 0.5, 1):
            for convention in ("secant", "tangent"):
                for unit in ("fraction", "percent"):
                    for interval in (1/365, 1, 30, 365):
                        for exposure in (1e-20, 1e-8, 0.1, 1, 5):
                            options = dict(interval=interval, b=b, convention=convention,
                                           effective_unit=unit)
                            nominal = exposure / interval
                            with self.subTest(options=options, exposure=exposure):
                                effective = nominal_to_effective(nominal, **options)
                                self.close(effective_to_nominal(effective, **options), nominal)

    def test_effective_round_trips(self):
        for b in (0, 0.5, 1):
            for effective in (1e-300, 0.25, 0.9, math.nextafter(1, 0)):
                options = dict(interval=3, b=b)
                nominal = effective_to_nominal(effective, **options)
                self.close(nominal_to_effective(nominal, **options), effective)

    def test_analytic_rate_ratios_and_tangent(self):
        # q/q0 = (1 + b*D*t)^(-1/b), evaluated independently at ordinary rates.
        for b in (0.25, 0.5, 1):
            expected = 1 - (1 + b * 0.2 * 3) ** (-1/b)
            self.close(nominal_to_effective(0.2, interval=3, b=b), expected)
            tangent = nominal_to_effective(0.2, interval=3, b=b, convention="tangent")
            self.close(tangent, 1 - math.exp(-0.6))
            self.assertGreater(tangent, expected)
        self.close(nominal_to_effective(2, interval=3, b=1), 6/7)
        self.close(effective_to_nominal(0.75, interval=4, b=0.5), 0.5)

    def test_continuous_limits(self):
        for b in (0, 1e-320, 1e-12):
            self.close(nominal_to_effective(0.2, interval=3, b=b), -math.expm1(-0.6))
            self.close(effective_to_nominal(0.3, interval=3, b=b), -math.log1p(-0.3)/3)
        self.close(nominal_to_effective(0.2, interval=3, b=1-1e-12), 0.6/1.6)
        for b in (0, 0.5, 1):
            self.close(nominal_to_effective(1e-20, interval=1, b=b), 1e-20)
            self.close(effective_to_nominal(1e-20, interval=1, b=b), 1e-20)
            self.assertEqual(nominal_to_effective(0, interval=1, b=b), 0)
            self.assertEqual(effective_to_nominal(0, interval=1, b=b), 0)

    def test_interval_rescaling_and_percent(self):
        for b in (0, 0.5, 1):
            yearly = nominal_to_effective(0.36, interval=1, b=b)
            monthly = nominal_to_effective(0.03, interval=12, b=b)
            self.close(monthly, yearly)
            self.close(nominal_to_effective(0.36, interval=1, b=b,
                                           effective_unit="percent"), 100*yearly)
            self.close(effective_to_nominal(100*yearly, interval=12, b=b,
                                           effective_unit="percent"), 0.03)
            # A new window starts with a different instantaneous nominal rate.
            later = 0.36 / (1 + b*0.36)
            e2 = nominal_to_effective(later, interval=1, b=b)
            e_total = nominal_to_effective(0.36, interval=2, b=b)
            self.close(1 - (1-yearly)*(1-e2), e_total)

    def test_invalid_numeric_inputs(self):
        for function in (nominal_to_effective, effective_to_nominal):
            for field in ("rate", "interval", "b"):
                for value in (True, None, "0.1", [], float("nan"),
                              float("inf"), -float("inf"), 10**1000):
                    args = dict(interval=1, b=0)
                    rate = value if field == "rate" else 0.1
                    if field != "rate":
                        args[field] = value
                    with self.subTest(function=function, field=field, value=str(value)[:30]):
                        with self.assertRaises(DeclineConventionError) as err:
                            function(rate, **args)
                        self.assertEqual(err.exception.code, "invalid_number")
            for interval in (0, -1):
                with self.assertRaisesRegex(DeclineConventionError, "invalid_interval"):
                    function(0, interval=interval)
            for b in (-0.1, 1.1):
                with self.assertRaisesRegex(DeclineConventionError, "invalid_b"):
                    function(0.1, interval=1, b=b)
            with self.assertRaises(TypeError):
                function(0.1)
        for unit, values in (("fraction", (-0.1, 1, 2)), ("percent", (-1, 100, 101))):
            for value in values:
                with self.assertRaisesRegex(DeclineConventionError, "invalid_effective"):
                    effective_to_nominal(value, interval=1, effective_unit=unit)

    def test_unrepresentable_results(self):
        for nominal, interval in ((1e308, 1e308), (1e-300, 1e-300), (1000, 1)):
            with self.assertRaisesRegex(DeclineConventionError, "numeric_range"):
                nominal_to_effective(nominal, interval=interval)
        for effective, interval, unit in ((0.5, 1e-320, "fraction"),
                                          (5e-324, 1e308, "fraction"),
                                          (5e-324, 1, "percent")):
            with self.assertRaisesRegex(DeclineConventionError, "numeric_range"):
                effective_to_nominal(effective, interval=interval, effective_unit=unit)


if __name__ == "__main__":
    unittest.main()
