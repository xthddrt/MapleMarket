"""New packet numbers reach a running display without a restart (owner, 2026-12-17: "it should be coordinately and then rolled
out in a simple well planned way"): packet_numbers.refresh, put_new, follow, SCRAPERS_ONLY and "code"; and the real proxy,
rehearsed: one game connection through it, opened on a build it doesn't know, gets its numbers midway and is read from then on,
its bytes passed on unchanged and never cut.
Offline: a copy of the code in a temporary folder; the proxy in a network of its own (unshare, nft; said when not possible here).

    python tests/test_numbers_live.py      ends with FAILURES: n
"""
import asyncio
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = 0x77777777
PORT = 18400


def exe(path, build):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"MZ" + bytes(0x3A) + struct.pack("<I", 0x80) + bytes(0x40) + b"PE\0\0"
                + struct.pack("<HHI", 0x8664, 7, build))


def copy(tmp, trader=False):
    """The proxy's files in a checkout of their own, on a game of BUILD."""
    os.makedirs(os.path.join(tmp, "logs"), exist_ok=True)
    for n in ("packet_proxy.py", "packet_numbers.py"):
        shutil.copy(os.path.join(ROOT, n), tmp)
        os.utime(os.path.join(tmp, n), (time.time() - 60,) * 2)
    exe(os.path.join(tmp, "wine/drive_c/Nexon/Library/maplestorycw/appdata/MapleStory.exe"), BUILD)
    with open(os.path.join(tmp, "config.local.json"), "w") as f:
        json.dump({"wine_prefix": os.path.join(tmp, "wine"), "money_account": "x" if trader else None}, f)


def renumbered(only=False, extra=""):
    """packet_numbers.py's text with a set for BUILD on top: today's, its set field and shop messages moved."""
    text = open(os.path.join(ROOT, "packet_numbers.py"), encoding="utf-8").read()
    new = (f'_t = dict(SETS[0], name="2027-01-01", builds=({BUILD:#x},), from_ns=1890000000 * 10**9{extra},\n'
           '          server=dict(SETS[0]["server"], set_field=0x1B0, shop_header=0x577, shop_item_list=0x578),\n'
           '          client=dict(SETS[0]["client"], mini_room_action=0x180))\nSETS.insert(0, _t)\n'
           + (f"SCRAPERS_ONLY = ({BUILD:#x},)\n" if only else ""))
    return text.replace("\n\ndef trader():", "\n\n" + new + "\n\ndef trader():", 1)


