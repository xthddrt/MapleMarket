"""The Buyers tab's Not Traded section (untraded.py, central_server's untraded_*; owner, 2026-12-30, OWNER_DECISIONS 357 to 361): the
bargain sales we could have sold on, as judged when read by the feed, the buyers' table and the rules of the moment, the day before the first round
by the saved buy-level lines; the list without what is in Trades; a row's chart; the page's outcome words. Offline: a temp server. Ends with "FAILURES: n"."""
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
from urllib.parse import urlparse
from conclude import conclude

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_untraded_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs  # noqa: E402
import equip_feed  # noqa: E402
import low_offers  # noqa: E402
import pricing  # noqa: E402
import sales  # noqa: E402
import trade_items  # noqa: E402
import untraded  # noqa: E402

checks = []
untraded.self_check()
checks.append(("off (the owner's word, OWNER_DECISIONS 363)", cs.UNTRADED_ON, False))
cs.UNTRADED_ON = True   # (the section as it is when it is brought back)
cs.DB = db = cs.open_db()
sales.ensure_table(db)
cs.ensure_web_changes(db)
traded = lambda lo, hi: [i for i in range(lo, hi) if i not in trade_items.NOT_TRADED and i not in equip_feed.excluded() and not trade_items.held_key(i)]  # noqa: E731
(SCROLL, SCROLL2), POTION, EQ, CAP, CHARM = traded(2040800, 2040900)[:2], traded(2000000, 2001000)[0], traded(1302000, 1303000)[0], 1002000, 5130000
CUT = next(i for i in sorted(trade_items.NOT_TRADED) if i // 1000000 == 2)
db.execute("CREATE TABLE game_items (item_id INTEGER PRIMARY KEY, name TEXT, category TEXT, is_cash INTEGER, untradeable INTEGER, nx_period_days INTEGER, "
           "one_of_a_kind INTEGER, req_job INTEGER, req_level INTEGER, item_type TEXT, sub_category TEXT, info TEXT, description TEXT)")
db.executemany("INSERT INTO game_items (item_id, name, category, is_cash) VALUES (?, ?, ?, ?)",
               [(EQ, "Sword", "Equip", 0), (CAP, "Cash hat", "Equip", 1), (CHARM, "Charm", "Cash", 1), (SCROLL, "Scroll", "Use", None), (SCROLL2, "Scroll 2", "Use", None),
                (POTION, "Elixir", "Use", None), (CUT, "Cut", "Use", None)])
db.commit()
cs.lows_start()
cs._UNTRADABLE.update(ids={CHARM}, at=time.time())
buy = {SCROLL, SCROLL2, POTION, CAP}
cs._BUY_IDS.update(ids=buy, limited=set(), at=time.time() + 9e9)
row = lambda i, g, fair, blend, **k: dict({"item_id": i, "group": g, "kind": "stackable", "fair": fair, "blend": blend, "chance": 1.0, "n_sales": 50}, **k)  # noqa: E731
rows = {r["item_id"]: r for r in (row(SCROLL, "Scroll", 200_000.0, 260_000.0), row(SCROLL2, "Scroll", 200_000.0, 260_000.0), row(POTION, "Use", 1_000.0, 1_200.0), row(CHARM, "NX", 75_000.0, 75_000.0),
                                  row(CUT, "Scroll", 100_000.0, 100_000.0))}
cs._feed_load = lambda: {"rows": rows, "fair": {}, "snapshot_ms": None}
now = int(time.time() * 1000)
S = lambda watk: json.dumps({"Type": "Sword", "Weapon Attack": {"value": watk}, "Remaining Enhancements": {"value": 7}})  # noqa: E731
K = lambda watk: low_offers.key_of(EQ, S(watk), True).split("|", 1)[1]  # noqa: E731
group = {"s": [[1_000_000, "x", f"s{i}", now - 3_600_000] for i in range(4)], "a": [], "w": [], "ns": 4.0, "nt": now - 3_600_000}
cs._equip_table = lambda: {"items": {str(EQ): {K(20): group}}}
iso = lambda m: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - m * 60))  # noqa: E731
n, ids = [0], {}


