"""Stop public display independently from replica synchronization."""
from domain.fields import integer, label, text
from domain.ledger import lived
from domain.sources import area_record
from runtime.errors import BusinessError

MASK_REASONS = ("owner_verification","sensitive_contents","bag_claim_dispute")
LIFT_REASONS = ("custodian_confirmation","identity_reconciled")


def current(conn, area, tag):
    return conn.execute("SELECT * FROM last_luggage_hold WHERE area=? AND tag=?",(area,tag)).fetchone()


def active_masks(conn, area, at):
    rows = conn.execute(
        "SELECT h.tag,h.revision,h.action FROM luggage_holds h JOIN ("
        "SELECT tag,max(revision) AS revision FROM luggage_holds WHERE area=? AND effective_at<=? GROUP BY tag"
        ") visible USING(tag,revision) WHERE h.area=?",
        (area,at,area),
    )
    return {row["tag"]:row["revision"] for row in rows if row["action"]=="mask"}


def set_hold(conn, body, role=None):
    area = area_record(conn,text(body,"area"))["area"]
    tag = text(body,"tag",limit=28).upper()
    action = label(body,"action",("mask","unmask"))
    reason = label(body,"reason",MASK_REASONS if action=="mask" else LIFT_REASONS)
    at = integer(body,"at",minimum=1)
    expected = integer(body,"expected",default=0)
    item = lived(conn,area,tag)
    if not item or item["kind"]=="reclaimed":
        raise BusinessError("Only an open custody item may change visibility")
    previous = current(conn,area,tag)
    revision = previous["revision"] if previous else 0
    if revision != expected:
        raise BusinessError("Custodian acted on an outdated hold revision")
    if previous and at <= previous["effective_at"]:
        raise BusinessError("Visibility changes must advance effective time")
    if at < item["found_at"]:
        raise BusinessError("Visibility change predates the open custody item")
    if (not previous and action=="unmask") or (previous and previous["action"]==action):
        raise BusinessError("Requested state does not change current visibility")
    if action=="unmask" and role!="admin":
        raise BusinessError("Only the duty supervisor can unmask an item",403,code="forbidden")
    conn.execute("INSERT INTO luggage_holds VALUES(?,?,?,?,?,?,?,?)",
                 (area,tag,revision+1,action,reason,role,at,item["sequence"]))
    return {"tag":tag,"revision":revision+1,"visibility":"masked" if action=="mask" else "public"}


def claim_history(conn, body, role=None):
    area = area_record(conn,text(body,"area"))["area"]
    tag = text(body,"tag",limit=28).upper()
    bound = integer(body,"at",minimum=1,default=2147483647)
    rows = conn.execute(
        "SELECT revision,action,reason,effective_at,recorded_sequence FROM luggage_holds "
        "WHERE area=? AND tag=? AND effective_at<=? ORDER BY revision",
        (area,tag,bound),
    )
    return {"area":area,"tag":tag,"visibility_events":[dict(row) for row in rows]}


def reclaim_suppression(conn, area):
    return {row["tag"] for row in conn.execute(
        "SELECT tag FROM found_item_events current WHERE area=? AND kind='reclaimed' AND NOT EXISTS ("
        "SELECT 1 FROM found_item_events later WHERE later.area=current.area AND later.tag=current.tag "
        "AND later.sequence>current.sequence)",(area,),
    )}


def visible_context(conn, area, at):
    masks = active_masks(conn,area,at)
    masks.update({
        row["tag"]:row["revision"] for row in conn.execute(
            "SELECT tag,revision FROM last_luggage_hold WHERE area=? AND action='mask'",(area,),
        )
    })
    return masks,reclaim_suppression(conn,area)


def open_disputes(conn, body, role=None):
    area = area_record(conn,text(body,"area"))["area"]
    at = integer(body,"at",minimum=1)
    minimum_age = integer(body,"minimum_age",default=0)
    cutoff = at - minimum_age
    limit = integer(body,"limit",minimum=1,maximum=50,default=20)
    sql = (
        "SELECT h.tag,h.revision,h.reason,h.effective_at,h.recorded_sequence "
        "FROM luggage_holds h WHERE h.area=? AND h.action='mask' AND h.effective_at<=? "
        "AND NOT EXISTS (SELECT 1 FROM luggage_holds later WHERE later.area=h.area AND later.tag=h.tag "
        "AND later.revision>h.revision AND later.effective_at<=?) "
        "ORDER BY h.effective_at,h.tag"
    )
    disputes = conn.execute(sql,(area,cutoff,at))
    claimed = reclaim_suppression(conn,area)
    queue = []
    for issue in disputes:
        if issue["tag"] in claimed:
            continue
        queue.append({
            **dict(issue),
            "age_seconds":at-issue["effective_at"],
        })
        if len(queue)==limit:
            break
    return {"area":area,"disputes":queue}


def check_evidence(conn, body, role=None):
    area = area_record(conn,text(body,"area"))["area"]
    tag = text(body,"tag").upper()
    revision = integer(body,"revision",minimum=1)
    evidence = conn.execute(
        "SELECT h.action,h.recorded_sequence,e.kind FROM luggage_holds h "
        "JOIN found_item_events e ON e.area=h.area AND e.sequence=h.recorded_sequence "
        "WHERE h.area=? AND h.tag=? AND h.revision=?",(area,tag,revision),
    ).fetchone()
    if evidence is None:
        raise BusinessError("Hold revision has no custody evidence",404,code="not_found")
    live = lived(conn,area,tag)
    return {
        "tag":tag, "revision":revision, "action":evidence["action"],
        "evidence_sequence":evidence["recorded_sequence"],
        "custody_current":bool(live and live["kind"]=="found"),
    }
