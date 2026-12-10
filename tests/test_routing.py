"""切流决策与预警 business behavior."""
from tests.support import ServiceCase


class RoutingTests(ServiceCase):
    def test_recent_primary_selected(self):
        response = self.call('check-luggage-route', {'area': 'T2', 'at': 101})
        self.subset(
            response,
            {'source': 'east', 'status': 'primary', 'watermark': 2},
        )

    def test_probe_from_future_cannot_route(self):
        response = self.call('check-luggage-route', {'area': 'T2', 'at': 99})
        self.subset(response, {'status': 'unavailable', 'watermark': 0})

    def test_stale_primary_and_gapped_standby_degrade(self):
        response = self.call('check-luggage-route', {'area': 'T2', 'at': 161})
        self.subset(response, {'status': 'unavailable', 'source': None})

    def test_same_clock_receipt_is_rejected(self):
        self.call('record-cutover', {'area': 'T2', 'at': 101})
        self.reject(
            'record-cutover',
            {'area': 'T2', 'at': 101},
            409,
            'business_rule',
        )

    def test_cutover_retains_evidence(self):
        self.call('record-cutover', {'area': 'T2', 'at': 101})
        response = self.call('cutover-timeline', {'area': 'T2'})
        self.subset(
            response,
            {'decisions': [{'chosen_source': 'east', 'effective_head': 2}]},
        )

    def test_deactivate_area_forces_unavailable(self):
        self.call('area-policy', {'area': 'T2', 'active': 0})
        response = self.call('check-luggage-route', {'area': 'T2', 'at': 101})
        self.subset(response, {'status': 'unavailable'})

    def test_freshness_preview_marks_clock_based_loss(self):
        response = self.call(
            'route-freshness-preview',
            {'area': 'T2', 'first': 100, 'second': 161},
        )
        self.subset(
            response,
            {'source_changed': True,
             'delivered_watermark_delta': -2,
             'at_second': {'status': 'unavailable'}},
        )

    def test_preview_disallows_reversed_clock_range(self):
        self.reject(
            'route-freshness-preview',
            {'area': 'T2', 'first': 101, 'second': 100},
            400,
            'invalid_input',
        )

