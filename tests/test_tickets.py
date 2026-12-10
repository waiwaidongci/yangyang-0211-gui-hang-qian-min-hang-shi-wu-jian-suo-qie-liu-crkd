"""双签寻物单 business behavior."""
import tracemalloc

from domain import ledger
from runtime.storage import transaction
from tests.support import ServiceCase

BATCH = 256
TICKETS = BATCH // 2
MEMORY_LIMIT = 96 * 1024


class TicketCase(ServiceCase):
    def setUp(self):
        super().setUp()
        with transaction(self.db) as conn:
            for number in range(1, BATCH + 1):
                ledger.append(conn, {
                    "area": "T2",
                    "sequence": 2 + number,
                    "tag": f"BX-{number:03d}",
                    "category": "case",
                    "color": "red" if number % 2 else "blue",
                    "note": f"Same-moment batch case {number}",
                    "found_at": 100,
                }, "operator")

    def open(self, at=300):
        return self.call('open-finding-ticket', {'area': 'T2', 'at': at})

    def count(self, sql):
        with transaction(self.db, write=False) as conn:
            return conn.execute(sql).fetchone()[0]

    def event_count(self):
        return self.count("SELECT count(*) FROM service_events")

    def ticket_count(self):
        return self.count("SELECT count(*) FROM finding_tickets")


class PairingTests(TicketCase):
    def test_batch_pairs_cover_every_case_exactly_once(self):
        seen = {}
        for number in range(1, TICKETS + 1):
            response = self.open(at=300 + number)
            self.assertEqual(response['ticket'], number)
            self.assertEqual(response['pairing'], 'same_color')
            self.assertEqual(response['shelf_trips'], 1)
            tags = [slot['tag'] for slot in response['slots']]
            self.assertEqual(len(set(tags)), 2)
            self.assertEqual(sorted(tags), sorted(response['fetch']))
            for tag in tags:
                seen[tag] = seen.get(tag, 0) + 1
        self.assertEqual(len(seen), BATCH)
        self.assertEqual(set(seen.values()), {1})
        self.assertIn('BX-256', seen)

    def test_open_beyond_stock_is_rejected(self):
        for number in range(TICKETS):
            self.open(at=300 + number)
        self.reject('open-finding-ticket', {'area': 'T2', 'at': 999}, 409, 'business_rule')
        self.assertEqual(self.ticket_count(), TICKETS)

    def test_mixed_pair_when_a_color_runs_odd(self):
        self.call('register-area', {'area': 'T9', 'label': 'Ninth terminal', 'fresh_seconds': 60, 'max_lag': 0})
        with transaction(self.db) as conn:
            for sequence, (tag, color) in enumerate(
                    [('C-1', 'blue'), ('C-2', 'blue'), ('C-3', 'blue'), ('C-4', 'red'), ('C-5', 'red')], start=1):
                ledger.append(conn, {'area': 'T9', 'sequence': sequence, 'tag': tag, 'category': 'case',
                                     'color': color, 'note': 'Odd stock', 'found_at': 50}, 'operator')
        first = self.call('open-finding-ticket', {'area': 'T9', 'at': 60})
        self.subset(first, {'pairing': 'same_color', 'fetch': ['C-1', 'C-2']})
        second = self.call('open-finding-ticket', {'area': 'T9', 'at': 61})
        self.subset(second, {'pairing': 'mixed', 'shelf_trips': 2, 'fetch': ['C-3', 'C-4']})
        self.reject('open-finding-ticket', {'area': 'T9', 'at': 62}, 409, 'business_rule')

    def test_viewer_cannot_open_a_ticket(self):
        self.reject('open-finding-ticket', {'area': 'T2', 'at': 300}, 403, 'forbidden', role='viewer')


class RetryTests(TicketCase):
    def test_retry_by_number_only_adds_audit_entries(self):
        first = self.open()
        before = self.event_count()
        for _ in range(3):
            again = self.call('finding-ticket', {'area': 'T2', 'ticket': 1})
            self.assertEqual(again, first)
        self.assertEqual(self.event_count(), before + 3)
        self.assertEqual(self.ticket_count(), 1)
        followup = self.open(at=301)
        self.assertEqual(followup['ticket'], 2)
        self.assertNotEqual(followup['fetch'], first['fetch'])

    def test_late_reclaim_marks_only_that_slot(self):
        first = self.open()
        claimed, kept = first['fetch']
        with transaction(self.db) as conn:
            ledger.append(conn, {'area': 'T2', 'sequence': 259, 'tag': claimed, 'category': 'case',
                                 'color': 'blue', 'note': 'Late reclaim at the desk',
                                 'found_at': 400, 'kind': 'reclaimed'}, 'operator')
        view = self.call('finding-ticket', {'area': 'T2', 'ticket': 1})
        self.assertEqual(view['slots'][0], {'slot': 1, 'state': 'claimed'})
        self.assertEqual(view['slots'][1],
                         {'slot': 2, 'state': 'on_shelf', 'tag': kept, 'color': 'blue'})
        self.assertEqual(view['fetch'], [kept])
        self.assertEqual(self.ticket_count(), 1)

    def test_same_idempotency_key_replays_the_first_ticket(self):
        first = self.call('open-finding-ticket', {'area': 'T2', 'at': 300}, key='counter-retry-1')
        replay = self.call('open-finding-ticket', {'area': 'T2', 'at': 300}, key='counter-retry-1')
        self.assertEqual(replay, first)
        self.assertEqual(self.ticket_count(), 1)
        followup = self.open(at=301)
        self.assertEqual(followup['ticket'], 2)

    def test_unknown_ticket_number_is_not_found(self):
        self.reject('finding-ticket', {'area': 'T2', 'ticket': 9}, 404, 'not_found')


class ReconciliationTests(TicketCase):
    def test_ledger_reports_full_coverage_after_the_batch(self):
        empty = self.call('finding-ticket-ledger', {'area': 'T2'})
        self.subset(empty, {'tickets': 0, 'assigned': 0, 'unassigned_on_shelf': BATCH, 'complete': False})
        for number in range(TICKETS):
            self.open(at=300 + number)
        report = self.call('finding-ticket-ledger', {'area': 'T2'})
        self.subset(report, {'tickets': TICKETS, 'assigned': BATCH,
                             'unassigned_on_shelf': 0, 'unassigned_tags': [], 'complete': True})

    def test_memory_increment_per_ticket_stays_bounded(self):
        self.open(at=290)
        tracemalloc.start()
        try:
            for number in range(2, TICKETS + 1):
                before = tracemalloc.get_traced_memory()[0]
                tracemalloc.reset_peak()
                self.open(at=290 + number)
                _, peak = tracemalloc.get_traced_memory()
                self.assertLessEqual(peak - before, MEMORY_LIMIT,
                                     f'ticket {number} used {peak - before} bytes')
        finally:
            tracemalloc.stop()
