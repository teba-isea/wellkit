import json
import math
from dataclasses import FrozenInstanceError
from datetime import date, datetime, timezone
from pathlib import Path
import unittest

from petro_methods.typewell.events import EventError, NumericEvent, fill_events

FIXTURE = Path(__file__).resolve().parents[1] / 'specs/cases/typewell-events.json'
MODES = ('none', 'forward', 'backward', 'next_then_previous', 'linear')


class EventTests(unittest.TestCase):
    def setUp(self):
        self.events = [NumericEvent('A', datetime(2024, 1, 1), 0),
                       NumericEvent('A', datetime(2024, 1, 3), 12)]
        self.queries = [date(2024, 1, day) for day in (1, 2, 3)]

    def call(self, events=None, queries=None, **kwargs):
        return fill_events(self.events if events is None else events,
                           self.queries if queries is None else queries,
                           **({'completion_ids': ['A'], 'mode': 'linear'} | kwargs))

    def assertCode(self, code, **kwargs):
        with self.assertRaises(EventError) as caught:
            self.call(**kwargs)
        self.assertEqual(caught.exception.code, code)

    def test_synthetic_fixture_all_modes(self):
        data = json.loads(FIXTURE.read_text())
        events = [NumericEvent(c, datetime.fromisoformat(t), v) for c, t, v in data['events']]
        queries = [date.fromisoformat(q) for q in data['queries']]
        for case in data['cases']:
            with self.subTest(mode=case['mode']):
                result = fill_events(iter(events), iter(queries),
                                     completion_ids=data['completion_ids'], mode=case['mode'])
                self.assertEqual([r.value for r in result if r.completion_id == 'A'], case['expected_A'])
                self.assertEqual([r.value for r in result if r.completion_id == 'B'], data['expected_B'])
                self.assertEqual([(r.completion_id, r.date) for r in result],
                                 [(c, d) for c in ['A', 'B'] for d in queries])
                self.assertEqual(result, fill_events(reversed(events), reversed(queries),
                                                    completion_ids=['B', 'A'], mode=case['mode']))

    def test_exact_matches_zero_and_precedence(self):
        expected_middle = {'none': None, 'forward': 0, 'backward': 12,
                           'next_then_previous': 12, 'linear': 6}
        for mode in MODES:
            rows = self.call(mode=mode)
            self.assertEqual([r.value for r in rows], [0, expected_middle[mode], 12])
        with self.assertRaises(FrozenInstanceError):
            self.call()[0].value = 9

    def test_empty_and_null_only_completions(self):
        for events in ([], [NumericEvent('A', datetime(2024, 1, 2), None)]):
            for mode in MODES:
                self.assertEqual([r.value for r in self.call(events=events, mode=mode)], [None] * 3)
        self.assertEqual(self.call(queries=[]), ())
        # Null after last value does not erase it; linear never extrapolates.
        events = self.events + [NumericEvent('A', datetime(2024, 1, 4), None)]
        query = [date(2024, 1, 5)]
        for mode, expected in [('forward', 12), ('backward', None),
                               ('next_then_previous', 12), ('linear', None), ('none', None)]:
            self.assertEqual(self.call(events, query, mode=mode)[0].value, expected)

    def test_distinct_times_same_day_and_temporal_distance(self):
        events = [NumericEvent('A', datetime(2024, 1, 1, 18), -8),
                  NumericEvent('A', datetime(2024, 1, 1, 23), 0),
                  NumericEvent('A', datetime(2024, 1, 2, 3), 16)]
        self.assertEqual(self.call(events, [date(2024, 1, 2)])[0].value, 4)
        self.assertEqual(self.call(events, [date(2024, 1, 2)], mode='forward')[0].value, 0)
        self.assertEqual(self.call(events, [date(2024, 1, 2)], mode='backward')[0].value, 16)
        # Microseconds, rather than record index or whole-day distance.
        events = [NumericEvent('A', datetime(2024, 1, 1, 23, 59, 59, 999999), 0),
                  NumericEvent('A', datetime(2024, 1, 2, 0, 0, 0, 3), 8)]
        self.assertAlmostEqual(self.call(events, [date(2024, 1, 2)])[0].value, 2, delta=1e-15)

    def test_month_queries_are_points_and_do_not_compress_gaps(self):
        events = [NumericEvent('A', datetime(2024, 1, 1), 0),
                  NumericEvent('A', datetime(2024, 4, 1), 91)]
        queries = [date(2024, 1, 1), date(2024, 2, 1), date(2024, 4, 1)]
        self.assertEqual([r.value for r in self.call(events, queries)], [0, 31, 91])
        self.assertEqual([r.date for r in self.call(events, queries)], queries)
        # Single numeric event: exact works in every mode, interpolation has no bracket elsewhere.
        event = events[:1]
        self.assertEqual([r.value for r in self.call(event, queries)], [0, None, None])

    def test_duplicate_policy_and_unknown_completion(self):
        for duplicate in (self.events[0], NumericEvent('A', self.events[0].at, None)):
            self.assertCode('duplicate_event', events=self.events + [duplicate])
        self.assertCode('duplicate_query', queries=self.queries + self.queries[:1])
        self.assertCode('duplicate_completion', completion_ids=['A', 'A'])
        self.assertCode('unknown_completion', completion_ids=['B'])
        self.assertCode('empty_completions', completion_ids=[])

    def test_type_and_numeric_validation(self):
        self.assertCode('invalid_mode', mode='interpolate_then_backfill')
        self.assertCode('invalid_event', events=[None])
        for identity in ('', ' ', 1, None):
            self.assertCode('invalid_completion', completion_ids=[identity])
            self.assertCode('invalid_completion', events=[NumericEvent(identity, datetime(2024, 1, 1), 1)])
        for instant in (None, '2024-01-01', date(2024, 1, 1), datetime(2024, 1, 1, tzinfo=timezone.utc)):
            self.assertCode('invalid_time', events=[NumericEvent('A', instant, 1)])
        for query in (None, '2024-01-01', datetime(2024, 1, 1)):
            self.assertCode('invalid_query', queries=[query])
        for value in (True, '2', math.nan, math.inf, -math.inf, 10**1000):
            self.assertCode('invalid_value', events=[NumericEvent('A', datetime(2024, 1, 1), value)])
        # Inputs are fully validated even with no output queries.
        self.assertCode('invalid_event', events=[None], queries=[])

    def test_extremes_and_no_mutation(self):
        copy = self.events[:]
        self.call()
        self.assertEqual(copy, self.events)
        events = [NumericEvent('A', datetime(2024, 1, 1), -1e308),
                  NumericEvent('A', datetime(2024, 1, 3), 1e308)]
        self.assertEqual(self.call(events)[1].value, 0)
        events = [NumericEvent('A', datetime.min, 0), NumericEvent('A', datetime.max, 10)]
        rows = self.call(events, [date.min, date.max])
        self.assertEqual(rows[0].value, 0)
        self.assertTrue(0 < rows[1].value <= 10)


if __name__ == '__main__':
    unittest.main()
