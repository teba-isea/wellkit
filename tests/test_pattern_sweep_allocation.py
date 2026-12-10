from dataclasses import astuple, FrozenInstanceError
import json
import math
from pathlib import Path
import unittest

from petro_methods import PetroMethodsError
from petro_methods._kernels.patterns.sweep_allocation import Injector, Producer, SeedTermination
from petro_methods._kernels.patterns.weighted_allocation import allocate_equal_seeds
from petro_methods._kernels.patterns.multiwell_time import seed_outcomes
from petro_methods._kernels.patterns.streamlines import RadialWell, trace_streamlines

FIXTURE = Path(__file__).resolve().parents[1] / "specs/cases/pattern-sweep-allocation.json"


class SweepAllocationTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(FIXTURE.read_text())
        self.injectors = [Injector(*row) for row in self.data["injectors"]]
        self.producers = [Producer(*row) for row in self.data["producers"]]
        self.terminations = [SeedTermination(*row) for row in self.data["terminations"]]

    def allocate(self, injectors=None, producers=None, terminations=None, **kwargs):
        return allocate_equal_seeds(self.injectors if injectors is None else injectors,
                              self.producers if producers is None else producers,
                              self.terminations if terminations is None else terminations,
                              **dict({"rate_unit": self.data["rate_unit"], "rate_basis": "reservoir"}, **kwargs))

    def assertCode(self, code, operation, *args, **kwargs):
        with self.assertRaises(PetroMethodsError) as error:
            operation(*args, **kwargs)
        self.assertEqual(error.exception.code, code)

    def test_analytic_fixture_through_public_api(self):
        result = self.allocate(iter(self.injectors), iter(self.producers), iter(self.terminations))
        self.assertEqual(result.rate_unit, self.data["rate_unit"])
        for actual, expected in zip(result.pairs, self.data["expected_pairs"]):
            self.assertEqual(astuple(actual)[:5], tuple(expected[:-1]))
            self.assertAlmostEqual(actual.producer_factor, expected[-1], delta=1e-12)
        self.assertEqual([astuple(row.balance) for row in result.injectors],
                         list(map(tuple, self.data["expected_injectors"])))
        for actual, expected in zip(result.producers, self.data["expected_producers"]):
            self.assertEqual(astuple(actual)[:-1], tuple(expected[:-1]))
            self.assertAlmostEqual(actual.producer_factor, expected[-1], delta=1e-12)
        self.assertEqual(result, self.allocate(reversed(self.injectors), reversed(self.producers),
                                               reversed(self.terminations)))

    def test_mass_closure_of_assigned_part_and_unassigned_remainder(self):
        result = self.allocate()
        for row in (i.balance for i in result.injectors):
            pairs = [p for p in result.pairs if p.injector_id == row.injector_id]
            self.assertEqual(sum(p.arrivals for p in pairs), row.arrived_seeds)
            self.assertEqual(sum(p.assigned_rate for p in pairs), row.assigned_rate)
            self.assertEqual(row.assigned_rate + row.unassigned_rate, row.net_rate)
            self.assertEqual(row.reported_seeds + row.missing_seeds, row.seed_count)
            self.assertEqual(row.arrived_seeds + row.terminated_seeds + row.incomplete_seeds,
                             row.reported_seeds)
        self.assertEqual(sum(p.assigned_rate for p in result.producers),
                         sum(i.balance.assigned_rate for i in result.injectors))
        self.assertEqual(sum(p.assigned_rate for p in result.producers), 80)
        self.assertEqual(sum(i.balance.unassigned_rate for i in result.injectors), 60)
        # Fractions use all declared seeds, not only observed or successful ones.
        self.assertEqual(result.pairs[0].flow_fraction, 3/10)
        self.assertNotEqual(result.pairs[0].flow_fraction, 3/5)
        self.assertNotEqual(result.pairs[0].flow_fraction, 3/8)

    def test_missing_and_incomplete_outcomes_never_renormalize(self):
        injector, producer = [Injector("I", 90, 3)], [Producer("P", -45)]
        arrived = [SeedTermination("I", 0, "arrived", "P")]
        missing = self.allocate(injector, producer, arrived)
        incomplete = self.allocate(injector, producer, arrived + [SeedTermination("I", 1, "incomplete")])
        terminated = self.allocate(injector, producer, arrived + [SeedTermination("I", 1, "terminated")])
        self.assertEqual(missing.pairs, incomplete.pairs)
        self.assertEqual(missing.pairs, terminated.pairs)
        self.assertEqual(missing.pairs[0].assigned_rate, 30)
        self.assertEqual(missing.injectors[0].balance.unassigned_rate, 60)
        self.assertEqual((missing.injectors[0].balance.missing_seeds, incomplete.injectors[0].balance.missing_seeds), (2, 1))
        with self.assertRaises(FrozenInstanceError):
            missing.pairs[0].arrivals = 2

    def test_signed_producer_rate_zero_unknown_and_factors_above_one(self):
        injector = [Injector("I", 100, 1)]
        arrived = [SeedTermination("I", 0, "arrived", "P")]
        for rate, factor in ((-20, 5), (0, None), (None, None)):
            result = self.allocate(injector, [Producer("P", rate)], arrived)
            self.assertEqual(result.pairs[0].assigned_rate, 100)
            self.assertEqual(result.pairs[0].producer_factor, factor)
            self.assertEqual(result.producers[0].producer_factor, factor)
            self.assertEqual(result.injectors[0].balance.unassigned_rate, 0)
        self.assertCode("invalid_rate_sign", Producer, "P", 1)
        self.assertCode("invalid_rate_sign", Injector, "I", -1, 1)
        zero = self.allocate([Injector("I", 0, 1)], [Producer("P", -20)], arrived)
        self.assertEqual((zero.pairs[0].flow_fraction, zero.pairs[0].assigned_rate,
                          zero.pairs[0].producer_factor), (1, 0, 0))

    def test_no_double_count_including_reclassified_or_other_target(self):
        row = self.terminations[0]
        for duplicate in (row, SeedTermination("I", 0, "arrived", "P2"),
                          SeedTermination("I", 0, "incomplete")):
            self.assertCode("duplicate_seed", self.allocate, terminations=self.terminations + [duplicate])
        self.assertCode("duplicate_well", self.allocate, injectors=self.injectors+self.injectors[:1])
        self.assertCode("duplicate_well", self.allocate, producers=self.producers+self.producers[:1])
        # Same seed index in different injectors is valid (present in fixture).
        self.assertEqual(self.allocate().injectors[1].balance.reported_seeds, 4)
        self.assertCode("ambiguous_role", self.allocate, [Injector("P1", 10, 1)], self.producers, [])

    def test_no_arrivals_empty_roles_and_cartesian_output(self):
        result = self.allocate(terminations=[])
        self.assertEqual(len(result.pairs), 4)
        self.assertTrue(all(p.arrivals == p.flow_fraction == p.assigned_rate == p.producer_factor == 0
                            for p in result.pairs))
        self.assertEqual([i.balance.unassigned_rate for i in result.injectors], [100, 40])
        self.assertEqual(self.allocate([], [], []).pairs, ())
        self.assertEqual(self.allocate([], self.producers, []).producers[0].assigned_rate, 0)
        self.assertEqual(self.allocate(self.injectors, [], []).injectors[0].balance.unassigned_rate, 100)

    def test_consistent_rate_conversion_preserves_factors_and_fractions(self):
        base = self.allocate()
        scale = 6.289810770432105
        changed = self.allocate([Injector(i.injector_id, i.net_rate*scale, i.seed_count) for i in self.injectors],
                                [Producer(p.producer_id, p.net_rate*scale) for p in self.producers],
                                rate_unit="bbl/day")
        for actual, expected in zip(changed.pairs, base.pairs):
            self.assertEqual(actual.flow_fraction, expected.flow_fraction)
            self.assertAlmostEqual(actual.producer_factor, expected.producer_factor, delta=1e-12)
            self.assertAlmostEqual(actual.assigned_rate, expected.assigned_rate*scale, delta=1e-12)
        self.assertEqual(self.allocate(rate_unit="bbl/day").pairs, base.pairs)
        # Nonbinary seed fractions still close to within floating-point tolerance.
        rows = [SeedTermination("I", n, "arrived", p) for n, p in enumerate(("A", "B", "C"))]
        result = self.allocate([Injector("I", 100, 3)], [Producer(p, -100) for p in ("A", "B", "C")], rows)
        balance = result.injectors[0].balance
        self.assertTrue(math.isclose(balance.assigned_rate + balance.unassigned_rate, balance.net_rate,
                                     rel_tol=1e-12, abs_tol=1e-12))

    def test_composition_with_public_streamline_api_and_cancelled_prefix(self):
        settings = dict(coordinate_space="projected", length_unit="m", rate_unit="m3/day",
                        bounds=(-5, -5, 20, 5), seed_count=2, seed_radius=1,
                        step=2, stop_radius=.5, max_steps=20, cancellation_tolerance=1e-12)
        wells = [RadialWell("I", 0, 0, 100), RadialWell("P", 10, 0, -100)]
        lines = trace_streamlines(wells, **settings).lines
        outcomes = seed_outcomes(lines)
        self.assertEqual([row.status for row in outcomes], ["arrived", "terminated"])
        result = self.allocate([Injector("I", 100, 2)], [Producer("P", -100)], outcomes)
        self.assertEqual((result.pairs[0].arrivals, result.pairs[0].flow_fraction,
                          result.pairs[0].assigned_rate, result.pairs[0].producer_factor), (1, .5, 50, .5))
        self.assertEqual(result.injectors[0].balance.unassigned_rate, 50)
        cancelled = trace_streamlines(wells, cancel=lambda: True, **settings)
        self.assertTrue(cancelled.cancelled)
        outcomes = seed_outcomes(cancelled.lines)
        self.assertEqual([row.status for row in outcomes], ["incomplete"])
        result = self.allocate([Injector("I", 100, 2)], [Producer("P", -100)], outcomes)
        self.assertEqual((result.injectors[0].balance.incomplete_seeds, result.injectors[0].balance.missing_seeds), (1, 1))
        self.assertEqual(result.injectors[0].balance.unassigned_rate, 100)

    def test_invalid_inputs_unregistered_arrivals_and_numeric_limits(self):
        for value in (True, "1", math.nan, math.inf, 10**1000):
            self.assertCode("invalid_rate", Injector, "I", value, 1)
            self.assertCode("invalid_rate", Producer, "P", value)
        self.assertCode("invalid_rate", Injector, "I", None, 1)
        for value in (0, -1, True, 1.0):
            self.assertCode("invalid_seed_count", Injector, "I", 1, value)
        for value in (-1, True, 1.0):
            self.assertCode("invalid_seed_index", SeedTermination, "I", value, "incomplete")
        self.assertCode("invalid_identity", Injector, " ", 1, 1)
        self.assertCode("invalid_identity", Producer, "", -1)
        self.assertCode("invalid_identity", SeedTermination, "I", 0, "arrived")
        self.assertCode("invalid_termination", SeedTermination, "I", 0, "other")
        self.assertCode("invalid_termination", SeedTermination, "I", 0, "incomplete", "P")
        self.assertCode("invalid_record", self.allocate, injectors=[{}])
        self.assertCode("invalid_record", self.allocate, terminations=2)
        self.assertCode("invalid_unit", self.allocate, rate_unit="unknown")
        self.assertCode("unknown_injector", self.allocate, terminations=[SeedTermination("X", 0, "incomplete")])
        self.assertCode("unknown_producer", self.allocate, terminations=[SeedTermination("I", 0, "arrived", "X")])
        self.assertCode("invalid_seed_index", self.allocate, terminations=[SeedTermination("I", 10, "incomplete")])
        self.assertCode("nonfinite_result", self.allocate, [Injector("I", 100, 1)], [Producer("P", -5e-324)],
                        [SeedTermination("I", 0, "arrived", "P")])
        self.assertCode("nonfinite_result", self.allocate, [Injector(i, 1e308, 1) for i in ("I", "J")],
                        [Producer("P", -1e308)], [SeedTermination(i, 0, "arrived", "P") for i in ("I", "J")])
        self.assertCode("invalid_limit", self.allocate, [Injector("I", 1, 10**6 + 1)], [], [])
        with self.assertRaises(TypeError):
            allocate_equal_seeds(self.injectors, self.producers, self.terminations)