def scan(mins, seller, *items):
    """One shop read `mins` minutes ago: items (item id, price, bundle, quantity left, listed, stats, more)."""
    n[0] += 1
    ids[seller] = n[0]
    li = [dict({"id": n[0] * 100 + k, "scan_id": n[0], "position": k, "item_name": f"n{i}", "item_id": i, "quantity": q, "listed_quantity": had, "bundle_size": b, "price": p,
                "sold": int(q == 0), "stats": s, "serial": None}, **(more[0] if more else {})) for k, (i, p, b, q, had, s, *more) in enumerate(items)]
    cs.ingest({"machine": "pc", "table": "scans", "rows": [{"scan": {"id": n[0], "scanned_at": iso(mins), "channel": 5, "room": 3, "seller": seller, "seller_id": n[0],
                                                                     "shop_id": n[0]}, "listings": li}]})


def count(*sellers):
    """Their reads' sales counted, as record_sales does it 10 to 20 minutes later: what of each slot is gone."""
    for lid, sid, price, b, q, had, at in db.execute(
            "SELECT l.id, l.scan_id, l.price, l.bundle_size, l.quantity, l.listed_quantity, s.scanned_at FROM listings l JOIN scans s ON s.id = l.scan_id "
            f"WHERE l.listed_quantity > l.quantity AND s.seller IN ({', '.join('?' * len(sellers))}) ORDER BY l.id", sellers).fetchall():
        db.execute("INSERT INTO sales (kind, quantity, unit_price, bundle_size, seen_at, scan_id, listing_id) VALUES ('sold_on_first_sight', ?, ?, ?, ?, ?, ?)",
                   (had - q, price, b, at, sid, lid))
    db.commit()


def seen(hours=1, **q):
    """The section's answer, its rows by seller."""
    v = cs.buyers_api(urlparse(f"/api/buyers/untraded?hours={hours}" + "".join(f"&{k}={x}" for k, x in q.items())))
    return v, {r["seller"]: r for r in v["rows"]}


one = lambda i, p, s=None, left=0, **more: (i, p, 1, left, 1, s, more)  # noqa: E731
OURS = trade_items.OUR_SELLERS[0]
bid = pricing.profit

# the day before the first round: by the saved buy-level line of then, one without a line by the fair of now
T = int(time.time() * 1000)
line = [[T - 40 * 3_600_000, 1, "cap", 9e9, 1.0, 9e9], [T - 30 * 3_600_000, 70_000, "cap", 100_000, 0.9, 120_000], [T - 10 * 3_600_000, 9_000, "profit 1/2", 90_000, 0.9, 110_000],
        [T - 60_000, 1, "cap", 10, 1.0, 10]]
import level_store  # noqa: E402
cs._levels_ro = lambda: sqlite3.connect(":memory:")
level_store.points = lambda s, key: line if key == str(SCROLL) else [[T - 30 * 3_600_000, 600_000, "cap 3/4", 1e6, 0.9, 1e6]] if key == f"{EQ}|{K(20)}" else None
scan(20 * 60, "Then", one(SCROLL, 75_000))          # over the bid of 20 hours ago, 70,000
scan(20 * 60, "Bought", one(SCROLL, 70_000))        # ... at it: our rules took it
scan(20 * 60, "Over", one(SCROLL, 85_001))
scan(5 * 60, "Later", one(SCROLL, 60_000))          # by the line's next point
scan(20 * 60, "NoLine", one(CUT, 20_000))
scan(26 * 60, "Old", one(SCROLL, 5))
scan(20 * 60, "Ours too", one(EQ, 500_000, S(20), serial="cc" * 8))   # a copy under its line's bid ...
scan(20 * 60, "Again", one(EQ, 500_000, S(20), serial="aa" * 8))      # ... and one whose own earlier sales are all but one of those the line is on
_sales = group["s"]
group["s"] = [[1_000_000, "x", equip_feed.serial_key(sk), T - h * 3_600_000] for sk, h in (("aa" * 8, 50), ("aa" * 8, 40), ("bb" * 8, 30), ("dd" * 8, 1))]
count("Then", "Bought", "Over", "Later", "NoLine", "Old", "Ours too", "Again")
checks.append(("before the first round: an empty list", seen()[0]["rows"], []))
r = cs.untraded_round()
group["s"] = _sales
v, by = seen(24)
eq = {s: by.pop(s) for s in ("Ours too", "Again")}
checks.append(("a past sale of a copy under its line's bid: one we'd have bought; not this very copy, whose own earlier sales don't count for it",
               [(x["code"], "1 identical sale" in x["why"]) for x in eq.values()], [("buy", False), ("bid", True)]))
