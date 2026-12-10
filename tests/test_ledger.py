"""机坪事件与水位 business behavior."""
from tests.support import ServiceCase


class LedgerTests(ServiceCase):
    def test_primary_replica_ack_is_contiguous(self):
        response = self.call('replication-cursor', {'source': 'east'})
        self.subset(response, {'contiguous': 2, 'next_missing': None})

    def test_gapped_replica_exposes_safe_prefix(self):
        response = self.call('replication-cursor', {'source': 'west'})
        self.subset(response, {'contiguous': 0, 'next_missing': 1})

    def test_unknown_central_event_not_acknowledgeable(self):
        self.reject(
            'accept-replication',
            {'source': 'west', 'sequence': 3, 'fingerprint': 'unknown'},
            404,
            'not_found',
        )

    def test_corrupt_fingerprint_is_rejected(self):
        self.reject(
            'accept-replication',
            {'source': 'east', 'sequence': 1, 'fingerprint': 'damaged'},
            409,
            'business_rule',
        )

    def test_central_gap_is_rejected(self):
        self.reject(
            'record-found-item',
            {'area': 'T2',
             'sequence': 4,
             'tag': 'QR-11',
             'category': 'other',
             'color': 'amber',
             'note': 'Tag fallen',
             'found_at': 90},
            409,
            'business_rule',
        )

    def test_reclaim_requires_open_item(self):
        self.reject(
            'record-found-item',
            {'area': 'T2',
             'sequence': 3,
             'tag': 'QR-11',
             'category': 'other',
             'color': 'amber',
             'note': 'Closed',
             'found_at': 90,
             'kind': 'reclaimed'},
            409,
            'business_rule',
        )

    def test_replay_window_lists_only_missing_events(self):
        response = self.call(
            'replay-replica-window',
            {'source': 'west', 'limit': 1},
        )
        self.subset(
            response,
            {'missing': [{'sequence': 1, 'tag': 'AC-19'}],
             'resume_after': 1},
        )

    def test_completed_prefix_has_no_replay_work(self):
        response = self.call('replay-replica-window', {'source': 'east'})
        self.subset(response, {'start': 2, 'missing': [], 'resume_after': None})

