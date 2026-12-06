"""Stat scroll cut (owner, 2026-12-06: "lets cut it off at the top 140"): buy_ids holds only STAT_SCROLLS_BOUGHT among
the stat scrolls; tradeable_ids keeps them all. A held cut scroll goes to an NPC, never listed (owner, same day: "for the
existing ones we hold just npc sell them dont even list them")."""
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import trade_items as T  # noqa: E402

db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE game_items (item_id, is_cash, sub_category, untradeable, info, nx_period_days)")
kept, cut, nx = 2040801, 2040410, 1002000   # Gloves Attack Intermediate (#1), Topwear MP Greater (#144), an NX hat
db.executemany("INSERT INTO game_items VALUES (?, ?, '', 0, '{}', 0)", [(kept, 0), (cut, 0), (nx, 1)])
assert len(T.STAT_SCROLLS_BOUGHT) == 140 and kept in T.STAT_SCROLLS_BOUGHT and cut not in T.STAT_SCROLLS_BOUGHT
assert set(T.buy_ids(db)) == {kept, nx}, T.buy_ids(db)
assert set(T.tradeable_ids(db)) == {kept, cut, nx}
assert T.cut_scroll(cut) and not T.cut_scroll(kept) and not T.cut_scroll(nx) and not T.cut_scroll(None)

import buyer  # noqa: E402
import store  # noqa: E402
buyer._npc.update({cut: 1, kept: 1, None: 0})   # (a stat scroll's NPC price is 1)
store.npc_only = lambda copy: False   # (no config.local.json here: no one-offs set by hand)
assert store.npc_sell("use", cut) and not store.npc_sell("use", kept)
inv = {"use": [{"item_id": cut, "name": "cut", "count": 2, "slot": 3}, {"item_id": kept, "name": "kept", "count": 1, "slot": 4}]}
assert store.npc_bound(inv) == [("use", "cut", 2, 1)], store.npc_bound(inv)

# The Buyers tab's "no order" rows leave the cut scrolls out (owner, 2026-12-06: "update the buyer tab so those ones cut
# don't show up anymore either")
import time  # noqa: E402
import buyers  # noqa: E402
edge, ops = sqlite3.connect(":memory:"), sqlite3.connect(":memory:")
edge.execute("CREATE TABLE offers (key, item_id, name, kind, seller, each, units, fair, channel, room, first_seen, "
             "last_seen, sold_at)")
edge.execute("CREATE TABLE meta (k, v)")
ops.execute("CREATE TABLE buy_orders (seller, item_id, price, bundle_size, serial, created_at)")
at = buyers.iso(time.time() - 60)
edge.executemany("INSERT INTO offers VALUES (?, ?, 'x', 'stat scroll', 's', 1000, 1, 2000, 1, 1, ?, ?, NULL)",
                 [("a", kept, at, at), ("b", cut, at, at)])
assert [r["item_id"] for r in buyers.edge_view(edge, ops, 1, None)["unordered"]] == [kept]

# The server refuses an order for one from a PC still on older code
import tempfile  # noqa: E402
TMP = tempfile.mkdtemp(prefix="mm_scroll_cut_")
os.environ.update(MARKET_ROOT=TMP, MARKET_DB=os.path.join(TMP, "central.db"))
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs  # noqa: E402
cs.DB = cs.open_db()
order = {"machine": "mini-5", "seen_at": "2026-12-06T09:00:00-06:00", "channel": 5, "room": 15, "seller": "s", "title": "t",
         "sign_x": 1, "sign_y": 1, "slot": 3, "item_name": "x", "price": 500, "bundle_size": 1, "units": 1,
         "buy_limit": 700.0, "fair": 1000.0, "expected_profit": 400.0}
got = cs.post_orders({"orders": [dict(order, item_id=cut), dict(order, item_id=kept, slot=4)]})["ids"]
assert got[0] is None and got[1] is not None, got
print("OK")
