"""The whispers other players send our buyer/sellers, kept for the website's Whispers tab (owner, 2026-12-22: "lets make a
whispers tab and shows all 3 accounts and the whispers they get in chronological order that I can scroll from").

The game server's whisper message (packet_numbers "whisper", 0x1b6 on the 2026-12-09 numbers; read off client-server's full
recordings of :8 :9 :11, 2026-12-15 to 12-22: 356 whispers, every one of this layout):
    u16 the number, u8 0x12 (0x0a: the answer to a whisper of ours, not kept), u32 the sender's account number (never kept),
    str the sender's name, u32 their character id, u8 their channel (from 0), u8 0, str the text as the game shows it (bad
    words as ***), str the name again, str the text as it was typed, 33 bytes (a number made from the sender and the text:
    the same again when they say the same again, so it is no id of the message)
Sender's side: collect() reads them out of a runner's own recordings (packet_proxy.py keeps the message from the first
start on numbers that have it) and send() posts them, run by buyer_report.py every 2 minutes. Server's side: store() and
view() (central_server.py: POST and GET /api/whispers, the page /whispers).

    python whispers.py                  its self-check
Read only: nothing here ever answers a whisper."""
import glob
import gzip
import json
import os
import re
import struct
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join("logs", "whispers_sent.json")   # (in a runner's folder: {"until_ms": read and sent up to here})
FIRST_DAYS = 7          # the first run looks this far back
SAME_MS = 100           # the same sender and text to the same account this close together is one whisper read twice, from two
#                         recordings (they differ by 0.4 ms at most; the closest real repeat of 356 whispers: 216 ms)
MAX_TEXT, MAX_NAME, PAGE, PAGE_MAX = 500, 40, 200, 1000
SCHEMA = """
    CREATE TABLE IF NOT EXISTS whispers (   -- what other players whispered to our buyer/sellers (whispers.py)
        id INTEGER PRIMARY KEY, at_ms INTEGER NOT NULL, account TEXT NOT NULL, machine TEXT, sender TEXT NOT NULL,
        sender_id INTEGER NOT NULL, channel INTEGER, text TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS idx_whispers_at ON whispers(at_ms, id);
    CREATE INDEX IF NOT EXISTS idx_whispers_sender ON whispers(account, sender_id, at_ms);
"""


# ---------- the message ----------
def _str(b, i):
    n = struct.unpack_from("<H", b, i)[0]
    if i + 2 + n > len(b):
        raise ValueError("a text longer than the message")
    return b[i + 2:i + 2 + n].decode("utf-8", "replace"), i + 2 + n


def parse(body):
    """{"sender", "sender_id", "channel" (as the game shows it, from 1), "text" (as typed)} of a whisper to us, else None
    (another kind of the message, or one that isn't laid out as above)."""
    try:
        if len(body) < 8 or body[2] != 0x12:
            return None
        name, i = _str(body, 7)
        cid, ch = struct.unpack_from("<IB", body, i)
        _, i = _str(body, i + 6)
        again, i = _str(body, i)
        text, _ = _str(body, i)
    except (struct.error, ValueError):
        return None
    if not name or again != name or not text:
        return None
    return {"sender": name, "sender_id": cid, "channel": ch + 1, "text": text}


