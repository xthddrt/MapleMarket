"""The Fair tab's equipment item is its most-sold copy (variants.fair_rows, fair_chart, central_server.fair_item_copy; owner,
2026-12-28, a Bardiche whose bid line stood over its fair line; OWNER_DECISIONS 349): its row and chart are that copy's own fair,
sales and buys, the Variants tab's, never every copy's in one line; the whole of it another copy's once that one is the most sold.
Made-up shops in a temp folder, the refresh itself run on them; ends with "FAILURES: n".

    python tests/test_fair_copy.py
"""
import json
import os
import sqlite3
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
import gzip
from conclude import conclude

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "research", "lean"))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_fair_copy_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ["INGEST_TOKEN"] = "t0ken"
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs  # noqa: E402
import equip_feed as EF  # noqa: E402
import feed  # noqa: E402
import level_store as LS  # noqa: E402
import sales_fair as SF  # noqa: E402
import trade_items  # noqa: E402

ORE, AXE = 4000000, 1412997   # (ids not on equip_excluded.json)
stats = lambda s: json.dumps({"Weapon Attack": {"value": s}, "Remaining Enhancements": {"value": 7}})   # noqa: E731
CHEAP, DEAR = (EF.copy_key(stats(s)) for s in (65, 69))
OURS = trade_items.OUR_SELLERS[0]
db = sqlite3.connect(os.environ["MARKET_DB"], isolation_level=None)
db.executescript(f"""
CREATE TABLE game_items (item_id INTEGER, name TEXT, category TEXT, is_cash INTEGER, max_stack TEXT, nx_period_days INTEGER,
    untradeable INTEGER, one_of_a_kind INTEGER, info TEXT, req_job INTEGER, req_level INTEGER, sub_category TEXT);
INSERT INTO game_items (item_id, name, category, is_cash, max_stack, req_job, req_level) VALUES ({ORE}, 'Ore', 'Etc', 0, '100', 0, 0),
    ({AXE}, 'Axe', 'Equip', 0, '1', 1, 45);
CREATE TABLE scans (id INTEGER PRIMARY KEY, scanned_at TEXT, machine TEXT, channel INTEGER, room INTEGER, seller TEXT,
    seller_id INTEGER, shop_id INTEGER, session_id INTEGER, source TEXT);
CREATE TABLE listings (id INTEGER PRIMARY KEY, scan_id INTEGER, position INTEGER, item_id INTEGER, item_name TEXT, price INTEGER,
    quantity INTEGER, listed_quantity INTEGER, sold INTEGER, serial TEXT, stats TEXT, expires_at TEXT, bundle_size INTEGER);
CREATE TABLE sales (id INTEGER PRIMARY KEY, scan_id INTEGER, listing_id INTEGER, item_id INTEGER, item_name TEXT, unit_price REAL,
    bundle_size INTEGER, quantity INTEGER, quantity_assumed INTEGER, seen_at TEXT, sold_after TEXT, kind TEXT,
    channel INTEGER, room INTEGER);
""")
serials = iter(range(1, 1000))


def offer(hour, item, price, st=None, seller="s", sold=1):
    """An offer read (sold: seen sold) hour hours after 2026-12-20 00:00 UTC."""
    t = f"2026-12-{20 + hour // 24:02d}T{hour % 24:02d}:01:00Z"
    n = next(serials)
    name = {ORE: "Ore", AXE: "Axe"}[item]
    sid = db.execute("INSERT INTO scans (scanned_at, machine, channel, room, seller) VALUES (?, 'pc', 1, 2, ?)", (t, seller)).lastrowid
    lid = db.execute("INSERT INTO listings (scan_id, position, item_id, item_name, price, quantity, listed_quantity, sold, serial, stats) "
                     "VALUES (?, 0, ?, ?, ?, ?, 1, ?, ?, ?)", (sid, item, name, price, 1 - sold, sold, st and f"{n:010x}", st)).lastrowid
    if sold:
        db.execute("INSERT INTO sales (scan_id, listing_id, item_id, item_name, unit_price, bundle_size, quantity, seen_at, kind, channel, room) "
                   "VALUES (?, ?, ?, ?, ?, 1, 1, ?, 'sold_on_first_sight', 1, 2)", (sid, lid, item, name, price, t))


st = SF.open_state(os.path.join(TMP, "lean"))
cs.LEAN_STATE = os.path.join(TMP, "lean", "sales_fair.db")
cs.LEVELS_DB = os.path.join(TMP, "none.db")
at = [1_797_900_000]


def refresh():
    SF.run(db, st, TMP, log=lambda *a: None)
    feed.write(db, st, os.path.join(TMP, "fair_web"), os.path.join(TMP, "feed_web"))
    for p in ("fair_web/items.json", "equip_deviation_web/equip_feed.json", "feed_web/items.json"):   # (a later second)
        at[0] += 1
        os.utime(os.path.join(TMP, p), (at[0], at[0]))


