"""站区与副本台账 business behavior."""
from tests.support import ServiceCase


class SourcesTests(ServiceCase):
    def test_registered_priority_is_deterministic(self):
        response = self.call('area-replicas', {'area': 'T2'})
        self.subset(
            response,
            {'replicas': [{'source': 'east', 'priority': 0},
                          {'source': 'west', 'priority': 1}]},
        )

    def test_old_probe_cannot_reopen_stopped_replica(self):
        self.call(
            'replica-probe',
            {'source': 'east', 'at': 102, 'cursor': 2, 'up': 0},
        )
        response = self.call(
            'replica-probe',
            {'source': 'east', 'at': 101, 'cursor': 2, 'up': 1},
        )
        self.subset(response, {'state': 'ignored_old_probe'})

    def test_same_clock_conflicting_observation(self):
        self.reject(
            'replica-probe',
            {'source': 'east', 'at': 100, 'cursor': 2, 'up': 0},
            409,
            'business_rule',
        )

    def test_a_new_probe_cannot_lower_cursor(self):
        self.reject(
            'replica-probe',
            {'source': 'east', 'at': 101, 'cursor': 1, 'up': 1},
            409,
            'business_rule',
        )

    def test_inactive_area_rejects_source(self):
        self.call('area-policy', {'area': 'T2', 'active': 0})
        self.reject(
            'register-replica',
            {'source': 'north', 'area': 'T2', 'priority': 4},
            409,
            'business_rule',
        )

    def test_source_does_not_move_between_areas(self):
        self.call(
            'register-area',
            {'area': 'T1',
             'label': 'Terminal One',
             'fresh_seconds': 60,
             'max_lag': 1},
        )
        self.reject(
            'register-replica',
            {'source': 'east', 'area': 'T1', 'priority': 0},
            409,
            'business_rule',
        )

    def test_uptime_reports_unknown_before_first_probe(self):
        self.call(
            'replica-probe',
            {'source': 'east', 'at': 105, 'cursor': 2, 'up': 0},
        )
        response = self.call(
            'replica-transition-report',
            {'source': 'east', 'start': 98, 'until': 111},
        )
        self.subset(response, {'seconds': {'unknown': 2, 'up': 5, 'down': 6}})

    def test_heartbeat_repeats_do_not_create_transitions(self):
        self.call(
            'replica-probe',
            {'source': 'east', 'at': 104, 'cursor': 2, 'up': 1},
        )
        response = self.call(
            'replica-transition-report',
            {'source': 'east', 'start': 100, 'until': 110},
        )
        self.subset(
            response,
            {'seconds': {'unknown': 0, 'up': 10, 'down': 0},
             'transitions': []},
        )

