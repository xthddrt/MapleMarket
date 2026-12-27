"""The Gear tab (owner, 2026-12-25: "What is the most expensive item per slot per class? ... make a progression chart based on
per level"; "Just add that as a new tab in the website"): gear.py's sets, served over HTTP from the buyers' table and
game_items. Off since 2026-12-27 (owner: "hide the gear tab now and defunct that. we can keep the code if I want it later"): no page
shows it, nothing is worked out; the rest is tried with it switched on. Temp folder, no network. Run: python tests/test_gear.py      ends with FAILURES: n"""
import http.server
import json
import os
import re
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="mm_gear_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs  # noqa: E402
import gear  # noqa: E402

checks = [("gear.py's self-check", gear.selfcheck(), True)]
cs.DB = db = cs.open_db()
have = {c[1] for c in db.execute("PRAGMA table_info(game_items)")}
if not have:
    db.execute(f"CREATE TABLE game_items ({', '.join(gear.COLS)}, category, is_cash)")
    have = {*gear.COLS, "category", "is_cash"}
checks.append(("game_items has every column it reads", {*gear.COLS, "category", "is_cash"} - have, set()))
for r in ((1302000, "Sword", "Weapon", "One-handed Sword", 0, 0, "Equip", 0), (1092003, "Lid", "Shield", "Shield", 5, 0, "Equip", 0),
          (1102000, "NX cape", "Cape", "Cape", 0, 0, "Equip", 1)):
    db.execute("INSERT INTO game_items (item_id, name, sub_category, item_type, req_level, req_job, category, is_cash) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", r)
db.commit()
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), cs.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()


def ask(path):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{srv.server_port}{path}", timeout=20) as r:
            b = r.read()
            if r.headers.get("Content-Encoding") == "gzip":
                b = __import__("gzip").decompress(b)
            return json.loads(b) if r.headers["Content-Type"].startswith("application/json") else b.decode()
    except urllib.error.HTTPError as e:
        return e.code


feed = os.path.join(TMP, "equip_deviation_web", "equip_feed.json")
os.makedirs(os.path.dirname(feed), exist_ok=True)


def put(price, at):
    sold = lambda p: {"s": [[p, "a", "x", time.time() * 1000]], "a": [], "q": p, "nq": 1.0, "nqt": time.time() * 1000}   # noqa: E731
    json.dump({"items": {"1302000": {'[[["WATK", 17]], 7]': sold(price)}, "1092003": {'[[["WDEF", 40]], 0]': sold(900)},
                         "1102000": {'[[["LUK", 1]], 0]': sold(5000)}}}, open(feed, "w"))
    os.utime(feed, (at, at))


put(100, 1_800_000_000)
checks.append(("off: neither the page nor its data, and nothing worked out", (cs.GEAR_ON, ask("/gear"), ask("/api/gear"), ask("/api/gear?min=2"), cs._GEAR["every"]),
               (False, 404, 404, 404, None)))
cs.GEAR_ON = True   # (as if the owner wanted it back)
os.rename(feed, feed + ".x")
checks.append(("on, no equipment table yet: said so", ask("/api/gear"), 404))
os.rename(feed + ".x", feed)
d = ask("/api/gear")
checks.append(("every class; the shield from its level on; no NX", {c: [(s["lvl"], [p["name"] for p in s["set"]]) for s in st] for c, st in d["classes"].items()},
               {c: [(0, ["Sword"]), (5, ["Sword", "Lid"])] for c in ("Warrior", "Mage", "Bowman", "Thief", "Beginner")}))
first = d["classes"]["Warrior"][0]["cost"]
put(200, 1_800_000_900)
checks.append(("a new table: new sets", ask("/api/gear")["classes"]["Warrior"][0]["cost"] > first, True))
checks.append(("two sales needed, one had: nothing; a bad number is refused", (ask("/api/gear?min=2")["classes"]["Mage"], ask("/api/gear?min=x")), ([], 400)))
checks.append(("the page", "Gear · MapleStory Market" in ask("/gear"), True))
srv.shutdown()
for name in ("fair", "variants", "pcs", "buyers", "market", "deviation", "equip_deviation", "spots", "whispers"):
    src = open(os.path.join(ROOT, "review", name + ".html"), encoding="utf-8").read()
    checks.append((f"{name}.html: its link is hidden", re.findall(r'<a [^>]*href="/gear"[^>]*>', src), ['<a data-retired hidden href="/gear">']))
src = open(os.path.join(ROOT, "deploy", "push_server.py"), encoding="utf-8").read()
checks.append(("both files go with a deploy", ('"gear.py"' in src, '"review/gear.html"' in src), (True, True)))

bad = [(n, got, want) for n, got, want in checks if got != want]
for n, got, want in bad:
    print(f"FAIL {n}: got {got!r}, want {want!r}")
print(f"{len(checks)} checks, FAILURES: {len(bad)}")
sys.stdout.flush()
os._exit(1 if bad else 0)