checks.append(("the first round: the last 24 hours' sales, each by its line of then", (r, {s: (x["code"], x["fair"], x["blend"], x["profit"], x["low"]) for s, x in by.items()}),
               ({"sales": 7, "kept": 6}, {"Then": ("bid", 100_000, 120_000, round(bid(120_000, 75_000)), None), "Bought": ("buy", 100_000, 120_000, round(bid(120_000, 70_000)), None),
                                          "Later": ("profit", 90_000, 110_000, round(bid(110_000, 60_000)), None),
                                          "NoLine": ("list", 100_000.0, 100_000.0, round(bid(100_000, 20_000)), None)})))
checks.append(("... with the bid of then in the words, and from when", (by["Then"]["why"], abs(cs._ms(v["since"]) - (T - 24 * 3_600_000)) < 60_000), ("over our bid of then, 70,000", True)))

# from then on: judged when read, by the fair and the rules of that moment; kept once counted
scan(9, "Half", one(SCROLL, 100_000))
scan(9, "Over85", one(SCROLL2, 170_001))
scan(9, OURS, one(EQ, 10_000, S(20)))
scan(9, "Charm", one(CHARM, 30_000))                                # can't be traded again
scan(9, "Lasts", one(SCROLL2, 9_000, expires_at="2027-01-05"))      # a copy that expires
scan(9, "Dear", one(EQ, 850_000, S(20)))                            # a copy with sales: at 85% of its floor, over our bid
scan(9, "Never", one(EQ, 5, S(30)))                                 # never sold: no floor
scan(9, "Unread", one(EQ, 5, None))
scan(9, "Part", (POTION, 80_000, 100, 100, 600, None), (POTION, 85_000, 100, 500, 510, None))   # 500 sold at 800 each; 10 at 850: too little
scan(9, "Up", one(SCROLL2, 1_000, left=1))                          # an offer, whatever its price
r = cs.untraded_round()
checks.append(("read, not counted yet: nothing new", (r, seen()[0]["all"]), ({"sales": 0, "kept": 0}, 0)))
rows[SCROLL].update(fair=1.0, blend=1.0)   # (the fair has moved when they are counted)
count("Half", "Over85", OURS, "Charm", "Lasts", "Dear", "Never", "Unread", "Part", "Up")
r = cs.untraded_round()
rows[SCROLL].update(fair=200_000.0, blend=260_000.0)
v, by = seen()
checks.append(("counted: at 85% of the floor or less with 40k+ for the units sold; none untradable, expiring, without a floor, ours or still up; by the fair of when read",
               (r, {s: (x["code"], x["units"], x["fair"], x["blend"], x["profit"]) for s, x in by.items()}),
               ({"sales": 10, "kept": 3}, {"Half": ("buy", 1, 200_000.0, 260_000.0, round(bid(260_000, 100_000))), "Dear": ("bid", 1, 1_000_000.0, 1_000_000.0, round(bid(1_000_000, 850_000))),
                                           "Part": ("profit", 500, 1_000.0, 1_200.0, round(bid(1_200, 800, 500)))})))
checks.append(("nothing new: nothing read again", cs.untraded_round(), {"sales": 0, "kept": 0}))

# what is in Trades isn't here: an order of it, a no-order; one our rules refused stays, with their words
order = lambda seller, price, **k: dict({"machine": "m", "seen_at": iso(9), "channel": 5, "room": 3, "seller": seller, "seller_id": ids[seller], "title": "t", "slot": 1,  # noqa: E731
                                         "item_id": SCROLL, "item_name": "Scroll", "price": price, "bundle_size": 1, "units": 1, "buy_limit": 9e9, "fair": 200_000.0,
                                         "expected_profit": 1.0}, **k)
