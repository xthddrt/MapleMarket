"""After a game update: new packet numbers tried on one display, then followed through the whole fleet (owner, 2026-12-17: "you
get scraper logic to packet protocol working and you get trader logic to packet protocol working and it runs ... coordinately
and then rolled out in a simple well planned way"). The plan: PATCH_UPDATE.md.

    .venv/bin/python tools/patch_rollout.py try N      this checkout's packet_numbers.py (not pushed yet) to display :N while it runs:
                                                 its proxy takes it within 20 s, packets are read from its next room on; no restart
    .venv/bin/python tools/patch_rollout.py untry N    taken back: :N reads by its own packet_numbers.py again
    .venv/bin/python tools/patch_rollout.py check N    each message a scraper or a buyer/seller needs, seen and read on :N since
                                                 its numbers were last known. Exit 0: nothing wrong, every needed one seen
    .venv/bin/python tools/patch_rollout.py fleet [MINUTES]   every PC's displays, by the server's shop reads of the last 10 minutes:
                                                 packets or screen. Exit 0: none reads from the screen

try and check work on this PC's displays only; the other PCs take the numbers from GitHub by themselves (packet_numbers.follow).
"""
import collections
import glob
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import packet_numbers as pn  # noqa: E402
import packet_shop as ps  # noqa: E402

# What each kind of display can't do without, by what packet_shop made of it (a number alone proves nothing: a moved one is
# another message's now). The rare ones are only named when not seen: they come when they come.
SCRAPER = ("rooms", "signs", "shops opened", "item lists", "our visits", "our portals")
TRADER = ("rooms", "shops opened", "item lists", "mesos after a change", "items after a change")
WORK = ("our buys", "our store's puts")   # (a buyer buys, a seller sets its store up: one of them on each, both before the fleet)
RARE = ("our storage requests", "an NPC's shop")   # (his lists alone say nothing: the server sends one at each sign-in)


def folder(n):
    d = os.path.expanduser(f"~/MapleMarket-{n}")
    if not os.path.exists(os.path.join(d, "config.local.json")):
        sys.exit(f":{n} isn't a display of this PC")
    return d


def is_trader(d):
    with open(os.path.join(d, "config.local.json"), encoding="utf-8") as f:
        c = json.load(f)
    return bool(c.get("money_account")) and not c.get("scrape_only")


def recording(d):
    files = [f for f in glob.glob(os.path.join(d, "captures", "packets", "proxy-*.jsonl")) if "decoded" not in f]
    return max(files, key=os.path.getmtime, default=None)


def seen(lines):
    """(build record, {what: how often}, problems) of a recording's lines since its game's build was last known."""
    feed, n, wrong = ps.Feed("/nonexistent"), collections.Counter(), collections.Counter()
    last = None
    for raw in lines:
        try:
            r = json.loads(raw)
        except ValueError:
            continue   # (the line being written)
        if r["kind"] == "build":
            if r.get("build") is None:
                continue
            if last is None or (r["build"], r["known"], r["numbers"]) != (last["build"], last["known"], last["numbers"]):
                n, wrong = collections.Counter(), collections.Counter()
                last = r
        if r["kind"] == "numbers_unknown":
            wrong["connections whose messages don't fit: " + str(r.get("why"))[:90]] += 1
        before = (feed.room_at, len(feed.signs), len(feed.opens) and feed.opens[-1][0], feed.item_list, len(feed.visits) and feed.visits[-1],
                  feed.portal_at, len(feed.buys) and feed.buys[-1], feed.mesos, len(feed.gains) and feed.gains[-1][0],
                  len(feed.puts) and feed.puts[-1], len(feed.storage_msgs) and feed.storage_msgs[-1][0],
                  len(feed.storage_requests) and feed.storage_requests[-1][0], feed.npc_shop)
        try:
            feed._take(r)
        except Exception as e:   # (a body that isn't what its number says)
            op = feed.numbers and {v: k for s in ("server", "client") for k, v in feed.numbers[s].items()}.get(int(r.get("opcode", "0"), 16))
            wrong[f"{op or r.get('opcode')}: not read ({type(e).__name__})"] += 1
            continue
        after = (feed.room_at, len(feed.signs), len(feed.opens) and feed.opens[-1][0], feed.item_list, len(feed.visits) and feed.visits[-1],
                 feed.portal_at, len(feed.buys) and feed.buys[-1], feed.mesos, len(feed.gains) and feed.gains[-1][0],
                 len(feed.puts) and feed.puts[-1], len(feed.storage_msgs) and feed.storage_msgs[-1][0],
                 len(feed.storage_requests) and feed.storage_requests[-1][0], feed.npc_shop)
        for what, a, b in zip(("rooms", "signs", "shops opened", "item lists", "our visits", "our portals", "our buys",
                               "mesos after a change", "items after a change", "our store's puts", "storage lists",
                               "our storage requests", "an NPC's shop"), before, after):
            if what == "signs":
                n[what] += max(0, b - a) if before[0] == after[0] else 0
            elif what == "rooms":
                n[what] += a != b and feed.map is not None
            elif what == "shops opened" and b != a:
                n[what] += 1
                try:
                    ps.parse_items(feed.opens[-1][2])
                    n["item lists"] += 1
                except Exception as e:
                    wrong[f"shop_item_list: not read to its end ({str(e)[:60]})"] += 1
            elif what != "item lists":
                n[what] += a != b
    return last, n, wrong


