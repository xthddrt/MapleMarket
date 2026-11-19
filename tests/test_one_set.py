"""sales.one_set / sets_as_one: a throwing star or bullet set is one item at its price (owner, 2026-11-19)."""
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sales  # noqa: E402

checks = []
li = sales.one_set({"item_id": 2070003, "quantity": 700, "bundle_size": 700, "price": 600000,
                    "raw_price": "700 for 600000 mesos (server data)"})
checks.append(("a Kumbi set: one item at its price", (li["quantity"], li["bundle_size"], li["raw_price"]),
               (1, 1, "1 for 600000 mesos (server data)")))
checks.append(("again: unchanged", sales.one_set(dict(li)), li))
checks.append(("a scroll stack: unchanged", sales.one_set({"item_id": 2040001, "quantity": 5, "bundle_size": 1}),
               {"item_id": 2040001, "quantity": 5, "bundle_size": 1}))
checks.append(("a sold set (quantity 0): stays 0", sales.one_set({"item_id": 2330000, "quantity": 0, "bundle_size": 800})["quantity"], 0))
db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE listings (item_id, quantity, bundle_size, price, raw_price)")
db.execute("CREATE TABLE sales (item_id, quantity, bundle_size, unit_price, mesos, raw_price)")
db.execute("INSERT INTO listings VALUES (2070003, 700, 700, 600000, '700 for 600000 mesos (server data)'), "
           "(2070001, 0, 500, 1499, '500 for 1499 mesos'), (2040001, 3, 1, 900, '1 for 900 mesos')")
db.execute("INSERT INTO sales VALUES (2070003, 1400, 700, 600000, 1200000, '700 for 600000 mesos (server data)')")
sales.sets_as_one(db)
sales.sets_as_one(db)
checks.append(("stored listings", db.execute("SELECT quantity, bundle_size, raw_price FROM listings").fetchall(),
               [(1, 1, "1 for 600000 mesos (server data)"), (0, 1, "1 for 1499 mesos"), (3, 1, "1 for 900 mesos")]))
checks.append(("stored sales: 2 sets, the mesos as they were", db.execute("SELECT quantity, bundle_size, mesos, raw_price FROM sales").fetchall(),
               [(2, 1, 1200000, "1 for 600000 mesos (server data)")]))
bad = 0
for name, got, want in checks:
    bad += got != want
    print(("ok  " if got == want else "FAIL"), name, "" if got == want else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
sys.exit(bool(bad))
