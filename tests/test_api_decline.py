"""Public decline API: every operation through `from wellkit import decline`."""
from dataclasses import asdict
from datetime import date, datetime
import json
import math
from pathlib import Path
import unittest

from wellkit import WellkitError, decline

CASES = Path(__file__).resolve().parents[1] / "specs/cases"


def load(name):
    return json.loads((CASES / f"{name}.json").read_text())


def history(case):
    return [decline.MonthlyVolume(month=date.fromisoformat(o["month"]), volume_bbl=o["volume_bbl"])
            for o in case["observations"]]


class MonthlyFitTests(unittest.TestCase):
    def test_exponential_matches_the_example_forecast(self):
        volumes = [(date(2024, 2, 1), 2677.6419958899164), (date(2024, 4, 1), 653.2356053642561),
                   (date(2024, 5, 1), 326.08803467783173)]
        fit = decline.fit_monthly([decline.MonthlyVolume(month=m, volume_bbl=v) for m, v in volumes],
                                  decline.Exponential())
        self.assertIsInstance(fit, decline.MonthlyFit)
        self.assertEqual(fit.model, decline.Arps(date(2024, 2, 1), fit.model.q0_bbl_day,
                                                 fit.model.decline_per_day, 0.0))
        self.assertAlmostEqual(fit.model.q0_bbl_day, 128, delta=1e-9)
        self.assertEqual(fit.identification, "interior_bounded_profile")
        june = decline.forecast(fit.model, as_of=date(2024, 5, 31), months=1)[1]
        self.assertEqual(f"{june.month_end},{june.volume_bbl:.12f},{june.cumulative_bbl:.12f},"
                         f"{june.rate_bbl_day:.12f}",
                         "2024-06-30,152.008832372833,152.008832372833,3.465595916833")
        self.assertEqual(asdict(fit)["model"]["b"], 0.0)

    def test_hyperbolic_recovers_fixture_parameters(self):
        for case in load("arps-general-fit")["cases"]:
            with self.subTest(case=case["name"]):
                fit = decline.fit_monthly(history(case), decline.Hyperbolic(b=case["b"]))
                self.assertEqual(fit.model.b, case["b"])
                self.assertTrue(math.isclose(fit.model.q0_bbl_day, case["q0_bbl_day"], rel_tol=2e-12))
                self.assertTrue(math.isclose(fit.model.decline_per_day, case["decline_per_day"],
                                             rel_tol=2e-12))

    def test_free_b_recovers_fixture_parameters(self):
        case = load("arps-free-b")["cases"][0]
        fit = decline.fit_monthly(history(case), decline.FreeB(
            b_bounds=tuple(case["b_bounds"]),
            decline_bounds_per_day=tuple(case["decline_bounds_per_day"])))
        self.assertIsInstance(fit, decline.FreeBMonthlyFit)
        for name in ("q0_bbl_day", "decline_per_day", "b"):
            self.assertTrue(math.isclose(getattr(fit.model, name), case[name], rel_tol=2e-10))

    def test_window_selects_months_and_sets_the_anchor(self):
        case = load("arps-general-fit")["cases"][0]
        months = [o.month for o in history(case)]
        fit = decline.fit_monthly(history(case), decline.Hyperbolic(b=case["b"]), start=months[1])
        self.assertEqual(fit.model.anchor, months[1])

    def test_rejections(self):
        three = [decline.MonthlyVolume(month=date(2024, m, 1), volume_bbl=100.0 / m) for m in (1, 2, 3)]
        for spec in (decline.Exponential(), decline.Hyperbolic(b=0.5)):
            with self.assertRaises(WellkitError):
                decline.fit_monthly(three[:2], spec)
        with self.assertRaises(WellkitError):
            decline.fit_monthly(three, decline.Hyperbolic(b=0.0))
        with self.assertRaises(WellkitError):
            decline.fit_monthly(three, decline.FreeB(b_bounds=(0.1, 0.9),
                                                     decline_bounds_per_day=(0, 1)))
        with self.assertRaises(WellkitError):
            decline.fit_monthly(three, "exponential")
        partial = [*three, decline.MonthlyVolume(month=date(2024, 4, 1), volume_bbl=1, complete=False)]
        with self.assertRaises(WellkitError):
            decline.fit_monthly(partial, decline.Exponential())


