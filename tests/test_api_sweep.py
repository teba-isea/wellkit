from dataclasses import FrozenInstanceError, asdict
from fractions import Fraction
import json
import math
from pathlib import Path
import unittest

from wellkit import WellkitError, sweep

CASES = Path(__file__).resolve().parents[1] / "specs/cases"
UNITS = dict(coordinate_space="projected", length_unit="m", rate_unit="m3/day", rate_basis="reservoir")


def case(name):
    return json.loads((CASES / f"pattern-{name}.json").read_text())


def field_of(wells, options=UNITS):
    return sweep.WellField(wells=wells, **{key: options[key] for key in UNITS})


def trace_controls(settings):
    return sweep.TraceControls(**{key: tuple(value) if isinstance(value, list) else value
                                  for key, value in settings.items()})


class SweepApiTests(unittest.TestCase):
    def assertRejected(self, code, operation, *args, **kwargs):
        with self.assertRaises(WellkitError) as error:
            operation(*args, **kwargs)
        self.assertEqual(error.exception.code, code)

    def test_invalid_first_arguments_raise_wellkit_error(self):
        wrong_record = sweep.EqualSeeds()
        rates = dict(rate_unit="m3/day", rate_basis="reservoir")
        controls = sweep.TraceControls(metric_bounds=(-5, -5, 5, 5), seed_count=1,
                                       metric_seed_radius=1, metric_step=1, metric_stop_radius=.5,
                                       max_steps=10, cancellation_tolerance=1e-12)
        calls = (
            (sweep.trace, (), dict(permeability=sweep.Isotropic(), controls=controls)),
            (sweep.allocate, ((), ()), dict(rates, weighting=sweep.EqualSeeds())),
            (sweep.radial_travel_time, (), dict(start_radius=1, end_radius=2)),
        )
        for operation, args, kwargs in calls:
            for value in (None, wrong_record, 17, [None], [wrong_record]):
                with self.subTest(operation=operation.__name__, value=value):
                    with self.assertRaises(WellkitError):
                        operation(value, *args, **kwargs)

    def test_public_names(self):
        for name in sweep.__all__:
            self.assertTrue(hasattr(sweep, name), name)
        for retired in ("allocate_sweep", "seed_outcomes", "pore_velocity", "trace_streamlines", "anisotropic_fronts"):
            self.assertNotIn(retired, sweep.__all__)

    def test_isotropic_trace_matches_streamline_case(self):
        data = case("streamlines")
        settings = data["settings"]
        controls = sweep.TraceControls(metric_bounds=tuple(settings["bounds"]), seed_count=1,
                                       metric_seed_radius=1, metric_step=2, metric_stop_radius=.5,
                                       max_steps=20, cancellation_tolerance=1e-12)
        wells = [sweep.RadialWell(*row) for row in data["wells"]]
        field = field_of(wells)
        result = sweep.trace(field, permeability=sweep.Isotropic(), controls=controls)
        line, = result.physical_lines
        self.assertEqual(line.points, tuple(map(tuple, data["expected"]["points"])))
        self.assertEqual((line.termination, line.target_id, line.steps), ("producer_reached", "P", 5))
        self.assertEqual(result.metric_result.lines, result.physical_lines)
        self.assertFalse(result.metric_result.cancelled)
        self.assertRejected("invalid_field", sweep.trace, field, permeability="isotropic", controls=controls)
        self.assertRejected("invalid_well_field", sweep.trace, wells, permeability=sweep.Isotropic(),
                            controls=controls)
        self.assertRejected("invalid_controls", sweep.trace, field, permeability=sweep.Isotropic(),
                            controls=asdict(controls))
        self.assertRejected("invalid_rate_basis", sweep.trace,
                            field_of(wells, dict(UNITS, rate_basis="surface")),
                            permeability=sweep.Isotropic(), controls=controls)
        cancelled = sweep.trace(field, permeability=sweep.Isotropic(), controls=controls,
                                cancel=lambda: True)
        self.assertTrue(cancelled.metric_result.cancelled)

    def test_anisotropic_trace_matches_anisotropy_case(self):
        data = case("anisotropy")
        settings = dict(data["trace"])
        field = sweep.Anisotropic(tensor=sweep.PermeabilityTensor(**data["tensor"]),
                                  origin=tuple(settings.pop("origin")))
        units = {key: settings.pop(key) for key in UNITS}
        result = sweep.trace(field_of([sweep.RadialWell(*row) for row in data["wells"]], units),
                             permeability=field, controls=trace_controls(settings))
        line, = result.physical_lines
        expected = data["expected"]
        self.assertAlmostEqual(line.points[0][0], expected["seed_x"], delta=1e-12)
        self.assertAlmostEqual(line.points[-1][0], expected["arrival_x"], delta=1e-12)
        self.assertEqual((line.termination, line.target_id, line.steps),
                         (expected["termination"], expected["target_id"], expected["steps"]))
        self.assertEqual(field.origin, (0.0, 0.0))
        self.assertRejected("invalid_tensor", sweep.Anisotropic, tensor=(4, 0, 1), origin=(0, 0))
        self.assertRejected("not_spd", sweep.PermeabilityTensor, 1, 2, 1, tensor_unit="relative")
        self.assertRejected("invalid_point", sweep.Anisotropic, tensor=field.tensor, origin=(0,))

    def fronts_case(self):
        data = case("anisotropic-fronts")
        model = dict(data["model"])
        field = sweep.Anisotropic(tensor=sweep.PermeabilityTensor(**data["tensor"]),
                                  origin=tuple(model.pop("origin")))
        wells = field_of([sweep.RadialWell(*row) for row in data["wells"]], model)
        options = dict(permeability=field, controls=trace_controls(data["trace"]),
                       timing_controls=sweep.TimingControls(**data["integration"]),
                       **{key: model[key] for key in ("thickness", "porosity", "time_unit")})
        return data, wells, field, options

    def test_anisotropic_fronts_match_spec_case(self):
        data, wells, field, options = self.fronts_case()
        result = sweep.fronts(wells, data["requested_times"], **options)
        arrival, other = result.timed_lines
        self.assertEqual((arrival.physical_path.end_kind, arrival.physical_path.target_id), ("arrived", "P"))
        self.assertAlmostEqual(arrival.physical_path.samples[0].x, data["expected"]["seed_x"], delta=1e-12)
        self.assertAlmostEqual(arrival.physical_path.samples[-1].x, data["expected"]["arrival_x"], delta=1e-9)
        self.assertEqual(other.physical_path.end_kind, data["expected"]["other_end_kind"])
        self.assertEqual([front.time for front in result.fronts.fronts], data["requested_times"])
        self.assertEqual([p.status for p in result.fronts.fronts[0].positions], ["start", "start"])
        late = result.fronts.fronts[-1].positions
        self.assertEqual([(p.status, p.point) for p in late], [("after_arrival", None), ("after_termination", None)])
        timing_only = sweep.fronts(wells, (), **options)
        self.assertEqual(timing_only.timed_lines, result.timed_lines)
        self.assertEqual(timing_only.fronts.fronts, ())
        self.assertRejected("incompatible_pipeline_units", sweep.fronts,
                            field_of(wells.wells, dict(UNITS, length_unit="ft", rate_unit="ft3/day")),
                            [0], **options)
        self.assertRejected("invalid_controls", sweep.fronts, wells, [0],
                            **dict(options, timing_controls=data["integration"]))

    def test_isotropic_fronts_time_the_axis_streamline(self):
        data = case("multiwell-time")
        wells = [sweep.RadialWell(*row) for row in data["wells"]]
        controls = sweep.TraceControls(metric_bounds=(-5, -5, 15, 5), seed_count=1, metric_seed_radius=1,
                                       metric_step=2, metric_stop_radius=.5, max_steps=20,
                                       cancellation_tolerance=1e-12)
        model = dict(data["model"])
        result = sweep.fronts(field_of(wells, model), [0, 8], permeability=sweep.Isotropic(),
                              controls=controls,
                              timing_controls=sweep.TimingControls(**data["integration"]),
                              **{key: model[key] for key in ("thickness", "porosity", "time_unit")})
        line, = result.timed_lines
        # t(x) = (5x^2 - x^3/3)/20 along the axis between the equal source and sink.
        expected = ((5 * 9.5**2 - 9.5**3 / 3) - (5 - 1 / 3)) / 20
        self.assertAlmostEqual(line.metric_timing.elapsed_time, expected, delta=1e-12)
        self.assertEqual(result.fronts.fronts[1].positions[0].status, "interpolated")

    def test_radial_travel_time_matches_spec_case(self):
        data = case("travel-time")
        model = sweep.RadialInjector(**data["model"])
        result = sweep.radial_travel_time(model, start_radius=1, end_radius=3)
        for name, value in data["expected"].items():
            self.assertAlmostEqual(getattr(result, name), value, delta=1e-12)
        self.assertEqual(result.velocity_unit, "m/day")
        self.assertRejected("inward_interval", sweep.radial_travel_time, model, start_radius=3, end_radius=1)
        self.assertRejected("incompatible_units", sweep.RadialInjector, **dict(data["model"], rate_unit="bbl/day"))

    def sweep_allocation_inputs(self):
        data = case("sweep-allocation")
        return (data, [sweep.Injector(*row) for row in data["injectors"]],
                [sweep.Producer(*row) for row in data["producers"]],
                [sweep.SeedTermination(*row) for row in data["terminations"]])

    def test_equal_seed_allocation_matches_spec_case(self):
        data, injectors, producers, terminations = self.sweep_allocation_inputs()
        result = sweep.allocate(injectors, producers, terminations, weighting=sweep.EqualSeeds(),
                                rate_unit="m3/day", rate_basis="reservoir")
        self.assertEqual([(p.injector_id, p.producer_id, p.arrivals, p.flow_fraction, p.assigned_rate)
                          for p in result.pairs], [tuple(row[:5]) for row in data["expected_pairs"]])
        for pair, expected in zip(result.pairs, data["expected_pairs"]):
            self.assertAlmostEqual(pair.producer_factor, expected[5], delta=1e-12)
        self.assertEqual([tuple(asdict(row.balance).values()) for row in result.injectors],
                         [tuple(row) for row in data["expected_injectors"]])
        self.assertRejected("invalid_weighting", sweep.allocate, injectors, producers, terminations,
                            weighting="equal", rate_unit="m3/day", rate_basis="reservoir")
        self.assertRejected("invalid_rate_basis", sweep.allocate, injectors, producers, terminations,
                            weighting=sweep.EqualSeeds(), rate_unit="m3/day", rate_basis="surface")

    def test_explicit_weight_allocation_matches_spec_case(self):
        data = case("weighted-allocation")
        weighting = sweep.ExplicitWeights(weights=(sweep.SeedWeight(*row) for row in data["weights"]))
        result = sweep.allocate([sweep.Injector(*row) for row in data["injectors"]],
                                [sweep.Producer(*row) for row in data["producers"]],
                                [sweep.SeedTermination(*row) for row in data["terminations"]],
                                weighting=weighting, rate_unit="m3/day", rate_basis="reservoir")
        self.assertEqual([(p.injector_id, p.producer_id, p.arrivals, p.flow_fraction, p.assigned_rate,
                           Fraction(p.exact_fraction)) for p in result.pairs],
                         [(*row[:5], Fraction(*row[6])) for row in data["expected_pairs"]])
        self.assertEqual(sum(row.balance.assigned_rate for row in result.injectors), data["expected_assigned"])
        self.assertEqual(sum(row.balance.unassigned_rate for row in result.injectors), data["expected_unassigned"])
        with self.assertRaises(FrozenInstanceError):
            weighting.weights = ()
        self.assertRejected("overallocated_weights", sweep.allocate, [sweep.Injector("I", 1, 2)], [], [],
                            weighting=sweep.ExplicitWeights(weights=[sweep.SeedWeight("I", 0, 3, 4),
                                                                     sweep.SeedWeight("I", 1, 1, 2)]),
                            rate_unit="m3/day", rate_basis="reservoir")
        self.assertRejected("invalid_record", sweep.ExplicitWeights, weights=None)

    def test_weighted_allocation_json_preserves_exact_shares(self):
        result = sweep.allocate(
            [sweep.Injector("I", 90, 3)], [sweep.Producer("P", -90)],
            [sweep.SeedTermination("I", 0, "arrived", "P")], weighting=sweep.EqualSeeds(),
            rate_unit="m3/day", rate_basis="reservoir")
        decoded = json.loads(json.dumps(asdict(result)))
        pair, = decoded["pairs"]
        self.assertEqual((pair["flow_fraction"], pair["exact_fraction"]), (1 / 3, "1/3"))
        balance, = decoded["injectors"]
        self.assertEqual(balance["missing_outcome_fraction"], 2 / 3)
        self.assertEqual(balance["exact"]["missing_outcome_fraction"], "2/3")

    def test_isolated_radial_partition_json_preserves_exact_boundaries(self):
        result = sweep.isolated_radial_partition(sweep.Injector("I", 90, 2),
                                                 (0, Fraction(1, 3), 1),
                                                 rate_unit="m3/day", rate_basis="reservoir")
        decoded = json.loads(json.dumps(asdict(result)))
        self.assertEqual(decoded["boundaries_in_turns"], [0, 1 / 3, 1])
        self.assertEqual(decoded["exact_boundaries_in_turns"], ["0/1", "1/3", "1/1"])
        self.assertEqual(decoded["weights"][0]["denominator"], 3)

    def test_trace_outcomes_feed_allocation(self):
        wells = [sweep.RadialWell("I", 0, 0, 100), sweep.RadialWell("P", 10, 0, -100)]
        controls = sweep.TraceControls(metric_bounds=(-5, -5, 20, 5), seed_count=2, metric_seed_radius=1,
                                       metric_step=2, metric_stop_radius=.5, max_steps=20,
                                       cancellation_tolerance=1e-12)
        traced = sweep.trace(field_of(wells), permeability=sweep.Isotropic(), controls=controls)
        result = sweep.allocate([sweep.Injector("I", 100, 2)], [sweep.Producer("P", -100)],
                                traced.physical_lines, weighting=sweep.EqualSeeds(),
                                rate_unit="m3/day", rate_basis="reservoir")
        pair, = result.pairs
        self.assertEqual((pair.flow_fraction, pair.assigned_rate, pair.producer_factor), (.5, 50, .5))
        balance = result.injectors[0].balance
        self.assertEqual((balance.arrived_seeds, balance.terminated_seeds), (1, 1))
        self.assertRejected("invalid_record", sweep.allocate, [], [], ["line"],
                            weighting=sweep.EqualSeeds(), rate_unit="m3/day", rate_basis="reservoir")

    def test_isolated_radial_partition_supplies_explicit_weights(self):
        injector = sweep.Injector("I", 120, 3)
        partition = sweep.isolated_radial_partition(injector, (0, Fraction(1, 4), Fraction(3, 4), 1),
                                                    rate_unit="m3/day", rate_basis="reservoir")
        self.assertEqual(partition.arc_rates, (30, 60, 30))
        outcomes = [sweep.SeedTermination("I", 0, "arrived", "P"), sweep.SeedTermination("I", 1, "arrived", "P")]
        result = sweep.allocate([injector], [sweep.Producer("P", -100)], outcomes,
                                weighting=sweep.ExplicitWeights(weights=partition.weights),
                                rate_unit="m3/day", rate_basis="reservoir")
        self.assertEqual((result.pairs[0].assigned_rate, result.injectors[0].balance.unassigned_rate), (90, 30))
        self.assertRejected("invalid_partition", sweep.isolated_radial_partition, injector, (0, Fraction(1, 2), 1),
                            rate_unit="m3/day", rate_basis="reservoir")


if __name__ == "__main__":
    unittest.main()
