"""Replica registration and timestamped source probes."""
from domain.fields import integer, lookup, text
from runtime.errors import BusinessError


def area_record(conn, area):
    return lookup(conn, "SELECT * FROM airport_areas WHERE area=?", (area,),
                  missing="Airport area does not exist")


def source_record(conn, source):
    return lookup(conn, "SELECT * FROM luggage_sources WHERE source=?", (source,),
                  missing="Replica does not exist")


def register_area(conn, body, role=None):
    area = text(body, "area", limit=20)
    name = text(body, "label")
    freshness = integer(body, "fresh_seconds", minimum=10, maximum=900)
    lag = integer(body, "max_lag", maximum=25)
    if conn.execute("SELECT 1 FROM airport_areas WHERE area=?", (area,)).fetchone():
        raise BusinessError("Use area-policy to adjust an existing area")
    conn.execute(
        "INSERT INTO airport_areas(area,label,fresh_seconds,max_lag) VALUES(?,?,?,?)",
        (area,name,freshness,lag),
    )
    return {"area":area,"active":True}


def revise_area(conn, body, role=None):
    area = area_record(conn, text(body,"area"))
    freshness = integer(body,"fresh_seconds",minimum=10,maximum=900,default=area["fresh_seconds"])
    lag = integer(body,"max_lag",maximum=25,default=area["max_lag"])
    active = integer(body,"active",maximum=1,default=area["active"])
    conn.execute(
        "UPDATE airport_areas SET fresh_seconds=?,max_lag=?,active=? WHERE area=?",
        (freshness,lag,active,area["area"]),
    )
    return {"area":area["area"],"active":bool(active),"fresh_seconds":freshness,"max_lag":lag}


def register(conn, body, role=None):
    source = text(body,"source",limit=32)
    area = area_record(conn,text(body,"area"))
    priority = integer(body,"priority",maximum=20)
    if not area["active"]:
        raise BusinessError("Cannot add a replica to an inactive area")
    old = conn.execute("SELECT * FROM luggage_sources WHERE source=?", (source,)).fetchone()
    if old is not None:
        if old["area"]!=area["area"] or old["priority"]!=priority:
            raise BusinessError("A replica's district and priority are immutable")
        return {"source":source,"config_version":old["config_version"]}
    conn.execute("INSERT INTO luggage_sources(source,area,priority) VALUES(?,?,?)",
                 (source,area["area"],priority))
    return {"source":source,"config_version":1}


def probe(conn, body, role=None):
    row = source_record(conn,text(body,"source"))
    at = integer(body,"at",minimum=1)
    cursor = integer(body,"cursor")
    online = bool(integer(body,"up",maximum=1))
    previous = row["last_seen"]
    if previous is not None and at < previous:
        return {"source":row["source"],"state":"ignored_old_probe","cursor":row["reported_cursor"]}
    if at == previous:
        if cursor!=row["reported_cursor"] or online!=bool(row["online"]):
            raise BusinessError("Conflicting heartbeat at the same time")
        return {"source":row["source"],"state":"unchanged","cursor":cursor}
    if cursor < row["reported_cursor"]:
        raise BusinessError("Replica watermarks cannot move backward")
    state = "up" if online else "down"
    conn.execute("INSERT INTO source_observations VALUES(?,?,?,?)",(row["source"],at,cursor,state))
    conn.execute("UPDATE luggage_sources SET last_seen=?,reported_cursor=?,online=? WHERE source=?",
                 (at,cursor,int(online),row["source"]))
    return {"source":row["source"],"state":state,"cursor":cursor}


def inspect(conn, body, role=None):
    area = area_record(conn,text(body,"area"))
    replicas = conn.execute(
        "SELECT source,priority,last_seen,reported_cursor,online FROM luggage_sources WHERE area=? ORDER BY priority",
        (area["area"],),
    )
    return {"area":dict(area),"replicas":[dict(replica) for replica in replicas]}


def transition_report(conn, body, role=None):
    replica = source_record(conn, text(body, "source"))
    start = integer(body, "start", minimum=1)
    until = integer(body, "until", minimum=start)
    baseline = conn.execute(
        "SELECT state FROM source_observations WHERE source=? AND observed_at<=? ORDER BY observed_at DESC LIMIT 1",
        (replica["source"],start),
    ).fetchone()
    changes = conn.execute(
        "SELECT state, observed_at, reported_cursor FROM source_observations "
        "WHERE source=? AND observed_at>? AND observed_at<=? ORDER BY observed_at",
        (replica["source"],start,until),
    )
    cursor, state = start, baseline["state"] if baseline else "unknown"
    duration = {"up":0,"down":0,"unknown":0}
    transitions = []
    for change in changes:
        moment = change["observed_at"]
        duration[state] += moment-cursor
        if state != change["state"]:
            transitions.append(dict(change))
        cursor, state = moment, change["state"]
    duration[state] += until-cursor
    return {
        "source":replica["source"],
        "area":replica["area"],
        "seconds":duration,
        "transitions":transitions,
    }