class RateTimeTests(unittest.TestCase):
    origin = date(2024, 1, 1)

    def points(self, pairs):
        return [decline.RatePoint(at=date.fromordinal(self.origin.toordinal() + t), rate_bbl_day=q)
                for t, q in pairs]

    def test_fixed_b_matches_the_spec_example(self):
        fit = decline.fit_rate_time(self.points([(0, 12), (1, 6), (3, 2.4)]), decline.RateTimeFixedB(
            b=1, reference_rate_bbl_day=12, rate_bounds_bbl_day=(1, 30),
            decline_bounds_per_day=(0, 3)), origin=self.origin)
        self.assertEqual(fit.status, "solved")
        self.assertAlmostEqual(fit.model.q0_bbl_day, 14, delta=1e-12)
        self.assertAlmostEqual(fit.model.decline_per_day, 19 / 12, delta=1e-12)
        self.assertEqual((fit.model.anchor, fit.model.b), (self.origin, 1.0))
        self.assertIsInstance(fit.loss, float)
        json.dumps(asdict(fit), default=str)

    def test_free_b_matches_refinement_oracles(self):
        for case in load("decline-rate-time-refinement")["cases"]:
            with self.subTest(case=case["id"]):
                fit = decline.fit_rate_time(self.points(case["pairs"]), decline.RateTimeFreeB(
                    reference_rate_bbl_day=12, rate_bounds_bbl_day=tuple(case["rate_bounds"]),
                    decline_bounds_per_day=tuple(case["decline_bounds"]),
                    b_bounds=tuple(case["b_bounds"])), origin=self.origin)
                oracle = case["oracle"]
                self.assertAlmostEqual(fit.loss, oracle["loss"], delta=2e-10)
                if not case["id"].startswith("off_grid"):  # the oracle sits on a bound
                    self.assertEqual((fit.status, fit.model), ("bound_limited", None))
                    continue
                self.assertEqual(fit.status, "converged")
                self.assertAlmostEqual(fit.model.q0_bbl_day, oracle["initial_rate"], delta=3e-4)
                self.assertAlmostEqual(fit.model.decline_per_day, oracle["decline"], delta=3e-5)
                self.assertAlmostEqual(fit.model.b, oracle["b"], delta=3e-4)

    def test_free_b_budget_is_reported_not_raised(self):
        case = load("decline-rate-time-refinement")["cases"][0]
        fit = decline.fit_rate_time(self.points(case["pairs"]), decline.RateTimeFreeB(
            reference_rate_bbl_day=12, rate_bounds_bbl_day=(1, 20), decline_bounds_per_day=(0, .5),
            b_bounds=(0, 1), controls=decline.RefinementControls(max_evaluations=3)),
            origin=self.origin)
        self.assertEqual((fit.status, fit.model, fit.loss), ("evaluation_limit", None, None))

    def test_rejections(self):
        spec = decline.RateTimeFixedB(b=0, reference_rate_bbl_day=12, rate_bounds_bbl_day=(1, 30),
                                      decline_bounds_per_day=(0, 3))
        for points in (self.points([(0, 12)]), [(self.origin, 12), (self.origin, 6)],
                       [decline.RatePoint(at=datetime(2024, 1, 2), rate_bbl_day=6)]):
            with self.assertRaises(WellkitError):
                decline.fit_rate_time(points, spec, origin=self.origin)
        with self.assertRaises(WellkitError):
            decline.fit_rate_time(self.points([(0, 12), (1, 6)]), spec, origin=date(2024, 1, 2))


