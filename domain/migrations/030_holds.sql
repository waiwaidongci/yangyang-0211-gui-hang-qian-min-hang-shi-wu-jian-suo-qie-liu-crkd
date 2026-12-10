CREATE TABLE luggage_holds (
    area TEXT NOT NULL REFERENCES airport_areas(area),
    tag TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK(revision>=1),
    action TEXT NOT NULL CHECK(action IN ('mask','unmask')),
    reason TEXT NOT NULL,
    actor_role TEXT NOT NULL,
    effective_at INTEGER NOT NULL,
    recorded_sequence INTEGER NOT NULL,
    PRIMARY KEY(area,tag,revision),
    FOREIGN KEY(area,recorded_sequence) REFERENCES found_item_events(area,sequence)
);
CREATE INDEX luggage_hold_asof ON luggage_holds(area,tag,effective_at DESC,revision DESC);
CREATE VIEW last_luggage_hold AS
    SELECT entry.* FROM luggage_holds entry
    WHERE NOT EXISTS (
        SELECT 1 FROM luggage_holds next
        WHERE next.area=entry.area AND next.tag=entry.tag AND next.revision>entry.revision
    );
