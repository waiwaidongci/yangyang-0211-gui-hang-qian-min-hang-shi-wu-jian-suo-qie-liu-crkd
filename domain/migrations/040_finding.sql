CREATE TABLE luggage_searches (
    id INTEGER PRIMARY KEY,
    area TEXT NOT NULL REFERENCES airport_areas(area),
    decided_at INTEGER NOT NULL,
    route_status TEXT NOT NULL CHECK(route_status IN ('primary','standby','unavailable')),
    replica TEXT REFERENCES luggage_sources(source),
    replica_watermark INTEGER NOT NULL,
    matched INTEGER NOT NULL,
    suppressed INTEGER NOT NULL,
    search_state TEXT NOT NULL CHECK(search_state IN ('found','no_match','unavailable','needs_details'))
);
CREATE INDEX luggage_queries_clock ON luggage_searches(area,decided_at);
CREATE VIEW luggage_search_load AS
    SELECT area, replica, route_status, search_state, count(*) AS requests,
           sum(matched) AS items_returned, sum(suppressed) AS items_withheld
    FROM luggage_searches GROUP BY area,replica,route_status,search_state;
