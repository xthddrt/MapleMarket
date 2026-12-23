"""What was offered but never seen sold is on the Fair price and Variants tabs too (never_sold.py; owner, 2026-12-23: "I want to
add all items with at least 1 offer and variant to be included on the tabs", "Make sure you have fair for these items. Which would
just be based on offer median"; OWNER_DECISIONS 315): its rows and chart from the refresh's own state, its fair the offer median
over the kind's premium (the formula without a sale), nothing in the files the buyers and stores price by, and gone from there once it sells. Made-up
shops in a temp folder, the refresh itself run on them; ends with "FAILURES: n".

    python tests/test_never_sold.py
"""
import gzip
import json
import os
import sqlite3
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "research", "lean"))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_never_sold_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ["INGEST_TOKEN"] = "t0ken"
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs  # noqa: E402
import equip_feed as EF  # noqa: E402
import feed  # noqa: E402
import fair_formula as F  # noqa: E402
import never_sold as NS  # noqa: E402
import pricing as P  # noqa: E402
import review_server  # noqa: E402
import sales_fair as SF  # noqa: E402

SOLD, OFFERED, NX, CAP, HAT = 4000000, 4000001, 1002999, 1002998, 1002997   # (ids not on equip_excluded.json)
stats = lambda s, left=5: json.dumps({"STR": {"value": s}, "Remaining Enhancements": {"value": left}})   # noqa: E731
A, B, C = (EF.copy_key(stats(s)) for s in (3, 4, 5))
db = sqlite3.connect(os.environ["MARKET_DB"], isolation_level=None)
db.executescript(f"""
CREATE TABLE game_items (item_id INTEGER, name TEXT, category TEXT, is_cash INTEGER, max_stack TEXT, nx_period_days INTEGER,
    untradeable INTEGER, one_of_a_kind INTEGER, info TEXT, req_job INTEGER, req_level INTEGER, sub_category TEXT);
INSERT INTO game_items (item_id, name, category, is_cash, max_stack, req_job, req_level) VALUES ({SOLD}, 'Ore', 'Etc', 0, '100', 0, 0),
    ({OFFERED}, 'Dye', 'Etc', 0, '100', 0, 0), ({NX}, 'Shades', 'Equip', 1, '1', 0, 0), ({CAP}, 'Cap', 'Equip', 0, '1', 1, 20),
    ({HAT}, 'Hat', 'Equip', 0, '1', 2, 30);
CREATE TABLE scans (id INTEGER PRIMARY KEY, scanned_at TEXT, machine TEXT, channel INTEGER, room INTEGER, seller TEXT,
    seller_id INTEGER, shop_id INTEGER, session_id INTEGER, source TEXT);
CREATE TABLE listings (id INTEGER PRIMARY KEY, scan_id INTEGER, position INTEGER, item_id INTEGER, price INTEGER,
    quantity INTEGER, listed_quantity INTEGER, sold INTEGER, serial TEXT, stats TEXT, expires_at TEXT, bundle_size INTEGER);
CREATE TABLE sales (id INTEGER PRIMARY KEY, scan_id INTEGER, listing_id INTEGER, item_id INTEGER, unit_price REAL,
    bundle_size INTEGER, quantity INTEGER, quantity_assumed INTEGER, seen_at TEXT, sold_after TEXT, kind TEXT,
    channel INTEGER, room INTEGER);
""")


def offer(minute, item, price, st=None, serial=None, seller="s", sold=0):
    t = f"2026-12-22T{minute // 60:02d}:{minute % 60:02d}:00Z"
    sid = db.execute("INSERT INTO scans (scanned_at, machine, channel, room, seller) VALUES (?, 'pc', 1, 2, ?)", (t, seller)).lastrowid
    lid = db.execute("INSERT INTO listings (scan_id, position, item_id, price, quantity, listed_quantity, sold, serial, stats) "
                     "VALUES (?, 0, ?, ?, ?, 1, ?, ?, ?)", (sid, item, price, 1 - sold, sold, serial, st)).lastrowid
    if sold:
        db.execute("INSERT INTO sales (scan_id, listing_id, item_id, unit_price, bundle_size, quantity, seen_at, kind, channel, room) "
                   "VALUES (?, ?, ?, ?, 1, 1, ?, 'sold_on_first_sight', 1, 2)", (sid, lid, item, price, t))


