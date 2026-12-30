"""The Buyers tab's Not Traded section (untraded.py, central_server's untraded_*; owner, 2026-12-30, OWNER_DECISIONS 357): a shop read's
listings judged by the feed, the buyers' table and the rules of the moment; the list without what is in Trades; a row's chart; the
page's outcome words. Offline: a temp server. Ends with "FAILURES: n"."""
import json
import math
import os
import re
import sqlite3
import sys
import tempfile
import time
from urllib.parse import quote, urlparse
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
cs.LEAN_STATE = os.path.join(TMP, "state.db")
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
st = sqlite3.connect(cs.LEAN_STATE)
st.execute("CREATE TABLE num (key TEXT PRIMARY KEY, q REAL, n REAL, nt INTEGER, k REAL, c INTEGER, t0 INTEGER)")
st.execute("INSERT INTO num VALUES (?, ?, 3.0, 0, 0, 3, 0)", (f"{EQ}|{K(30)}", math.log10(1_090_000)))
st.commit()
iso = lambda m: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - m * 60))  # noqa: E731
n, ids = [0], {}


def scan(mins, seller, *items):
    """One shop read `mins` minutes ago: items (item id, price, bundle, quantity left, listed, stats, sold, more)."""
    n[0] += 1
    ids[seller] = n[0]
    li = [dict({"id": n[0] * 100 + k, "scan_id": n[0], "position": k, "item_name": f"n{i}", "item_id": i, "quantity": q, "listed_quantity": had, "bundle_size": b, "price": p,
                "sold": sold, "stats": s, "serial": None}, **(more[0] if more else {})) for k, (i, p, b, q, had, s, sold, *more) in enumerate(items)]
    cs.ingest({"machine": "pc", "table": "scans", "rows": [{"scan": {"id": n[0], "scanned_at": iso(mins), "channel": 5, "room": 3, "seller": seller, "seller_id": n[0],
                                                                     "shop_id": n[0]}, "listings": li}]})


def seen(hours=1, **q):
    """The section's answer, its rows by seller."""
    v = cs.buyers_api(urlparse(f"/api/buyers/untraded?hours={hours}" + "".join(f"&{k}={x}" for k, x in q.items())))
    return v, {r["seller"]: r for r in v["rows"]}


checks.append(("before the first round: an empty list", seen()[0]["rows"], []))
one = lambda i, p, s=None, sold=0, **more: (i, p, 1, 0 if sold else 1, 1, s, sold, more)  # noqa: E731
scan(9, "At80", one(SCROLL, 160_000))
scan(9, "Over80", one(SCROLL2, 160_001))
scan(9, trade_items.OUR_SELLERS[0], one(EQ, 10_000, S(50)))
scan(9, "Small", (POTION, 80_000, 100, 100, 100, None, 0))      # 800 each: 80% of the floor, 100 x (0.97 x 1,199 - 800) = 36k
scan(9, "Tiny", (POTION, 8_000, 10, 10, 10, None, 0))           # ten of them: 3.6k, under the 20k
scan(9, "Charm", one(CHARM, 20_000))
scan(9, "Cut", one(CUT, 20_000))
scan(9, "Dear", one(EQ, 780_000, S(20)))                        # a copy with sales: under 80% of 1M, over our bid
scan(9, "Half", one(EQ, 900_000, S(20)))
scan(9, "Never", one(EQ, 9_000_000, S(30)))                     # never sold, its offers' median known: whatever its price
scan(9, "First", one(EQ, 5, S(40)))                             # never sold nor offered
scan(9, "Unread", one(EQ, 5, None))
scan(9, "Hat", one(CAP, 77))                                    # an item never sold
scan(9, "Gone", one(SCROLL, 100_000, sold=1))
r = cs.untraded_round()
v, by = seen()
checks.append(("one round: every read judged; the bargains by the floor and the whole offer's profit, all without a price of their own; ours not",
               (r["reads"], r["listings"], sorted(by)), (14, 14, ["At80", "Charm", "Cut", "Dear", "First", "Gone", "Hat", "Never", "Small", "Unread"])))
checks.append(("why each isn't a buy, by what we never buy, then the server's own rule",
               {s: x["code"] for s, x in by.items()}, {"At80": "buy", "Charm": "resale", "Cut": "list", "Dear": "bid", "First": "never", "Gone": "buy", "Hat": "never",
                                                       "Never": "never", "Small": "profit", "Unread": "unread"}))
checks.append(("a potion under its minimum a unit: the rule's own words", (by["Small"]["code"], "a unit brings" in by["Small"]["why"], by["Small"]["units"]), ("profit", True, 100)))
checks.append(("the numbers: the floor, the blend, the profit at the blend as our store would list it",
               (by["At80"]["fair"], by["At80"]["blend"], by["At80"]["profit"]), (200_000.0, 260_000.0, round(pricing.profit(260_000, 160_000)))))
checks.append(("never sold: no floor, the offers' own fair and the profit on it; never offered either: none",
               ([by["Never"][k] for k in ("fair", "blend")], by["Never"]["profit"] < 0, [by["First"][k] for k in ("fair", "blend", "profit")]),
               ([None, 1_000_000.0], True, [None] * 3)))
