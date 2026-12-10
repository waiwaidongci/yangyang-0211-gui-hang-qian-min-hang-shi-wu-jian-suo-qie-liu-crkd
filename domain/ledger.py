"""Append the central item ledger and calculate the usable replica prefix."""
from hashlib import sha256
import json

from domain.fields import integer, label, lookup, text
from domain.sources import area_record, source_record
from runtime.errors import BusinessError

CATEGORIES = ("case","backpack","coat","device","other")


def head(conn, area):
    return conn.execute("SELECT coalesce(max(sequence),0) FROM found_item_events WHERE area=?",(area,)).fetchone()[0]


def lived(conn, area, tag):
    return conn.execute(
        "SELECT * FROM found_item_events WHERE area=? AND tag=? ORDER BY sequence DESC LIMIT 1",
        (area,tag),
    ).fetchone()


def append(conn, body, role=None):
    area = area_record(conn,text(body,"area"))
    index = integer(body,"sequence",minimum=1)
    tag = text(body,"tag",limit=28).upper()
    category = label(body,"category",CATEGORIES)
    color = text(body,"color",limit=20).casefold()
    note = text(body,"note",limit=240)
    found_at = integer(body,"found_at",minimum=1)
    kind = label(body,"kind",("found","reclaimed"),default="found")
    event = (area["area"],index,tag,category,color,note,found_at,kind)
    digest = sha256(json.dumps(event,ensure_ascii=False).encode()).hexdigest()
    known = conn.execute(
        "SELECT fingerprint FROM found_item_events WHERE area=? AND sequence=?",event[:2],
    ).fetchone()
    if known:
        if known["fingerprint"] != digest:
            raise BusinessError("Sequence refers to a different item event")
        return {"sequence":index,"fingerprint":digest,"state":"unchanged"}
    if not area["active"] or index != head(conn,area["area"])+1:
        raise BusinessError("Events require the next sequence in an active area")
    prior = lived(conn,area["area"],tag)
    if kind=="reclaimed" and (prior is None or prior["kind"]=="reclaimed"):
        raise BusinessError("No open item to reclaim")
    if prior and found_at < prior["found_at"]:
        raise BusinessError("Item event predates its own prior state")
    conn.execute("INSERT INTO found_item_events VALUES(?,?,?,?,?,?,?,?,?)",(*event,digest))
    return {"sequence":index,"fingerprint":digest,"state":kind}


def event_at(conn, area, sequence):
    return lookup(conn,"SELECT * FROM found_item_events WHERE area=? AND sequence=?",(area,sequence),
                  missing="Event is absent from the originating ledger")


def frontier(conn, source):
    row = conn.execute("SELECT contiguous FROM replica_checkpoints WHERE source=?",(source,)).fetchone()
    return row[0] if row else 0


def acknowledge(conn, body, role=None):
    replica = source_record(conn,text(body,"source"))
    sequence = integer(body,"sequence",minimum=1)
    event = event_at(conn,replica["area"],sequence)
    fingerprint = text(body,"fingerprint",limit=64)
    if fingerprint != event["fingerprint"]:
        raise BusinessError("Replica payload failed source event verification")
    conn.execute("INSERT OR IGNORE INTO replica_receipts VALUES(?,?,?,?)",
                 (replica["source"],replica["area"],sequence,fingerprint))
    contiguous = frontier(conn,replica["source"])
    for receipt in conn.execute(
        "SELECT sequence FROM replica_receipts WHERE source=? AND sequence>? ORDER BY sequence",
        (replica["source"],contiguous),
    ):
        if receipt["sequence"]!=contiguous+1:
            break
        contiguous += 1
    conn.execute(
        "INSERT INTO replica_checkpoints VALUES(?,?) ON CONFLICT(source) DO UPDATE SET contiguous=excluded.contiguous",
        (replica["source"],contiguous),
    )
    return {"source":replica["source"],"contiguous":contiguous,"accepted":sequence}


def fingerprint(conn, body, role=None):
    area = text(body,"area")
    event = event_at(conn,area,integer(body,"sequence",minimum=1))
    return {"area":area,"sequence":event["sequence"],"fingerprint":event["fingerprint"]}


def contiguous_status(conn, body, role=None):
    replica = source_record(conn,text(body,"source"))
    end = frontier(conn,replica["source"])
    return {"source":replica["source"],"area":replica["area"],"contiguous":end,
            "next_missing":end+1 if end<head(conn,replica["area"]) else None}


def replay_window(conn, body, role=None):
    replica = source_record(conn, text(body, "source"))
    lead = frontier(conn, replica["source"])
    page = integer(body, "limit", minimum=1, maximum=50, default=10)
    after = integer(body, "after", minimum=lead, default=lead)
    owned = missing_events(
        conn, replica["area"], replica["source"], after, page,
    )
    request = [dict(row) for row in owned]
    return {
        "source": replica["source"],
        "start": after,
        "missing": request,
        "resume_after": request[-1]["sequence"] if len(request)==page else None,
    }


def missing_events(conn,area,source,after,limit):
    return conn.execute(
        "SELECT sequence, tag, fingerprint FROM found_item_events event "
        "WHERE area=? AND sequence>? AND NOT EXISTS("
        "SELECT 1 FROM replica_receipts r WHERE r.source=? AND r.sequence=event.sequence"
        ") ORDER BY sequence LIMIT ?",
        (area,after,source,limit),
    )
