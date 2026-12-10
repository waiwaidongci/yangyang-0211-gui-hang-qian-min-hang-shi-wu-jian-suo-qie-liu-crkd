CREATE TABLE route_decisions (
    id INTEGER PRIMARY KEY,
    area TEXT NOT NULL REFERENCES airport_areas(area),
    decided_at INTEGER NOT NULL,
    preferred_source TEXT REFERENCES luggage_sources(source),
    chosen_source TEXT REFERENCES luggage_sources(source),
    central_head INTEGER NOT NULL,
    effective_head INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('primary','standby','unavailable')),
    CHECK(effective_head <= central_head),
    UNIQUE(area,decided_at)
);
CREATE TABLE route_rejections (
    decision_id INTEGER NOT NULL REFERENCES route_decisions(id) ON DELETE CASCADE,
    source TEXT NOT NULL REFERENCES luggage_sources(source),
    checkpoint INTEGER NOT NULL,
    reason TEXT NOT NULL,
    PRIMARY KEY(decision_id,source,reason)
);
CREATE INDEX route_timeline ON route_decisions(area,decided_at DESC);
