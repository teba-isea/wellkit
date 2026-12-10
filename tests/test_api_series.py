from dataclasses import asdict
import json
import unittest
from contextlib import contextmanager
from datetime import date
from fractions import Fraction
from pathlib import Path

from petro_methods import PetroMethodsError, series

CASES = Path(__file__).resolve().parents[1] / "specs/cases"


def load(name):
    return json.loads((CASES / f"series-{name}.json").read_text())


def day(text):
    return date.fromisoformat(text)


def dated(rows):
    return [(day(at), value) for at, value in rows]


class Case(unittest.TestCase):
    @contextmanager
    def rejects(self, code):
        with self.assertRaises(PetroMethodsError) as caught:
            yield
        self.assertEqual(caught.exception.code, code)


class CalendarTests(Case):
    def setUp(self):
        self.case = load("calendar")

    def test_group_observations_keeps_empty_periods(self):
        case = self.case["group"]
        periods = [series.Period(start=day(a), stop=day(b)) for a, b in case["periods"]]
        groups = series.group_observations(dated(case["observations"]), periods=periods)
        self.assertEqual([[[at.isoformat(), v] for at, v in g.observations] for g in groups],
                         case["expected"])
        with self.rejects("observation_outside_periods"):
            series.group_observations([(date(2024, 5, 1), 1)], periods=periods)

    def test_shift_date(self):
        for case in self.case["shifts"]:
            with self.subTest(case["id"]):
                call = lambda: series.shift_date(day(case["at"]), months=case["months"],
                                                 days=case["days"], month_end=case["policy"])
                if "error" in case:
                    with self.rejects(case["error"]):
                        call()
                else:
                    self.assertEqual(call(), day(case["expected"]))

    def test_difference_dates_reconstructs_stop(self):
        diff = series.difference_dates(date(2024, 1, 31), date(2024, 3, 15), month_end="clip")
        self.assertEqual((diff.months, diff.days), (1, 15))
        self.assertEqual(series.shift_date(date(2024, 1, 31), months=diff.months,
                                           days=diff.days, month_end="clip"),
                         date(2024, 3, 15))
        with self.rejects("invalid_month_end_policy"):
            series.difference_dates(date(2024, 1, 31), date(2024, 3, 15), month_end="nearest")

    def test_elapsed_time(self):
        for case in self.case["elapsed"]:
            with self.subTest(case["id"]):
                result = series.elapsed_time(day(case["start"]), day(case["stop"]))
                self.assertEqual((result.days, result.months), (case["days"], case["months"]))

    def test_average_daily_rate(self):
        for case in self.case["rates"]:
            with self.subTest(case["id"]):
                result = series.average_daily_rate(
                    case["volume"], period=series.Period(start=day(case["start"]),
                                                         stop=day(case["stop"])),
                    volume_unit=case["unit"])
                self.assertEqual(result.calendar_days, case["days"])
                self.assertAlmostEqual(result.average_rate, case["rate"], places=12)
                self.assertEqual(result.rate_unit, case["unit"] + "/day")
        with self.rejects("invalid_volume"):
            series.average_daily_rate(-1, period=series.Period(start=date(2024, 1, 1),
                                                               stop=date(2024, 2, 1)),
                                      volume_unit="bbl")

    def test_period_must_have_positive_length(self):
        with self.rejects("invalid_period"):
            series.Period(start=date(2024, 2, 1), stop=date(2024, 2, 1))


class ScalingTests(Case):
    def test_cases(self):
        for case in load("scaling")["cases"]:
            with self.subTest(case["id"]):
                if "source_unit" in case:
                    conversion = series.UnitConversion(source_unit=case["source_unit"],
                                                       target_unit=case["target_unit"],
                                                       factor=case["factor"])
                    result = series.convert_series(case["values"],
                                                   source_unit=case["source_unit"],
                                                   conversion=conversion)
                    unit = case["target_unit"]
                else:
                    result = series.scale_series(case["values"], factor=case["factor"],
                                                 unit=case["unit"])
                    unit = case["unit"]
                self.assertEqual(result.values, tuple(case["expected"]))
                self.assertEqual(result.unit, unit)

    def test_label_mismatch_is_rejected(self):
        conversion = series.UnitConversion(source_unit="L", target_unit="m3", factor=0.001)
        with self.rejects("source_unit_mismatch"):
            series.convert_series([1], source_unit="bbl", conversion=conversion)


