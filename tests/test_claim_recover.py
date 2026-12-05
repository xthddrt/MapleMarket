"""A claim the server took after the runner gave up on its answer (owner, 2026-12-04, orders 1252 and 1253: a 2 min
server stall, Counterfeits' claim written at 120 s just as it timed out, the orders held as its own for 10 min with
nobody going, both sold by then). The poll lists the orders the server holds as claimed by this PC; one it never got
(not in logs/orders.jsonl) is asked for again by the next claim ("recover"). Offline: the server faked; and the server's
side (central_server: the poll's "claimed", claim_orders' "recover") on a temp ops.db.

    python tests/test_claim_recover.py      ends with FAILURES: n
"""
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import money_swap  # noqa: E402
import orders  # noqa: E402
import sync_client  # noqa: E402
import traders  # noqa: E402

checks = []
TMP = tempfile.mkdtemp()
orders.ORDER_LOG = os.path.join(TMP, "orders.jsonl")
now = datetime.now(timezone.utc)
iso = lambda d: d.strftime("%Y-%m-%dT%H:%M:%SZ")   # noqa: E731
order = lambda i: {"id": i, "created_at": iso(now - timedelta(seconds=30)), "seen_at": iso(now - timedelta(seconds=40)),  # noqa: E731
                   "channel": 21, "room": 8, "seller": "momon", "item_id": 1112259, "item_name": "Frog Word Bubble Ring",
                   "price": 80000, "slot": 1}
with open(orders.ORDER_LOG, "w", encoding="utf-8") as f:
    f.write(json.dumps({"claimed": [order(900), order(901)]}) + "\n")
    f.write(json.dumps({"results": [{"id": 900, "result": "bought 1 at 1"}], "sent": True}) + "\n")
    f.write('{"claimed": [{"id": 9')   # (a line cut short by a kill)

orders._cfg = lambda: {"machine": "linux-home-2-D", "money_account": True}
orders._serves = lambda: True
orders.is_money = lambda: True
money_swap.races_orders = lambda: False
money_swap.account = lambda: None
traders.races = lambda: False
traders.account = lambda: "Counterfeits"
sync_client.load_config = lambda: {"machine": "linux-home-2-D"}
posts = []
answer = {}


def post(cfg, path, body, timeout=None, **k):
    posts.append((path, dict(body), timeout))
    if isinstance(answer.get("claim"), Exception):
        raise answer["claim"]
    return answer.get("claim") or {}


sync_client.post = post

checks.append(("known: the ids this PC was given (its log; a cut line skipped)", sorted(orders.known_ids()), [900, 901]))
q = orders._for_me()
checks.append(("the poll names this PC always (its claimed orders), race only when racing",
               ("&machine=linux-home-2-D" in q, "race=1" in q), (True, False)))
traders.races = lambda: True
checks.append(("... racing: race=1 too, machine once", (orders._for_me().count("machine="), "&race=1" in orders._for_me()),
               (1, True)))
traders.races = lambda: False

# the poll says the server holds 1252, 1253 and 901 as ours: 901 we have (a trip on it), the other two we never got
posts_old = []
answer["claim"] = {"orders": []}
orders._state.update(open=1, theirs=set(), lists=False)
orders.claim()
checks.append(("a server that doesn't list them yet: the claim waits 120 s as before", [t for _, _, t in posts], [120]))
posts.clear()
orders._state.update(open=0, theirs={1252, 1253, 901}, lists=True)
checks.append(("lost: held as ours, never given to us", orders.lost(), [1252, 1253]))
checks.append(("... so an order waits for us (the idle loop claims)", orders.pending(), True))

# the claim asks for them back first; the server gives them (recovered)
answer["claim"] = {"orders": [order(1252), order(1253)], "recovered": True}
got = orders.claim()
checks.append(("the claim: recover [1252, 1253], a 30 s limit", [(p, b.get("recover"), t) for p, b, t in posts],
               [("/api/orders/claim", [1252, 1253], 30)]))
checks.append(("... both ours now: the trip goes for them", [o["id"] for o in got], [1252, 1253]))
checks.append(("... nothing lost now, known", (orders.lost(), {1252, 1253} <= orders.known_ids()), ([], True)))
logged = [r for r in map(json.loads, [x for x in open(orders.ORDER_LOG, encoding="utf-8") if x.endswith("}\n")]) if [o["id"] for o in r.get("claimed") or ()] == [1252, 1253]]
checks.append(("... logged as claimed (resend_unreported sees them)", len(logged), 1))

# a claim with no lost order: no "recover" (an old-style claim)
posts.clear()
orders._state.update(open=1, theirs={1252, 901})
answer["claim"] = {"orders": [order(1300)]}
orders.claim()
checks.append(("ours already: no recover sent", [b.get("recover") for _, b, _ in posts], [None]))

# a claim that fails: nothing taken here; whatever the server took comes back by the next poll
posts.clear()
orders._state.update(open=1, theirs=set())
answer["claim"] = TimeoutError("The read operation timed out")
checks.append(("a timed-out claim: none", orders.claim(), []))
orders._state["theirs"] = {1301, 1302}   # (the server wrote it 2 min later: the next poll lists them)
checks.append(("... the next poll lists them: lost, pending", (orders.lost(), orders.pending()), ([1301, 1302], True)))

