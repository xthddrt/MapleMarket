"""The Buyers tab's load (owner, 2026-12-11: "why does this page take so long to load each time i go into it"): a
Trades row's final Last read is kept in ops' last_read, so a restart doesn't read the crawls again (27 s for 24 h with
them on disk), and the equipment table is parsed again only when its file changes. No game, no server running.

    python tests/test_buyers_load.py      ends with FAILURES: n
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TMP = tempfile.mkdtemp(prefix="mm_buyers_load_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("MARKET_OPS_DB", None)
import central_server as cs  # noqa: E402

checks = []
cache = cs._last_read_cache()
n = len(cache)
cache["order:7"], cache["seller|2040501|1000"] = 140, None   # (what room_last_read adds: final values)
cs._last_read_keep(cache, n)
cs._last_read_keep(cache, n)   # (twice: no error, nothing doubled)
cs._LAST_READ = None   # (a restart)
checks.append(("Last read kept over a restart, a None too", cs._last_read_cache(),
               {"order:7": 140, "seller|2040501|1000": None}))

p = os.path.join(TMP, "equip_deviation_web", "equip_feed.json")
os.makedirs(os.path.dirname(p))
json.dump({"items": {"1": []}}, open(p, "w"))
first = cs._equip_table()
checks.append(("the equipment table parsed once while its file is unchanged", cs._equip_table() is first, True))
json.dump({"items": {"2": []}}, open(p, "w"))
os.utime(p, (1, 1))
checks.append(("... and again when it changes", cs._equip_table(), {"items": {"2": []}}))

fails = 0
for name, got, want in checks:
    ok = got == want
    fails += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {fails}")
sys.exit(1 if fails else 0)
