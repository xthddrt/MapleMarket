"""Sales in visit order on the central server: scans from two PCs arriving interleaved, late (a backlog after
an outage), sent again (a correction) or around a restart give the same sessions and sales as if every scan
had arrived in the order the shops were visited. Calls central_server's upload handling (ingest) and its
worker's sales round (record_sales) directly, on throwaway in-memory databases (no network, no files).
Prints each case and ends with "FAILURES: n"."""
import collections, datetime, itertools, os, random, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["MARKET_ROOT"] = os.path.join(ROOT, "tests", "no_such_dir")   # nothing is written there
os.environ["MARKET_DB"] = ":memory:"
import central_server as cs
import sales

ITEMS = {"Arrows": (1, "Use"), "Red Hwarang Shirt": (2, "Equip"), "Iron Ore": (3, "Etc"), "Blue Potion": (4, "Use"),
         "Blue Hwarang Shirt": (5, "Equip"), "Work Gloves": (6, "Equip")}


def server():
    """A fresh central database with the game items, as just after a start."""
    cs.DB = cs.open_db()
    cs.state.update(rebuild=True, last_rebuild=0.0)
    cs.replace_reference({"table": "game_items", "columns": ["item_id", "name", "category", "item_type", "is_cash",
                                                             "req_level", "nx_price", "nx_period_days"],
                          "rows": [[i, n, cat, cat, 0, 0, None, None] for n, (i, cat) in ITEMS.items()]})
    cs.record_sales()
    return cs.DB


def item(name, qty, price, sold, bundle=1, checked=1, stats=None):
    return name, qty, price, sold, bundle, checked, stats


class PC:
    """A scraping PC: numbers its own rows, as each market.db does."""
    def __init__(self, name):
        self.name, self.ids = name, collections.Counter()

    def scan(self, at, items, seller="Baggie", title="Cheap stuff", ch=1, room=1, complete=1, crawl=None):
        """items: (name, quantity, price, sold[, bundle[, name_checked[, stats]]])"""
        self.ids["scans"] += 1
        sid, listings = self.ids["scans"], []
        for pos, it in enumerate(items):
            name, qty, price, sold, bundle, checked, stats = item(*it)
            self.ids["listings"] += 1
            listings.append({"id": self.ids["listings"], "scan_id": sid, "position": pos, "item_name": name,
                             "quantity": qty, "bundle_size": bundle, "price": price, "sold": sold,
                             "raw_price": f"{bundle} for {price}", "name_checked": checked,
                             "item_id": ITEMS.get(name, (None,))[0], "price_checked": 1, "item_id_checked": 1,
                             "stats": stats, "stats_checked": 1 if stats else None})
        return (self.name, {"scan": {"id": sid, "scanned_at": at, "started_at": at, "channel": ch, "room": room,
                                     "seller": seller, "shop_title": title, "title_checked": 1, "complete": complete,
                                     "crawl_id": crawl, "sign_x": 100, "sign_y": 200, "seller_checked": 1},
                            "listings": listings})


def send(*uploads):
    """Upload scans as sync_client does (one request per machine's run of scans)."""
    for machine, group in itertools.groupby(uploads, key=lambda u: u[0]):
        cs.ingest({"machine": machine, "table": "scans", "rows": [b for _, b in group]})


def own_ids(db):
    """(table, central id) -> (machine, its own id), from each row's own key (central_server.own_keys): a quote as
    (machine, (its scan's own id, its slot))."""
    o = {}
    for t in ("scans", "crawls", "channel_log"):
        for c, m, l in db.execute(f"SELECT id, machine, local_id FROM {t}"):
            o[(t, c)] = (m, l)
    for c, m, l in db.execute("SELECT cs.rowid, c.machine, cs.local_id FROM crawl_shops cs JOIN crawls c ON c.id = cs.crawl_id"):
        o[("crawl_shops", c)] = (m, l)
    for c, s, p in db.execute("SELECT id, scan_id, position FROM listings"):
        if ("scans", s) in o:
            o[("listings", c)] = (o[("scans", s)][0], (o[("scans", s)][1], p))
    return o


