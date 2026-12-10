"""Connect authenticated command names to the service's domain operations."""
from domain import sources, ledger, routing, holds, finding, tickets

ALL = ("viewer", "operator", "admin")
TEAM = ("operator", "admin")
ADMIN = ("admin",)

OPERATIONS = {
    'register-area': (sources.register_area, ADMIN),
    'area-policy': (sources.revise_area, ADMIN),
    'register-replica': (sources.register, ADMIN),
    'replica-probe': (sources.probe, TEAM),
    'area-replicas': (sources.inspect, ALL),
    'replica-transition-report': (sources.transition_report, TEAM),
    'record-found-item': (ledger.append, TEAM),
    'source-event': (ledger.fingerprint, TEAM),
    'accept-replication': (ledger.acknowledge, TEAM),
    'replication-cursor': (ledger.contiguous_status, TEAM),
    'replay-replica-window': (ledger.replay_window, TEAM),
    'check-luggage-route': (routing.choose, ALL),
    'record-cutover': (routing.save, TEAM),
    'cutover-timeline': (routing.timeline, TEAM),
    'route-freshness-preview': (routing.compare_clock, TEAM),
    'custody-visibility': (holds.set_hold, TEAM),
    'custody-history': (holds.claim_history, TEAM),
    'aging-custody-disputes': (holds.open_disputes, TEAM),
    'inspect-custody-evidence': (holds.check_evidence, TEAM),
    'find-luggage': (finding.search, ALL),
    'luggage-queue-load': (finding.load, TEAM),
    'luggage-interval-load': (finding.interval_load, TEAM),
    'preview-luggage-query': (finding.describe_request, ALL),
    'open-finding-ticket': (tickets.open_ticket, TEAM),
    'finding-ticket': (tickets.show, ALL),
    'finding-ticket-ledger': (tickets.ledger, TEAM),
}

NO_REPLAY = frozenset(['area-policy',
 'replica-probe',
 'area-replicas',
 'replica-transition-report',
 'record-found-item',
 'source-event',
 'accept-replication',
 'replication-cursor',
 'replay-replica-window',
 'check-luggage-route',
 'record-cutover',
 'cutover-timeline',
 'route-freshness-preview',
 'custody-visibility',
 'custody-history',
 'aging-custody-disputes',
 'inspect-custody-evidence',
 'find-luggage',
 'luggage-queue-load',
 'luggage-interval-load',
 'preview-luggage-query',
 'finding-ticket',
 'finding-ticket-ledger'])
