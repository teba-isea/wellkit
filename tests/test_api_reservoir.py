from dataclasses import asdict
import json
import math
import pickle
from pathlib import Path
import unittest

from wellkit import WellkitError, reservoir

CASES = Path(__file__).resolve().parents[1]/"specs/cases"


def load(name):
    return json.loads((CASES/name).read_text())


def physical(inputs):
    return {k: v for k, v in inputs.items() if k != "context" and not k.endswith("_unit")}


def serializable(result):
    return json.loads(json.dumps(asdict(result)))


class WellTests(unittest.TestCase):
    def test_vertical_disk_forecast_matches_fixture(self):
        data = load("pvt-vertical-pss.json")
        well = reservoir.VerticalDisk(**physical(data["geometry"]))
        model = physical(data["model"])
        result = reservoir.forecast(well, data["times_s"], **model)
        self.assertAlmostEqual(result.productivity.productivity_m3_per_pa_s/data["expected_productivity"], 1, delta=1e-14)
        self.assertAlmostEqual(result.productivity.terms["geometric_resistance"],
                               data["expected_geometric_resistance"], delta=1e-14)
        for state, expected in zip(result.states, data["expected_states"]):
            self.assertAlmostEqual(state.average_pressure_pa, expected[0], delta=1e-6)
            self.assertAlmostEqual(state.rate_m3_per_s, expected[1], delta=1e-14)
            self.assertAlmostEqual(state.cumulative_m3, expected[2], delta=1e-9)
        self.assertEqual(serializable(result)["productivity"]["well"], physical(data["geometry"]))

    def test_vertical_rectangle_productivity_matches_fixture(self):
        data = load("pvt-vertical-rectangle.json")
        p = dict(data["parameters"])
        short = p.pop("short_side_m")
        for case in data["cases"]:
            well = reservoir.VerticalRectangle(**p, side_x_m=short, side_y_m=short*case["aspect_ratio"])
            result = reservoir.productivity(well)
            self.assertAlmostEqual(result.productivity_m3_per_pa_s/case["productivity_m3_per_pa_s"], 1, delta=1e-9)
            self.assertAlmostEqual(result.terms["dietz_shape_factor"]/case["shape_factor"], 1, delta=1e-9)

    def test_horizontal_domains_match_coverage_fixture(self):
        data = load("pvt-horizontal-coverage.json")
        specs = {"isotropic_full": reservoir.HorizontalIsotropic,
                 "anisotropic_full": reservoir.HorizontalAnisotropic,
                 "isotropic_partial_case1": reservoir.HorizontalPartial}
        for case in data["cases"]:
            with self.subTest(case=case["id"]):
                well = specs[case["api"]](**physical(case["inputs"]))
                result = reservoir.forecast(well, data["times_s"], **data["closure"])
                first = case["expected"][0]
                self.assertAlmostEqual(result.productivity.productivity_m3_per_pa_s/float(first["productivity_m3_per_pa_s"]), 1, delta=4e-14)
                self.assertAlmostEqual(result.productivity.terms["total_resistance"]/float(first["total_resistance"]), 1, delta=4e-14)
                for state, expected in zip(result.states, case["expected"]):
                    self.assertAlmostEqual(state.rate_m3_per_s, float(expected["rate_m3_per_s"]), delta=1e-13)
                serializable(result)

    def test_fractured_wells_match_fixtures(self):
        data = load("pvt-fractured-linear-pss.json")
        result = reservoir.forecast(reservoir.FracturedSlabs(**physical(data["geometry"])),
                                    [s["time_s"] for s in data["states"]], **physical(data["tank"]))
        self.assertAlmostEqual(result.productivity.productivity_m3_per_pa_s, data["productivity_m3_per_pa_s"], delta=1e-22)
        for state, expected in zip(result.states, data["states"]):
            self.assertAlmostEqual(state.average_pressure_pa, expected["average_pressure_pa"], delta=1e-6)
            self.assertAlmostEqual(state.cumulative_m3, expected["cumulative_m3"], delta=1e-8)
        data = load("pvt-fractured-rectangle-pss.json")
        case = data["dimensionless_cases"][0]
        geometry = physical(data["geometry"])
        k, h, mu, half_length = 1e-13, 10, .001, 100
        geometry.update(half_width_m=float(case["aspect_ratio"])*half_length,
                        fracture_conductivity_m3=float(case["dimensionless_conductivity"])*k*half_length)
        result = reservoir.productivity(reservoir.FracturedRectangle(**geometry))
        expected = k*h/(mu*float(case["dimensionless_resistance"]))
        self.assertAlmostEqual(result.productivity_m3_per_pa_s/expected, 1, delta=1e-12)

    def test_constant_productivity_is_the_closed_tank(self):
        data = load("pvt-pss-material-balance.json")["cases"][0]
        well = reservoir.ConstantProductivity(productivity_m3_per_pa_s=data["productivity_m3_per_pa_s"])
        result = reservoir.forecast(well, data["times_s"], initial_pressure_pa=data["initial_pressure_pa"],
                                    bottomhole_pressure_pa=data["bottomhole_pressure_pa"],
                                    storage_m3_per_pa=data["storage_m3_per_pa"])
        for state, expected in zip(result.states, data["expected"]):
            self.assertAlmostEqual(state.average_pressure_pa, expected[0], delta=1e-12)
            self.assertAlmostEqual(state.rate_m3_per_s, expected[1], delta=1e-12)
            self.assertAlmostEqual(state.cumulative_m3, expected[2], delta=1e-12)
        self.assertEqual(result.productivity.terms, {})

    def test_rejections(self):
        data = load("pvt-horizontal-coverage.json")
        iso = physical(data["cases"][0]["inputs"])
        for call in (
            lambda: reservoir.productivity(reservoir.HorizontalIsotropic(**(iso | {"well_length_m": 150}))),
            lambda: reservoir.productivity(reservoir.VerticalRectangle(
                permeability_m2=1e-12, thickness_m=10, viscosity_pa_s=.001, well_radius_m=.1,
                side_x_m=1000, side_y_m=5000, skin=0)),
            lambda: reservoir.productivity(reservoir.ConstantProductivity(productivity_m3_per_pa_s=-1)),
            lambda: reservoir.productivity(object()),
            lambda: reservoir.forecast(reservoir.ConstantProductivity(productivity_m3_per_pa_s=1), [0],
                                       initial_pressure_pa=1, bottomhole_pressure_pa=2, storage_m3_per_pa=1),
        ):
            with self.assertRaises(WellkitError):
                call()


