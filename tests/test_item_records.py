"""Each item's group and sub-kinds (trade_items.item_group, item_tags, item_records; owner, 2026-11-28: "stars are stars and
nx is nx ... add to each item's records what subcategory it is"); and the new-NX cut only for NX. No game, a made-up table."""
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buy_rule  # noqa: E402
import trade_items as T  # noqa: E402

db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE game_items (item_id INTEGER, category TEXT, is_cash INTEGER, nx_period_days INTEGER, "
           "untradeable INTEGER, one_of_a_kind INTEGER, info TEXT)")
db.execute("CREATE TABLE nx_trade_reads (id INTEGER PRIMARY KEY, item_id INTEGER, untradable INTEGER)")
db.executemany("INSERT INTO game_items VALUES (?, ?, ?, ?, ?, ?, ?)", [
    (2070001, "Use", 0, 0, 0, 0, "{}"),          # Wolbi Throwing Stars
    (2330000, "Use", 0, 0, 0, 0, "{}"),          # a bullet
    (2040501, "Use", 0, 0, 0, 0, "{}"),          # a stat scroll
    (1077036, "Equip", 1, 10, 0, 0, "{}"),       # Red Loose Sox: the Cash Shop's 10 days
    (5120002, "Cash", 1, 0, 0, 0, "{}"),         # Soap Bubbles
    (5000001, "Pet", 1, 0, 0, 0, "{}"),          # a pet
    (1002140, "Equip", 0, 0, 1, 1, "{}"),        # untradeable, one of a kind
    (2430045, "Use", 0, 0, 0, 0, '{"timeLimited": 1}'),   # Mystery Palette Exchange Coupon
    (4000000, "Etc", 0, 0, 0, 0, "{}")])
db.executemany("INSERT INTO nx_trade_reads (item_id, untradable) VALUES (?, ?)", [(5120002, 0), (5120002, 1)])
rec = T.item_records(db)
checks = [
    ("stars are Throwing Stars, bullets Bullets, a stat scroll Scroll",
     [rec[i]["group"] for i in (2070001, 2330000, 2040501)], ["Throwing Stars", "Bullets", "Scroll"]),
    ("NX clothing NX, time-limited by its Cash Shop days", rec[1077036], {"group": "NX", "tags": ["time-limited (10 days)"]}),
    ("an NX effect: untradable after a trade by its newest tooltip read", rec[5120002], {"group": "NX", "tags": ["untradable after a trade"]}),
    ("a pet: Pet", rec[5000001]["group"], "Pet"),
    ("equipment: untradeable, one of a kind", rec[1002140], {"group": "Equipment", "tags": ["untradeable", "one of a kind"]}),
    ("the palette coupon: NX, time-limited, traded as NX", rec[2430045], {"group": "NX", "tags": ["time-limited", "traded as NX"]}),
    ("an etc item: Etc", rec[4000000]["group"], "Etc"),
    ("not in the game's table: Unknown", T.item_group(9999999, None, None), "Unknown"),
    ("the new-NX cut: on NX", buy_rule.trigger_fair({"kind": "NX piece", "group": "NX", "fair": 100.0, "first_seen_ms": 1000},
                                                   now_ms=1000) < 100, True),
    ("... never on stars (an NX piece, group Throwing Stars)",
     buy_rule.trigger_fair({"kind": "NX piece", "group": "Throwing Stars", "fair": 100.0, "first_seen_ms": 1000}, now_ms=1000), 100.0),
]
bad = 0
for name, got, want in checks:
    bad += got != want
    print("ok  " if got == want else "FAIL", name, "" if got == want else f"| got {got} want {want}")
print("FAILURES:", bad)
