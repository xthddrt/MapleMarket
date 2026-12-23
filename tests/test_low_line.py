"""The lowest other offers in the server and the buy line on them (owner, 2026-12-10: 60 minutes, 12.5% (20% for an hour); 12-09: 30 and 12.5%), every item
and equipment, "build it now and we'll turn it on when it looks good"): central_server's lows_add (a new scan's offers,
from ingest), _judge_order (post_orders: the numbers on every order; with the switch file the line refuses), POST
/api/lows (the stores' list price) and lows_start (the last hour from the database at a start).
Offline: a temp server database. Prints each check and ends with "FAILURES: n"."""
import json
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_lowline_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import buyers  # noqa: E402
import central_server as cs  # noqa: E402
import low_offers  # noqa: E402
import pricing  # noqa: E402
import sales  # noqa: E402
import trade_items  # noqa: E402

checks = []
cs.DB = db = cs.open_db()
sales.ensure_table(db)
cs.ensure_web_changes(db)
SCROLL, STAR, EQ, NOBODY = 2040804, 2070005, 1302000, 2040805
db.execute("CREATE TABLE game_items (item_id INTEGER PRIMARY KEY, name TEXT, category TEXT, is_cash INTEGER)")
db.executemany("INSERT INTO game_items VALUES (?, ?, ?, ?)", [(EQ, "Sword", "Equip", 0), (1002000, "Cash hat", "Equip", 1),
                                                              (SCROLL, "Scroll", "Use", None)])
db.commit()
cs.lows_start()   # (an empty hour; the equipment ids)
checks.append(("regular equipment goes by the copy; a cash piece and a scroll by the item", sorted(cs.LOW_EQUIP), [EQ]))

A = '{"Type": "Sword", "STR": {"value": 1}, "Weapon Attack": {"value": 20}, "Remaining Enhancements": {"value": 7}}'
B = A.replace('"STR": {"value": 1}', '"STR": {"value": 3}')
KA, KB = low_offers.key_of(EQ, A, True), low_offers.key_of(EQ, B, True)
iso = lambda m: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - m * 60))  # noqa: E731
n = [0]


def scan(mins, seller_id, seller, *items):
    """One shop read `mins` minutes ago: items (item id, price, bundle, stats or None, sold)."""
    n[0] += 1
    rows = [{"id": n[0] * 100 + k, "scan_id": n[0], "position": k, "item_name": "x", "item_id": i, "quantity": 1,
             "bundle_size": b, "price": p, "sold": sold, "stats": st} for k, (i, p, b, st, sold) in enumerate(items)]
    return {"scan": {"id": n[0], "scanned_at": iso(mins), "channel": 5, "room": 3, "seller": seller, "seller_id": seller_id,
                     "shop_id": n[0]}, "listings": rows}


first = scan(20, 11, "Alice", (SCROLL, 1000, 1, None, 0), (EQ, 2_000_000, 1, A, 0), (EQ, 50_000, 1, B, 0))
up = [first,
      scan(5, 12, "Bob", (SCROLL, 2400, 2, None, 0), (SCROLL, 100, 1, None, 1), (STAR, 15_000_000, 800, None, 0)),
      scan(3, 99, trade_items.OUR_SELLERS[0], (SCROLL, 5000, 1, None, 0)),   # our own store: as anyone's
      scan(90, 13, "Old", (SCROLL, 1, 1, None, 0)),                          # sent late: older than the hour
      scan(-30, 14, "Ahead", (SCROLL, 2, 1, None, 0))]                       # a PC's clock half an hour ahead
cs.ingest({"machine": "pc", "table": "scans", "rows": up})
cs.ingest({"machine": "pc", "table": "scans", "rows": [first]})              # the same scan sent again
got = cs.post_lows({"keys": [str(SCROLL), KA, str(EQ), str(STAR), str(NOBODY)]})
want = {str(SCROLL): {"30": [1000.0, 3], "60": [1000.0, 3]},
        KA: {"30": [2_000_000.0, 1], "60": [2_000_000.0, 1]},
        str(EQ): {"30": None, "60": None},
        str(STAR): {"30": [15_000_000.0, 1], "60": [15_000_000.0, 1]},
        str(NOBODY): {"30": None, "60": None}}