class TabulatedAndScheduleTests(unittest.TestCase):
    def test_tabulated_forecast_matches_fixture(self):
        data = load("pvt-pss-variable.json")
        result = reservoir.forecast_tabulated(
            [row["time_s"] for row in data["expected"]],
            table=[reservoir.ConstitutivePoint(*row) for row in data["table"]],
            initial_pressure_pa=data["initial_pressure_pa"],
            bottomhole_pressure_pa=data["bottomhole_pressure_pa"],
            inventory_reference_pressure_pa=data["inventory_reference_pressure_pa"])
        for state, expected in zip(result.states, data["expected"]):
            self.assertAlmostEqual(state.average_pressure_pa, expected["pressure_pa"], delta=5e-8)
            self.assertAlmostEqual(state.cumulative_m3, expected["cumulative_m3"], delta=5e-9)
        serializable(result)

    def test_tabulated_rejects_pressure_outside_table(self):
        with self.assertRaises(WellkitError):
            reservoir.forecast_tabulated(
                [1], table=[reservoir.ConstitutivePoint(100, .02, .001), reservoir.ConstitutivePoint(200, .03, .002)],
                initial_pressure_pa=350, bottomhole_pressure_pa=50, inventory_reference_pressure_pa=100)

    def test_step_and_ramp_intervals_match_fixture(self):
        for case in load("pvt-pressure-schedules.json")["cases"]:
            intervals = [reservoir.PressureInterval(*row) for row in case["intervals"]]
            for expected in case["expected"]:
                with self.subTest(case=case["id"], time=expected["time"], side=expected["side"]):
                    result = reservoir.forecast(
                        reservoir.ConstantProductivity(productivity_m3_per_pa_s=case["productivity"]),
                        [expected["time"]], initial_pressure_pa=case["initial_pressure"],
                        bottomhole_pressure_pa=intervals, storage_m3_per_pa=case["storage"],
                        allow_injection=case["flow_mode"] == "signed",
                        at_steps="before" if expected["side"] == "left" else "after")
                    state = result.states[0]
                    for name, key in (("bottomhole_pressure_pa", "flowing_pressure"),
                                      ("average_pressure_pa", "reservoir_pressure"),
                                      ("rate_m3_per_s", "rate"), ("cumulative_m3", "cumulative")):
                        self.assertAlmostEqual(getattr(state, name), expected[key], delta=1e-9)
                    serializable(result)

    def test_intervals_reject_reverse_flow_unless_injection_is_allowed(self):
        well = reservoir.ConstantProductivity(productivity_m3_per_pa_s=1)
        options = dict(initial_pressure_pa=200, storage_m3_per_pa=1,
                       bottomhole_pressure_pa=[reservoir.PressureInterval(0, 1, 100, 300)])
        with self.assertRaises(WellkitError) as caught:
            reservoir.forecast(well, [1], **options)
        self.assertEqual(caught.exception.code, "negative_differential")
        self.assertEqual(caught.exception.field, "bottomhole_pressure_pa[0]")
        self.assertEqual((caught.exception.context["value"], caught.exception.context["limit"]),
                         (300.0, caught.exception.context["limit"]))
        self.assertIn("300.0 Pa", str(caught.exception))
        self.assertLess(reservoir.forecast(well, [1], allow_injection=True,
                                           **options).states[0].rate_m3_per_s, 0)