offer(1, SOLD, 100, sold=1)
offer(2, SOLD, 110)
offer(3, OFFERED, 5000)
offer(10, OFFERED, 7000)
offer(4, NX, 90000)
offer(5, CAP, 3000, stats(3), "01", sold=1)
offer(6, CAP, 8000, stats(4), "02", "x")   # (a variant never sold of an item that has)
offer(500, CAP, 9000, stats(4), "03", "y")
offer(501, CAP, 9500, stats(4), "04", "z")
offer(7, HAT, 20000, stats(5), "05")       # (an equipment item no copy of which ever sold)
offer(502, HAT, 30000, stats(3), "06")
st = SF.open_state(os.path.join(TMP, "lean"))
cs.LEAN_STATE = os.path.join(TMP, "lean", "sales_fair.db")


def refresh():
    SF.run(db, st, TMP, log=lambda *a: None)
    feed.write(db, st, os.path.join(TMP, "fair_web"), os.path.join(TMP, "feed_web"))
    for p in ("fair_web/items.json", "equip_deviation_web/equip_feed.json", "feed_web/items.json"):   # (a later second)
        refresh.at += 1
        os.utime(os.path.join(TMP, p), (refresh.at, refresh.at))


near = lambda a, b: abs(a / b - 1) < 1e-4   # noqa: E731
refresh.at = 1_797_900_000
refresh()
srv = cs.ThreadingHTTPServer(("127.0.0.1", 0), cs.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()


def get(path):
    try:
        r = urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{srv.server_port}{path}", headers={"Accept-Encoding": "gzip"}))
    except urllib.error.HTTPError as e:
        return e.code
    b = r.read()
    return json.loads(gzip.decompress(b) if r.headers.get("Content-Encoding") == "gzip" else b)


checks = []
# ---------- the Fair tab ----------
own = json.load(open(os.path.join(TMP, "fair_web", "items.json")))["items"]
f = get("/api/fair/items")
rows = {r["key"]: r for r in f["items"]}
checks.append(("the refresh's own list: the items with a sale alone, as before", sorted(r["key"] for r in own), [str(CAP), str(SOLD)]))
checks.append(("the Fair tab: every item sold or offered", sorted(rows), sorted(map(str, (SOLD, OFFERED, NX, CAP, HAT)))))
checks.append(("... those with a sale as the refresh wrote them", [rows[r["key"]] for r in own], own))
r = rows[str(OFFERED)]
checks.append(("... one never sold: no sale, its quote median and first offer", (r["name"], r["category"], r["kind"], r["group"], r["sales"],
               r["last_sale"], 5000 <= r["q_med"] <= 7000, r["first_seen"]), ("Dye", "Etc", "stackable", "Etc", 0, None, True, 1_797_897_780_000)))
over = lambda r, kind: near(r["fair"], r["q_med"] / P.KINDS[kind]["premium"])   # noqa: E731
checks.append(("... its fair: the offer median over its kind's premium, the band of an item too young for its own",
               (over(r, "Etc"), over(rows[str(NX)], "NX"), near(r["hi"] / r["fair"], 10 ** SF.SIGMA_DEFAULT), near(r["fair"] / r["lo"], 10 ** SF.SIGMA_DEFAULT)), (True,) * 4))
checks.append(("... the very number a refresh would give it: fair_formula.fair without a sale", near(r["fair"], 10 ** F.fair(None, 0.0, SF.Quotes(st).get(str(OFFERED))[0], 2.0, 1.06)), True))
checks.append(("... the same columns as the refresh's rows", [sorted(x) for x in rows.values() if x["sales"] == 0], [sorted(own[0])] * 3))
checks.append(("... an NX piece; an equipment item by its copy offered most (a tie: the newest), its first offer any copy's",
               ([rows[str(NX)][k] for k in ("kind", "q_med")], [rows[str(HAT)][k] for k in ("kind", "q_med", "first_seen")], over(rows[str(HAT)], "Equipment")),
               (["NX", 90000], ["equipment", 30000, 1_797_898_020_000], True)))
d = get(f"/api/fair/item?key={OFFERED}&days=7")
checks.append(("its chart: its offers, and the fair by them", (d["name"], d["fair_src"], [q[1:] for q in d["q"]], d["sales"], d["generated_ms"] == f["meta"]["generated_ms"]),
               ("Dye", "offers", [[5000, 1], [7000, 1]], [], True)))
checks.append(("... a step at each offer: over the first alone, then both; the list's at its end, in time order",
               (near(d["fair"][0][1], 5000 / 1.06), d["fair"][0][0] == d["q"][0][0], d["fair"][-1][1] == r["fair"], d["fair"] == sorted(d["fair"], key=lambda p: p[0])), (True,) * 4))
d = get(f"/api/fair/item?key={HAT}")
checks.append(("... an equipment item's: every copy's offers in time order, the line its typical copy's", ([q[1] for q in d["q"]], d["typical"], near(d["fair"][-1][1], 30000 / 1.09)),
               ([20000, 30000], "STR 3, 5 slots left", True)))
d = get(f"/api/fair/item?key={SOLD}")
checks.append(("... one with a sale: the refresh's file, as before (its sale, no offers)", (d["fair_src"], len(d["sales"]), d["q"]), ("sales", 1, [])))
checks.append(("... an item nobody ever offered, and no item id", (get("/api/fair/item?key=4999999"), get("/api/fair/item?key=../x")), (404, 404)))
lv = get("/api/buy-level/now")["levels"]
checks.append(("We'd pay: no buy for one never sold", (lv[str(OFFERED)][0], str(HAT) in lv), (0, False)))
b = get(f"/api/buy-level?key={HAT}")
checks.append(("... the number above its chart, and no line to wait for", (b["now"][1], b["pts"], b["note"], b["rule"]["least_from"] is not None), (0, [], None, True)))

# ---------- the Variants tab ----------
v = get("/api/variants")
o = v["offered"]
off = {x["key"]: x for x in (dict(zip(o["cols"], r)) for r in o["rows"])}
checks.append(("the Variants tab: the copy with a sale, and apart those offered, the one offered last first",
               ([r[0] for r in v["rows"]], list(off)), ([f"{CAP}|{A}"], [f"{HAT}|{A}", f"{CAP}|{B}", f"{HAT}|{C}"])))
x = off[f"{CAP}|{B}"]
checks.append(("... its numbers", [x[k] for k in ("item", "name", "cls", "lvl", "variant", "left", "low", "q_used", "pay_why")],
               [CAP, "Cap", "Warrior", 20, "STR 4", 5, 9000, 3, "sales"]))
checks.append(("... its fair: its offer median over equipment's premium", near(x["fair"], x["q_med"] / 1.09), True))
checks.append(("... the cheapest offer as the buyers' table works it out (listed in the last hours alone)", ({k: a[0][0] for k, (a, w, c) in SF.asks_of(st).items() if a}, NS.LIVE_H),
               (NS.lows(st), SF.LIVE_H)))
checks.append(("... every column is one of the list's", set(o["cols"]) | set(o["all"]) <= set(v["cols"]), True))
d = get("/api/variants/chart?key=" + urllib.parse.quote(f"{CAP}|{B}"))
checks.append(("its chart: its offers and the fair by them, the list's now; what our store would list one at (the nearest sold variant's) beside it",
               ([q[1] for q in d["q"]], near(d["fair_now"], x["fair"]), d["fair"][-1][1] == d["fair_now"], near(d["fair"][0][1], 8000 / 1.09), d["offers_only"], d["near"], d["sales"]),
               ([8000, 9000, 9500], True, True, True, True, 3000, [])))
d = get("/api/variants/chart?key=" + urllib.parse.quote(f"{CAP}|{A}"))
checks.append(("... a sold one's: its fair, as before", (d["fair_now"], d["near"], d["offers_only"], len(d["sales"])), (3000, None, False, 1)))

# ---------- nothing the buyers and stores price by ----------
eq = json.load(open(os.path.join(TMP, "equip_deviation_web", "equip_feed.json")))["items"]
fd = json.load(open(os.path.join(TMP, "feed_web", "items.json")))["items"]
checks.append(("the buyers' tables: the sold ones alone", ({i: list(g) for i, g in eq.items()}, sorted(r["item_id"] for r in fd)), ({str(CAP): [A]}, [CAP, SOLD])))

# ---------- it sells: the refresh's own row from then on, once ----------
offer(600, OFFERED, 6000, sold=1)
offer(601, CAP, 8800, stats(4), "02", "x", sold=1)
refresh()
rows2, v2 = get("/api/fair/items")["items"], get("/api/variants")
checks.append(("once sold: a priced row, once", [(r["sales"], bool(r["fair"])) for r in rows2 if r["key"] == str(OFFERED)], [(1, True)]))
checks.append(("... the copy the same", (sorted(r[0] for r in v2["rows"]), [r[0] for r in v2["offered"]["rows"]]),
               (sorted([f"{CAP}|{A}", f"{CAP}|{B}"]), [f"{HAT}|{A}", f"{HAT}|{C}"])))
checks.append(("... its chart the refresh's", get(f"/api/fair/item?key={OFFERED}")["fair_src"], "sales"))

# ---------- no state to read, the password ----------
kept = cs.LEAN_STATE
cs.LEAN_STATE = os.path.join(TMP, "none", "x.db")
cs._FAIR_ITEMS["mtime"] = cs._VARIANTS["mtime"] = None
cs._VARIANTS["lock"].acquire()   # (the list being built: the one before, at once)
checks.append(("while a list is being built: the one before", get("/api/variants") == v2, True))
cs._VARIANTS["lock"].release()
checks.append(("without the refresh's state: the sold ones, no error", (len(get("/api/fair/items")["items"]), get("/api/variants")["offered"]), (3, None)))
cs.LEAN_STATE = kept
review_server.PASSWORD = "pw"
checks.append(("the site's password as before", (get("/api/fair/items"), get(f"/api/fair/item?key={HAT}"), get("/api/variants")), (401, 401, 401)))
review_server.PASSWORD = ""

# ---------- the pages, the deploy ----------
read = lambda p: open(os.path.join(ROOT, p), encoding="utf-8").read()   # noqa: E731
checks.append(("the Variants page puts them after the sold ones", "...(o ? from(o.cols, o.rows, o.all) : [])" in read("review/variants.html"), True))
checks.append(("the Fair page draws their offers", "S.quotesInRange = unsold(d)" in read("review/fair.html"), True))
checks.append(("both pages hide them until the box is unticked (owner, 2026-12-23)",
               ('kind: "", priced: true}' in read("review/fair.html"), "S.f.priced ? all.filter(r => r.sales > 0) : all" in read("review/fair.html"),
                "sold: true," in read("review/variants.html"), 'id="fsold" checked' in read("review/variants.html"),
                "S.sold ? found.filter(r => r.sales > 0) : found" in read("review/variants.html")), (True,) * 5))
checks.append(("the Variants page starts with the most mesos sold in 7 days (owner, 2026-12-23)", 'sort: {k: "m7", dir: -1}' in read("review/variants.html"), True))
js = read("review/colfilter.js")
checks.append(("... and the ▾ lists", "state.pool ? state.pool() : state.items" in js, True))
checks.append(("a filter's list draws a part of a long column (100,000 variants), and takes no Math.min of all of it",
               ("found.slice(0, MOST)" in js, "Math.min(...vals)" in js), (True, False)))
checks.append(("the new file goes with a deploy", '"never_sold.py"' in read("deploy/push_server.py"), True))

bad = [(n, got, want) for n, got, want in checks if got != want]
for n, got, want in bad:
    print(f"FAIL {n}\n   got  {got!r}\n   want {want!r}")
print(f"{len(checks)} checks, FAILURES: {len(bad)}")
srv.shutdown()
sys.exit(1 if bad else 0)
