"""Pair on-shelf suitcases into two-tag finding tickets and reconcile them."""
from domain.fields import integer, lookup, text
from domain.ledger import lived
from domain.sources import area_record
from runtime.errors import BusinessError

ON_SHELF_CASES = (
    "SELECT tag,color FROM found_item_events current "
    "WHERE area=? AND kind='found' AND category='case' AND NOT EXISTS ("
    "SELECT 1 FROM found_item_events later WHERE later.area=current.area "
    "AND later.tag=current.tag AND later.sequence>current.sequence)"
)
UNASSIGNED = (
    " AND NOT EXISTS (SELECT 1 FROM finding_tickets ticket WHERE ticket.area=current.area "
    "AND current.tag IN (ticket.first_tag,ticket.second_tag))"
)


def present(conn, row):
    slots = []
    colors = []
    fetch = []
    for position, tag in enumerate((row["first_tag"], row["second_tag"]), start=1):
        latest = lived(conn, row["area"], tag)
        colors.append(latest["color"])
        if latest["kind"] == "reclaimed":
            slots.append({"slot": position, "state": "claimed"})
        else:
            slots.append({"slot": position, "state": "on_shelf", "tag": tag, "color": latest["color"]})
            fetch.append(tag)
    trips = len({slot["color"] for slot in slots if slot["state"] == "on_shelf"})
    return {
        "area": row["area"],
        "ticket": row["ticket"],
        "opened_at": row["opened_at"],
        "pairing": "same_color" if colors[0] == colors[1] else "mixed",
        "shelf_trips": trips,
        "slots": slots,
        "fetch": fetch,
    }


def open_ticket(conn, body, role=None):
    area = area_record(conn, text(body, "area"))["area"]
    at = integer(body, "at", minimum=1)
    pair = conn.execute(ON_SHELF_CASES + UNASSIGNED + " ORDER BY color,tag LIMIT 2", (area,)).fetchall()
    if len(pair) < 2:
        raise BusinessError("Not enough on-shelf cases to open a two-tag ticket")
    number = conn.execute(
        "SELECT coalesce(max(ticket),0)+1 FROM finding_tickets WHERE area=?", (area,),
    ).fetchone()[0]
    first, second = (row["tag"] for row in pair)
    conn.execute(
        "INSERT INTO finding_tickets VALUES(?,?,?,?,?)", (area, number, at, first, second),
    )
    return present(conn, {"area": area, "ticket": number, "opened_at": at,
                          "first_tag": first, "second_tag": second})


def show(conn, body, role=None):
    area = area_record(conn, text(body, "area"))["area"]
    number = integer(body, "ticket", minimum=1)
    row = lookup(conn, "SELECT * FROM finding_tickets WHERE area=? AND ticket=?",
                 (area, number), missing="Finding ticket does not exist")
    return present(conn, row)


def ledger(conn, body, role=None):
    area = area_record(conn, text(body, "area"))["area"]
    tickets = conn.execute(
        "SELECT count(*) FROM finding_tickets WHERE area=?", (area,),
    ).fetchone()[0]
    unassigned = [
        row["tag"]
        for row in conn.execute(ON_SHELF_CASES + UNASSIGNED + " ORDER BY color,tag", (area,))
    ]
    return {
        "area": area,
        "tickets": tickets,
        "assigned": tickets * 2,
        "unassigned_on_shelf": len(unassigned),
        "unassigned_tags": unassigned,
        "complete": not unassigned,
    }
