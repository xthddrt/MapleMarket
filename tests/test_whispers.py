"""The Whispers tab (owner, 2026-12-22: "lets make a whispers tab and shows all 3 accounts and the whispers they get in
chronological order that I can scroll from"): whispers.py read off a runner's recordings, sent once, kept once on the
server, served by time and page by page over HTTP; the tab on every page's bar. Temp folders, no game, no network.
Run: python tests/test_whispers.py      ends with FAILURES: n"""
import gzip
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
TMP = tempfile.mkdtemp(prefix="mm_whispers_")
os.environ["MARKET_ROOT"] = TMP
os.environ["MARKET_DB"] = os.path.join(TMP, "central.db")
os.environ["INGEST_TOKEN"] = "t0ken"
os.environ.pop("REVIEW_PASSWORD", None)
import central_server as cs  # noqa: E402
import packet_numbers  # noqa: E402
import packet_proxy  # noqa: E402
import whispers  # noqa: E402

checks = [("whispers.py's self-check", whispers.selfcheck(), True)]
SET = packet_numbers.SETS[0]
checks.append(("the message is kept by the recorder: S 0x1b6 on the 2026-12-09 numbers",
               (SET["server"]["whisper"], 0x1B6 in packet_proxy.Numbers(SET).keep), (0x1B6, True)))
checks.append(("no other message has its number", [k for k, n in SET["server"].items() if n == 0x1B6], ["whisper"]))

# ---- a runner's recordings: whispers among other messages, one from before the state, a gzipped one, a cut line
run = os.path.join(TMP, "runner")
os.makedirs(os.path.join(run, "captures", "packets"))
os.makedirs(os.path.join(run, "logs"))
NOW = time.time()
ms = lambda ago_s: int((NOW - ago_s) * 1000)   # noqa: E731


def rec(ago_s, body, direction="server_to_client"):
    return json.dumps({"kind": "message", "direction": direction, "conn": 1, "time_ns": ms(ago_s) * 1_000_000,
                       "opcode": f"0x{int.from_bytes(body[:2], 'little'):x}", "body_hex": body.hex()}) + "\n"


build = lambda name: json.dumps({"kind": "build", "conn": 1, "time_ns": 1, "build": "0x1", "known": True, "numbers": name}) + "\n"   # noqa: E731
M = whispers.make
with gzip.open(os.path.join(run, "captures", "packets", "proxy-1.jsonl.gz"), "wt") as f:
    f.write(build(SET["name"]) + rec(9 * 86400, M("Old", "too long ago")) + rec(7200, M("Annabel", "is it still there?", cid=5, ch=0)))
with open(os.path.join(run, "captures", "packets", "proxy-2.jsonl"), "w") as f:
    f.write(build("2026-11-24") + rec(3700, M("Wrong", "another build's numbers"))
            + build(SET["name"]) + rec(3600, M("Bertram", "hi", cid=6)) + rec(3595, M("Bertram", "hi", cid=6))
            + rec(3000, M("Us", "our own answer", mode=0x0A)) + rec(2990, M("Us", "sent by us"), "client_to_server")
            + rec(2000, b"\x6e\x05" + bytes(30)) + rec(60, M("<b>Bad</b>", "50% <script>alert(1)</script>", cid=8)) + rec(50, M("Cut", "off"))[:60])
sent = []


def post(cfg, path, body, timeout=0):
    if cfg == "down":
        raise OSError("no server")
    sent.append((path, body))
    with cs.ops_lock:
        return whispers.store(cs.ops(), body)


try:
    whispers.send("down", run, "pc-1", "Brahma", post, NOW)
    down = "sent"
except OSError:
    down = os.path.exists(os.path.join(run, whispers.STATE))
checks.append(("the server down: nothing noted as sent", down, False))
checks.append(("the first run: every whisper of the last 7 days", whispers.send({}, run, "pc-1", "Brahma", post, NOW), 4))
checks.append(("...by time, the same words 5 s apart both kept, no answer of ours, no other build's number",
               [(w["sender"], w["text"], w["channel"]) for w in sent[0][1]["whispers"]],
               [("Annabel", "is it still there?", 1), ("Bertram", "hi", 26), ("Bertram", "hi", 26),
                ("<b>Bad</b>", "50% <script>alert(1)</script>", 26)]))
