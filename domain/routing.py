"""Select a safely complete replica and persist operational cutover receipts."""
from domain.fields import integer, text
from domain.ledger import frontier, head
from domain.sources import area_record
from runtime.errors import BusinessError

def rejected(policy, replica, clock, visible, target):
    reasons = []
    if not replica["online"]:
        reasons.append("probe_down")
    elif replica["last_seen"] is None:
        reasons.append("unprobed")
    elif clock < replica["last_seen"]:
        reasons.append("probe_from_future")
    elif clock - replica["last_seen"] > policy["fresh_seconds"]:
        reasons.append("probe_stale")
    if replica["reported_cursor"] > visible:
        reasons.append("sequence_gap")
    if target - visible > policy["max_lag"]:
        reasons.append("excess_lag")
    if target and not visible:
        reasons.append("empty_replica")
    return reasons


def pick(conn, area, clock):
    policy = area_record(conn,area)
    target = head(conn,area)
    replicas = conn.execute("SELECT * FROM luggage_sources WHERE area=? ORDER BY priority,source",(area,)).fetchall()
    reasons = []
    choice = None
    visible = 0
    preferred = replicas[0]["source"] if replicas else None
    for replica in replicas:
        key = replica["source"]
        prefix = min(frontier(conn,key),replica["reported_cursor"],target)
        problems = rejected(policy,replica,clock,prefix,target)
        if not policy["active"]:
            problems.append("area_inactive")
        reasons.extend({"source":key,"reason":problem,"checkpoint":prefix} for problem in problems)
        if not problems and choice is None:
            choice,visible = key,prefix
    status = "unavailable"
    if choice:
        status = "primary" if choice == preferred else "standby"
    return {"area":area,"at":clock,"status":status,"source":choice,"preferred":preferred,
            "watermark":visible,"central_head":target,"rejections":reasons}


def choose(conn, body, role=None):
    return pick(conn,text(body,"area"),integer(body,"at",minimum=1))


def save(conn, body, role=None):
    decision = choose(conn,body)
    current = conn.execute(
        "SELECT id,decided_at FROM route_decisions WHERE area=? ORDER BY decided_at DESC LIMIT 1",
        (decision["area"],),
    ).fetchone()
    if current and decision["at"]<=current["decided_at"]:
        raise BusinessError("A cutover receipt clock must increase")
    fields = ("area","at","preferred","source","central_head","watermark","status")
    cursor = conn.execute(
        "INSERT INTO route_decisions(area,decided_at,preferred_source,chosen_source,central_head,effective_head,status) "
        "VALUES(?,?,?,?,?,?,?)",tuple(decision[field] for field in fields),
    )
    conn.executemany(
        "INSERT INTO route_rejections VALUES(?,?,?,?)",
        ((cursor.lastrowid,item["source"],item["checkpoint"],item["reason"]) for item in decision["rejections"]),
    )
    return {**decision,"receipt":cursor.lastrowid}


def timeline(conn, body, role=None):
    area = area_record(conn,text(body,"area"))
    limit = integer(body,"limit",minimum=1,maximum=30,default=10)
    events = conn.execute(
        "SELECT id,decided_at,chosen_source,effective_head,status FROM route_decisions "
        "WHERE area=? ORDER BY decided_at DESC LIMIT ?",(area["area"],limit),
    ).fetchall()
    response = []
    for event in events:
        problems = conn.execute(
            "SELECT source,reason,checkpoint FROM route_rejections WHERE decision_id=? ORDER BY source,reason",
            (event["id"],),
        )
        response.append({**dict(event),"rejected":[dict(problem) for problem in problems]})
    return {"area":area["area"],"decisions":response}


def compare_clock(conn, body, role=None):
    area = text(body, "area")
    first = integer(body, "first", minimum=1)
    second = integer(body, "second", minimum=first)
    start = pick(conn, area, first)
    end = pick(conn, area, second)
    return {
        "area": area,
        "source_changed": start["source"] != end["source"],
        "delivered_watermark_delta": end["watermark"] - start["watermark"],
        "at_first": {"at": first, "status": start["status"], "source": start["source"]},
        "at_second": {"at": second, "status": end["status"], "source": end["source"]},
        "new_rejections": differing_rejections(start, end),
        "central_head_unchanged": start["central_head"] == end["central_head"],
        "lag_at_end": end["central_head"] - end["watermark"],
    }


def differing_rejections(start, end):
    old = {(row["source"], row["reason"]) for row in start["rejections"]}
    return [
        {"source":row["source"],"reason":row["reason"]}
        for row in end["rejections"] if (row["source"], row["reason"]) not in old
    ]