class ReductionTests(Case):
    def setUp(self):
        self.case = load("reductions")

    def test_moving_reduce(self):
        windows = [tuple(w) for w in self.case["windows"]]
        for name, reduction in (("sum", series.Sum()), ("mean", series.Mean())):
            with self.subTest(name):
                result = series.moving_reduce(self.case["values"], reduction, windows=windows,
                                              min_points=1, null_policy="omit")
                self.assertEqual(result, tuple(self.case["moving"][name]))
        result = series.moving_reduce(self.case["values"], series.Sum(), windows=windows,
                                      min_points=1, null_policy="propagate")
        self.assertEqual(result, tuple(self.case["propagating_sum"]))

    def test_cumulative_reduce_with_reset(self):
        for name, reduction in (("sum", series.Sum()), ("mean", series.Mean())):
            with self.subTest(name):
                result = series.cumulative_reduce(self.case["values"], reduction,
                                                  reset_before=self.case["reset_before"],
                                                  min_points=1, null_policy="omit")
                self.assertEqual(result, tuple(self.case[f"cumulative_{name}"]))

    def test_reduce_periods(self):
        periods = [series.Period(start=day(a), stop=day(b)) for a, b in self.case["periods"]]
        reductions = {"sum": series.Sum(), "mean": series.Mean(), "min": series.Min(),
                      "max": series.Max(), "first": series.First(), "last": series.Last()}
        for name, expected in self.case["period_results"].items():
            with self.subTest(name):
                rows = series.reduce_periods(dated(self.case["observations"]), reductions[name],
                                             periods=periods, min_points=1, null_policy="omit")
                self.assertEqual([r.value for r in rows], expected)
                self.assertEqual([r.count for r in rows], [2, 0, 2])

    def test_dispersion(self):
        for case in self.case["dispersion"]:
            reduction = {
                "variance": lambda: series.Variance(normalization=case["normalization"]),
                "stddev": lambda: series.StandardDeviation(normalization=case["normalization"]),
                "absolute_deviation": lambda: series.AbsoluteDeviation(center=case["center"]),
            }[case["operation"]]()
            with self.subTest(reduction=reduction, values=case["values"]):
                self.assertEqual(series.reduce_values(case["values"], reduction, min_points=1,
                                                      null_policy="omit"), case["expected"])

    def test_insufficient_points_return_none(self):
        self.assertIsNone(series.reduce_values([1, None], series.Mean(), min_points=2,
                                               null_policy="omit"))

    def test_rejections(self):
        with self.rejects("invalid_moving_operation"):
            series.moving_reduce([1, 2], series.Max(), windows=[(0, 2)], min_points=1,
                                 null_policy="omit")
        with self.rejects("invalid_operation"):
            series.reduce_values([1, 2], "sum", min_points=1, null_policy="omit")
        with self.rejects("dispersion_convention_required"):
            series.reduce_values([1, 2], series.Variance(normalization="unbiased"),
                                 min_points=1, null_policy="omit")


class ComparisonTests(Case):
    def setUp(self):
        self.case = load("comparison")

    def test_pearson(self):
        for case in self.case["pearson"]:
            with self.subTest(case=case["status"]):
                result = series.pearson(case["left"], case["right"], min_pairs=2)
                self.assertEqual(list(result.keys), case["keys"])
                self.assertEqual(result.coefficient, case["coefficient"])
                self.assertEqual(result.status, case["status"])
        with self.rejects("duplicate_key"):
            series.pearson([("a", 1), ("a", 2)], [("a", 1)], min_pairs=2)

    def test_combine_columns(self):
        rows, columns = self.case["rows"], self.case["columns"]
        for name, reduction, policy in (("sum", series.Sum(), "omit"),
                                        ("mean", series.Mean(), "omit"),
                                        ("propagate_sum", series.Sum(), "propagate")):
            with self.subTest(name):
                self.assertEqual(series.combine_columns(rows, reduction, columns=columns,
                                                        min_points=1, null_policy=policy),
                                 tuple(self.case[name]))
        with self.rejects("missing_column"):
            series.combine_columns([{"oil": 1}], series.Sum(), columns=columns, min_points=1,
                                   null_policy="omit")

    def test_select_positions_and_dates(self):
        observations = dated(self.case["observations"])
        selected = series.select_positions(observations, positions=self.case["positions"],
                                           missing="null")
        self.assertEqual([None if r is None else [r[0].isoformat(), r[1]] for r in selected],
                         self.case["selected_positions"])
        selected = series.select_dates(observations,
                                       dates=[day(d) for d in self.case["dates"]],
                                       duplicates="all", missing="empty")
        self.assertEqual([[[at.isoformat(), v] for at, v in group] for group in selected],
                         self.case["selected_dates"])
        with self.rejects("position_absent"):
            series.select_positions(observations, positions=[8], missing="raise")

    def test_observation_change(self):
        for case in self.case["changes"]:
            with self.subTest(base=case["base"], current=case["current"]):
                result = series.observation_change(base=case["base"], current=case["current"])
                self.assertEqual((result.absolute, result.percentage, result.status),
                                 (case["absolute"], case["percentage"], case["status"]))
        with self.rejects("invalid_value"):
            series.observation_change(base=float("nan"), current=1)