checks.append(("the next run: nothing new, nothing posted", (whispers.send({}, run, "pc-1", "Brahma", post, NOW + 120), len(sent)), (0, 1)))
with open(os.path.join(run, "captures", "packets", "proxy-2.jsonl"), "a") as f:
    f.write("\n" + rec(-130, M("Late", "one more", cid=9)))
os.utime(os.path.join(run, "captures", "packets", "proxy-2.jsonl"), (NOW + 130, NOW + 130))
checks.append(("a new one: only it", (whispers.send({}, run, "pc-1", "Brahma", post, NOW + 240), len(sent[-1][1]["whispers"])), (1, 1)))

# ---- the server: once each, whichever recording it was read from
db = cs.ops()
again = [dict(w, at_ms=w["at_ms"] + 40) for w in sent[0][1]["whispers"]]
checks.append(("the same whispers read 40 ms later (another recording): none twice",
               whispers.store(db, {"account": "Brahma", "machine": "x", "whispers": again}), {"new": 0}))
checks.append(("the same words to another account are another whisper",
               whispers.store(db, {"account": "Illusionists", "machine": "y", "whispers": again[:1]}), {"new": 1}))
checks.append(("the sender's account number is kept nowhere", [r[1] for r in db.execute("PRAGMA table_info(whispers)")],
               ["id", "at_ms", "account", "machine", "sender", "sender_id", "channel", "text", "shop"]))

# ---- what is said in a shop we are in (owner, 2026-12-22: "include those as well ... just bracket shop")
import sqlite3  # noqa: E402
shoprun = os.path.join(TMP, "shoprunner")
os.makedirs(os.path.join(shoprun, "captures", "packets"))
os.makedirs(os.path.join(shoprun, "logs"))
with open(os.path.join(shoprun, whispers.STATE), "w") as f:   # (a runner of before: its whispers sent up to a minute ago)
    json.dump({"until_ms": ms(60)}, f)
MS = whispers.make_shop
with open(os.path.join(shoprun, "captures", "packets", "proxy-3.jsonl"), "w") as f:
    f.write(build(SET["name"]) + rec(5000, M("Annabel", "whispered before", cid=5)) + rec(4000, MS("Annabel", "is this ur price?", cid=5))
            + rec(3990, MS("Brahma", "said by us")) + rec(3980, MS("Annabel", "x", action=3)) + rec(3970, MS("Us", "typed", cid=9), "client_to_server"))
old = sqlite3.connect(":memory:")   # (the server's table as it was made before the shop column)
old.execute("CREATE TABLE whispers (id INTEGER PRIMARY KEY, at_ms INTEGER NOT NULL, account TEXT NOT NULL, machine TEXT, "
            "sender TEXT NOT NULL, sender_id INTEGER NOT NULL, channel INTEGER, text TEXT NOT NULL)")
old.execute("INSERT INTO whispers (at_ms, account, sender, sender_id, channel, text) VALUES (?, 'Brahma', 'Annabel', 5, 26, 'whispered before')", (ms(5000),))
checks.append(("the page reads a table of before the shop column", [(r["text"], r["shop"]) for r in whispers.view(old, {})["rows"]], [("whispered before", None)]))
topost = lambda cfg, path, body, timeout=0: whispers.store(old, body)   # noqa: E731
checks.append(("the shop chat of the last 7 days comes once, though the whispers were sent before; what we said and who left don't",
               (whispers.send({}, shoprun, "pc-1", "Brahma", topost, NOW), whispers.send({}, shoprun, "pc-1", "Brahma", topost, NOW + 5),
                [(r["text"], r["shop"], r["channel"]) for r in whispers.view(old, {})["rows"]]),
               (1, 0, [("whispered before", None, 26), ("is this ur price?", 1, None)])))
checks.append(("the recorder keeps the shop's members message", all(s["server"]["mini_room_member"] in packet_proxy.Numbers(s).keep
                                                                   for s in packet_numbers.SETS if "mini_room_member" in s["server"]), True))

