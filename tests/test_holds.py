"""保管处展示遮罩 business behavior."""
from tests.support import ServiceCase


class HoldsTests(ServiceCase):
    def test_mask_sets_first_custodian_revision(self):
        response = self.call(
            'custody-visibility',
            {'area': 'T2',
             'tag': 'AC-19',
             'action': 'mask',
             'reason': 'owner_verification',
             'at': 103},
        )
        self.subset(response, {'revision': 1, 'visibility': 'masked'})

    def test_unmask_without_prior_verification_hold(self):
        self.reject(
            'custody-visibility',
            {'area': 'T2',
             'tag': 'AC-19',
             'action': 'unmask',
             'reason': 'custodian_confirmation',
             'at': 103},
            409,
            'business_rule',
        )

    def test_optimistic_hold_rejects_stale_revision(self):
        self.call(
            'custody-visibility',
            {'area': 'T2',
             'tag': 'AC-19',
             'action': 'mask',
             'reason': 'owner_verification',
             'at': 103},
        )
        self.reject(
            'custody-visibility',
            {'area': 'T2',
             'tag': 'AC-19',
             'action': 'unmask',
             'reason': 'custodian_confirmation',
             'at': 104},
            409,
            'business_rule',
        )

    def test_operator_unmask_denied(self):
        self.call(
            'custody-visibility',
            {'area': 'T2',
             'tag': 'AC-19',
             'action': 'mask',
             'reason': 'owner_verification',
             'at': 103},
        )
        self.reject(
            'custody-visibility',
            {'area': 'T2',
             'tag': 'AC-19',
             'action': 'unmask',
             'reason': 'custodian_confirmation',
             'at': 104,
             'expected': 1},
            403,
            'forbidden',
            'operator',
        )

    def test_custody_history_respects_asof(self):
        self.call(
            'custody-visibility',
            {'area': 'T2',
             'tag': 'AC-19',
             'action': 'mask',
             'reason': 'owner_verification',
             'at': 103},
        )
        response = self.call(
            'custody-history',
            {'area': 'T2', 'tag': 'AC-19', 'at': 102},
        )
        self.subset(response, {'visibility_events': []})

    def test_mask_cannot_backdate_before_arrival(self):
        self.reject(
            'custody-visibility',
            {'area': 'T2',
             'tag': 'AC-19',
             'action': 'mask',
             'reason': 'owner_verification',
             'at': 60},
            409,
            'business_rule',
        )

    def test_aging_report_only_lists_masks_older_than_threshold(self):
        self.call(
            'custody-visibility',
            {'area': 'T2',
             'tag': 'AC-19',
             'action': 'mask',
             'reason': 'owner_verification',
             'at': 103},
        )
        response = self.call(
            'aging-custody-disputes',
            {'area': 'T2', 'at': 110, 'minimum_age': 7},
        )
        self.subset(
            response,
            {'disputes': [{'tag': 'AC-19', 'age_seconds': 7}]},
        )

    def test_unmasked_dispute_disappears_from_queue(self):
        self.call(
            'custody-visibility',
            {'area': 'T2',
             'tag': 'AC-19',
             'action': 'mask',
             'reason': 'owner_verification',
             'at': 103},
        )
        self.call(
            'custody-visibility',
            {'area': 'T2',
             'tag': 'AC-19',
             'action': 'unmask',
             'reason': 'custodian_confirmation',
             'at': 104,
             'expected': 1},
        )
        response = self.call(
            'aging-custody-disputes',
            {'area': 'T2', 'at': 110},
        )
        self.subset(response, {'disputes': []})