checks.append(("POST /api/lows: uploaded scans' unsold offers, each once, our own store's too (OWNER_DECISIONS 251); not late or ahead",
               got["lows"], want))
checks.append(("... with the shop reads behind the 30 minutes and the server's time",
               (got["scans_30"], abs(got["at"] - time.time() * 1000) < 5000), (3, True)))
checks.append(("... a seller left out on request", cs.post_lows({"keys": [str(SCROLL)], "exclude": 11})["lows"][str(SCROLL)]["30"],
               [1200.0, 2]))

live = cs.LOWS
cs.LOWS = low_offers.Store()
cs.lows_start()
checks.append(("a server start reads the same numbers back from the database",
               cs.post_lows({"keys": list(want)})["lows"], want))
cs.LOWS = live


def order(slot, price, seller="Carol", seller_id=21, item=SCROLL, **kw):
    o = {"machine": "mini-10", "seen_at": iso(0), "channel": 5, "room": 3, "seller": seller, "seller_id": seller_id,
         "title": "t", "slot": slot, "item_id": item, "item_name": "thing", "price": price, "bundle_size": 1, "units": 1,
         "buy_limit": 9e9, "fair": 5000.0, "expected_profit": 100.0}
    o.update(kw)
    return o


def row(oid):
    st, result, lows = cs.ops().execute("SELECT status, result, lows FROM buy_orders WHERE id = ?", (oid,)).fetchone()
    return st, result, json.loads(lows) if lows else None


# the switch off: every order goes on and carries its numbers and the verdict
oid, = cs.post_orders({"orders": [order(1, 950)]})["ids"]
st, result, lows = row(oid)
checks.append(("the line off: an order over it is still open", (st, result), ("open", None)))
checks.append(("... with the two numbers, its price each, the coverage and the verdict it would have had", lows,
               {"30": [1000.0, 3], "60": [1000.0, 3], "each": 950.0, "scans_30": 3, "over": True, "on": False, "at": lows["at"]}))

open(cs.LOW_LINE_ON, "w").close()
oid, = cs.post_orders({"orders": [order(2, 950, "Dave", 22)]})["ids"]
st, result, lows = row(oid)
checks.append(("the line on: over 0.90 x the lowest of the 60 minutes (OWNER_DECISIONS 308; 0.875 before) is kept, closed, with why",
               (st, result, lows["over"], lows["on"]),
               ("done", "skipped: over the line: 950 each is 0.95 of the lowest other offer of the last 60 min, 1,000", True, True)))
checks.append(("... the Buyers tab's verdict for it", buyers.no_trip(result), "over_line"))
checks.append(("... and no buyer is sent for it", [o["id"] for o in cs.claim_orders({"machine": "buyer-pc"})["orders"]
                                                  if o["id"] == oid], []))
again, = cs.post_orders({"orders": [order(2, 950, "Dave", 22)]})["ids"]
checks.append(("the same offer read again: judged again, a new closed order", (again != oid, row(again)[0]), (True, "done")))
ok, = cs.post_orders({"orders": [order(3, 900, "Erin", 23)]})["ids"]
checks.append(("exactly 10% under: ordered", row(ok)[0], "open"))
own, = cs.post_orders({"orders": [order(4, 1000, "Alice", 11)]})["ids"]
st, _, lows = row(own)
checks.append(("the order's own seller is no other offer: 1,000 against the next seller's 1,200 (0.83: under the line)",
               (st, lows["30"], lows["60"], lows["over"]), ("open", [1200.0, 2], [1200.0, 2], False)))
checks.append(("an offer we ordered is ours now: the stores' lowest other offer moves on",
               cs.post_lows({"keys": [str(SCROLL)]})["lows"][str(SCROLL)]["30"], [1200.0, 2]))
npc, = cs.post_orders({"orders": [order(5, 1150, "Finn", 24, purpose="npc")]})["ids"]
st, _, lows = row(npc)
checks.append(("a buy for an NPC is not judged, only numbered", (st, lows["over"]), ("open", False)))
none, = cs.post_orders({"orders": [order(6, 10 ** 9, "Gail", 25, item=NOBODY)]})["ids"]
st, _, lows = row(none)
checks.append(("nothing to compare against: bought as now", (st, lows["30"], lows["over"]), ("open", None, False)))
star, = cs.post_orders({"orders": [order(7, 14_000_000, "Hank", 26, item=STAR, bundle_size=800)]})["ids"]
checks.append(("a star set is judged at its set's price: 14.0M against 15.0M refused", row(star)[0], "done"))