def check(n):
    d = folder(n)
    path = recording(d)
    if path is None:
        sys.exit(f":{n} has no recording of the game's messages")
    with open(path, encoding="utf-8") as f:
        build, got, wrong = seen(f)
    trader = is_trader(d)
    print(f":{n} ({'buyer/seller' if trader else 'scraper'}), {os.path.basename(path)}, last written "
          f"{time.time() - os.path.getmtime(path):.0f} s ago")
    if build is None or not build["known"]:
        print(f"  the game's version {build and build['build']} isn't known to it: it reads from the screen")
        return 1
    since = time.strftime("%H:%M:%S", time.localtime(build["time_ns"] / 1e9))
    print(f"  version {build['build']}, numbers of {build['numbers']}, since {since}")
    need = TRADER if trader else SCRAPER
    for what in need + (WORK + RARE if trader else ()):
        word = "seen" if got[what] else "NOT YET" if what in need else "not yet" if what in WORK else "not yet (rare)"
        print(f"  {word:15}{what}: {got[what]}")
    for what, k in wrong.most_common():
        print(f"  WRONG          {what} ({k} times)")
    return 1 if wrong or not all(got[w] for w in need) or (trader and not any(got[w] for w in WORK)) else 0


def fleet(minutes):
    """The server's shop reads: one read by packets names its seller's id (scans.seller_id), one from the screen can't. (Rows of no
    PC are our own stores' sales.)"""
    import sqlite3
    import subprocess
    import tempfile
    cfg = next((c for c in [os.path.join(ROOT, "config.local.json"), *sorted(glob.glob(os.path.expanduser(
        "~/MapleMarket-*/config.local.json")))] if os.path.exists(c) and "machine" in json.load(open(c))), None)
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "rows.db")
        p = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "fetch_rows.py"), db, f"--from=-{minutes}m"]
                           + (["--config", cfg] if cfg else []), capture_output=True, text=True)
        if p.returncode:
            sys.exit("the server's reads can't be had: " + (p.stderr or p.stdout).strip()[-300:])
        rows = sqlite3.connect(db).execute("SELECT machine, scanned_at, seller_id IS NOT NULL FROM scans "
                                          "WHERE machine IS NOT NULL ORDER BY scanned_at").fetchall()
    by = collections.defaultdict(list)
    for m, at, packets in rows:
        by[m].append((at[11:19], packets))
    on_screen = 0
    for m, v in sorted(by.items(), key=lambda x: (x[1][-1][1], x[0])):
        now = "packets" if v[-1][1] else "SCREEN"
        on_screen += not v[-1][1]
        print(f"  {now:8} {m:18} {len(v):4} shops, {sum(not p for _, p in v):4} of them from the screen; the last {v[-1][0]}")
    print(f"{len(by)} displays sent shops in the last {minutes} min; {on_screen} of them from the screen at their last one")
    return 1 if on_screen or not by else 0


def main(a):
    if a[:1] == ["try"] and len(a) == 2:
        d = folder(a[1])
        with open(os.path.join(ROOT, "packet_numbers.py"), encoding="utf-8") as f:
            text = f.read()
        build = pn.game_build(os.path.join(os.path.expanduser(json.load(open(os.path.join(d, "config.local.json"))).get("wine_prefix") or "~/.wine"),
                                           "drive_c", "Nexon", "Library", "maplestorycw", "appdata", "MapleStory.exe"))
        sets, _ = pn.read(text)
        if not any(build in s["builds"] for s in sets):
            sys.exit(f"this packet_numbers.py doesn't know :{a[1]}'s version {build and hex(build)} either")
        # (tried for a buyer/seller too, whatever SCRAPERS_ONLY says: that's what the try is for)
        pn.put_new(pn.TRIAL + text.replace("\nif __name__ ==", "\nSCRAPERS_ONLY = ()\n\nif __name__ ==", 1),
                   os.path.join(d, "logs", "packet_numbers_new.py"))
        print(f":{a[1]} takes these numbers for {hex(build)} within 20 s and reads by them from its next room on; then: "
              f"tools/patch_rollout.py check {a[1]}")
        return 0
    if a[:1] == ["untry"] and len(a) == 2:
        p = os.path.join(folder(a[1]), "logs", "packet_numbers_new.py")
        print("taken back" if os.path.exists(p) else "nothing to take back")
        if os.path.exists(p):
            os.remove(p)
        return 0
    if a[:1] == ["check"] and len(a) == 2:
        return check(a[1])
    if a[:1] == ["fleet"] and len(a) <= 2:
        return fleet(int(a[1]) if len(a) == 2 else 10)
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
