"""The Buyers tab's Not Traded section (untraded.py, central_server's untraded_*; owner, 2026-12-30, OWNER_DECISIONS 357 to 359): the
bargain sales and offers we could sell on, as judged when read by the feed, the buyers' table and the rules of the moment; the list without
what is in Trades; a row's chart; the page's outcome words. Offline: a temp server. Ends with "FAILURES: n"."""
import json
import os
import re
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
    """The section's answer, its rows by seller ("+ sale" a sale's)."""
    v = cs.buyers_api(urlparse(f"/api/buyers/untraded?hours={hours}" + "".join(f"&{k}={x}" for k, x in q.items())))
    return v, {r["seller"] + (" sale" if r["sale"] else ""): r for r in v["rows"]}


checks.append(("before the first round: an empty list", seen()[0]["rows"], []))
one = lambda i, p, s=None, left=1, **more: (i, p, 1, left, 1, s, more)  # noqa: E731
OURS = trade_items.OUR_SELLERS[0]
scan(9, "At90", one(SCROLL, 160_000))                           # (80%: at 90% our own rule wouldn't order it below)
scan(9, "Over90", one(SCROLL2, 180_001), one(SCROLL2, 180_001, None, 0))
scan(9, OURS, one(EQ, 10_000, S(20)), one(EQ, 10_000, S(20), 0))
scan(9, "Small", (POTION, 90_000, 100, 100, 100, None))         # 900 each: 90% of the floor, 100 x (0.97 x 1,199 - 900) = 26k
scan(9, "Tiny", (POTION, 9_000, 10, 10, 10, None))              # ten of them: 2.6k, under the 20k
scan(9, "Charm", one(CHARM, 20_000), one(CHARM, 30_000, None, 0))   # can't be traded again: neither the offer nor the sale
scan(9, "Cut", one(CUT, 20_000))
scan(9, "Lasts", one(SCROLL2, 9_000, expires_at="2027-01-05"), one(SCROLL2, 9_000, None, 0, expires_at="2027-01-05"))   # a copy that expires: neither
scan(9, "Dear", one(EQ, 900_000, S(20)))                        # a copy with sales: at 90% of its floor, over our bid
scan(9, "Never", one(EQ, 5, S(30)), one(EQ, 5, S(30), 0))       # never sold: no floor, so neither, whatever its price
scan(9, "Unread", one(EQ, 5, None), one(EQ, 5, None, 0))
scan(9, "Part", (POTION, 80_000, 100, 100, 600, None), (POTION, 85_000, 100, 500, 510, None))   # 500 sold at 800 each; 10 at 850: too little
scan(9, "Gone", one(SCROLL, 100_000, None, 0))
r = cs.untraded_round()
v, by = seen()
checks.append(("one round: every read judged; the offers at 90% of the floor or less with 20k+ for the whole offer, none we couldn't sell on, none without a "
               "floor, none of ours; no sale before it is counted",
               (r["reads"], r["listings"], sorted(by), v["sales"], v["offers"]), (13, 20, ["At90", "Cut", "Dear", "Part", "Small"], 0, 6)))
checks.append(("why each isn't a buy, by what we never buy, then the server's own rule", {s: x["code"] for s, x in by.items() if s != "Part"},
               {"At90": "buy", "Cut": "list", "Dear": "bid", "Small": "profit"}))
checks.append(("a potion under its minimum a unit: the rule's own words", ("a unit brings" in by["Small"]["why"], by["Small"]["units"]), (True, 100)))
checks.append(("the numbers: the floor, the blend, the profit at the blend as our store would list it",
               (by["At90"]["fair"], by["At90"]["blend"], by["At90"]["profit"]), (200_000.0, 260_000.0, round(pricing.profit(260_000, 160_000)))))

# the sales, counted later, by the fair of when they were read (the scroll's has moved since): the same two numbers, for the units sold
rows[SCROLL].update(fair=1.0, blend=1.0)
count("Over90", OURS, "Charm", "Lasts", "Never", "Unread", "Part", "Gone")
r = cs.untraded_round()
rows[SCROLL].update(fair=200_000.0, blend=260_000.0)
v = seen()[0]
got = [(x["seller"], x["units"], x["remain"], x["fair"], x["blend"], x["profit"]) for x in sorted(v["rows"], key=lambda x: x["key"]) if x["sale"]]
checks.append(("the sales by the same rule, for the units sold: not over 90%, not too little, none untradable, expiring, without a floor or ours",
               (r["sales"], v["sales"], v["offers"], sorted(got)),
               (2, 2, 6, [("Gone", 1, 0, 200_000.0, 260_000.0, round(pricing.profit(260_000, 100_000))),
                          ("Part", 500, 100, 1_000.0, 1_200.0, round(pricing.profit(1_200, 800, 500)))])))