rows[SCROLL]["n_sales"] = 1   # (the server's refusal: too few sales)
cs.post_orders({"orders": [order("Half", 100_000)]})
v, by = seen()
checks.append(("a refused order's sale stays, by the server's reason", (by["Half"]["code"], "fewer than" in by["Half"]["why"]), ("few", True)))
rows[SCROLL]["n_sales"] = 50
cs.post_orders({"orders": [order("Half", 100_000, seen_at=iso(8)), order("Then", 75_000, no_order="sold before we read it", sold=True)]})
v, by = seen(24)
checks.append(("an order's and a no-order's sale are in Trades: not here", ("Half" in by, "Then" in by, v["all"]), (False, False, 7)))
api = cs.buyers_api(urlparse("/api/buyers?hours=1"))
checks.append(("... and Trades has their profit at the blend, the floor beside it",
               [(o["fair"], o["blend"], o["expected_profit"]) for o in api["orders"] if o["status"] == "open"] + [(u["fair"], u["blend"], u["profit"]) for u in api["edge"]["unordered"]],
               [(200_000.0, 260_000, round(bid(260_000, 100_000))), (200_000.0, 260_000, round(bid(260_000, 75_000)))]))
v = seen(24, sort="profit", dir=-1, n=2)[0]
checks.append(("sorted and cut on the server, the count of all", (len(v["rows"]), v["rows"][0]["profit"] >= v["rows"][1]["profit"], v["all"]), (2, True, 7)))

# a row's chart: the item's, or a copy's own variant
cs._equip_ids()
chart = lambda k: cs.buyers_api(urlparse(f"/api/buyers/chart?untraded={k}"))  # noqa: E731
checks.append(("the chart a row opens", [chart(by[s]["key"])["chart"] for s in ("Part", "Dear", "NoLine")],
               [["fair", str(POTION)], ["variants", f"{EQ}|{K(20)}"], ["fair", str(CUT)]]))
checks.append(("... no such row", chart(10 ** 9), {"error": "no such listing"}))

# switched off: no rows, and the page is told so; a day later, back on: begun again with the last 24 hours
told = lambda: cs.buyers_api(urlparse("/api/buyers?hours=1"))["untraded"]  # noqa: E731
on = told()
cs.UNTRADED_ON = False
checks.append(("off: the page is told, nothing to show", (on, told(), seen(24)[0]["rows"]), (True, False, [])))
cs.UNTRADED_ON = True
u = untraded.open_db(cs.UNTRADED_DB)
untraded.meta(u, "round", time.time() - 25 * 3600)
untraded.meta(u, "since", "2020-01-01T00:00:00Z")
u.commit()
u.close()
cs.untraded_round()
checks.append(("... back after a day: from 24 hours back", abs(cs._ms(seen(24)[0]["since"]) - (time.time() - 24 * 3600) * 1000) < 60_000, True))

# every outcome the server gives has its words on the page
page = open(os.path.join(ROOT, "review", "buyers.html"), encoding="utf-8").read()
words = set(re.findall(r"(\w+): \"", page.split("const WHY = {", 1)[1].split("};", 1)[0]))
src = open(os.path.join(ROOT, "central_server.py"), encoding="utf-8").read().split("def _never_buy", 1)[1].split("def _untraded_reads", 1)[0]
codes = {c for t in re.findall(r"return \(?\"(\w+)\",|\(\"(\w+)\", \"", src) for c in t if c}
codes |= set(re.findall(r"\"(\w+)\" (?:if|\n)", open(os.path.join(ROOT, "untraded.py"), encoding="utf-8").read().split("def code_of", 1)[1].split("def hold", 1)[0]))
codes -= set(untraded.NEVER)
checks.append(("the page has words for every outcome", (sorted(codes - words), len(codes) >= 10), ([], True)))
conclude(checks)
