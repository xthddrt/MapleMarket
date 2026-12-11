"""The not-traded list (owner, 2026-12-06; trade_items.NOT_TRADED, not_traded.json): buy_ids leaves its items out and
keeps every other Etc and Use item, one never seen included ("items we have never seen before if it is not in our
not-trade list or is expiry or untradable all are traded"), never a Setup item; tradeable_ids keeps the cut ones. A held
cut item stays, never listed; none goes to an NPC unless bought to sell there (owner, 2026-12-10, decision 177: "except
selling what was designated as npc buys"; from 12-06 a held cut stat scroll, or a cut item we bought, went there)."""
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import trade_items as T  # noqa: E402

db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE game_items (item_id, is_cash, sub_category, untradeable, info, nx_period_days)")
kept, cut, nx = 2040801, 2040410, 1002000   # Gloves Attack Intermediate, Topwear MP Greater (7-day median under 10k), an NX hat
spore, ore, sack, unseen, setup, chaos = 4000048, 4010001, 2100010, 4000000, 3010000, 2040803   # (ore: Iron Ore, cut)
db.executemany("INSERT INTO game_items VALUES (?, ?, '', 0, '{}', 0)",
               [(i, 0) for i in (kept, cut, spore, ore, sack, unseen, setup, chaos)] + [(nx, 1)])
assert T.not_traded(cut) and T.not_traded(ore) and T.not_traded(str(ore)) and not T.not_traded(None)
assert set(T.buy_ids(db)) == {kept, nx, spore, sack, unseen, chaos}, T.buy_ids(db)   # (Gloves Attack Chaos: the owner's exception)
assert set(T.tradeable_ids(db)) == {kept, cut, nx, chaos}
assert set(T.tradeable_ids(db, etc=True)) == {kept, cut, nx, chaos, spore, ore, sack, unseen}   # (never a Setup item)
assert [T.is_etc(i) for i in (spore, sack, unseen, kept, setup, nx, 2070000, 2430045, None)] == [True] * 3 + [False] * 6

import buyer  # noqa: E402
import store  # noqa: E402
buyer._npc.update({cut: 1, kept: 1, ore: 60, None: 0})   # (a stat scroll's NPC price is 1)
store.bought_for = lambda: ({}, set())
assert not store.npc_sell("use", cut) and not store.npc_sell("use", kept)   # (a cut stat scroll held: kept, decision 177)
assert not store.npc_sell("etc", ore)   # (a cut item we never bought: not sold)
store.bought_for = lambda: ({}, {ore})
assert not store.npc_sell("etc", ore)   # (one we bought to list: kept too, decision 177)
store.bought_for = lambda: ({ore: set()}, set())
assert store.npc_sell("etc", ore)   # (one bought to sell to an NPC: there, as ever)
store.bought_for = lambda: ({}, set())
store.traded_names = lambda: {"Iron Ore": ore, "Mushmom Spore": spore}
store._live_factors = lambda: None
got, notes = store.plan({"etc": [{"slot": 0, "name": "Iron Ore", "count": 5, "item_id": ore, "why": "ok"},
                                 {"slot": 1, "name": "Mushmom Spore", "count": 1, "item_id": spore, "why": "ok"}]},
                        {ore: {"item_id": ore, "fair": 3_000}, spore: {"item_id": spore, "fair": 400_000}}, [])
assert [e["name"] for e in got] == ["Mushmom Spore"], got   # (the cut one we didn't buy: kept, not listed)
assert "Iron Ore: on the not-traded list (not_traded.json): not listed" in notes, notes
inv = {"use": [{"item_id": cut, "name": "cut", "count": 2, "slot": 3}, {"item_id": kept, "name": "kept", "count": 1, "slot": 4}]}
assert store.npc_bound(inv) == [], store.npc_bound(inv)   # (nothing bought to sell to an NPC: no trip, decision 177)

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
