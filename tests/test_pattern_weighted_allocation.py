from dataclasses import astuple, FrozenInstanceError
from fractions import Fraction
import json
import math
from pathlib import Path
import unittest

from petro_methods._kernels.patterns.weighted_allocation import (
    SeedWeight, WeightedAllocationError, allocate_equal_seeds, allocate_weighted,
    isolated_radial_partition,
)
from petro_methods._kernels.patterns.sweep_allocation import (
    Injector, Producer, SeedTermination, SweepAllocationError,
)
from petro_methods._kernels.patterns.streamlines import RadialWell, trace_streamlines
from petro_methods._kernels.patterns.multiwell_time import MultiwellModel, time_streamline
from petro_methods._kernels.patterns.anisotropy import PermeabilityTensor, trace_anisotropic

FIXTURE = Path(__file__).resolve().parents[1] / "specs/cases/pattern-weighted-allocation.json"


class WeightedAllocationTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(FIXTURE.read_text())
        self.injectors = tuple(Injector(*r) for r in self.data["injectors"])
        self.producers = tuple(Producer(*r) for r in self.data["producers"])
        self.weights = tuple(SeedWeight(*r) for r in self.data["weights"])
        self.outcomes = tuple(SeedTermination(*r) for r in self.data["terminations"])

    def allocate(self, injectors=None, producers=None, weights=None, outcomes=None, **options):
        return allocate_weighted(self.injectors if injectors is None else injectors,
                                  self.producers if producers is None else producers,
                                  self.weights if weights is None else weights,
                                  self.outcomes if outcomes is None else outcomes,
                                  **dict({"rate_unit": "m3/day", "rate_basis": "reservoir"}, **options))

    def assertCode(self, code, operation, *args, **kwargs):
        with self.assertRaises(WeightedAllocationError) as error:
            operation(*args, **kwargs)
        self.assertEqual(error.exception.code, code)

    def test_public_analytic_fixture_and_exact_conservative_balances(self):
        result = self.allocate()
        self.assertEqual((result.rate_unit, result.rate_basis), ("m3/day", "reservoir"))
        self.assertEqual(len(result.pairs), len(self.data["expected_pairs"]))
        for actual, expected in zip(result.pairs, self.data["expected_pairs"]):
            self.assertEqual(astuple(actual)[:-1], tuple(expected[:-1]))
            self.assertEqual(Fraction(actual.exact_fraction), Fraction(*expected[-1]))
        self.assertEqual([astuple(r) for r in result.producers], list(map(tuple, self.data["expected_producers"])))
        self.assertEqual(sum(i.balance.assigned_rate for i in result.injectors), self.data["expected_assigned"])
        self.assertEqual(sum(i.balance.unassigned_rate for i in result.injectors), self.data["expected_unassigned"])
        self.assertEqual(sum(p.assigned_rate for p in result.producers), 70)
        for row in result.injectors:
            exact = row.exact
            self.assertEqual(sum(map(Fraction, (exact.assigned_fraction, exact.terminated_fraction,
                                                exact.incomplete_fraction, exact.missing_outcome_fraction,
                                                exact.unrepresented_fraction))), 1)
            self.assertEqual(row.balance.assigned_rate+row.balance.unassigned_rate, row.balance.net_rate)
            self.assertEqual(row.weighted_seeds+row.unweighted_seeds, row.balance.seed_count)
            self.assertEqual(row.balance.reported_seeds+row.balance.missing_seeds, row.balance.seed_count)
        i, j = result.injectors
        self.assertEqual(tuple(map(Fraction, (i.exact.missing_outcome_fraction,
                                              i.exact.incomplete_fraction,
                                              i.exact.terminated_fraction))),
                         (Fraction(1, 5), Fraction(1, 10), Fraction(1, 10)))
        self.assertEqual((j.declared_fraction, j.unrepresented_fraction, j.unweighted_seeds),
                         (Fraction(3, 4), Fraction(1, 4), 1))
        self.assertEqual(result, self.allocate(reversed(self.injectors), reversed(self.producers),
                                               reversed(self.weights), reversed(self.outcomes)))

    def test_uniform_weights_equal_the_equal_seed_convention(self):
        for count in (3, 7, 10, 13):
            with self.subTest(count=count):
                injectors = [Injector("I", 100, count), Injector("J", 13, count)]
                producers = [Producer("A", -37), Producer("B", -19)]
                weights = [SeedWeight(i.injector_id, n, 1, count) for i in injectors for n in range(count)]
                outcomes = []
                for i in injectors:
                    for n in range(count-1):
                        status = ("arrived", "arrived", "terminated", "incomplete")[n % 4]
                        outcomes.append(SeedTermination(i.injector_id, n, status,
                                                        ("A" if n % 2 == 0 else "B") if status == "arrived" else None))
                equal = allocate_equal_seeds(injectors, producers, outcomes,
                                             rate_unit="m3/day", rate_basis="reservoir")
                new = self.allocate(injectors, producers, weights, outcomes)
                self.assertEqual(new, equal)
                self.assertTrue(all(r.declared_fraction == 1 for r in new.injectors))

    def test_absent_and_incomplete_flow_is_not_renormalized(self):
        missing = self.allocate(outcomes=self.outcomes[:1])
        pair = missing.pairs[0]
        self.assertEqual((pair.flow_fraction, pair.assigned_rate), (.4, 40))
        self.assertEqual(missing.injectors[0].balance.unassigned_rate, 60)
        incomplete = self.allocate(outcomes=self.outcomes[:1]+(SeedTermination("I", 1, "incomplete"),))
        self.assertEqual(incomplete.pairs, missing.pairs)
        self.assertCode("missing_weight", self.allocate,
                        outcomes=[SeedTermination("J", 2, "arrived", "P1")])
        self.assertCode("missing_weight", self.allocate,
                        outcomes=[SeedTermination("J", 2, "incomplete")])
        empty = self.allocate(weights=[], outcomes=[])
        self.assertTrue(all(i.unrepresented_fraction == 1 for i in empty.injectors))
        self.assertEqual([i.balance.unassigned_rate for i in empty.injectors], [100, 40])

    def test_zero_weights_rates_missing_production_and_unclamped_factors(self):
        outcomes = [SeedTermination("I", 0, "arrived", "P")]
        for rate, factor in ((-20, 5), (0, None), (None, None)):
            result = self.allocate([Injector("I", 100, 1)], [Producer("P", rate)],
                                    [SeedWeight("I", 0, 1, 1)], outcomes)
            self.assertEqual((result.pairs[0].assigned_rate, result.pairs[0].producer_factor), (100, factor))
        zero_weight = self.allocate([Injector("I", 100, 1)], [Producer("P", -20)],
                                    [SeedWeight("I", 0, 0, 7)], outcomes)
        self.assertEqual((zero_weight.pairs[0].arrivals, zero_weight.pairs[0].assigned_rate), (1, 0))
        self.assertEqual(zero_weight.injectors[0].balance.unassigned_rate, 100)
        zero_rate = self.allocate([Injector("I", 0, 1)], [Producer("P", -20)],
                                  [SeedWeight("I", 0, 1, 1)], outcomes)
        self.assertEqual((zero_rate.pairs[0].assigned_rate, zero_rate.pairs[0].producer_factor), (0, 0))
        with self.assertRaises(SweepAllocationError):
            Injector("I", -1, 1)
        with self.assertRaises(SweepAllocationError):
            Producer("P", 1)
        self.assertEqual(self.allocate([], [], [], []).pairs, ())
        self.assertEqual(self.allocate([], self.producers, [], []).producers[0].assigned_rate, 0)
        self.assertEqual(self.allocate(self.injectors, [], [], []).injectors[0].balance.unassigned_rate, 100)

    def test_exact_weight_conservation_and_no_double_count(self):
        # Even an excess smaller than floating-point resolution is rejected.
        bad = [SeedWeight("I", 0, 1, 1), SeedWeight("I", 1, 1, 10**100)]
        self.assertCode("overallocated_weights", self.allocate, weights=bad, outcomes=[])
        self.assertCode("duplicate_weight", self.allocate, weights=self.weights+self.weights[:1])
        self.assertCode("duplicate_seed", self.allocate, outcomes=self.outcomes+self.outcomes[:1])
        reclassified = self.outcomes+(SeedTermination("I", 0, "incomplete"),)
        self.assertCode("duplicate_seed", self.allocate, outcomes=reclassified)
        other_target = self.outcomes+(SeedTermination("I", 0, "arrived", "P2"),)
        self.assertCode("duplicate_seed", self.allocate, outcomes=other_target)
        with self.assertRaises(FrozenInstanceError):
            self.weights[0].numerator = 1

    def test_isolated_source_arc_partition_matches_conservation_oracle(self):
        injector = Injector("isolated", 80, 3)
        turns = [0, Fraction(1, 8), Fraction(1, 2), 1]
        part = isolated_radial_partition(injector, turns, rate_unit="m3/day", rate_basis="reservoir")
        self.assertEqual([w.fraction for w in part.weights], [Fraction(1, 8), Fraction(3, 8), Fraction(1, 2)])
        self.assertEqual(part.arc_rates, (10, 30, 40))
        self.assertEqual(sum(w.fraction for w in part.weights), 1)
        self.assertEqual(sum(part.arc_rates), injector.net_rate)
        for radius in (2, 7):
            h = 10
            darcy_speed = 80/(math.tau*radius*h)
            for a, b, rate in zip(turns, turns[1:], part.arc_rates):
                # q/(2*pi*r*h) times cylindrical arc area r*h*dtheta.
                expected = darcy_speed*radius*h*math.tau*float(b-a)
                self.assertAlmostEqual(rate, expected, delta=1e-12)
        # Arc/tube 0 goes to A; others to B. Not point-seed inferred weights.
        outcomes = [SeedTermination("isolated", n, "arrived", "A" if n == 0 else "B") for n in range(3)]
        result = self.allocate([injector], [Producer("A", -10), Producer("B", -70)], part.weights, outcomes)
        self.assertEqual([r.assigned_rate for r in result.pairs], [10, 70])
        self.assertEqual([r.producer_factor for r in result.pairs], [1, 1])

    def test_explicit_composition_with_isotropic_timing_and_spd_trace(self):
        wells = [RadialWell("I", 0, 0, 100), RadialWell("P", 10, 0, -100)]
        trace = trace_streamlines(wells, coordinate_space="projected", length_unit="m", rate_unit="m3/day",
                                  bounds=(-5, -5, 20, 5), seed_count=2, seed_radius=1,
                                  step=2, stop_radius=.5, max_steps=20, cancellation_tolerance=1e-12)
        model = MultiwellModel(wells=wells, thickness=10, porosity=.25, coordinate_space="projected",
                               length_unit="m", time_unit="day", rate_unit="m3/day", rate_basis="reservoir")
        outcomes = [time_streamline(model, line, path_id=f"I/{line.seed_index}", max_panel_length=.1,
                                    max_panels=10000, exclusion_radius=.25, minimum_speed=0,
                                    stagnation_tolerance=1e-12, minimum_forward_cosine=.9).outcome
                    for line in trace.lines]
        # Supplied synthetic shares, not inferred from the equal angular spacing.
        weights = [SeedWeight("I", 0, 4, 5), SeedWeight("I", 1, 1, 5)]
        result = self.allocate([Injector("I", 100, 2)], [Producer("P", -100)], weights, outcomes)
        self.assertEqual((result.pairs[0].arrivals, result.pairs[0].flow_fraction,
                          result.pairs[0].assigned_rate), (1, .8, 80))
        self.assertEqual(result.injectors[0].balance.unassigned_rate, 20)
        spd = trace_anisotropic(wells, tensor=PermeabilityTensor(4, 0, 1, tensor_unit="relative"),
                                 origin=(0, 0), coordinate_space="projected", length_unit="m", rate_unit="m3/day",
                                 rate_basis="reservoir", metric_bounds=(-5, -5, 20, 5), seed_count=2,
                                 metric_seed_radius=1, metric_step=2, metric_stop_radius=.5,
                                 max_steps=20, cancellation_tolerance=1e-12)
        declared = [SeedWeight("I", 0, 2, 5), SeedWeight("I", 1, 3, 5)]
        outcomes = [SeedTermination(line.source_id, line.seed_index,
                                    "arrived" if line.termination == "producer_reached" else "terminated",
                                    line.target_id if line.termination == "producer_reached" else None)
                    for line in spd.physical_lines]
        result = self.allocate([Injector("I", 100, 2)], [Producer("P", -100)], declared, outcomes)
        self.assertEqual(result.pairs[0].assigned_rate, 40)
        self.assertEqual(result.injectors[0].balance.unassigned_rate, 60)

    def test_units_scale_common_rates_without_changing_shares(self):
        base = self.allocate()
        scale = 6.289810770432105
        changed = self.allocate([Injector(i.injector_id, i.net_rate*scale, i.seed_count) for i in self.injectors],
                                [Producer(p.producer_id, p.net_rate*scale) for p in self.producers],
                                rate_unit="bbl/day")
        for a, b in zip(changed.pairs, base.pairs):
            self.assertEqual((a.flow_fraction, a.exact_fraction), (b.flow_fraction, b.exact_fraction))
            self.assertAlmostEqual(a.assigned_rate, b.assigned_rate*scale, delta=1e-12)
            self.assertAlmostEqual(a.producer_factor, b.producer_factor, delta=1e-12)
        self.assertEqual(self.allocate(rate_unit="bbl/day").pairs, base.pairs)

    def test_invalid_shares_partitions_and_unknown_records(self):
        for numerator, denominator in ((-1, 2), (3, 2), (0, 0), (1, -1), (True, 2), (1, True), (.1, 1), (1, .5)):
            self.assertCode("invalid_weight", SeedWeight, "I", 0, numerator, denominator)
        self.assertCode("invalid_identity", SeedWeight, " ", 0, 1, 2)
        self.assertCode("invalid_seed_index", SeedWeight, "I", True, 1, 2)
        self.assertCode("invalid_seed_index", self.allocate, weights=[SeedWeight("I", 5, 1, 2)], outcomes=[])
        self.assertCode("unknown_injector", self.allocate, weights=[SeedWeight("X", 0, 1, 2)], outcomes=[])
        self.assertCode("unknown_producer", self.allocate, outcomes=[SeedTermination("I", 0, "arrived", "X")])
        self.assertCode("duplicate_well", self.allocate, injectors=self.injectors+self.injectors[:1])
        self.assertCode("ambiguous_role", self.allocate, injectors=[Injector("P1", 10, 1)], weights=[], outcomes=[])
        self.assertCode("invalid_record", self.allocate, weights=[None])
        self.assertCode("invalid_record", self.allocate, outcomes=2)
        self.assertCode("invalid_unit", self.allocate, rate_unit="m3/s")
        self.assertCode("invalid_rate_basis", self.allocate, rate_basis="surface")
        for bounds in ([0, .5, 1], [0, Fraction(1, 2), Fraction(1, 2)], [0, Fraction(1, 4), Fraction(1, 2)],
                       [0, Fraction(3, 4), Fraction(1, 2), 1], None):
            self.assertCode("invalid_partition", isolated_radial_partition, Injector("I", 80, 2), bounds,
                            rate_unit="m3/day", rate_basis="reservoir")
        self.assertCode("invalid_isolated_source", isolated_radial_partition, Injector("I", 0, 1), [0, 1],
                        rate_unit="m3/day", rate_basis="reservoir")
        self.assertCode("nonfinite_result", self.allocate, [Injector(i, 1e308, 1) for i in ("I", "J")],
                        [Producer("P", -1e308)], [SeedWeight(i, 0, 1, 1) for i in ("I", "J")],
                        [SeedTermination(i, 0, "arrived", "P") for i in ("I", "J")])
        self.assertCode("nonfinite_result", self.allocate, [Injector("I", 100, 1)], [Producer("P", -5e-324)],
                        [SeedWeight("I", 0, 1, 1)], [SeedTermination("I", 0, "arrived", "P")])