class FitTests(unittest.TestCase):
    def setUp(self):
        self.data = load("pvt-physical-typecurve-observables.json")
        self.disk = reservoir.VerticalDisk(**physical(self.data["geometry"]))
        self.pressures = dict(initial_pressure_pa=self.data["initial_pressure_pa"],
                              bottomhole_pressure_pa=self.data["bottomhole_pressure_pa"])
        self.window = dict(fit_start_s=self.data["fit_start_s"], fit_stop_s=self.data["fit_stop_s"])
        self.both = reservoir.FitProductivityAndStorage(
            productivity_bounds_m3_per_pa_s=tuple(self.data["productivity_bounds"]),
            storage_bounds_m3_per_pa=tuple(self.data["storage_bounds"]))

    def check_recovered(self, result, productivity, storage):
        self.assertAlmostEqual(result.productivity_m3_per_pa_s/productivity, 1, delta=1e-7)
        self.assertAlmostEqual(result.storage_m3_per_pa/storage, 1, delta=1e-7)
        self.assertEqual(result.status, "interior")
        self.assertAlmostEqual(reservoir.productivity(result.well).productivity_m3_per_pa_s,
                               result.productivity_m3_per_pa_s, delta=1e-22)
        serializable(result)

    def test_rate_storage_fit(self):
        data = load("pvt-physical-typecurve-fit.json")
        result = reservoir.fit(
            [reservoir.RateObservation(*row) for row in data["observations"]],
            well=reservoir.VerticalDisk(**physical(data["geometry"])),
            parameters=reservoir.FitStorage(storage_bounds_m3_per_pa=tuple(data["bounds_m3_per_pa"])),
            initial_pressure_pa=data["initial_pressure_pa"], bottomhole_pressure_pa=data["bottomhole_pressure_pa"],
            fit_start_s=data["fit_start_s"], fit_stop_s=data["fit_stop_s"])
        self.assertEqual((result.observable, result.fitted_parameters), ("rate_m3_per_s", ("S",)))
        self.check_recovered(result, data["expected_productivity"], data["true_storage_m3_per_pa"])

    def test_rate_joint_fit(self):
        data = load("pvt-physical-typecurve-joint-fit.json")
        result = reservoir.fit([reservoir.RateObservation(*row) for row in data["observations"]],
                               well=self.disk, parameters=self.both, **self.pressures, **self.window)
        self.assertEqual(result.fitted_parameters, ("J", "S"))
        self.check_recovered(result, data["true_productivity_m3_per_pa_s"], data["true_storage_m3_per_pa"])
        self.assertAlmostEqual(result.well.permeability_m2/data["true_permeability_m2"], 1, delta=1e-7)

    def test_pressure_storage_fit(self):
        result = reservoir.fit(
            [reservoir.PressureObservation(*row) for row in self.data["pressure_observations"]],
            well=reservoir.VerticalDisk(**physical(self.data["pressure_geometry"])),
            parameters=reservoir.FitStorage(storage_bounds_m3_per_pa=tuple(self.data["storage_bounds"])),
            **self.pressures, **self.window)
        self.assertEqual((result.observable, result.residual_unit), ("average_pressure_pa", "Pa"))
        self.check_recovered(result, self.data["true_productivity_m3_per_pa_s"], self.data["true_storage_m3_per_pa"])

    def test_cumulative_joint_fit(self):
        result = reservoir.fit(
            [reservoir.CumulativeObservation(*row) for row in self.data["cumulative_observations"]],
            well=self.disk, parameters=self.both, **self.pressures, **self.window)
        self.assertEqual((result.observable, result.residual_unit), ("cumulative_m3", "m3"))
        self.check_recovered(result, self.data["true_productivity_m3_per_pa_s"], self.data["true_storage_m3_per_pa"])

    def test_unsupported_combinations(self):
        pressure = [reservoir.PressureObservation(*row) for row in self.data["pressure_observations"]]
        for observations, code in ((pressure, "unsupported_fit"), ([], "insufficient_observations")):
            with self.assertRaises(WellkitError) as caught:
                reservoir.fit(observations, well=self.disk, parameters=self.both,
                              **self.pressures, **self.window)
            self.assertEqual(caught.exception.code, code)

    def test_every_well_fits_every_observable_it_can_identify(self):
        common = dict(viscosity_pa_s=1e-3)
        box = dict(box_x_m=200, box_y_m=200, thickness_m=20, well_radius_m=.01, **common)
        wells = (
            reservoir.ConstantProductivity(productivity_m3_per_pa_s=1e-9),
            self.disk,
            reservoir.VerticalRectangle(permeability_m2=1e-13, thickness_m=20, well_radius_m=.1,
                                        side_x_m=400, side_y_m=300, skin=.5, **common),
            reservoir.HorizontalIsotropic(permeability_m2=1e-13, well_length_m=200, **box),
            reservoir.HorizontalAnisotropic(permeability_x_m2=1.2e-13, permeability_z_m2=1e-13,
                                            well_length_m=300, **(box | dict(box_y_m=300))),
            reservoir.HorizontalPartial(permeability_m2=1e-13, well_length_m=120, **box),
            reservoir.FracturedSlabs(permeability_m2=1e-15, area_per_side_m2=2000,
                                     half_width_m=50, **common),
            reservoir.FracturedRectangle(permeability_m2=1e-14, fracture_conductivity_m3=1e-12,
                                         half_width_m=100, half_length_m=80, thickness_m=20,
                                         **common),
        )
        head, tau = 1e7, 700.0
        times = [150.0*i for i in range(1, 9)]
        for well in wells:
            j = reservoir.productivity(well).productivity_m3_per_pa_s
            s = j*tau
            storage = reservoir.FitStorage(storage_bounds_m3_per_pa=(s/30, s*30))
            both = reservoir.FitProductivityAndStorage(
                productivity_bounds_m3_per_pa_s=(j/30, j*30), storage_bounds_m3_per_pa=(s/30, s*30))
            rate = [reservoir.RateObservation(t, j*head*math.exp(-t/tau)) for t in times]
            pressure = [reservoir.PressureObservation(t, 1e7+head*math.exp(-t/tau)) for t in times]
            volume = [reservoir.CumulativeObservation(t, -s*head*math.expm1(-t/tau))
                      for t in times]
            for observations, parameters in ((rate, storage), (rate, both), (pressure, storage),
                                             (volume, storage), (volume, both)):
                with self.subTest(well=type(well).__name__, observed=type(observations[0]).__name__,
                                  parameters=type(parameters).__name__):
                    fit = reservoir.fit(observations, well=well, parameters=parameters,
                                        initial_pressure_pa=2e7, bottomhole_pressure_pa=1e7,
                                        fit_start_s=0, fit_stop_s=1e6)
                    self.assertAlmostEqual(fit.storage_m3_per_pa/s, 1, delta=1e-6)
                    self.assertAlmostEqual(fit.productivity_m3_per_pa_s/j, 1, delta=1e-6)
                    self.assertEqual(fit.status, "interior")
                    if parameters is storage:
                        self.assertIs(fit.well, well)
                    refit = reservoir.productivity(fit.well).productivity_m3_per_pa_s
                    self.assertAlmostEqual(refit/fit.productivity_m3_per_pa_s, 1, delta=1e-12)

    def test_wide_bounds_are_accepted_and_the_limit_is_explained(self):
        well = reservoir.ConstantProductivity(productivity_m3_per_pa_s=1e-9)
        times = [700.0*i for i in range(1, 6)]
        volume = [reservoir.CumulativeObservation(t, -7e-7*1e7*math.expm1(-t/700)) for t in times]
        options = dict(well=well, initial_pressure_pa=2e7, bottomhole_pressure_pa=1e7,
                       fit_start_s=0, fit_stop_s=1e6)
        fit = reservoir.fit(volume, parameters=reservoir.FitProductivityAndStorage(
            productivity_bounds_m3_per_pa_s=(1e-11, 1e-7),
            storage_bounds_m3_per_pa=(7e-9, 7e-5)), **options)
        self.assertAlmostEqual(fit.storage_m3_per_pa/7e-7, 1, delta=1e-6)
        with self.assertRaises(WellkitError) as caught:
            reservoir.fit(volume, parameters=reservoir.FitStorage(
                storage_bounds_m3_per_pa=(1e-30, 1e-6)), **options)
        self.assertEqual((caught.exception.code, caught.exception.context["limit"]),
                         ("numerical_domain", 10**6))