# ---------------------------------------------------------------- the rehearsal, inside a network of its own
def rehearse(tmp):
    sys.path.insert(0, tmp)
    import packet_numbers as pn
    import packet_proxy as pp
    from cryptography.hazmat.decrepit.ciphers.algorithms import TripleDES
    from cryptography.hazmat.primitives.ciphers import Cipher, modes
    assert os.path.dirname(os.path.abspath(pp.__file__)) == tmp
    pp.LOOK_S = 0.3
    out = {"known_before": pn.for_build(BUILD) is not None}

    def frames(msgs, iv, client=False):
        raw = bytearray()
        for op, payload in msgs:
            body = struct.pack("<H", op) + payload
            w0 = pp.send_header(iv) if client else pp.header_of(iv)
            raw += struct.pack("<HH", w0, w0 ^ len(body))
            raw += pp.decrypt_send(iv, body) if client else bytes((b + iv[0]) & 0xFF for b in body)
            iv = pp.get_new_iv(iv)
        return bytes(raw), iv

    siv, civ = bytes((1, 2, 3, 4)), b"xxxx"
    hs = struct.pack("<HH", 19, 83) + b"x" * 7 + bytes(4) + siv + b"yy"
    n = 0x180 - 0xC7 + 1   # (the client's renamed numbers: entry i goes out as 10000 + i)
    text = (str(n) + "".join(f"|{10000 + i}" for i in range(n))).encode() + b"\0"
    text += b"\0" * (-len(text) % 8)
    e = Cipher(TripleDES(pp.TABLE_KEY + pp.TABLE_KEY[:8]), modes.ECB()).encryptor()
    enc = e.update(text) + e.finalize()
    visit = lambda k: (10000 + 0x180 - 0xC7, struct.pack("<II", 2, k))   # noqa: E731

    async def main():
        got, seen = {"server": b"", "client": b""}, {}

        async def game_server(r, w):
            seen["w"] = w
            try:
                while d := await r.read(65536):
                    got["server"] += d
            except OSError:
                pass
        srv = await asyncio.start_server(game_server, "127.0.0.2", 8585)
        task = asyncio.create_task(pp.serve(PORT, 0, lambda s: out.setdefault("log", []).append(s)))
        await asyncio.sleep(0.5)
        r, w = await asyncio.open_connection("127.0.0.2", 8585)   # (sent to the proxy by nft, as the game's is)

        async def read():
            while d := await r.read(65536):
                got["client"] += d
        rd = asyncio.create_task(read())
        await asyncio.sleep(0.3)
        sent_s, sent_c = hs, b""

        async def both(smsgs, cmsgs):
            nonlocal siv, civ, sent_s, sent_c
            a, siv = frames(smsgs, siv)
            b, civ = frames(cmsgs, civ, client=True)
            sent_s, sent_c = sent_s + a, sent_c + b
            seen["w"].write(a)
            w.write(b)
            await asyncio.sleep(0.4)
        seen["w"].write(hs)
        await both([(0x32, struct.pack("<I", len(enc)) + enc), (0x1B0, b"room one")] + [(0x10, b"")] * 5, [(0x70, b"p"), visit(1)])
        out["kept_unknown"] = sum('"message"' in x for x in open(rec(tmp)))
        pn.put_new(open(os.path.join(tmp, "trial.py")).read())   # the new numbers, while the connection is open
        await asyncio.sleep(1)
        await both([(0x11, b"x")] * 500, [])                     # (a long stay in the room: no false "don't fit")
        await both([(0x1B0, b"room two"), (0x577, b"header"), (0x578, b"list"), (0x1A3, b"the old number")], [visit(2)])
        out["passed"] = (got["client"] == sent_s, got["server"] == sent_c)
        w.close()
        await asyncio.sleep(0.3)
        for t in (task, rd):
            t.cancel()
        srv.close()
    asyncio.run(asyncio.wait_for(main(), 60))
    out["lines"] = [json.loads(x) for x in open(rec(tmp))]
    print("RESULT " + json.dumps(out))


def rec(tmp):
    d = os.path.join(tmp, "captures", "packets")
    return os.path.join(d, sorted(os.listdir(d))[-1])