# a "no order" (buyer.no_order: sold before we read it, or skipped on the scraper) comes the order's way: kept in edge.db
# at once, never an order (owner, 2026-12-09: "when we scan a shop it should immediately tell us a buy order or no-order")
n_before = cs.ops().execute("SELECT COUNT(*) FROM buy_orders").fetchone()[0]
nid = cs.post_orders({"orders": [dict(order(9, 500, "Jill", 28), no_order="sold before we read it", sold=True)]})["ids"]
import sqlite3  # noqa: E402
kept = sqlite3.connect(cs.EDGE_DB_PATH).execute("SELECT item_id, seller, each, why, sold_at IS NOT NULL FROM offers").fetchall()
checks.append(("a no-order: no id, no order made, kept for the Buyers tab with why, sold",
               (nid, cs.ops().execute("SELECT COUNT(*) FROM buy_orders").fetchone()[0] - n_before, kept),
               ([None], 0, [(SCROLL, "Jill", 500.0, "sold before we read it", 1)])))
# ... judged by the line as an order of it would have been, never taking the offer (owner, 2026-12-09: "anything that is
# considered market edge should be things we would trade"): the Buyers tab leaves one over the line out of the edge
cs.post_orders({"orders": [dict(order(10, 1150, "Kay", 30), no_order="sold before we read it", sold=True)]})
nl = {s_: json.loads(l_) for s_, l_ in sqlite3.connect(cs.EDGE_DB_PATH).execute("SELECT seller, lows FROM offers")}
checks.append(("... its numbers kept: 500 under the line, 1,150 over it (the line on)",
               {s_: (l_["30"], l_["each"], l_["over"], l_["on"]) for s_, l_ in nl.items()},
               {"Jill": ([1200.0, 2], 500.0, False, True), "Kay": ([1200.0, 2], 1150.0, True, True)}))
checks.append(("... and the lowest other offer doesn't move: we didn't buy it",
               cs.post_lows({"keys": [str(SCROLL)]})["lows"][str(SCROLL)]["30"], [1200.0, 2]))
cs.post_orders({"orders": [dict(order(10, 1150, "Kay", 30), no_order="sold before we read it", sold=True, low_key=["x"])]})
checks.append(("... a later sending keeps the first numbers; a key that is no text is no reason to lose it",
               json.loads(sqlite3.connect(cs.EDGE_DB_PATH).execute("SELECT lows FROM offers WHERE seller = 'Kay'").fetchone()[0])["at"],
               nl["Kay"]["at"]))

# equipment: by the copy, and only with the copy's key from the PC
old, = cs.post_orders({"orders": [order(8, 1_900_000, "Ivy", 27, item=EQ)]})["ids"]
checks.append(("an equipment order from a PC on older code (no copy key): not judged, ordered", row(old), ("open", None, None)))
eq, = cs.post_orders({"orders": [order(9, 1_900_000, "Ivy", 27, item=EQ, low_key=KA)]})["ids"]
checks.append(("with its key: 1.9M against an identical copy at 2.0M refused", row(eq)[0], "done"))
other, = cs.post_orders({"orders": [order(10, 1_900_000, "Ivy", 27, item=EQ, low_key=low_offers.key_of(EQ, B.replace("3}", "9}"), True))]})["ids"]
st, _, lows = row(other)
checks.append(("a copy nobody else offers: ordered", (st, lows["30"]), ("open", None)))
bad, = cs.post_orders({"orders": [order(11, 1_900_000, "Ivy", 27, item=EQ, low_key=str(SCROLL))]})["ids"]
checks.append(("a key that is not this item's copy: not judged", row(bad), ("open", None, None)))
import buyer  # noqa: E402
checks.append(("the PC's key of a copy (buyer.low_key, from the listing's stats) is the server's key of its uploaded scan",
               [buyer.low_key({"item_id": EQ, "stats": st_}, {"kind": "equip piece"}) for st_ in (A, json.loads(A))], [KA, KA]))