# ---------- a runner's side ----------
def collect(files, since_ms):
    """Every whisper from since_ms on in these packet_proxy recordings, by time: parse()'s with "at_ms"."""
    import packet_numbers
    ops = {s["name"]: s["server"].get("whisper") for s in packet_numbers.SETS}
    keys = [f'"0x{op:x}"'.encode() for op in {o for o in ops.values() if o}]
    out = []
    for f in files:
        try:
            with (gzip.open if f.endswith(".gz") else open)(f, "rb") as fh:
                op = None   # (of the numbers the recording says it goes by: its "build" lines)
                for line in fh:
                    build = line.startswith(b'{"kind": "build"')
                    if not build and not (op and any(k in line for k in keys)):
                        continue
                    try:
                        r = json.loads(line)
                        if build:
                            op = ops.get(r.get("numbers"))
                        elif r["direction"] == "server_to_client" and int(r["opcode"], 16) == op and r["time_ns"] >= since_ms * 1e6:
                            w = parse(bytes.fromhex(r["body_hex"]))
                            if w:
                                out.append(dict(w, at_ms=r["time_ns"] // 1_000_000))
                    except (ValueError, KeyError, TypeError):
                        continue   # (a line being written, or cut short)
        except (OSError, EOFError):
            continue
    out.sort(key=lambda w: w["at_ms"])
    return out


def send(cfg, root, machine, account, post=None, now=None):
    """root's new whispers to the server; how many it had not. Where it got to is kept only once they are sent, so what a
    server that is down misses goes with the next run."""
    if post is None:
        import sync_client
        post = sync_client.post
    now, path = time.time() if now is None else now, os.path.join(root, STATE)
    try:
        with open(path) as f:
            since = int(json.load(f)["until_ms"])
    except (OSError, ValueError, KeyError, TypeError):
        since = int((now - FIRST_DAYS * 86400) * 1000)
    files = [f for f in glob.glob(os.path.join(root, "captures", "packets", "proxy-*.jsonl*")) if os.path.getmtime(f) * 1000 >= since]
    got = collect(sorted(files), since)
    new = post(cfg, "/api/whispers", {"machine": machine, "account": account, "whispers": got}, timeout=60)["new"] if got else 0
    with open(path + ".new", "w") as f:   # (10 s back: a line written while this read)
        json.dump({"until_ms": int((now - 10) * 1000)}, f)
    os.replace(path + ".new", path)
    return new


# ---------- the server's side ----------
def store(db, body):
    """A runner's whispers into the ops database, each once ({"new": how many weren't there})."""
    db.executescript(SCHEMA)
    account, machine, new = str(body["account"])[:MAX_NAME], str(body.get("machine") or "")[:60] or None, 0
    if not account:
        raise ValueError("no account")
    rows = [(int(w["at_ms"]), str(w["sender"])[:MAX_NAME], int(w["sender_id"]), None if w.get("channel") is None else int(w["channel"]),
             str(w["text"])[:MAX_TEXT]) for w in body["whispers"]]
    for at, sender, sid, ch, text in rows:
        if db.execute("SELECT 1 FROM whispers WHERE account = ? AND sender_id = ? AND text = ? AND at_ms BETWEEN ? AND ?",
                      (account, sid, text, at - SAME_MS + 1, at + SAME_MS - 1)).fetchone():
            continue
        db.execute("INSERT INTO whispers (at_ms, account, machine, sender, sender_id, channel, text) VALUES (?, ?, ?, ?, ?, ?, ?)",
                   (at, account, machine, sender, sid, ch, text))
        new += 1
    db.commit()
    return {"new": new}


def view(db, q, accounts=()):
    """The tab's rows, oldest first: {"accounts": [{"account", "n", "last_ms"}] (every buyer/seller, with a whisper or none),
    "rows": [{"id", "at_ms", "account", "sender", "channel", "text"}], "more": whether older ones are left, "top": the newest
    id}. q: {"account": one only, "q": words in the text or the name, "before": "at_ms,id" (the ones older than that row: the
    page scrolled up), "after": an id (what came in since: the page's look every few seconds), "limit"}."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'whispers'").fetchone():
        return {"accounts": [{"account": a, "n": 0, "last_ms": None} for a in sorted(set(accounts))], "rows": [], "more": False, "top": 0}
    where, args = ["1"], []
    if q.get("account"):
        where, args = where + ["account = ?"], args + [q["account"]]
    for word in (q.get("q") or "").split()[:8]:
        like = "%" + re.sub(r"([%_\\])", r"\\\1", word) + "%"
        where, args = where + ["(text LIKE ? ESCAPE '\\' OR sender LIKE ? ESCAPE '\\')"], args + [like, like]
    if q.get("before"):
        at, i = (int(x) for x in q["before"].split(","))
        where, args = where + ["(at_ms, id) < (?, ?)"], args + [at, i]
    if q.get("after"):
        where, args = where + ["id > ?"], args + [int(q["after"])]
    n = min(max(int(q.get("limit") or PAGE), 1), PAGE_MAX)
    rows = db.execute(f"SELECT id, at_ms, account, sender, channel, text FROM whispers WHERE {' AND '.join(where)} "
                      "ORDER BY at_ms DESC, id DESC LIMIT ?", (*args, n + 1)).fetchall()
    have = {a: (c, last) for a, c, last in db.execute("SELECT account, COUNT(*), MAX(at_ms) FROM whispers GROUP BY account")}
    return {"accounts": [{"account": a, "n": have.get(a, (0, None))[0], "last_ms": have.get(a, (0, None))[1]}
                         for a in sorted({*accounts, *have})],
            "rows": [dict(zip(("id", "at_ms", "account", "sender", "channel", "text"), r)) for r in reversed(rows[:n])],
            "more": len(rows) > n, "top": db.execute("SELECT COALESCE(MAX(id), 0) FROM whispers").fetchone()[0]}


def make(sender, text, cid=7, ch=25, shown=None, mode=0x12, op=0x1B6):
    """A whisper message's bytes as the game server sends it (the tests)."""
    s = lambda t: struct.pack("<H", len(t.encode())) + t.encode()   # noqa: E731
    return (struct.pack("<HBI", op, mode, 99) + s(sender) + struct.pack("<IBB", cid, ch, 0) + s(shown or text) + s(sender) + s(text)
            + bytes(8) + b"\xff" + bytes(24))


def selfcheck():
    assert parse(make("Annabel", "good day")) == {"sender": "Annabel", "sender_id": 7, "channel": 26, "text": "good day"}
    assert parse(make("Abc", "darn it", shown="**** it"))["text"] == "darn it"
    assert parse(make("Abc", "x", mode=0x0A)) is None and parse(make("Abc", "hello")[:20]) is None and parse(b"") is None
    return True


if __name__ == "__main__":
    print("whispers self-check", "ok" if selfcheck() else "FAIL")