def result(db):
    """Sessions and sales with every id as (machine, its own id): comparable whatever order rows arrived in."""
    o = own_ids(db)
    ref = lambda t, c: None if c is None else o[(t, c)]
    scans = sorted((ref("scans", i), ref("scans", s), note, exc)
                   for i, s, note, exc in db.execute("SELECT id, session_id, session_note, excluded FROM scans"))
    refs = {"scan_id": "scans", "prev_scan_id": "scans", "session_id": "scans", "listing_id": "listings",
            "prev_listing_id": "listings", "crawl_id": "crawls"}
    rows = [{c: ref(refs[c], v) if c in refs else v for c, v in zip(sales.SALE_COLUMNS, r)}
            for r in db.execute(f"SELECT {', '.join(sales.SALE_COLUMNS)} FROM sales")]
    return scans, sorted((tuple(r[c] for c in sales.SALE_COLUMNS) for r in rows), key=repr)


def brief(db):
    """(kind, item, quantity, seen by (machine, id)) for each sale."""
    o = {c: (m, l) for c, m, l in db.execute("SELECT id, machine, local_id FROM scans")}
    return sorted((k, n, q, o[s]) for k, n, q, s in db.execute("SELECT kind, item_name, quantity, scan_id FROM sales"))


def excluded(db):
    o = {c: (m, l) for c, m, l in db.execute("SELECT id, machine, local_id FROM scans")}
    return sorted(o[i] for (i,) in db.execute("SELECT id FROM scans WHERE excluded IS NOT NULL"))


checks = []
d1, d2 = PC("desk1"), PC("desk2")
A, S = "Arrows", "Red Hwarang Shirt"

# (sales per read since 2026-12-06, owner: "can we not just scrap all secondary sales calculation links": the
#  scenarios of a shop read twice, relisted or misread, are gone with them; tests/test_sales_per_read.py)
# Arrival-order invariance: scans of several shops from both PCs, uploaded in many orders (in runs, the worker
# running between some of them, restarts, scans sent again, big redos held back), always end as in visit order.
p1, p2 = d1, d2
b17 = d1.scan("2026-10-09T17:00:00-06:00", [(A, 10, 100, 0), (S, 1, 5000, 0)])   # (Baggie: read four times by two PCs)
b18 = d2.scan("2026-10-10T00:00:00+00:00", [(A, 7, 100, 0), (S, 1, 5000, 0)])   # 18:00 local, a PC on UTC
b19 = d1.scan("2026-10-09T19:00:00-06:00", [(A, 4, 100, 0), (S, 0, 5000, 1)])
b21 = d1.scan("2026-10-09T21:00:00-06:00", [(A, 4, 100, 0), (S, 0, 5000, 1)])
O, P, G = "Iron Ore", "Blue Potion", "Work Gloves"
world = [b17, b18, b19, b21,                                     # Baggie
         p1.scan("2026-10-09T17:05:00-06:00", [(O, 50, 300, 0), (P, 20, 50, 0)], seller="Kokoko"),
         p2.scan("2026-10-09T18:05:00-06:00", [(O, 40, 300, 0), (P, 20, 50, 0)], seller="Kokoka"),   # name misread
         # Pat adds gloves, sells 2 ore, then takes the gloves off again: with 18:40 missing, 18:10 looks misread
         p1.scan("2026-10-09T17:10:00-06:00", [(O, 10, 300, 0), (P, 5, 50, 0)], seller="Pat", room=2),
         p2.scan("2026-10-09T18:10:00-06:00", [(O, 10, 300, 0), (P, 5, 50, 0), (G, 1, 900, 0)], seller="Pat", room=2),
         p2.scan("2026-10-09T18:40:00-06:00", [(O, 8, 300, 0), (P, 5, 50, 0), (G, 1, 900, 0)], seller="Pat", room=2),
         p1.scan("2026-10-09T19:10:00-06:00", [(O, 8, 300, 0), (P, 5, 50, 0)], seller="Pat", room=2),
         # Rita: a row lost in the middle scan (a misread, excluded), an incomplete scan
         p1.scan("2026-10-09T17:20:00-06:00", [(O, 10, 300, 0), (P, 5, 50, 0), (O, 3, 50, 1)], seller="Rita", room=2),
         p2.scan("2026-10-09T18:20:00-06:00", [(O, 10, 300, 0), (P, 5, 50, 0)], seller="Rita", room=2),
         p2.scan("2026-10-09T18:50:00-06:00", [(O, 9, 300, 0)], seller="Rita", room=2, complete=0),
         p1.scan("2026-10-09T19:20:00-06:00", [(O, 8, 300, 0), (P, 0, 50, 1), (O, 3, 50, 1)], seller="Rita", room=2),
         # Sam, another channel
         p2.scan("2026-10-09T17:30:00-06:00", [(A, 1000, 850, 0, 1000)], seller="Sam", ch=2, room=5),
         p1.scan("2026-10-09T18:30:00-06:00", [(A, 0, 850, 1, 1000)], seller="Sam", ch=2, room=5)]