checks.append(("... and only equipment carries one", buyer.low_key({"item_id": SCROLL}, {"kind": "stackable"}), None))
os.remove(cs.LOW_LINE_ON)
off, = cs.post_orders({"orders": [order(12, 950, "Jon", 28)]})["ids"]
checks.append(("the switch file gone: the line stops refusing at once", row(off)[0], "open"))

odd, = cs.post_orders({"orders": [order(13, 700, "Kim", 29, low_key=["not", "a", "key"])]})["ids"]
checks.append(("a key that is no text: the order is kept all the same", row(odd)[0], "open"))

# the rule asked here at our list price (central_server._rule; a feed row for the item): an order it refuses is kept, closed
# with why, and never takes its offer (Bob's 2,400 for 2: 1,200 each on a list price of 1,300)
real_feed = cs._feed_load
cs._feed_load = lambda: {"rows": {SCROLL: {"item_id": SCROLL, "group": "Scroll", "kind": "stackable", "fair": 1_300.0,
                                           "n_sales": 50}}, "fair": {}, "snapshot_ms": None}
no, = cs.post_orders({"orders": [order(15, 2400, "Bob", 12, bundle_size=2)]})["ids"]
cs._feed_load = real_feed
st, result, lows = row(no)
checks.append(("an order the buy rule refuses at our list price, no cut in it: kept, closed, with why; the Buyers tab's "
               "verdict refused (not Low 60m's list_cut)",
               (st, result, lows["cut"], buyers.no_trip(result)),
               ("done", "skipped: not a buy at our list price: a unit brings 60 at our list price 1,299, under the 20,000 a "
                        "unit of Scroll needs; 1,200 each, our list price 1,300", True, "refused")))
checks.append(("... and its offer stays another seller's lowest: we didn't buy it",
               cs.post_lows({"keys": [str(SCROLL)]})["lows"][str(SCROLL)]["30"], [1200.0, 2]))

# a restart: the scans and the offers our orders took come back; without the equipment list nothing is judged
before = cs.post_lows({"keys": [str(SCROLL), KA]})["lows"]
cs.LOWS = low_offers.Store()
cs.lows_start()
checks.append(("a restart keeps what our orders of the hour took out of the others' lowest (Alice's 1,000 stays ours)",
               (cs.post_lows({"keys": [str(SCROLL), KA]})["lows"], before[str(SCROLL)]["30"]), (before, [1200.0, 2])))
# ... and takes nothing for an order the line or the rule refused (lows_start: Bob's 1,200 above stands), whichever of
# the rule's two wordings closed it (a server on the code before 2026-12-14 wrote "over the bid at our cut list price")
with cs.ops_lock:
    cs.ops().execute("UPDATE buy_orders SET result = 'skipped: over the bid at our cut list price: 1,200 each, bid 1,040 "
                     "on our list price 1,300' WHERE id = ?", (no,))
    cs.ops().commit()
cs.LOWS = low_offers.Store()
cs.lows_start()
checks.append(("... an order the rule refused took nothing, by its older wording too: Bob's 1,200 is still the lowest",
               (before[str(SCROLL)]["60"], cs.post_lows({"keys": [str(SCROLL)]})["lows"][str(SCROLL)]["60"]),
               ([1200.0, 2], [1200.0, 2])))
real, held = cs._equip_ids, set(cs.LOW_EQUIP)


def no_list():
    raise cs.sqlite3.OperationalError("no such table: game_items")


cs._equip_ids = no_list
cs.LOW_EQUIP.clear()
size = cs.LOWS.size()
cs.ingest({"machine": "pc", "table": "scans", "rows": [scan(1, 31, "Lee", (EQ, 5, 1, A, 0), (SCROLL, 5, 1, None, 0))]})
blind, = cs.post_orders({"orders": [order(14, 990, "Mia", 32)]})["ids"]
checks.append(("no equipment list (game_items unread): the upload is taken, nothing kept, the order goes on unjudged",
               (cs.LOWS.size(), row(blind)), (size, ("open", None, None))))
