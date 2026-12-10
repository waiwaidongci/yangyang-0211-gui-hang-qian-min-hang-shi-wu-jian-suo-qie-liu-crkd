CREATE TABLE airport_areas (
    area TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    fresh_seconds INTEGER NOT NULL CHECK(fresh_seconds BETWEEN 10 AND 900),
    max_lag INTEGER NOT NULL CHECK(max_lag BETWEEN 0 AND 25),
    active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1))
);
CREATE TABLE luggage_sources (
    source TEXT PRIMARY KEY,
    area TEXT NOT NULL REFERENCES airport_areas(area),
    priority INTEGER NOT NULL CHECK(priority BETWEEN 0 AND 20),
    last_seen INTEGER,
    reported_cursor INTEGER NOT NULL DEFAULT 0,
    online INTEGER NOT NULL DEFAULT 1 CHECK(online IN (0,1)),
    config_version INTEGER NOT NULL DEFAULT 1,
    UNIQUE(area,priority)
);
CREATE TABLE source_observations (
    source TEXT NOT NULL REFERENCES luggage_sources(source),
    observed_at INTEGER NOT NULL,
    reported_cursor INTEGER NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('up','down')),
    PRIMARY KEY(source,observed_at)
);
CREATE INDEX observed_state_history ON source_observations(source,observed_at DESC);