in_visit_order = sorted(world, key=lambda u: datetime.datetime.fromisoformat(u[1]["scan"]["scanned_at"]))
db = server()
for u in in_visit_order:
    send(u)
    cs.record_sales()
want = result(db)
sales.rebuild(db)
checks.append(("visit-order uploads = sales.rebuild", result(db) == want, True))
print("   notes:", [n for _, _, n, _ in want[0]])
rng = random.Random(20261009)
orders = [list(reversed(in_visit_order)), [u for u in world if u[0] == "desk1"] + [u for u in world if u[0] == "desk2"],
          [u for u in world if u[0] == "desk2"] + [u for u in world if u[0] == "desk1"]]
orders += [rng.sample(world, len(world)) for _ in range(300)]
waiting = []   # (no redo since 2026-12-06: an order other than the visits' gives other sales; every scan is worked out)
for n, order in enumerate(orders):
    db = server()
    i = 0
    while i < len(order):
        k = rng.choice((1, 1, 2, 3))
        send(*order[i:i + k])
        i = min(i + k, len(order))
        if rng.random() < 0.6:
            cs.record_sales()
        if rng.random() < 0.1:
            cs.state["rebuild"] = True   # a restart
        if rng.random() < 0.1:
            send(order[rng.randrange(i)])   # sent again (a correction that changed nothing)
    cs.record_sales()
    if db.execute("SELECT COUNT(*) FROM scans WHERE session_note IS NULL").fetchone()[0]:
        waiting.append(n)
checks.append((f"{len(orders)} arrival orders (reversed, each PC's backlog first, random): every scan worked out", waiting, []))

# Durable: what waits is in the database. Uploads with no worker round in between, then a restart (it
# works everything out again), or a round with nothing in memory: nothing lost either way.
db = server()
send(*world[:6])
cs.state.update(rebuild=True, last_rebuild=0.0)   # restart: memory gone, the database kept
send(*world[6:])
cs.record_sales()
checks.append(("restart before the worker ran: every scan worked out, as in visit order", result(db) == want, True))
db = server()
send(*world)
cs.record_sales()
checks.append(("everything uploaded, then one round: as in visit order", result(db) == want, True))