srv = cs.ThreadingHTTPServer(("127.0.0.1", 0), cs.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()


def get(path):
    try:
        r = urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{srv.server_port}{path}", headers={"Accept-Encoding": "gzip"}))
    except urllib.error.HTTPError as e:
        return e.code
    b = r.read()
    return json.loads(gzip.decompress(b) if r.headers.get("Content-Encoding") == "gzip" else b)


row = lambda key: next(r for r in get("/api/fair/items")["items"] if r["key"] == str(key))   # noqa: E731
variant = lambda ck: next(dict(zip(v["cols"], r)) for v in [get("/api/variants")] for r in v["rows"] if r[0] == f"{AXE}|{ck}")   # noqa: E731
near = lambda a, b, by=1e-3: abs(a / b - 1) < by   # noqa: E731
checks = []

# ---------- the cheap copy sold most ----------
offer(0, ORE, 100)
for h in (1, 3, 5, 30, 32):
    offer(h, AXE, 20_000, stats(65))
for h in (2, 4, 6, 31):
    offer(h, AXE, 700_000, stats(69))
offer(33, AXE, 800_000, stats(69), sold=0)
refresh()
own = {r["key"]: r for r in json.load(open(os.path.join(TMP, "fair_web", "items.json")))["items"]}
r, v, d = row(AXE), variant(CHEAP), get(f"/api/fair/item?key={AXE}")
checks.append(("the row names its most-sold copy, its numbers that copy's: its sales alone, the last 24 h's, its last",
               [r[k] for k in ("copy", "sales", "sales_24h", "mesos_24h", "med_24h", "last_price", "s_med")], ["WATK 65, 7 slots left", 5, 2, 40_000, 20_000, 20_000, 20_000]))
checks.append(("... its fair the Variants tab's, no band", (r["fair"], r["lo"], r["hi"], r["sigma_pct"]), (v["fair"], None, None, None)))
checks.append(("... the same columns as every row, and the copy", set(r) - {"copy"}, set(own[str(ORE)])))
checks.append(("another kind's row: the refresh's, as it is", row(ORE), own[str(ORE)]))
checks.append(("its chart: that copy's sales at their own prices, none of another copy's", ([s[3] for s in d["sales"]], d["copy"], d["variant"]), ([20_000] * 5, r["copy"], f"{AXE}|{CHEAP}")))
checks.append(("... the line ends at the list's fair, in time order, none before its first sale",
               (d["fair"][-1][1], d["fair"] == sorted(d["fair"], key=lambda p: p[0]), d["fair"][0][0] > d["sales"][0][0], d["generated_ms"] == get("/api/fair/items")["meta"]["generated_ms"]), (r["fair"], True, True, True)))
checks.append(("... no other copy's price anywhere in it", max(p[3] for p in d["fair"]) < 30_000, True))
o = get(f"/api/fair/item?key={ORE}")
checks.append(("another kind's chart: the refresh's file, no copy", ("copy" in o, len(o["sales"])), (False, 1)))

# ---------- the dear copy sells more: all of it that one's ----------
for h in (40, 41):
    offer(h, AXE, 700_000, stats(69))
offer(42, AXE, 600_000, stats(69), OURS)
refresh()
r, v, d = row(AXE), variant(DEAR), get(f"/api/fair/item?key={AXE}")
checks.append(("another copy the most sold: the row is that one's", (r["copy"], r["sales"], r["fair"], r["last_price"]), ("WATK 69, 7 slots left", 7, v["fair"], 600_000)))
checks.append(("... its chart too, its whole past, nothing of the cheap copy's", ([s[3] for s in d["sales"]], min(p[1] for p in d["fair"]) > 500_000), ([700_000] * 6 + [600_000], True)))
checks.append(("... our own store's sale marked, each sale's fair before it", ([s[9] for s in d["sales"]], d["sales"][0][8], near(d["sales"][-1][8], 700_000, 0.05)), ([""] * 6 + ["o"], None, True)))
checks.append(("... no mixed line: the refresh's own file has the jump", any(p[1] < 100_000 for x in open(os.path.join(TMP, "fair_web", "hist", f"{AXE}.jsonl")) for p in json.loads(x).get("f", ())), True))
b = get(f"/api/buy-level?key={AXE}")
checks.append(("the bid line is the same copy's, and never over its fair", (b["ck"], b["label"], 0 < b["now"][1] < r["fair"]), (DEAR, "WATK 69, 7 slots left", True)))
w = get(f"/api/fair/item?key={AXE}&days=0.1")
checks.append(("only the days asked for: the line's point before them kept; a word for days: all of it",
               (w["since_ms"] == d["generated_ms"] - 8_640_000 - 3_600_000, all(s[0] >= w["since_ms"] for s in w["sales"]), w["fair"][-1] == d["fair"][-1],
                len(get(f"/api/fair/item?key={AXE}&days=x")["sales"]), len(get(f"/api/fair/item?key={AXE}")["sales"])), (True, True, True, 7, 7)))

# ---------- our buys: that copy's alone ----------
ops = sqlite3.connect(cs.OPS_DB_PATH)
ops.execute("CREATE TABLE IF NOT EXISTS buy_orders (id INTEGER PRIMARY KEY, item_id INTEGER, done_at TEXT, price INTEGER, result TEXT, low_key TEXT, status TEXT)")
ops.executemany("INSERT INTO buy_orders (id, item_id, done_at, price, result, low_key, status) VALUES (?, ?, '2026-12-21T09:00:00Z', ?, 'bought 1', ?, 'done')",
                [(1, AXE, 300_000, f"{AXE}|{DEAR}"), (2, AXE, 1_500, f"{AXE}|{CHEAP}")])
ops.commit()
checks.append(("our buys on its chart: that copy's alone; the other's on the Variants tab",
               ([x[1] for x in get(f"/api/buy-level?key={AXE}")["ours"]], [x[1] for x in get("/api/buy-level?key=" + urllib.parse.quote(f"{AXE}|{CHEAP}"))["ours"]]), ([300_000], [1_500])))

# ---------- its saved line, as the Variants tab draws it ----------
s = sqlite3.connect(os.path.join(TMP, "levels.db"))
s.executescript(LS.SCHEMA)
t0 = d["sales"][0][0]
pts = [[t0 - 1000, 0, "sales", None, None, None], [t0 + 900_000, 300_000, "cap", 700_000, 0.8, 690_000.0]]
s.execute("INSERT INTO lv (key, new) VALUES (?, ?)", (f"{AXE}|{DEAR}", json.dumps(pts)))
s.commit()
cs.LEVELS_DB = os.path.join(TMP, "levels.db")
cs._FAIR_ITEMS["mtime"] = None
cs._FAIR_COPY.clear()
read, LS.offers_of = LS.offers_of, None   # (its offers aren't read then: most of the time it takes)
e = get(f"/api/fair/item?key={AXE}")
LS.offers_of = read
checks.append(("with a saved line: the fair out of it, every sale from the database, no offer read",
               ({p[1] for p in e["fair"][:-2]}, len(e["sales"]), e["fair"][-1][1]), ({690_000}, 7, r["fair"])))
s.execute("UPDATE lv SET new = ?", (json.dumps(pts + [[t0 + 1_800_000, 0, "never", None, None]]),))
s.commit()
cs._FAIR_COPY.clear()
e = get(f"/api/fair/item?key={AXE}")
checks.append(("... one no longer gone on with (not bought any more): worked out on its sales and offers", ({p[1] for p in e["fair"]} == {690_000, r["fair"]}, len(e["sales"]), near(e["fair"][0][1], 700_000)), (False, 7, True)))

# ---------- the fair a day ago ----------
import variants as V  # noqa: E402
H = 3_600_000
line = [[H * i, 0, "cap", 1, 1, 100.0 if i < 60 else 200.0] for i in range(1, 100)]
checks.append(("a day ago by the saved line, smoothed as the chart's", (near(V.day_ago("1|x", [], [], line, 50 * H), 100), near(V.day_ago("1|x", [], [], line, 99 * H), V.smoothed(V.saved_line(line), 99 * H)[-1][1], 3e-3),   # (fair_formula.SETTLED)
              
               V.day_ago("1|x", [], [], line, H // 2)), (True, True, None)))
kept = [[H * i, 5.0] for i in range(1, 61)]
checks.append(("... without one by the rows kept; none when those don't go back far enough, or before its first sale",
               (near(V.day_ago("1|x", kept, [], None, 40 * H), 1e5), V.day_ago("1|x", kept, [], None, 10 * H), V.day_ago("1|x", kept[:5], [], None, H // 2)), (True, None, None)))

# ---------- the state can't be read: no number rather than the mixed one ----------
kept_state, cs.LEAN_STATE = cs.LEAN_STATE, os.path.join(TMP, "none", "x.db")
cs._FAIR_ITEMS["mtime"] = None
r = row(AXE)
checks.append(("without the refresh's state: equipment without a fair, the rest as it is; its chart says so", (r["fair"], r["s_med"], row(ORE)["fair"] == own[str(ORE)]["fair"], get(f"/api/fair/item?key={AXE}")), (None, None, True, 400)))
cs.LEAN_STATE = kept_state

# ---------- the page ----------
page = open(os.path.join(ROOT, "review", "fair.html"), encoding="utf-8").read()
checks.append(("the page names the copy in the list, the title, the embed and the legend, and shows no band for one",
               ("${r.copy ?" in page, "<b>· ${esc(d.copy)}</b>" in page, "${d.copy ? `${esc(d.copy)} · ` : \"\"}fair now" in page, "`fair of ${esc(d.copy)}`" in page, '${PAY_TILE}${d.copy ? "" : st(' in page), (True,) * 5))
conclude(checks)
