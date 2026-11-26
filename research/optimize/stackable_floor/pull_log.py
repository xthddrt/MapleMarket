import sqlite3, json, gzip
db = sqlite3.connect("file:/srv/market/data/central.db?mode=ro", uri=True)
ops = sqlite3.connect("file:/srv/market/data/ops.db?mode=ro", uri=True)
with gzip.open("/tmp/mm_l4.jsonl.gz", "wt") as f:
    for at, line in db.execute("SELECT at, line FROM pc_log WHERE machine='linux4' ORDER BY id"):
        f.write(json.dumps(["P", at, line]) + "\n")
    for row in ops.execute("SELECT id, machine, taken_at, reason, items FROM inventory ORDER BY id"):
        f.write(json.dumps(["I", list(row)]) + "\n")