class InterpolationTests(Case):
    METHODS = {"linear": series.Linear(), "previous": series.Hold(side="previous"),
               "next": series.Hold(side="next")}

    def setUp(self):
        self.case = load("interpolation")

    def test_interpolate(self):
        for name, method in self.METHODS.items():
            with self.subTest(name):
                values = series.interpolate(self.case["points"], method,
                                            queries=self.case["queries"], outside="null",
                                            missing="raise")
                self.assertEqual(values, tuple(self.case["evaluations"][name]))
                values = series.interpolate(self.case["missing_points"], method,
                                            queries=self.case["missing_queries"],
                                            outside="raise", missing="null")
                self.assertEqual(values, tuple(self.case["missing_evaluations"][name]))

    def test_integrate(self):
        for case in self.case["areas"]:
            with self.subTest(case=case):
                result = series.integrate(self.case["points"], self.METHODS[case["method"]],
                                          start=case["start"], stop=case["stop"],
                                          missing="raise")
                self.assertEqual((result.area, result.complete), (case["area"], True))
        for case in self.case["partial_areas"]:
            with self.subTest(partial=case["method"]):
                result = series.integrate(self.case["missing_points"],
                                          self.METHODS[case["method"]], start=0, stop=4,
                                          missing="omit")
                self.assertEqual((result.area, result.complete), (case["area"], False))
                self.assertEqual(result.supported_segments, tuple(case["supported"]))
                self.assertEqual(result.missing_segments, tuple(case["missing"]))

    def test_rejections(self):
        with self.rejects("query_outside_domain"):
            series.interpolate(self.case["points"], series.Linear(), queries=[6],
                               outside="raise", missing="raise")
        with self.rejects("invalid_method"):
            series.interpolate(self.case["points"], "linear", queries=[1], outside="null",
                               missing="null")
        with self.rejects("invalid_method"):
            series.integrate(self.case["points"], series.Hold(side="left"), start=0, stop=1,
                             missing="raise")


    def test_hold_cannot_select_linear_interpolation(self):
        method = series.Hold(side="linear")
        with self.rejects("invalid_method"):
            series.interpolate([(0, 0), (2, 4)], method, queries=[1], outside="raise",
                               missing="raise")
        with self.rejects("invalid_method"):
            series.integrate([(0, 0), (2, 4)], method, start=0, stop=2, missing="raise")