# two lost in two rooms: the server gives the first room's; the other stays lost, asked for by the next claim
posts.clear()
orders._state.update(open=0, theirs={1401, 1402})
answer["claim"] = {"orders": [order(1401)], "recovered": True}
checks.append(("two lost, two rooms: the first room's now", [o["id"] for o in orders.claim()], [1401]))
checks.append(("... the other still lost, still pending", (orders.lost(), orders.pending()), ([1402], True)))
answer["claim"] = {"orders": [order(1402)], "recovered": True}
checks.append(("... the next claim asks for it and gets it", ([o["id"] for o in orders.claim()], posts[-1][1].get("recover")),
               ([1402], [1402])))
orders._state["theirs"] = {1301, 1302}

# the server gave none back (opened again meanwhile, or an older server that only claims): asked once, not again
posts.clear()
answer["claim"] = {"orders": []}
checks.append(("none given back: no trip", orders.claim(), []))
checks.append(("... and not asked for again", (orders.lost(), orders.pending()), ([], False)))

# ---- the server's side ----
os.environ["MARKET_OPS_DB"] = os.path.join(TMP, "ops.db")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
try:
    import central_server as cs  # noqa: E402
    has_server = hasattr(cs, "claimed_by")
except Exception as e:   # noqa: BLE001
    print("central_server not importable here:", type(e).__name__, e)
    has_server = False
if has_server:
    cs.OPS = None
    db = cs.ops()
    db.execute("DELETE FROM buy_orders")
    mk = lambda i, status, by=None, result=None, raced=None, ago_s=60: db.execute(   # noqa: E731
        "INSERT INTO buy_orders (id, created_at, machine, seen_at, channel, room, seller, slot, item_id, item_name, price, "
        "bundle_size, units, status, claimed_by, claimed_at, result, raced_by) VALUES (?, strftime('%Y-%m-%dT%H:%M:%SZ', "
        "'now', ?), 'mini-6', strftime('%Y-%m-%dT%H:%M:%SZ', 'now', ?), 21, 8, 'momon', ?, 1112259, 'Ring', 80000, 1, 1, "
        "?, ?, CASE WHEN ? IS NULL THEN NULL ELSE strftime('%Y-%m-%dT%H:%M:%SZ', 'now', ?) END, ?, ?)",
        (i, f"-{ago_s} seconds", f"-{ago_s} seconds", i % 10, status, by, by, f"-{ago_s} seconds", result,
         json.dumps(raced) if raced else None))
    mk(1252, "claimed", "linux-home-2-D")
    mk(1253, "claimed", "linux-home-2-D")
    mk(1254, "claimed", "linux4")
    mk(1255, "done", "linux-home-2-D", "bought 1 at 80000")
    mk(1256, "claimed", "linux-home-2-D", ago_s=700)   # (older than CLAIM_STALE_S: opened again soon anyway)
    mk(1257, "claimed", "linux4", raced=["linux4", "linux-home-2-D"])   # (a race: we took it too)
    mk(1258, "open")
    db.commit()
    checks.append(("server: the orders it holds as claimed by this PC, unreported, young (races too)",
                   sorted(cs.claimed_by(db, "linux-home-2-D")), [1252, 1253, 1257]))
    checks.append(("... none for no machine", cs.claimed_by(db, None), []))
    r = cs.claim_orders({"machine": "linux-home-2-D", "recover": [1252, 1253, 1254, 1255, 1258]})
    checks.append(("server: recover gives back only ours, still claimed, unreported; marked recovered",
                   ([o["id"] for o in r["orders"]], r.get("recovered")), ([1252, 1253], True)))
    st = {i: s for i, s in db.execute("SELECT id, status || ':' || COALESCE(claimed_by, '') FROM buy_orders")}
    checks.append(("... nothing changed by it", (st[1252], st[1254], st[1258]), ("claimed:linux-home-2-D", "claimed:linux4", "open:")))
    db.execute("UPDATE buy_orders SET room = 9 WHERE id = 1257")   # (the race one in another room)
    db.commit()
    r = cs.claim_orders({"machine": "linux-home-2-D", "recover": [1252, 1257]})
    checks.append(("server: lost ones in two rooms: the first one's room only (one trip a room)",
                   [o["id"] for o in r["orders"]], [1252]))
    r = cs.claim_orders({"machine": "linux-home-2-D", "recover": [1257]})
    checks.append(("... the other room's with the next claim", [o["id"] for o in r["orders"]], [1257]))
    r = cs.claim_orders({"machine": "linux-home-2-D", "recover": [1254, 1255]})
    checks.append(("server: none of ours among them: an ordinary claim (the open one)",
                   ([o["id"] for o in r["orders"]], bool(r.get("recovered"))), ([1258], False)))
    r = cs.claim_orders({"machine": "linux-home-2-D", "recover": ["x", None]})
    checks.append(("server: a bad recover list is ignored", r.get("orders"), []))
else:
    print("(the server's side not checked: central_server without claimed_by)")

bad = 0
for name, g, want in checks:
    ok = g == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {g!r}, want {want!r}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