# A session_id / session_note sent by a PC is ignored; a correction is worked out again.
db = server()
c = PC("desk1")
c1 = c.scan("2026-10-09T17:00:00-06:00", [(A, 10, 100, 0)], seller="Cora")
c2 = c.scan("2026-10-09T18:00:00-06:00", [(A, 4, 100, 0)], seller="Cora")
c2[1]["scan"].update(session_id=999, session_note="continues")
send(c1, c2)
checks.append(("session fields from the PC not stored", db.execute("SELECT COUNT(*) FROM scans WHERE session_note IS NOT NULL "
                                                                  "OR session_id IS NOT NULL").fetchone()[0], 0))
cs.record_sales()
c2[1]["listings"][0]["quantity"] = 5   # corrected on the PC (reverify)
send(c2)
checks.append(("correction waits to be worked out", db.execute("SELECT COUNT(*) FROM scans WHERE session_note IS NULL").fetchone()[0], 1))
cs.record_sales()
checks.append(("correction worked out again, on its own read (no amount first put up: no sale of it)", brief(db), []))

# One scan that can't be worked out (unreadable stats) is noted; the others are still recorded.
db = server()
e = PC("desk1")
send(e.scan("2026-10-09T17:00:00-06:00", [(G, 1, 900, 0, 1, 1, '{"Weapon Def.": 6}')], seller="Ed"),
     e.scan("2026-10-09T17:30:00-06:00", [(G, 1, 900, 0, 1, 1, '{broken')], seller="Ed"),
     e.scan("2026-10-09T17:40:00-06:00", [(A, 10, 100, 0)], seller="Flo"),
     e.scan("2026-10-09T18:40:00-06:00", [(A, 6, 100, 0)], seller="Flo"))
cs.record_sales()
notes = [n for (n,) in db.execute("SELECT session_note FROM scans ORDER BY id")]
checks.append(("a read with unreadable stats: nothing on it to work out (no comparison with another read), all recorded "
               "(a scan that fails is noted: the rebuild check below)", (notes[1][:6], notes[2:], brief(db)),
               ("read", ["read", "read"], [])))
cs.record_sales()
checks.append(("...and not retried every round", db.execute("SELECT COUNT(*) FROM scans WHERE session_note IS NULL").fetchone()[0], 0))

# A scan pointing at a crawl that hasn't arrived (the crawl started after this round read the crawls) is
# refused whole, nothing kept; sent again after the crawl, it keeps its crawl.
db = server()
f = PC("desk1")
crawl = {"id": 7, "started_at": "2026-10-09T17:00:00-06:00", "channel": 1, "room": 1, "shops_found": 3}
g1 = f.scan("2026-10-09T17:01:00-06:00", [(A, 10, 100, 0)], seller="Gus")
g2 = f.scan("2026-10-09T17:02:00-06:00", [(A, 10, 100, 0)], seller="Hal", crawl=7)
try:
    send(g1, g2)
    refused = None
except ValueError as err:
    refused = str(err)
checks.append(("scan of a crawl not here yet: refused", refused, "scans.crawl_id = 7: desk1's crawls row 7 hasn't arrived yet"))
checks.append(("...nothing of that upload kept", [db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("scans", "listings", "crawls")],
               [0, 0, 0]))
cs.ingest({"machine": "desk1", "table": "crawls", "rows": [crawl]})
send(g1, g2)
checks.append(("...sent again after the crawl: its crawl kept",
               db.execute("SELECT c.started_at FROM scans s JOIN crawls c ON c.id = s.crawl_id WHERE s.seller = 'Hal'").fetchall(),
               [("2026-10-09T17:00:00-06:00",)]))
li = dict(g1[1]["listings"][0], id=99, reused_from=55)
try:
    cs.ingest({"machine": "desk1", "table": "listings", "rows": [li]})
    refused = None
except ValueError as err:
    refused = str(err)
checks.append(("a row copied from a listing not here yet (a screen-era link, no longer kept): taken, without the link",
               (refused, db.execute("SELECT count(*) FROM listings WHERE reused_from IS NOT NULL").fetchone()[0]), (None, 0)))

