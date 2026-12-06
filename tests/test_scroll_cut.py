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
print("ok")
