CREATE TABLE found_item_events (
    area TEXT NOT NULL REFERENCES airport_areas(area),
    sequence INTEGER NOT NULL CHECK(sequence>0),
    tag TEXT NOT NULL,
    category TEXT NOT NULL,
    color TEXT NOT NULL,
    note TEXT NOT NULL,
    found_at INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('found','reclaimed')),
    fingerprint TEXT NOT NULL,
    PRIMARY KEY(area,sequence)
);
CREATE INDEX luggage_event_history ON found_item_events(area,tag,sequence DESC);
CREATE TABLE replica_receipts (
    source TEXT NOT NULL REFERENCES luggage_sources(source),
    area TEXT NOT NULL,
    sequence INTEGER NOT NULL,
    fingerprint TEXT NOT NULL,
    PRIMARY KEY(source,sequence),
    FOREIGN KEY(area,sequence) REFERENCES found_item_events(area,sequence)
);
CREATE TABLE replica_checkpoints (
    source TEXT PRIMARY KEY REFERENCES luggage_sources(source),
    contiguous INTEGER NOT NULL CHECK(contiguous>=0)
);
CREATE INDEX source_seen_sequence ON replica_receipts(source,sequence DESC);
