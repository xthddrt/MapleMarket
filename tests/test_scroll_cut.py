"""Stat scroll cut (owner, 2026-12-06: "lets cut it off at the top 140"): buy_ids holds only STAT_SCROLLS_BOUGHT among
the stat scrolls; tradeable_ids (what we list and sell) keeps them all."""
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
print("ok")
