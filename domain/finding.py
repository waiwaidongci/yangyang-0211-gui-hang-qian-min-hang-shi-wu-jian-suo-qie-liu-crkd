"""Return public luggage matches with watermarks and safe fallbacks."""
from collections import Counter
import re
from unicodedata import normalize

from domain.fields import integer, text
from domain.holds import visible_context
from domain.ledger import CATEGORIES
from domain.routing import pick
from domain.sources import area_record

WORD = re.compile(r"[^\W_]+", re.UNICODE)


def tokens(value):
    return WORD.findall(normalize("NFKC",value).casefold())


def visible_prefix(conn, area, watermark):
    return conn.execute(
        "SELECT event.* FROM found_item_events AS event JOIN ("
        "SELECT tag,max(sequence) AS sequence FROM found_item_events WHERE area=? AND sequence<=? GROUP BY tag"
        ") recent USING(tag,sequence) WHERE event.area=? AND kind='found'",
        (area,watermark,area),
    )


def score(row, words):
    category = set(tokens(row["category"]))
    color = set(tokens(row["color"]))
    features = set(tokens(row["note"]))
    name = set(tokens(row["tag"]))
    matches = {"category":len(category & words),"color":len(color & words),
               "description":len(features & words),"tag":len(name & words)}
    points = 4*matches["category"]+3*matches["color"]+matches["description"]+5*matches["tag"]
    return points,[part for part,count in matches.items() if count]


def search(conn, body, role=None):
    area = area_record(conn,text(body,"area"))["area"]
    at = integer(body,"at",minimum=1)
    query = body.get("query","")
    category = body.get("category")
    limit = integer(body,"limit",minimum=1,maximum=20,default=6)
    if category not in CATEGORIES:
        category = None
    words = set(tokens(query)) if isinstance(query,str) and len(query)<=180 else set()
    route = pick(conn,area,at)
    matches = []
    suppressed = Counter()
    if route["status"]=="unavailable":
        state = "unavailable"
    elif not words and category is None:
        state = "needs_details"
    else:
        masks,claims = visible_context(conn,area,at)
        for row in visible_prefix(conn,area,route["watermark"]):
            if row["found_at"]>at or (category and category != row["category"]):
                continue
            rank,why = score(row,words)
            if words and not rank:
                continue
            if row["tag"] in masks or row["tag"] in claims:
                suppressed["restricted"] += 1
                continue
            matches.append({"tag":row["tag"],"category":row["category"],"color":row["color"],
                            "found_at":row["found_at"],"score":rank,"matched_fields":why})
        matches.sort(key=lambda row:(-row["score"],-row["found_at"],row["tag"]))
        matches = matches[:limit]
        state = "found" if matches else "no_match"
    conn.execute(
        "INSERT INTO luggage_searches(area,decided_at,route_status,replica,replica_watermark,matched,suppressed,search_state) "
        "VALUES(?,?,?,?,?,?,?,?)",
        (area,at,route["status"],route["source"],route["watermark"],len(matches),sum(suppressed.values()),state),
    )
    return {"state":state,"source":route["source"],"watermark":route["watermark"],
            "mode":route["status"],"matches":matches}


def load(conn, body, role=None):
    area = area_record(conn,text(body,"area"))["area"]
    rows = conn.execute(
        "SELECT replica,route_status,search_state,requests,items_returned,items_withheld "
        "FROM luggage_search_load WHERE area=? ORDER BY route_status,replica,search_state",
        (area,),
    )
    return {"area":area,"groups":[dict(row) for row in rows]}


def interval_load(conn, body, role=None):
    area = area_record(conn,text(body,"area"))["area"]
    start = integer(body,"start",minimum=1)
    stop = integer(body,"stop",minimum=start)
    rows = conn.execute(
        "SELECT route_status, count(*) AS requests, sum(matched) AS published, "
        "sum(suppressed) AS withheld, min(replica_watermark) AS low_watermark, "
        "max(replica_watermark) AS high_watermark "
        "FROM luggage_searches WHERE area=? AND decided_at BETWEEN ? AND ? GROUP BY route_status",
        (area,start,stop),
    ).fetchall()
    total = sum(row["requests"] for row in rows)
    published = sum(row["published"] for row in rows)
    withheld = sum(row["withheld"] for row in rows)
    inactive = sum(row["requests"] for row in rows if row["route_status"]=="unavailable")
    return {
        "area":area,
        "range":{"start":start,"stop":stop},
        "summary":{"requests":total,"published":published,"withheld":withheld,"unavailable":inactive},
        "sources":[dict(row) for row in sorted(rows,key=lambda row:row["route_status"])],
    }


def describe_request(conn, body, role=None):
    area = area_record(conn,text(body,"area"))["area"]
    raw = body.get("query","")
    parsed = sorted(set(tokens(raw))) if isinstance(raw,str) and len(raw)<=180 else []
    category = body.get("category")
    effective = category if category in CATEGORIES else None
    return {
        "area":area,
        "category":effective,
        "terms":parsed,
        "action":"choose_category_or_add_detail" if not (effective or parsed) else "search_ready",
    }