class LateTests(unittest.TestCase):
    def test_fixed_b_recovers_fixture_scales(self):
        for case in load("fetkovich-late")["cases"]:
            with self.subTest(case=case["id"]):
                rows = [decline.RatePoint(at=date.fromisoformat(t), rate_bbl_day=q)
                        for t, q in case["observations"]]
                fit = decline.fit_late(rows, decline.RateTimeFixedB(
                    b=case["b"], reference_rate_bbl_day=128, rate_bounds_bbl_day=(1, 1000),
                    decline_bounds_per_day=(0, .1)),
                    origin=date.fromisoformat(case["origin"]),
                    bdf_since=date.fromisoformat(case["bdf_since"]),
                    bdf_until=rows[-1].at, basis=case["basis"])
                self.assertEqual((fit.status, fit.identification), ("solved", "b_fixed"))
                self.assertAlmostEqual(fit.model.rate_scale_bbl_day / case["rate_scale_bbl_day"], 1,
                                       delta=2e-12)
                self.assertAlmostEqual(fit.model.decline_scale_per_day / case["decline_scale_per_day"],
                                       1, delta=2e-12)
                start, stop = map(date.fromisoformat, (case["volume_start"], case["volume_stop"]))
                self.assertAlmostEqual(fit.model.volume(start, stop) / case["expected_volume_bbl"], 1,
                                       delta=1e-14)

    def test_free_b_recovers_fixture_scales(self):
        data = load("fetkovich-late-free-b")
        case = data["cases"][2]
        fit = decline.fit_late(
            [decline.RatePoint(at=date.fromisoformat(t), rate_bbl_day=q) for t, q in case["observations"]],
            decline.LateFreeB(reference_rate_bbl_day=data["reference_rate_bbl_day"],
                              rate_bounds_bbl_day=tuple(data["rate_bounds_bbl_day"]),
                              decline_bounds_per_day=tuple(data["decline_bounds_per_day"]),
                              b_bounds=tuple(data["b_bounds"])),
            origin=date.fromisoformat(data["origin"]), bdf_since=date.fromisoformat(data["bdf_since"]),
            bdf_until=date.fromisoformat(data["bdf_until"]), basis="empirical_arps_bdf")
        expected = case["expected"]
        self.assertEqual((fit.status, fit.identification), ("converged", "not_flagged"))
        self.assertAlmostEqual(fit.model.rate_scale_bbl_day, expected["q_i"], delta=.003)
        self.assertAlmostEqual(fit.model.decline_scale_per_day, expected["D_i"], delta=2e-7)
        self.assertAlmostEqual(fit.model.b, expected["b"], delta=3e-5)
        self.assertGreater(fit.b_sensitivity_rms, data["b_sensitivity_floor"])

    def test_match_point_scales_the_curve(self):
        origin, at = date(2024, 2, 1), date(2024, 3, 2)
        model = decline.late_from_match(origin=origin, bdf_since=origin, at=at, rate_bbl_day=50,
                                        t_dd=0.6, q_dd=math.exp(-0.6), b=0,
                                        basis="single_phase_constant_pwf")
        self.assertAlmostEqual(model.rate(at), 50, delta=1e-12)
        self.assertAlmostEqual(model.decline_scale_per_day, 0.6 / 30, delta=1e-15)

    def test_rejections(self):
        origin = date(2024, 2, 1)
        rows = [decline.RatePoint(at=date(2024, 2, d), rate_bbl_day=100 - d) for d in (5, 10, 15)]
        spec = decline.RateTimeFixedB(b=0.5, reference_rate_bbl_day=100, rate_bounds_bbl_day=(1, 1000),
                                      decline_bounds_per_day=(0, .1))
        for until, basis in ((date(2024, 2, 10), "empirical_arps_bdf"),
                             (date(2024, 3, 1), "single_phase_constant_pwf")):
            with self.assertRaises(WellkitError):
                decline.fit_late(rows, spec, origin=origin, bdf_since=origin, bdf_until=until,
                                 basis=basis)
        with self.assertRaises(WellkitError) as caught:
            decline.late_from_match(origin=origin, bdf_since=origin, at=date(2024, 3, 2),
                                    rate_bbl_day=50, t_dd=0.6, q_dd=0.5, b=0,
                                    basis="single_phase_constant_pwf")
        self.assertEqual(caught.exception.code, "inconsistent_match")


class RateCumulativeTests(unittest.TestCase):
    points = [decline.CumulativePoint(cumulative_bbl=n, rate_bbl_day=q) for n, q in ((0, 10), (1, 9), (2, 6))]

    def test_unconstrained_half_b_is_exact(self):
        points = [decline.CumulativePoint(cumulative_bbl=n, rate_bbl_day=q)
                  for n, q in ((0, 100), (2000, 64), (5000, 25), (7500, 6.25))]
        fit = decline.fit_rate_cumulative(points, cumulative_origin_bbl=0, b=0.5)
        self.assertEqual((fit.q0_bbl_day, fit.decline_per_day), (100, .02))
        self.assertEqual(fit.fitted_rates_bbl_day, (100, 64, 25, 6.25))
        self.assertEqual(fit.active_constraints, ())

    def test_active_bound_is_solved_inside_the_objective(self):
        fit = decline.fit_rate_cumulative(self.points, cumulative_origin_bbl=0, b=0,
                                          bounds=decline.RateCumulativeBounds(
                                              q0_bounds_bbl_day=(1, 9), minimum_fitted_rate_bbl_day=0.1,
                                              decline_bounds_per_day=(0, 3)))
        self.assertAlmostEqual(fit.q0_bbl_day, 9, delta=1e-12)
        self.assertAlmostEqual(fit.decline_per_day, 1.2, delta=1e-12)
        self.assertEqual(fit.active_constraints, ("q0_upper",))

    def test_rejections(self):
        with self.assertRaises(WellkitError) as caught:
            decline.fit_rate_cumulative([decline.CumulativePoint(cumulative_bbl=0, rate_bbl_day=1),
                                         decline.CumulativePoint(cumulative_bbl=1, rate_bbl_day=4)],
                                        cumulative_origin_bbl=0, b=0)
        self.assertEqual(caught.exception.code, "non_declining_fit")
        with self.assertRaises(WellkitError) as caught:
            decline.fit_rate_cumulative(self.points, cumulative_origin_bbl=0, b=0.5,
                                        bounds=decline.RateCumulativeBounds(
                                            q0_bounds_bbl_day=(1, 9), minimum_fitted_rate_bbl_day=0.1,
                                            decline_bounds_per_day=(0, 3)))
        self.assertEqual(caught.exception.code, "unsupported_constraints")