# ---- over HTTP, as the page asks
db.execute("INSERT INTO traders (account, machine, at) VALUES ('Counterfeits', 'pc-2', strftime('%Y-%m-%dT%H:%M:%SZ', 'now')), "
           "('Gone', 'pc-3', '2026-01-01T00:00:00Z')")
db.commit()
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), cs.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_port}"


def ask(path, body=None, token=None):
    q = urllib.request.Request(URL + path, None if body is None else json.dumps(body).encode(), {"Authorization": f"Bearer {token}"} if token else {})
    try:
        with urllib.request.urlopen(q, timeout=20) as r:
            b = r.read()
            return json.loads(b) if r.headers["Content-Type"].startswith("application/json") else b.decode()
    except urllib.error.HTTPError as e:
        return e.code


d = ask("/api/whispers")
checks.append(("every account in use, one with no whisper too, by name", [(a["account"], a["n"]) for a in d["accounts"]],
               [("Brahma", 5), ("Counterfeits", 0), ("Illusionists", 1)]))
checks.append(("oldest first, all accounts in one list", ([r["at_ms"] for r in d["rows"]] == sorted(r["at_ms"] for r in d["rows"]),
                                                          len(d["rows"]), d["rows"][-1]["text"], d["more"]), (True, 6, "one more", False)))
p1 = ask("/api/whispers?limit=2")
p2 = ask("/api/whispers?limit=3&before=%d,%d" % (p1["rows"][0]["at_ms"], p1["rows"][0]["id"]))
p3 = ask("/api/whispers?limit=3&before=%d,%d" % (p2["rows"][0]["at_ms"], p2["rows"][0]["id"]))
checks.append(("page by page upwards: every row once", ([r["id"] for r in p3["rows"] + p2["rows"] + p1["rows"]], p1["more"], p2["more"], p3["more"]),
               ([r["id"] for r in d["rows"]], True, True, False)))
checks.append(("one account only", {r["account"] for r in ask("/api/whispers?account=Illusionists")["rows"]}, {"Illusionists"}))
checks.append(("a word of the text or the name; % is a plain sign", [len(ask("/api/whispers?q=" + q)["rows"]) for q in ("still%20there", "bertram", "50%25", "%25", "nope")],
               [2, 2, 1, 1, 0]))
checks.append(("what came in since", [r["text"] for r in ask(f"/api/whispers?after={d['top'] - 1}")["rows"]], [d["rows"][-1]["text"] if d["rows"][-1]["id"] == d["top"] else "is it still there?"]))
checks.append(("a bad question is refused in words", ask("/api/whispers?before=x"), 400))
w = {"at_ms": ms(5), "sender": "Nn", "sender_id": 3, "channel": 2, "text": "new"}
checks.append(("only a PC of ours can add one", (ask("/api/whispers", {"account": "Brahma", "whispers": [w]}),
                                                 ask("/api/whispers", {"account": "Brahma", "whispers": [w]}, "t0ken")), (401, {"new": 1})))
page = ask("/whispers")
checks.append(("the page: other players' words only as text, never as markup", ("Whispers · MapleStory Market" in page, "innerHTML" in page), (True, False)))
checks.append(("the page brackets shop chat", "w.shop ? `[shop] ${w.text}` : w.text" in page, True))
srv.shutdown()
for name in ("fair", "variants", "pcs", "buyers", "market", "deviation", "equip_deviation", "spots"):
    src = open(os.path.join(ROOT, "review", name + ".html"), encoding="utf-8").read()
    checks.append((f"{name}.html: the tab is on its bar", len(re.findall(r'<a href="/whispers">Whispers</a></?', src)), 1))
sys.path.insert(0, os.path.join(ROOT, "deploy"))
src = open(os.path.join(ROOT, "deploy", "push_server.py"), encoding="utf-8").read()
checks.append(("both files go with a deploy", ('"whispers.py"' in src, '"review/whispers.html"' in src), (True, True)))

bad = [(n, got, want) for n, got, want in checks if got != want]
for n, got, want in bad:
    print(f"FAIL {n}: got {got!r}, want {want!r}")
print(f"{len(checks)} checks, FAILURES: {len(bad)}")
sys.stdout.flush()
os._exit(1 if bad else 0)