# A visit time that can't be read can't be placed: left out (no sales), the same incrementally and in a rebuild.
db = server()
z = PC("desk1")
send(z.scan("2026-10-09T17:00:00-06:00", [(A, 10, 100, 0), (O, 1, 300, 0)], seller="Zed"),
     z.scan("2026-10-09 18:00:00 -0600", [(A, 5, 100, 0), (O, 0, 300, 1)], seller="Zed"))
cs.record_sales()
got = (db.execute("SELECT session_note FROM scans ORDER BY id").fetchall(), brief(db))
sales.rebuild(db)
checks.append(("unreadable visit time: left out, no sales; a rebuild agrees", (got, (db.execute("SELECT session_note FROM scans ORDER BY id").fetchall(), brief(db))),
               (([("read",), ("left out: visit time not readable ('2026-10-09 18:00:00 -0600')",)], []),) * 2))

# Every sale is worked out again at a start only on the owner's word (MARKET_SALES_REBUILD=1; 2026-12-06): another
# sales.py's rules apply to the reads from then on, the sales before kept.
db = server()
send(c1, c2)
cs.record_sales()
cs.start_state(db)
checks.append(("restart, same sales.py: no rebuild", cs.state["rebuild"], False))
db.execute("UPDATE sales_rules SET version = 'older'")
cs.start_state(db)
checks.append(("restart, another sales.py: no rebuild (new reads follow it)", cs.state["rebuild"], False))
cs.record_sales()
checks.append(("...and its version is kept", db.execute("SELECT version FROM sales_rules").fetchall(), [(cs.rules_version(),)]))
db.execute("UPDATE sales_rules SET version = 'older'")
os.environ["MARKET_SALES_REBUILD"] = "1"
cs.start_state(db)
os.environ.pop("MARKET_SALES_REBUILD")
checks.append(("...a rebuild on the owner's word (MARKET_SALES_REBUILD=1)", cs.state["rebuild"], True))
cs.record_sales()

# A rebuild where (nearly) every scan fails changes nothing: the sales stay (the server logs it once), and on a
# PC it fails as before.
db = server()
send(c1, c2)
cs.record_sales()
kept = brief(db)
real, sales.record_for_scan = sales.record_for_scan, lambda db, scan_id: 1 / 0
try:
    cs.state["rebuild"] = True
    try:
        cs.record_sales()
        raised = None
    except RuntimeError as err:
        raised = str(err)[:24]
    try:
        sales.rebuild(db)
        pc_raised = False
    except RuntimeError:
        pc_raised = True
finally:
    sales.record_for_scan = real
checks.append(("every scan failing: rebuild rolled back, sales kept, not retried each round",
               (raised, brief(db), db.execute("SELECT COUNT(*) FROM scans WHERE session_note LIKE 'error:%'").fetchone()[0],
                cs.state["rebuild"], pc_raised),
               ("2 of 2 scans not worked ", kept, 0, False, True)))

# The batch waits SALES_LAG_S: a scan read seconds ago is worked out by a later batch, so the reads uploaded a little
# late by other PCs are in by then (owner, 2026-12-06: "every 10 minutes on all the data 10min older than the moment")
from datetime import datetime, timezone  # noqa: E402
db = server()
fresh = PC("desk1").scan(datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00"), [(A, 10, 100, 0)], seller="Now")
send(fresh)
cs.record_sales()
waits = db.execute("SELECT COUNT(*) FROM scans WHERE session_note IS NULL").fetchone()[0]
lag, cs.SALES_LAG_S = cs.SALES_LAG_S, 0
cs.record_sales()
cs.SALES_LAG_S = lag
checks.append(("a scan read just now waits for a later batch; once SALES_LAG_S old, worked out",
               (waits, db.execute("SELECT COUNT(*) FROM scans WHERE session_note IS NULL").fetchone()[0]), (1, 0)))

bad = 0
for name, got, want_ in checks:
    ok = got == want_
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want_}")
print("FAILURES:", bad)