class ProjectionTests(unittest.TestCase):
    def assertRows(self, rows, expected):
        self.assertEqual(len(rows), len(expected))
        for row, want in zip(rows, expected):
            self.assertEqual(row.month_end, date.fromisoformat(want["month_end"]))
            for name in ("volume_bbl", "cumulative_bbl", "rate_bbl_day"):
                self.assertTrue(math.isclose(getattr(row, name), want[name], rel_tol=1e-10,
                                             abs_tol=1e-12), (name, getattr(row, name), want[name]))

    def test_curves_project_onto_month_ends(self):
        d = load("duong")
        duong = decline.Duong(date.fromisoformat(d["origin"]), date.fromisoformat(d["anchor"]),
                              d["q_anchor_bbl_day"], d["a"], d["m"])
        p = load("ple")
        ple = decline.PLE(date.fromisoformat(p["anchor"]), p["q0_bbl_day"], p["d_hat_per_day_n"],
                          p["d_infinity_per_day"], p["n"])
        s = load("sepd")["cases"][0]
        sepd = decline.SEPD(date.fromisoformat(s["anchor"]), s["q0_bbl_day"], s["tau_days"], s["n"])
        k = load("arps-schedule")
        schedule = decline.Schedule(tuple(
            decline.Segment(date.fromisoformat(x["start"]), date.fromisoformat(x["stop"]),
                            x["decline_per_day"], x["b"], x["mode"], x.get("q0_bbl_day"))
            for x in k["segments"]))
        for curve, case in ((duong, d), (ple, p), (sepd, s), (schedule, k)):
            with self.subTest(curve=type(curve).__name__):
                rows = decline.forecast(curve, as_of=date.fromisoformat(case["as_of"]),
                                        months=case["months"])
                self.assertRows(rows, case["rows"])

    def test_forecast_rejections(self):
        arps = decline.Arps(date(2024, 2, 1), 100, 0.01, 0.5)
        with self.assertRaises(WellkitError):
            decline.forecast(arps, as_of=date(2024, 5, 30), months=1)
        with self.assertRaises(WellkitError):
            decline.Duong(date(2024, 1, 2), date(2024, 2, 1), 100, 60, 1)

    def test_limits_cut_at_the_first_crossing(self):
        data = load("forecast-limits")
        case = data["cases"][0]
        start, horizon = date.fromisoformat(data["start"]), date.fromisoformat(data["horizon"])
        result = decline.forecast_to_limits(decline.Arps(start, case["q0_bbl_day"],
                                                         case["decline_per_day"], 0.0),
                                            start=start, horizon=horizon, **case["limits"])
        self.assertIsInstance(result, decline.LimitedForecast)
        self.assertEqual(result.causes, tuple(case["causes"]))
        self.assertEqual(result.stop, datetime.fromisoformat(case["stop"]))
        self.assertTrue(math.isclose(result.volume_bbl, case["volume_bbl"], rel_tol=1e-10))
        with self.assertRaises(WellkitError):
            decline.forecast_to_limits(decline.Arps(start, 80, 0.01, 0), start=start, horizon=horizon,
                                       cumulative_limit_bbl=100, cumulative_basis="total")
        with self.assertRaises(WellkitError):
            decline.forecast_to_limits(decline.SEPD(start, 80, 30, 0.5), start=start, horizon=horizon,
                                       minimum_rate_bbl_day=10)


    def test_curve_keyword(self):
        start, stop = date(2024, 2, 1), date(2024, 3, 1)
        curve = decline.Arps(start, 100, 0, 0)
        calls = (
            (decline.forecast, dict(as_of=date(2024, 2, 29), months=1)),
            (decline.forecast_to_limits, dict(start=start, horizon=stop)),
            (decline.reanchor, dict(at=stop)),
            (decline.scale_to_rate, dict(at=stop, rate_bbl_day=50)),
            (decline.scale_to_monthly_volume, dict(observation=decline.MonthlyVolume(start, 2900))),
        )
        for operation, options in calls:
            with self.subTest(operation=operation.__name__):
                self.assertEqual(operation(curve=curve, **options), operation(curve, **options))


