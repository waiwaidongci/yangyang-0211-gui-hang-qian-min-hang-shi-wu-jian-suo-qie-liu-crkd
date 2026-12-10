CREATE TABLE finding_tickets (
    area TEXT NOT NULL REFERENCES airport_areas(area),
    ticket INTEGER NOT NULL CHECK(ticket>0),
    opened_at INTEGER NOT NULL,
    first_tag TEXT NOT NULL,
    second_tag TEXT NOT NULL,
    PRIMARY KEY(area,ticket),
    CHECK(first_tag<>second_tag)
);
CREATE UNIQUE INDEX finding_ticket_first_tag ON finding_tickets(area,first_tag);
CREATE UNIQUE INDEX finding_ticket_second_tag ON finding_tickets(area,second_tag);