cs._equip_ids = real
cs.LOW_EQUIP.update(held)

# the fair the buyers and stores go by (owner, 2026-12-10): the feed with each item's fair the lower of the formula's and
# its credible low (feed_cl), by the row's "group" (pricing.kind_of); an NX item (a cash item: no credible low since 12-10
# ~17:00, OWNER_DECISIONS 164; a row without a group is NX) and an equipment row as they are; a star set (an NX piece of
# another group) has one; served while fresh
CL = {"10": 70_000.0, "11": 200_000.0, "12": 30_000.0, "13": None, "14": 30_000.0, "15": 80_000.0, "16": 1_000.0}
fd = {"meta": {"snapshot_ms": 1}, "items": [
    {"item_id": 10, "kind": "stackable", "group": "Scroll", "fair": 100_000.0},
    {"item_id": 11, "kind": "stackable", "group": "Scroll", "fair": 100_000.0},       # (credible low over fair: fair)
    {"item_id": 12, "kind": "NX piece", "group": "NX", "fair": 100_000.0},
    {"item_id": 13, "kind": "NX piece", "fair": 100_000.0},                          # (no group: NX)
    {"item_id": 14, "kind": "equip piece", "group": "Equipment", "fair": 100_000.0},
    {"item_id": 15, "kind": "NX piece", "group": "Throwing Stars", "fair": 100_000.0},   # (a star set: its credible low)
    {"item_id": 16, "kind": "stackable", "group": "NX", "fair": 100_000.0}]}            # (a Megaphone: NX, none)
asked = []
out = cs.feed_cl(fd, 123, credible=lambda k, at, over: asked.append((k, at, round(over))) or CL.get(k))
checks.append(("feed_cl: fair the lower of the formula's and the credible low; NX (pieces, a Megaphone) and equipment as "
               "they are; a star set lowered",
               [(r["item_id"], r["fair"], r.get("fair_formula"), r.get("cl")) for r in out["items"]],
               [(10, 70_000.0, 100_000.0, 70_000.0), (11, 100_000.0, 100_000.0, 200_000.0), (12, 100_000.0, None, None),
                (13, 100_000.0, None, None), (14, 100_000.0, None, None), (15, 80_000.0, 100_000.0, 80_000.0),
                (16, 100_000.0, None, None)]))
checks.append(("... asked over the bargain line on the formula's fair (pricing.bargain: 0.80 x fair), at the time given",
               asked[0], ("10", 123, round(pricing.bargain("Scroll", 100_000.0)))))
_asked = []
cs.feed_cl({"items": [{"item_id": 30, "kind": "stackable", "group": "Scroll", "fair": 100_000.0, "chance": 0.9}]}, 123,
           credible=lambda k, at, over: _asked.append(round(over)))
checks.append(("... the line x the row's chance it sells (our buy level, OWNER_DECISIONS 223, 224): 0.80 x 100,000 x 0.9",
               _asked, [72_000]))
cheap = []
cs.feed_cl({"items": [{"item_id": 20, "kind": "stackable", "group": g, "fair": 10_000.0} for g in ("Scroll", "Etc", "Bullets")]},
           123, credible=lambda k, at, over: cheap.append(round(over)))
checks.append(("... the same 0.80 x fair on a cheap item of every kind (no S-curve: OWNER_DECISIONS 219)", cheap, [8_000] * 3))
checks.append(("... the feed's meta says so", (out["meta"]["cl_at_ms"], out["meta"]["cl_lower"], out["meta"]["snapshot_ms"]), (123, 2, 1)))
checks.append(("... only the rows that have one asked", [a[0] for a in asked], ["10", "11", "15"]))
# the stores' list fair (owner, 2026-12-13, OWNER_DECISIONS 207): the credible low and the cheapest offer both over the
# formula's fair: the lower of the feed's blend and the credible low; the buyers' fair stays the formula's
fb = {"meta": {}, "items": [{"item_id": i, "kind": "stackable", "group": "Scroll", "fair": 100_000.0, "blend": b}
                            for i, b in ((11, 150_000.0), (17, 250_000.0), (18, 150_000.0), (10, 150_000.0), (19, None))]}