checks.append(("nothing new: nothing read again", cs.untraded_round(), {"reads": 0, "listings": 0, "offers": 0, "sales": 0}))

# what is in Trades isn't here: an order of it, a no-order; one our rules refused stays, with their words
order = lambda seller, price, **k: dict({"machine": "m", "seen_at": iso(9), "channel": 5, "room": 3, "seller": seller, "seller_id": ids[seller], "title": "t", "slot": 1,  # noqa: E731
                                         "item_id": SCROLL, "item_name": "Scroll", "price": price, "bundle_size": 1, "units": 1, "buy_limit": 9e9, "fair": 200_000.0,
                                         "expected_profit": 1.0}, **k)
rows[SCROLL]["n_sales"] = 1   # (the server's refusal: too few sales)
cs.post_orders({"orders": [order("At90", 160_000)]})
v, by = seen()
checks.append(("a refused order's offer stays, by the server's reason", (by["At90"]["code"], "fewer than" in by["At90"]["why"]), ("few", True)))
rows[SCROLL]["n_sales"] = 50
cs.post_orders({"orders": [order("At90", 160_000, seen_at=iso(8)), order("Gone", 100_000, no_order="sold before we read it", sold=True)]})
v, by = seen()
checks.append(("an order's offer and a no-order's sale are in Trades: not here", ("At90" in by, "Gone sale" in by, v["sales"], v["offers"]), (False, False, 1, 5)))
api = cs.buyers_api(urlparse("/api/buyers?hours=1"))
checks.append(("... and Trades has their profit at the blend, the floor beside it",
               [(o["fair"], o["blend"], o["expected_profit"]) for o in api["orders"] if o["status"] == "open"] + [(u["fair"], u["blend"], u["profit"]) for u in api["edge"]["unordered"]],
               [(200_000.0, 260_000, round(pricing.profit(260_000, 160_000))), (200_000.0, 260_000, round(pricing.profit(260_000, 100_000)))]))

# an offer kept, sold later: its sale in its place
scan(0, "Cut", one(CUT, 20_000, None, 0))
cs.untraded_round()
before = "Cut" in seen()[1]
count("Cut")
cs.untraded_round()
v, by = seen()
checks.append(("an offer sold later: its sale in its place, once counted", (before, "Cut" in by, by["Cut sale"]["code"], v["sales"], v["offers"]), (True, False, "list", 2, 4)))
v = seen(sort="profit", dir=-1, n=2)[0]
checks.append(("sorted and cut on the server, the counts of all", (len(v["rows"]), v["rows"][0]["profit"] >= v["rows"][1]["profit"], v["sales"], v["offers"]), (2, True, 2, 4)))
checks.append(("sales or offers alone", [{r["sale"] for r in seen(only=k)[0]["rows"]} for k in ("sale", "offer")], [{1}, {0}]))

# a row's chart: the item's, or a copy's own variant
cs._equip_ids()
every = {(r["seller"], r["sale"]): r["key"] for r in seen()[0]["rows"]}
chart = lambda *k: cs.buyers_api(urlparse("/api/buyers/chart?untraded=" + quote(every[k])))  # noqa: E731
checks.append(("the chart a row opens, a sale's too", [chart("Small", 0)["chart"], chart("Dear", 0)["chart"], chart("Cut", 1)["chart"]],
               [["fair", str(POTION)], ["variants", f"{EQ}|{K(20)}"], ["fair", str(CUT)]]))
checks.append(("... no such row", cs.buyers_api(urlparse("/api/buyers/chart?untraded=nobody")), {"error": "no such listing"}))

# every outcome the server gives has its words on the page
page = open(os.path.join(ROOT, "review", "buyers.html"), encoding="utf-8").read()
words = set(re.findall(r"(\w+): \"", page.split("const WHY = {", 1)[1].split("};", 1)[0]))
src = open(os.path.join(ROOT, "central_server.py"), encoding="utf-8").read().split("def untraded_why", 1)[1].split("def _untraded_scans", 1)[0]
codes = {c for t in re.findall(r"return \(?\"(\w+)\",|\(\"(\w+)\", \"", src) for c in t if c}
codes |= set(re.findall(r"\"(\w+)\" (?:if|\n)", open(os.path.join(ROOT, "untraded.py"), encoding="utf-8").read().split("def code_of", 1)[1].split("def keep", 1)[0]))
codes -= set(untraded.NEVER)
checks.append(("the page has words for every outcome", (sorted(codes - words), len(codes) >= 10), ([], True)))
conclude(checks)