checks.append(("a sale and the offers told apart, and counted", (by["Gone"]["sold_at"] is not None, by["At80"]["sold_at"], v["all"], v["sold"]), (True, None, 10, 1)))
checks.append(("nothing new: nothing read again", cs.untraded_round()["listings"], 0))

# what is in Trades isn't here: an order of it, a no-order; one our rules refused stays, with their words
order = lambda seller, price, **k: dict({"machine": "m", "seen_at": iso(9), "channel": 5, "room": 3, "seller": seller, "seller_id": ids[seller], "title": "t", "slot": 1,  # noqa: E731
                                         "item_id": SCROLL, "item_name": "Scroll", "price": price, "bundle_size": 1, "units": 1, "buy_limit": 9e9, "fair": 200_000.0,
                                         "expected_profit": 1.0}, **k)
rows[SCROLL]["n_sales"] = 1   # (the server's refusal: too few sales)
cs.post_orders({"orders": [order("At80", 160_000)]})
v, by = seen()
checks.append(("a refused order's offer stays, by the server's reason", (by["At80"]["code"], "fewer than" in by["At80"]["why"]), ("few", True)))
rows[SCROLL]["n_sales"] = 50
cs.post_orders({"orders": [order("At80", 160_000, seen_at=iso(8)), order("Gone", 100_000, no_order="sold before we read it", sold=True)]})
v, by = seen()
checks.append(("an order's and a no-order's offers are in Trades: not here", ("At80" in by, "Gone" in by, v["all"]), (False, False, 8)))
api = cs.buyers_api(urlparse("/api/buyers?hours=1"))
checks.append(("... and Trades has their profit at the blend, the floor beside it",
               [(o["fair"], o["blend"], o["expected_profit"]) for o in api["orders"] if o["status"] == "open"] + [(u["fair"], u["blend"], u["profit"]) for u in api["edge"]["unordered"]],
               [(200_000.0, 260_000, round(pricing.profit(260_000, 160_000))), (200_000.0, 260_000, round(pricing.profit(260_000, 100_000)))]))

# an offer kept, read sold later: the sale is the news, though its price is no bargain any more
scan(0, "Never", one(EQ, 9_000_000, S(30), sold=1))
rows[CUT].update(fair=1.0, blend=1.0)
scan(0, "Cut", one(CUT, 20_000, sold=1))
cs.untraded_round()
v, by = seen()
checks.append(("read sold later: a sale from then on, its first judgement kept",
               [(by[s]["sold_at"] is not None, by[s]["at"] == by[s]["sold_at"], by[s]["at"] > by[s]["first_seen"], by[s]["code"]) for s in ("Never", "Cut")],
               [(True, True, True, "never"), (True, True, True, "list")]))
v, by = seen(sort="profit", dir=-1, n=2)
checks.append(("sorted and cut on the server, the counts of all", (len(v["rows"]), v["rows"][0]["profit"] >= v["rows"][1]["profit"], v["all"]), (2, True, 8)))
checks.append(("one outcome alone", {r["code"] for r in seen(code="never")[0]["rows"]}, {"never"}))

# a row's chart: the item's, a copy's own variant; one neither sold nor offered before the refresh: the item's, said so
cs._equip_ids()
keys = {r["seller"]: r["key"] for r in seen()[0]["rows"]}
chart = lambda s: cs.buyers_api(urlparse("/api/buyers/chart?untraded=" + quote(keys[s])))  # noqa: E731
got = {s: chart(s) for s in ("Small", "Dear", "Never", "First")}
checks.append(("the chart a row opens", {s: c["chart"] for s, c in got.items()},
               {"Small": ["fair", str(POTION)], "Dear": ["variants", f"{EQ}|{K(20)}"], "Never": ["variants", f"{EQ}|{K(30)}"], "First": ["fair", str(EQ)]}))
checks.append(("... why the item's for a copy never offered before", ("never offered before" in got["First"]["note"], got["Never"]["note"]), (True, None)))
checks.append(("... no such row", cs.buyers_api(urlparse("/api/buyers/chart?untraded=nobody")), {"error": "no such listing"}))

# every outcome the server gives has its words on the page
page = open(os.path.join(ROOT, "review", "buyers.html"), encoding="utf-8").read()
words = set(re.findall(r"(\w+): \"", page.split("const WHY = {", 1)[1].split("};", 1)[0]))
src = open(os.path.join(ROOT, "central_server.py"), encoding="utf-8").read().split("def untraded_why", 1)[1].split("def untraded_round", 1)[0]
codes = set(re.findall(r"return \(?\"(\w+)\",|\(\"(\w+)\", \"|code=\"(\w+)\"|None, \"(\w+)\"$", src, re.M))
codes = {c for t in codes for c in t if c} | set(re.findall(r"\"(\w+)\" (?:if|\n)", open(os.path.join(ROOT, "untraded.py"), encoding="utf-8").read().split("def code_of", 1)[1].split("def keep", 1)[0]))
checks.append(("the page has words for every outcome", (sorted(codes - words), len(codes) >= 12), ([], True)))
conclude(checks)