def rehearsal(text, trader=False):
    """rehearse() in a user and network namespace with the redirect linux/packet_redirect.sh makes; None: not possible here."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = os.path.realpath(tmp)
        copy(tmp, trader)
        with open(os.path.join(tmp, "trial.py"), "w", encoding="utf-8") as f:
            f.write(text)
        nft = ("table ip t { chain out { type nat hook output priority -100; policy accept; "
               f"meta mark != 0x4d4d tcp dport 8400-8999 redirect to :{PORT}; }}; }}")
        sh = f'ip link set lo up && nft list ruleset >/dev/null || {{ echo NOT HERE; exit 0; }}; echo "{nft}" | nft -f - && exec "$0" "$1" --inside "$2"'
        try:
            p = subprocess.run(["unshare", "-Urn", "bash", "-c", sh, sys.executable, os.path.abspath(__file__), tmp],
                               capture_output=True, text=True, timeout=90)
        except OSError:
            return None
        m = re.search(r"^RESULT (.*)$", p.stdout, re.M)
        if m:
            return json.loads(m[1])
        return None if "NOT HERE" in p.stdout or p.stderr.startswith("unshare:") else {"error": (p.stdout + p.stderr)[-600:]}


if __name__ == "__main__" and sys.argv[1:2] == ["--inside"]:
    rehearse(sys.argv[2])
    sys.exit(0)

sys.path.insert(0, ROOT)
checks = []


def check(name, got, want):
    checks.append(got == want)
    print(("ok   " if got == want else "FAIL ") + name + ("" if got == want else f": got {got!r}, want {want!r}"))


def ask(tmp, code):
    p = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {tmp!r})\nimport packet_numbers as pn\nB={BUILD}\n"
                        + code], capture_output=True, text=True, timeout=60, cwd=tmp)
    return p.stdout.strip() or p.stderr[-300:]


with tempfile.TemporaryDirectory() as tmp:
    copy(tmp)
    new = os.path.join(tmp, "logs", "packet_numbers_new.py")
    check("a build nobody has numbers for", ask(tmp, "print(pn.for_build(B))"), "None")
    with open(os.path.join(tmp, "t.py"), "w") as f:
        f.write(renumbered())
    check("NEW written while it runs: known after refresh, once",
          ask(tmp, "pn.put_new(open('t.py').read()); print(pn.refresh(), pn.for_build(B)['name'], pn.refresh())"),
          "True 2027-01-01 False")
    check("... and to every program started after it", ask(tmp, "print(pn.for_build(B)['name'])"), "2027-01-01")
    with open(new, "w") as f:
        f.write("SETS = [")
    check("a NEW that doesn't read: the numbers stay", ask(tmp, "print(len(pn.SETS) > 2, pn.for_build(0x6B22F33C)['name'])"),
          "True 2026-12-09")
    check("put_new refuses it", "SyntaxError" in ask(tmp, "pn.put_new('SETS = [')"), True)
    with open(new, "w") as f:
        f.write(renumbered())
    os.utime(os.path.join(tmp, "packet_numbers.py"))
    check("this checkout's own file is newer (a pull): its numbers, not NEW's", ask(tmp, "print(pn.for_build(B))"), "None")
    with open(os.path.join(tmp, "t.py"), "w") as f:
        f.write(renumbered(extra=", code=99"))
    check("a set that needs newer code isn't taken by this one",
          ask(tmp, "pn.put_new(open('t.py').read()); pn.refresh(); print(pn.for_build(B))"), "None")
    with open(os.path.join(tmp, "t.py"), "w") as f:
        f.write(renumbered(only=True))
    two = "pn.put_new(open('t.py').read()); pn.refresh(); print(pn.SCRAPERS_ONLY == (B,), (pn.for_build(B) or {}).get('name'))"
    check("SCRAPERS_ONLY: a scraper takes them", ask(tmp, two), "True 2027-01-01")
    copy(tmp, trader=True)
    check("SCRAPERS_ONLY: a buyer/seller doesn't yet", ask(tmp, two), "True None")

# -- GitHub's numbers, by a running display: a repository of its own in GitHub's place
with tempfile.TemporaryDirectory() as tmp:
    hub, co = os.path.join(tmp, "hub"), os.path.join(tmp, "co")
    git = lambda d, *a: subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@t", *a],   # noqa: E731
                                       capture_output=True, text=True, check=True)
    os.makedirs(hub)
    git(hub, "init", "-q", "-b", "main")
    shutil.copy(os.path.join(ROOT, "packet_numbers.py"), hub)
    git(hub, "add", "."), git(hub, "commit", "-q", "-m", "a")
    subprocess.run(["git", "clone", "-q", hub, co], check=True)
    copy(co)
    go = ("import time\npn.FOLLOW_S = 0.3\nt = pn.follow(lambda: pn.for_build(B) is None, log=lambda s: print('LOG'))\n"
          "t2 = pn.follow(lambda: True)\nprint(t is t2)\ntime.sleep(1.5)\nprint(pn.for_build(B) is None)\n")
    check("GitHub doesn't know the build yet: nothing taken, one watch", ask(co, go).split(), ["True", "True"])
    with open(os.path.join(hub, "packet_numbers.py"), "w") as f:
        f.write(renumbered())
    git(hub, "commit", "-qam", "b")
    got = ask(co, go + "t.join(5); print(t.is_alive(), pn.for_build(B)['name'])")
    check("GitHub has them: taken by the running display, and the watch ends", got.split(), ["True", "LOG", "False", "False", "2027-01-01"])
    with open(os.path.join(co, "logs", "packet_numbers_new.py"), "w") as f:   # (a trial of other numbers, for a misfit)
        f.write("# a trial: tools/patch_rollout.py try\n" + renumbered().replace("2027-01-01", "trial"))
    got = ask(co, "import time\npn.FOLLOW_S = 0.2\npn.refresh()\nt = pn.follow(lambda: True)\ntime.sleep(1.2)\npn.refresh()\n"
                  "print(pn.for_build(B)['name'])")
    check("a trial isn't overwritten by GitHub's", got, "trial")
    check("... with the checkout itself left as it was", git(co, "status", "--porcelain", "-uno").stdout, "")

# -- the real proxy
r = rehearsal(renumbered())
if r is None:
    print("     (the proxy's rehearsal isn't possible here: no unshare or nft)")
elif "error" in r:
    check("the proxy's rehearsal runs", r["error"], "")
else:
    kinds = [(x["kind"], x.get("known"), x.get("numbers")) for x in r["lines"] if x["kind"] == "build"]
    check("the connection opens on an unknown build, nothing kept", (r["known_before"], r["kept_unknown"]), (False, 0))
    check("the same connection, known from then on", (kinds, {x["conn"] for x in r["lines"]}),
          ([("build", False, None), ("build", True, "2027-01-01")], {1}))
    check("after it: the set field, the shop's header and list, our visit; not the old number",
          [(x["opcode"], x["direction"][:6]) for x in r["lines"] if x["kind"] == "message"],
          [("0x1b0", "server"), ("0x577", "server"), ("0x578", "server"), ("0x180", "client")]
          if [x["opcode"] for x in r["lines"] if x["kind"] == "message"][-1:] == ["0x180"] else
          [("0x180", "client"), ("0x1b0", "server"), ("0x577", "server"), ("0x578", "server")])
    check("our visit's own words (the client's side was followed all along)",
          [x["body_hex"][4:] for x in r["lines"] if x.get("opcode") == "0x180"], [struct.pack("<II", 2, 2).hex()])
    check("a long stay in the room after it: no false \"don't fit\"", [x for x in r["lines"] if x["kind"] == "numbers_unknown"], [])
    check("every byte passed on as it came, both ways", r["passed"], [True, True])
    # the runner's side: the same recording, read by packet_shop
    import packet_numbers as pn   # noqa: E402
    import packet_shop as ps   # noqa: E402
    saved = [list(pn.SETS), pn.NEW, pn._used]
    with tempfile.TemporaryDirectory() as tmp:
        try:
            pn.NEW = os.path.join(tmp, "new.py")
            feed, t = ps.Feed("/nonexistent"), time.time_ns()
            feed._take({"kind": "build", "conn": 1, "time_ns": t, "build": hex(BUILD), "known": False, "numbers": None})
            was = feed.numbers_ok()
            pn.put_new(renumbered())
            os.utime(pn.NEW, (time.time() + 5,) * 2)
            feed._take({"kind": "build", "conn": 1, "time_ns": t + 1, "build": hex(BUILD), "known": True, "numbers": "2027-01-01"})
            between = feed.numbers_ok()
            body = bytearray(103)
            struct.pack_into("<H", body, 0, 0x1B0)
            struct.pack_into("<I", body, 36, ps.FM_MAP + 7)
            feed._take({"kind": "message", "direction": "server_to_client", "conn": 1, "time_ns": t + 2, "opcode": "0x1b0",
                        "body_hex": bytes(body).hex()})
            check("a running runner: the screen, still the screen until the next room, then packets",
                  (was, between, feed.numbers_ok(), feed.map == ps.FM_MAP + 7, b'"0x577"' in ps.LINE_KEYS), (False, False, True, True, True))
        finally:
            pn.SETS[:], pn.NEW, pn._used = saved
            ps._name_tables()
r = rehearsal(renumbered(only=True), trader=True)
if r is not None:
    check("SCRAPERS_ONLY numbers: a buyer/seller's proxy goes on keeping nothing",
          r.get("error") or [x["kind"] for x in r["lines"] if x["kind"] in ("message", "numbers_unknown")], [])

print(f"FAILURES: {checks.count(False)}")
sys.exit(1 if False in checks else 0)