class RadialTests(unittest.TestCase):
    scales = reservoir.RadialScales(
        permeability_m2=1e-13, thickness_m=10, viscosity_pa_s=.001, porosity=.2,
        total_compressibility_per_pa=1e-9, well_radius_m=.1, initial_pressure_pa=2e7,
        bottomhole_pressure_pa=1e7, formation_volume_factor_m3_m3=1.2)

    def test_rate_covers_early_and_late_fixtures(self):
        early = load("fetkovich-early-radial.json")["cases"][0]
        late = load("fetkovich-transient.json")["rates"][1]
        for t_d, q_d in ((early["t_d"], float(early["q_d"])), (late["t_d"], late["q_d"])):
            self.assertTrue(math.isclose(reservoir.radial_rate(t_d).rate_d, q_d, rel_tol=1e-8))
        serializable(reservoir.radial_rate(.5))

    def test_surface_rate_scales_dimensionless_rate(self):
        result = reservoir.radial_surface_rate(.25*self.scales.time_scale_s, scales=self.scales)
        expected = reservoir.radial_rate(result.radial.time_d).rate_d*2*math.pi*1e-13*10*1e7/(.001*1.2)
        self.assertTrue(math.isclose(result.surface_rate_m3_s, expected, rel_tol=1e-14))
        serializable(result)

    def test_mean_rate_matches_fixture(self):
        row = load("fetkovich-transient.json")["means"][0]
        result = reservoir.radial_mean_rate(row["start_t_d"], row["stop_t_d"])
        self.assertTrue(math.isclose(result.mean_rate_d, row["mean_q_d"], rel_tol=1e-8))

    def test_rejections(self):
        for call in (lambda: reservoir.radial_rate(.001), lambda: reservoir.radial_mean_rate(.5, 2),
                     lambda: reservoir.radial_surface_rate(0, scales=self.scales),
                     lambda: reservoir.RadialScales(**(asdict(self.scales) | {"porosity": 1.5}))):
            with self.assertRaises(WellkitError):
                call()


