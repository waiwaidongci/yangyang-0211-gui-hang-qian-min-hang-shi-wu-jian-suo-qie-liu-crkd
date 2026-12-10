"""寻物命中与审查 business behavior."""
from tests.support import ServiceCase


class FindingTests(ServiceCase):
    def test_weighted_category_and_color_match(self):
        response = self.call(
            'find-luggage',
            {'area': 'T2', 'at': 101, 'query': 'blue backpack'},
        )
        self.subset(
            response,
            {'state': 'found', 'matches': [{'tag': 'AC-19', 'score': 7}]},
        )

    def test_dirty_search_returns_details_request(self):
        response = self.call(
            'find-luggage',
            {'area': 'T2',
             'at': 101,
             'query': ['blue'],
             'category': 'invalid'},
        )
        self.subset(response, {'state': 'needs_details', 'matches': []})

    def test_stale_route_returns_no_cached_matches(self):
        response = self.call(
            'find-luggage',
            {'area': 'T2', 'at': 200, 'query': 'blue'},
        )
        self.subset(response, {'state': 'unavailable', 'matches': []})

    def test_hold_suppresses_existing_index_candidate(self):
        self.call(
            'custody-visibility',
            {'area': 'T2',
             'tag': 'AC-19',
             'action': 'mask',
             'reason': 'owner_verification',
             'at': 103},
        )
        response = self.call(
            'find-luggage',
            {'area': 'T2', 'at': 104, 'query': 'blue'},
        )
        self.subset(response, {'state': 'no_match', 'matches': []})

    def test_unicode_normalization_keeps_exact_color(self):
        response = self.call(
            'find-luggage',
            {'area': 'T2', 'at': 104, 'query': 'ＢＬＵＥ'},
        )
        self.subset(response, {'state': 'found', 'matches': [{'tag': 'AC-19'}]})

    def test_reclaim_rechecks_primary_ledger(self):
        self.call(
            'record-found-item',
            {'area': 'T2',
             'sequence': 3,
             'tag': 'AC-19',
             'category': 'backpack',
             'color': 'blue',
             'note': 'Returned at desk',
             'found_at': 105,
             'kind': 'reclaimed'},
        )
        self.call('area-policy', {'area': 'T2', 'max_lag': 1})
        response = self.call(
            'find-luggage',
            {'area': 'T2', 'at': 105, 'query': 'blue'},
        )
        self.subset(response, {'state': 'no_match', 'watermark': 2})

    def test_query_preview_normalizes_and_deduplicates(self):
        response = self.call(
            'preview-luggage-query',
            {'area': 'T2', 'query': 'Blue blue  Ｂｌｕｅ', 'category': 'other'},
        )
        self.subset(
            response,
            {'terms': ['blue'],
             'category': 'other',
             'action': 'search_ready'},
        )

    def test_mask_applies_to_explicitly_backdated_search(self):
        self.call(
            'custody-visibility',
            {'area': 'T2',
             'tag': 'AC-19',
             'action': 'mask',
             'reason': 'owner_verification',
             'at': 103},
        )
        response = self.call(
            'find-luggage',
            {'area': 'T2', 'at': 101, 'query': 'blue'},
        )
        self.subset(response, {'state': 'no_match', 'matches': []})

    def test_empty_service_interval_has_zero_activity(self):
        response = self.call(
            'luggage-interval-load',
            {'area': 'T2', 'start': 100, 'stop': 105},
        )
        self.subset(
            response,
            {'sources': [], 'summary': {'requests': 0, 'unavailable': 0}},
        )