class AnchoringAndConventionTests(unittest.TestCase):
    def test_reanchor_and_scale_match_fixture(self):
        data = load("anchoring")
        case = data["cases"][1]
        source, new = date.fromisoformat(data["source_anchor"]), date.fromisoformat(data["new_anchor"])
        arps = decline.Arps(source, case["q0_bbl_day"], case["decline_per_day"], case["b"])
        moved = decline.reanchor(arps, at=new)
        self.assertTrue(math.isclose(moved.q0_bbl_day, case["new_q0_bbl_day"], rel_tol=1e-12))
        self.assertTrue(math.isclose(moved.decline_per_day, case["new_decline_per_day"], rel_tol=1e-12))
        stop = date.fromisoformat(data["month_stop"])
        scaled = decline.scale_to_rate(arps, at=new, rate_bbl_day=case["rate_observation_bbl_day"])
        self.assertTrue(math.isclose(scaled.volume(new, stop), case["rate_scaled_march_volume_bbl"],
                                     rel_tol=1e-12))
        observed = decline.MonthlyVolume(month=new, volume_bbl=case["volume_observation_bbl"])
        scaled = decline.scale_to_monthly_volume(arps, observation=observed)
        self.assertTrue(math.isclose(scaled.q0_bbl_day, case["volume_scaled_q0_bbl_day"], rel_tol=1e-12))
        with self.assertRaises(WellkitError):
            decline.reanchor(arps, at=date(2024, 1, 1))
        with self.assertRaises(WellkitError):
            decline.scale_to_monthly_volume(arps, observation=decline.MonthlyVolume(
                month=new, volume_bbl=1, complete=False))

    def test_conventions_round_trip_fixture(self):
        for case in load("decline-conventions")["cases"]:
            with self.subTest(case=case["id"]):
                options = {k: case[k] for k in ("interval", "b", "convention", "effective_unit")}
                self.assertTrue(math.isclose(decline.nominal_to_effective(case["nominal"], **options),
                                             case["effective"], rel_tol=1e-12))
                self.assertTrue(math.isclose(decline.effective_to_nominal(case["effective"], **options),
                                             case["nominal"], rel_tol=1e-12))
        with self.assertRaises(WellkitError) as caught:
            decline.effective_to_nominal(1.0, interval=1, b=0, convention="secant",
                                         effective_unit="fraction")
        self.assertEqual(caught.exception.code, "invalid_effective")


    def test_conventions_require_every_semantic_option(self):
        options = dict(interval=1, b=0, convention="secant", effective_unit="fraction")
        for convert in (decline.nominal_to_effective, decline.effective_to_nominal):
            for omitted in options:
                with self.subTest(convert=convert.__name__, omitted=omitted):
                    with self.assertRaises(TypeError):
                        convert(0.2, **{key: value for key, value in options.items() if key != omitted})


class NamespaceTests(unittest.TestCase):
    def test_invalid_first_arguments_raise_wellkit_error(self):
        day = date(2024, 1, 1)
        wrong_record = decline.CumulativePoint(0, 100)
        rate_spec = decline.RateTimeFixedB(b=0, reference_rate_bbl_day=100,
                                           rate_bounds_bbl_day=(1, 1000),
                                           decline_bounds_per_day=(0, 1))
        calls = (
            (decline.fit_monthly, (decline.Exponential(),), {}),
            (decline.fit_rate_time, (rate_spec,), dict(origin=day)),
            (decline.fit_late, (rate_spec,), dict(origin=day, bdf_since=day, bdf_until=day,
                                                 basis="empirical_arps_bdf")),
            (decline.fit_rate_cumulative, (), dict(cumulative_origin_bbl=0, b=0)),
        )
        for operation, args, kwargs in calls:
            for value in (None, wrong_record, 17, [None], [wrong_record]):
                with self.subTest(operation=operation.__name__, value=value):
                    with self.assertRaises(WellkitError):
                        operation(value, *args, **kwargs)

    def test_all_names_resolve(self):
        for name in decline.__all__:
            self.assertTrue(hasattr(decline, name), name)


if __name__ == "__main__":
    unittest.main()