class AquiferTests(unittest.TestCase):
    def test_invalid_first_arguments_raise_wellkit_error(self):
        wrong_record = reservoir.InfiniteAquifer()
        pressures = dict(initial_pressure_pa=200, bottomhole_pressure_pa=100)
        calls = (
            (reservoir.aquifer_response, (), dict(inner_boundary="constant_rate", exterior=wrong_record)),
            (reservoir.forecast_tabulated, (), dict(inventory_reference_pressure_pa=50,
                table=(reservoir.ConstitutivePoint(50, 10, 2), reservoir.ConstitutivePoint(200, 10, 2)),
                **pressures)),
            (reservoir.forecast, (), dict(times_s=[1], storage_m3_per_pa=10, **pressures)),
            (reservoir.fit, (), dict(well=reservoir.ConstantProductivity(productivity_m3_per_pa_s=1),
                parameters=reservoir.FitStorage(storage_bounds_m3_per_pa=(1, 10)),
                fit_start_s=0, fit_stop_s=10, **pressures)),
        )
        for operation, args, kwargs in calls:
            for value in (None, wrong_record, 17, [None], [wrong_record]):
                with self.subTest(operation=operation.__name__, value=value):
                    with self.assertRaises(WellkitError):
                        operation(value, *args, **kwargs)

    def test_infinite_pressure_step_validates_controls_with_no_times(self):
        for spec, code in ((reservoir.InfiniteAquifer(relative_tolerance=-1), "invalid_tolerance"),
                           (reservoir.InfiniteAquifer(max_cells=10), "invalid_budget")):
            with self.subTest(spec=spec), self.assertRaises(WellkitError) as caught:
                reservoir.aquifer_response([], inner_boundary="pressure_step", exterior=spec)
            self.assertEqual(caught.exception.code, code)

    def test_infinite_pressure_step_wd(self):
        rows = load("wd-infinite-pressure.json")["cases"][:3]
        result = reservoir.aquifer_response([0]+[r["t_d"] for r in rows], inner_boundary="pressure_step",
                                            exterior=reservoir.InfiniteAquifer())
        self.assertEqual(result.quantity, "cumulative_influx_d")
        self.assertEqual(result.samples[0].response_d, 0)
        for sample, row in zip(result.samples[1:], rows):
            self.assertAlmostEqual(sample.response_d/row["wd"], 1, delta=1e-3)
        serializable(result)

    def test_infinite_constant_rate_pd(self):
        rows = load("pvt-aquifer-rate-pressure.json")["cases"][:3]
        result = reservoir.aquifer_response([r["time_dimensionless"] for r in rows], inner_boundary="constant_rate",
                                            exterior=reservoir.InfiniteAquifer())
        self.assertEqual((result.quantity, result.mesh_change_d), ("pressure_drop_d", None))
        for sample, row in zip(result.samples, rows):
            self.assertAlmostEqual(sample.response_d/row["pressure_dimensionless"], 1, delta=2e-9)

    def test_sealed_both_modes(self):
        cases = load("pvt-aquifer-finite-sealed.json")["cases"]
        for mode in ("pressure_step", "constant_rate"):
            rows = [c for c in cases if c["mode"] == mode and c["radius_ratio"] == 1.5]
            result = reservoir.aquifer_response([r["time_D"] for r in rows], inner_boundary=mode,
                                                exterior=reservoir.SealedAquifer(radius_ratio=1.5))
            for sample, row in zip(result.samples, rows):
                self.assertAlmostEqual(sample.response_d, float(row["response_D"]), delta=3e-5+1e-5*float(row["response_D"]))
            serializable(result)

    def test_rejections(self):
        for times, boundary, exterior in (
            ([1], "constant_flux", reservoir.InfiniteAquifer()),
            ([1e4], "constant_rate", reservoir.InfiniteAquifer()),
            ([1], "constant_rate", reservoir.InfiniteAquifer(max_cells=1024)),
            ([1], "pressure_step", reservoir.SealedAquifer(radius_ratio=5)),
            ([1], "pressure_step", None),
        ):
            with self.assertRaises(WellkitError):
                reservoir.aquifer_response(times, inner_boundary=boundary, exterior=exterior)




