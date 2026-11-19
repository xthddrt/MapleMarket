"""fairprice/harness/data.same_item_ids: a screen-era id of a shared name moves onto the one id the server's data shows."""
import os
import sqlite3
import sys
import tempfile

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "research", "fairprice", "harness"))
import data as D  # noqa: E402

db_path = os.path.join(tempfile.mkdtemp(), "t.db")
db = sqlite3.connect(db_path)
db.execute("CREATE TABLE game_items (item_id INTEGER, name TEXT)")
db.execute("CREATE TABLE listings (item_name TEXT, item_id INTEGER, raw_price TEXT)")
db.executemany("INSERT INTO game_items VALUES (?, ?)", [
    (1112100, "White Label Ring"), (1112222, "White Label Ring"),     # the screen took the first; the server shows the other
    (1040035, "Red Bennis Chainmail"), (1041042, "Red Bennis Chainmail"),   # the server's: too few readings
    (2000000, "Blue Potion"), (2000001, "Blue Potion"),                 # the server shows both: nothing to move
    (4000000, "Leaf"), (1002000, "Leaf")])                              # never on the server: nothing to move
rows = ([("White Label Ring", 1112100, "1 for 9 mesos")] * 5 + [("White Label Ring", 1112222, "1 for 9 mesos (server data)")] * 20
        + [("Red Bennis Chainmail", 1040035, "1 for 9 mesos"), ("Red Bennis Chainmail", 1041042, "1 for 9 mesos (server data)")]
        + [("Blue Potion", 2000000, "1 for 9 mesos")] + [("Blue Potion", i, "1 for 9 mesos (server data)") for i in (2000000, 2000001)] * 20
        + [("Leaf", 4000000, "1 for 9 mesos")])
db.executemany("INSERT INTO listings VALUES (?, ?, ?)", rows)
db.commit()

ids = D.same_item_ids(db_path)
moved = D.onto_server_ids(pd.DataFrame({"item_id": [1112100, 1112222, 2000000], "key": ["1112100", "1112222", "2000000"]}), ids)
checks = [("only the White Label Ring moves", ids, {1112100: 1112222}),
          ("its id and key moved, the rest kept", moved.values.tolist(),
           [[1112222, "1112222"], [1112222, "1112222"], [2000000, "2000000"]])]
bad = 0
for name, got, want in checks:
    bad += got != want
    print(("ok  " if got == want else "FAIL"), name, "" if got == want else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
sys.exit(bool(bad))