class FitTests(Case):
    def setUp(self):
        self.case = load("polynomial-fit")

    def test_fits(self):
        for case in self.case["fits"]:
            with self.subTest(case["id"]):
                fit = series.fit_polynomial(case["points"], degree=case["degree"],
                                            missing="raise")
                self.assertEqual((fit.center, fit.scale), (float(Fraction(case["center"])),
                                                           float(Fraction(case["scale"]))))
                self.assertEqual(fit.coefficients, tuple(float(Fraction(c)) for c in case["coefficients"]))
                self.assertEqual(fit.residual_sum_squares, float(Fraction(case["sse"])))
                json.dumps(asdict(fit))
                self.assertEqual(fit.predict(case["queries"]), tuple(case["predictions"]))

    def test_invalid_first_arguments_raise_petro_methods_error(self):
        month = date(2024, 1, 1)
        periods = (series.Period(month, date(2024, 2, 1)),)
        wrong_record = series.Sum()
        reducer = (series.Sum(),)
        options = dict(min_points=1, null_policy="omit")
        calls = (
            (series.group_observations, (), dict(periods=periods)),
            (series.scale_series, (), dict(factor=2, unit="m")),
            (series.convert_series, (), dict(source_unit="m", conversion=series.UnitConversion("m", "cm", 100))),
            (series.reduce_values, reducer, options),
            (series.moving_reduce, reducer, dict(windows=((0, 1),), **options)),
            (series.reduce_periods, reducer, dict(periods=periods, **options)),
            (series.cumulative_reduce, reducer, dict(reset_before=(), **options)),
            (series.pearson, ([("C", 1)],), dict(min_pairs=2)),
            (series.combine_columns, reducer, dict(columns=("C",), **options)),
            (series.select_positions, (), dict(positions=(0,), missing="raise")),
            (series.select_dates, (), dict(dates=(month,), duplicates="raise", missing="raise")),
            (series.interpolate, (series.Linear(),), dict(queries=(0,), outside="raise", missing="raise")),
            (series.integrate, (series.Linear(),), dict(start=0, stop=1, missing="raise")),
            (series.fit_polynomial, (), dict(degree=1, missing="raise")),
            (series.r_squared, (), dict(missing="raise", min_pairs=2)),
            (series.discount_flows, (), dict(effective_rate=0.1, period_unit="month", value_unit="USD")),
        )
        for operation, args, kwargs in calls:
            for value in (None, wrong_record, 17, [wrong_record]):
                with self.subTest(operation=operation.__name__, value=value):
                    with self.assertRaises(PetroMethodsError):
                        operation(value, *args, **kwargs)

    def test_prediction_retains_a_center_between_adjacent_floats(self):
        x = 1 + 2**-52
        fit = series.fit_polynomial([(1, 0), (x, 1)], degree=1, missing="raise")
        self.assertEqual(fit.predict([1, x]), (0.0, 1.0))
        restored = series.PolynomialFit(**json.loads(json.dumps(asdict(fit))))
        self.assertEqual(restored.predict([1, x]), (0.0, 1.0))

    def test_selection_and_omission(self):
        case = self.case["conditional"]
        fit = series.fit_polynomial(case["points"], degree=case["degree"], missing="omit",
                                    selected=case["selected"])
        self.assertEqual((fit.count, fit.excluded, fit.omitted),
                         (case["count"], case["excluded"], case["omitted"]))
        self.assertEqual(fit.coefficients, tuple(float(Fraction(c)) for c in case["coefficients"]))

    def test_rejections(self):
        with self.rejects("unsupported_degree"):
            series.fit_polynomial([(0, 1), (1, 2), (2, 3), (3, 4)], degree=3, missing="raise")
        with self.rejects("rank_deficient"):
            series.fit_polynomial([(1, 1), (1, 2)], degree=1, missing="raise")

    def test_r_squared(self):
        for case in load("numerics")["r2_cases"]:
            with self.subTest(case["id"]):
                result = series.r_squared(case["pairs"], missing="omit", min_pairs=2)
                self.assertEqual((result.count, result.omitted, result.score, result.status),
                                 (case["count"], case["omitted"], case["score"], case["status"]))
        with self.rejects("incomplete_pair"):
            series.r_squared([(1, None)], missing="raise", min_pairs=2)


class DiscountTests(Case):
    def test_cases(self):
        case_file = load("discount")
        for case in case_file["cases"]:
            with self.subTest(case["id"]):
                result = series.discount_flows(
                    [series.CashFlow(time=t, amount=a) for t, a in case["flows"]],
                    effective_rate=case["effective_rate"], period_unit=case["period"],
                    value_unit=case_file["value_unit"])
                for flow, expected in zip(result.flows, case["expected"]):
                    if expected is None:
                        self.assertIsNone(flow.present_value)
                    else:
                        self.assertAlmostEqual(flow.present_value, expected, places=12)
                self.assertEqual(result.period_unit, case["period"])

    def test_rate_at_or_below_minus_one_is_rejected(self):
        with self.rejects("invalid_rate"):
            series.discount_flows([series.CashFlow(time=1, amount=1)], effective_rate=-1,
                                  period_unit="year", value_unit="USD")


if __name__ == "__main__":
    unittest.main()