class TankRejectionMessageTests(unittest.TestCase):
    """Every tank rejection names its code, shows what it got and survives pickle."""

    def test_messages_and_pickle(self):
        well = reservoir.ConstantProductivity(productivity_m3_per_pa_s=1e-9)
        table = (reservoir.ConstitutivePoint(5e6, 8e-4, 2e-9),
                 reservoir.ConstitutivePoint(3e7, 1.2e-3, 4e-9))

        def forecast(times_s=(1.0,), **changes):
            request = dict(initial_pressure_pa=2e7, bottomhole_pressure_pa=1e7, storage_m3_per_pa=1e-6)
            return reservoir.forecast(well, times_s, **{**request, **changes})

        def tabulated(times_s=(1.0,), *, rows=table, **options):
            return reservoir.forecast_tabulated(
                times_s, table=rows, initial_pressure_pa=2e7, bottomhole_pressure_pa=1e7,
                inventory_reference_pressure_pa=5e6, options=reservoir.TabulatedOptions(**options))

        def fit(observations):
            return reservoir.fit(
                observations, well=well, parameters=reservoir.FitStorage(storage_bounds_m3_per_pa=(1e-7, 1e-5)),
                initial_pressure_pa=2e7, bottomhole_pressure_pa=1e7, fit_start_s=0, fit_stop_s=10)

        cases = [
            (lambda: forecast(5), "invalid_time", "got 5", {"unit": "s"}),
            (lambda: forecast(allow_injection=1), "invalid_option", "got 1", {"limit": [True, False]}),
            (lambda: forecast(at_steps="left"), "invalid_option", "got 'left'",
             {"limit": ["after", "before"]}),
            (lambda: forecast(storage_m3_per_pa=0), "invalid_storage", "got 0.0", None),
            (lambda: forecast(bottomhole_pressure_pa=(reservoir.PressureInterval(0, 1, 1e7, 1e7),),
                              times_s=(2.0,)), "outside_schedule", "got 2.0 s", None),
            (lambda: tabulated(5), "invalid_time", "got 5", {"unit": "s"}),
            (lambda: tabulated(rows=5), "constitutive_point_required", "got 5", None),
            (lambda: tabulated(max_depth=10**5000), "invalid_budget", "too large to display", {"limit": 40}),
            (lambda: tabulated(max_iter=1), "root_limit", "used 1 iteration at", None),
            (lambda: fit(5), "invalid_observation", "got 5", None),
        ]
        for operation, code, text, context in cases:
            with self.subTest(code=code, text=text):
                with self.assertRaises(WellkitError) as caught:
                    operation()
                error = caught.exception
                self.assertEqual(error.code, code)
                self.assertTrue(str(error).startswith(f"{code}: "), str(error))
                self.assertIn(text, str(error))
                if context:
                    self.assertEqual(error.context, context)
                self.assertEqual(pickle.loads(pickle.dumps(error)).to_dict(), error.to_dict())


if __name__ == "__main__":
    unittest.main()