CL2 = {"11": 200_000.0, "17": 200_000.0, "18": 200_000.0, "10": 70_000.0, "19": 200_000.0}
C1 = {"11": 180_000.0, "17": 210_000.0, "18": 90_000.0, "10": 60_000.0, "19": 180_000.0}
out2 = cs.feed_cl(fb, 123, credible=lambda k, at, over: CL2.get(k), cheapest=lambda k, at, over: C1.get(k))
checks.append(("feed_cl's list fair: the blend; the credible low under it; a cheaper offer under fair, a credible low "
               "under fair (lowered) or no blend: none",
               [(r["item_id"], r["fair"], r.get("list_fair")) for r in out2["items"]],
               [(11, 100_000.0, 150_000.0), (17, 100_000.0, 200_000.0), (18, 100_000.0, None), (10, 70_000.0, None),
                (19, 100_000.0, None)]))
# as the server's own loop calls it, with nothing given: the offers it holds (2026-12-15: the default for the cheapest
# offer was lost in a merge, every write failed on the first item with a credible low over its fair, and the buyers had
# the formula's feed alone)
_held, cs.LOWS = cs.LOWS, low_offers.Store()
for i, (item, price) in enumerate(((11, 180_000), (11, 181_000), (10, 90_000), (10, 91_000))):
    cs.LOWS.add_scan(1_000_000 + i, 900 + i, f"seller{i}", [{"item_id": item, "price": price, "bundle_size": 1, "listed_quantity": 5,
                                                          "unit_price": price}])
out3 = {r["item_id"]: r for r in cs.feed_cl({"items": [x for x in fb["items"] if x["item_id"] in (10, 11)]}, 1_000_100)["items"]}
checks.append(("feed_cl with the server's own offers, as its loop calls it: a credible low over fair lists at the blend, "
               "one under fair lowers it", (out3[11]["fair"], out3[11].get("list_fair"), out3[10]["fair"] < 100_000.0, out3[10]["cl"] is not None),
               (100_000.0, 150_000.0, True, True)))
cs.LOWS = _held
os.makedirs(os.path.dirname(cs.FEED_RAW), exist_ok=True)
with open(cs.FEED_RAW, "w") as fh:
    json.dump(fd, fh)
checks.append(("no credible-low feed yet: the formula's served", cs._feed_path(), cs.FEED_RAW))
with open(cs.FEED_CL, "w") as fh:
    json.dump(out, fh)
checks.append(("a fresh one: it is served (and the Buyers tab's fairs read it)", (cs._feed_path(), cs._feed_fair()[10]),
               (cs.FEED_CL, 70_000.0)))
os.utime(cs.FEED_CL, (time.time() - cs.FEED_CL_MAX_S - 1,) * 2)
checks.append(("an old one (its loop stopped): the formula's", cs._feed_path(), cs.FEED_RAW))

# the deploy copies a list of files: every module of ours the server's code imports must be on it
import ast  # noqa: E402
import re  # noqa: E402
files = ast.literal_eval(re.search(r"^FILES = (\[.*?\])", open(os.path.join(ROOT, "deploy", "push_server.py"),
                                                              encoding="utf-8").read(), re.S | re.M).group(1))
missing = set()
PC_ONLY = {("whispers.py", "packet_numbers.py"), ("whispers.py", "sync_client.py")}   # (in its parse and send, a buyer PC's)
for f in files:
    if f.endswith(".py"):
        for node in ast.walk(ast.parse(open(os.path.join(ROOT, f), encoding="utf-8").read())):
            names = ([x.name for x in node.names] if isinstance(node, ast.Import) else
                     [node.module] if isinstance(node, ast.ImportFrom) and node.module else [])
            missing |= {m + ".py" for m in (x.split(".")[0] for x in names)
                        if os.path.exists(os.path.join(ROOT, m + ".py")) and m + ".py" not in files and (f, m + ".py") not in PC_ONLY}
checks.append(("deploy/push_server.py's file list has every module the server's code imports (low_offers, low_history)",
               sorted(missing), []))

fails = 0
for name, got, want in checks:
    ok = got == want
    fails += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f"\n       got  {got!r}\n       want {want!r}"))
print(f"FAILURES: {fails}")
sys.exit(1 if fails else 0)
