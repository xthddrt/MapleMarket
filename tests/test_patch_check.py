"""patch_check.py: a game version packet_numbers.py doesn't know is told to this PC's Claude session once (owner,
2026-12-17). Stand-in displays, session and keyboard in a folder of its own; nothing real is read or told.

    .venv/bin/python tests/test_patch_check.py      ends with FAILURES: n
"""
import json
import os
import struct
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
if not sys.platform.startswith("linux"):
    print("linux only\nFAILURES: 0")
    raise SystemExit
import packet_numbers   # noqa: E402
import patch_check as pc   # noqa: E402

bad = 0


def check(what, ok, more=""):
    global bad
    bad += not ok
    print("ok  " if ok else "FAIL", what, "" if ok else more)


tmp = tempfile.mkdtemp()
pc.HOME, pc.STATE, pc.KEYS = tmp, os.path.join(tmp, "state.json"), os.path.join(tmp, "keys")
KNOWN, NEW, NEW2 = packet_numbers.SETS[0]["builds"][0], 0x6B99AA01, 0x6B99AA02
github, told = set(), []
pc.on_github = lambda b: b in github
pc.alerts.record = lambda kind, message: told.append((kind, message))
T0 = time.time()


def game(n, build):
    d = os.path.join(tmp, f"MapleMarket-{n}")
    os.makedirs(os.path.join(d, "logs"), exist_ok=True)
    json.dump({"wine_prefix": os.path.join(tmp, f"wine{n}")}, open(os.path.join(d, "config.local.json"), "w"))
    exe = pc.game_file(d)
    os.makedirs(os.path.dirname(exe), exist_ok=True)
    head = bytearray(512)
    struct.pack_into("<I", head, 0x3C, 0x80)
    head[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<I", head, 0x88, build)
    open(exe, "wb").write(head)
    return d


def alert(d, t, build, misfit=False):
    why = (f"400 messages without a set field (build {build:#x})" if misfit else
           f"the game's build {build if build is None else hex(build)} isn't in packet_numbers.py (a game update)")
    with open(os.path.join(d, "logs", "alerts.jsonl"), "a") as f:
        f.write(json.dumps({"ts": t, "kind": "packet_numbers", "message": why}) + "\n")


talk = os.path.join(tmp, ".claude", "projects", "p", "sid.jsonl")
sess = os.path.join(tmp, ".claude", "sessions", f"{os.getpid()}.json")
for p in (talk, sess, os.path.join(tmp, ".config", "claude-session", "X-NA.id")):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w").write("sid")


def is_(status):
    json.dump({"pid": os.getpid(), "name": "X-NA", "sessionId": "sid", "status": status}, open(sess, "w"))


def keyed():
    try:
        return os.read(kb, 65536).decode()
    except BlockingIOError:
        return ""


os.mkfifo(pc.KEYS)
kb = os.open(pc.KEYS, os.O_RDWR | os.O_NONBLOCK)
key = f"0x{NEW:08x}"

d7, d8 = game(7, KNOWN), game(8, KNOWN)
alert(d7, T0 - 60, KNOWN)   # (a display on older code)
alert(d7, T0 - 60, None)    # (the game's file was being written)
is_("idle")
check("a known version, an old display's alert and 'build None': nothing", pc.run(T0) == {} and not keyed())

game(7, NEW)
alert(d7, T0, NEW)
pc.run(T0 + 60)
check("not in the first minutes: the shops for it aren't read yet", not keyed())
late = T0 + pc.READ_MIN * 60 + 60
for s in ("busy", "waiting"):
    is_(s)
    pc.run(late)
    check(f"nothing typed while the session is {s}", not keyed())
is_("idle")
pc.run(late)
k = keyed()
check("typed once it's idle: one line, then Enter", k.endswith("\r") and k.count("\r") == 1 and "\n" not in k, repr(k))
check("it says what, where and that the owner didn't type it",
      all(x in k for x in (key, ":7", "PATCH_UPDATE.md", "not typed by the owner")), k)
check("it doesn't start with a command's sign", k[0] not in "/!#@")
open(talk, "a").write(json.dumps({"type": "user", "content": k.strip()}) + "\n")
st = pc.run(late + 300)
check("seen in the conversation: done", st[key].get("done") == "sent" and not keyed(), st)
alert(d7, late + 400, NEW)
game(8, NEW)
pc.run(late + 600)
check("another display with the same version: not told again", not keyed())

game(8, NEW2)
alert(d8, T0, NEW2)
for i in range(pc.TRIES):
    pc.run(late)
    check(f"not seen in the conversation: typed, no. {i + 1}", f"no. {i + 1}:" in keyed())
check("the desktop alert only after that", not told)
pc.run(late)
pc.run(late)
check("then one desktop alert and no more typing", [t[0] for t in told] == ["patch_check"] and not keyed(), told)

os.remove(pc.STATE)
os.remove(os.path.join(d8, "logs", "alerts.jsonl"))
github.add(NEW)
st = pc.run(late)
check("its numbers on GitHub already (another PC was first): nothing sent", st[key]["done"] == "on GitHub" and not keyed())
k8 = f"0x{NEW2:08x}"
check("a new game file and no alert: waits", k8 in st and not st[k8].get("done") and not st[k8]["tries"])
pc.run(late + pc.SILENT_MIN * 60 + 60)
check("... then told that no display got into the game", "look at the sign-in" in keyed())

game(7, KNOWN), game(8, KNOWN)
os.remove(pc.STATE)
alert(d8, late, KNOWN, misfit=True)
pc.run(late + pc.READ_MIN * 60 + 60)
check("a known version whose messages don't fit its numbers: told too", "don't fit its numbers" in keyed())

os.remove(pc.STATE)
os.close(kb)
st = pc.run(late + pc.READ_MIN * 60 + 60)
check("nobody at the keyboard: not counted as a try", all(not s["tries"] for s in st.values()) and st)
os.remove(sess)
check("no session running: no error, nothing counted", pc.session() is None and
      all(not s["tries"] for s in pc.run(late + pc.READ_MIN * 60 + 60).values()))

# the service's loop, on a clock of its own
is_("idle")
for d in (d7, d8):
    if os.path.exists(os.path.join(d, "logs", "alerts.jsonl")):
        os.remove(os.path.join(d, "logs", "alerts.jsonl"))
if os.path.exists(pc.STATE):
    os.remove(pc.STATE)
now = [T0]


def nap(s):
    now[0] += s


pc.wait(0, nap, lambda: now[0])
check("after a login with nothing new: one look and gone", now[0] == T0)
pc.wait(pc.SETTLE_MIN, nap, lambda: now[0])
check("a game file changed to a version we know: gone after SETTLE_MIN", 0 <= now[0] - T0 - pc.SETTLE_MIN * 60 < 100, now[0] - T0)
kb = os.open(pc.KEYS, os.O_RDWR | os.O_NONBLOCK)
github.clear()
got, start = [], now[0]


def nap2(s):
    nap(s)
    if now[0] - start == 600:   # (the launcher finishes 10 minutes after the first change; the alert comes with it)
        game(7, NEW)
        alert(d7, now[0], NEW)
    k = keyed()
    if k:
        got.append(now[0] - start)
        open(talk, "a").write(k)


T_old, pc.time.time = pc.time.time, lambda: now[0]
pc.wait(pc.SETTLE_MIN, nap2, lambda: now[0])
pc.time.time = T_old
check("a new version while it waits: told once, READ_MIN after the alert, then gone",
      len(got) == 1 and 0 <= got[0] - 600 - pc.READ_MIN * 60 <= 120 and now[0] - start < pc.SETTLE_MIN * 60 + 120, (got, now[0] - start))
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
