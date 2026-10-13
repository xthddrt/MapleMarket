"""The Store spots tab's data: every room look of the store search (store.look_for_space saves each to
captures/store_space/<HHMMSS>_ch<channel>_fm<room>.png, marked: red = the stores seen, green = the free spots it
found, magenta = players) from one day, each with what the crawl log said about it, for the owner to mark where a
store could have opened (owner, 2026-10-13: the search found no space anywhere in an hour; "i will review all the room
snips you have from tonight and tell you if i think a shop might been able to open there").

Writes central/spots_web/index.json and central/spots_web/img/<id>.jpg; deploy/push_backtest.py spots copies them to
the server (the page: review/spots.html, deployed with deploy/push_server.py; the owner's marks are kept on the
server in review/spot_feedback.json).

    python deploy/export_spots.py [--day 2026-10-13] [--since 00:00] [--until 23:59:59] [--source desk1=<folder>] ...
Each --source is another PC's copy (its captures/store_space/ and logs/ under <folder>, file times kept); this PC's own
are always in, as "desk2" (ids unprefixed, as the owner's marks of 2026-10-13 night are keyed), another's ids prefixed
by its name (owner, 2026-10-13: "get all the snips and have them all for my review").
"""
import argparse
import glob
import json
import os
import re
import shutil
from datetime import datetime

import cv2

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SNIPS = os.path.join(ROOT, "captures", "store_space")
OUT = os.path.join(ROOT, "central", "spots_web")
JPEG_QUALITY = 72
NAME = re.compile(r"(\d{6})_ch(\d+)_fm(\d+)\.png$")
TRY_NAME = re.compile(r"^\d{4}_(\d{6})_ch(\d+)_fm(\d+)_(.+)\.png$")


def _plus(hhmmss, seconds):
    h, m, sec = map(int, hhmmss.split(":"))
    t = min(h * 3600 + m * 60 + sec + seconds, 86399)
    return f"{t // 3600:02d}:{t % 3600 // 60:02d}:{t % 60:02d}"


def log_looks(day, since="00:00:00", root=ROOT):
    """Every room look in the day's crawl logs, in order: {channel, room, space (the 'space in room' line), lines (what
    followed it: the spots tried and their answers), search (which store search: its '=== opening the store' line)}."""
    looks = []
    for path in sorted(glob.glob(os.path.join(root, "logs", f"crawl_{day}_*.log"))):
        text = open(path, encoding="utf-8", errors="replace").read()
        fin = re.search(r"^FINISHED \S+ (\d\d:\d\d:\d\d)", text, re.M)
        if fin and fin.group(1) < since[:8]:
            continue   # (a run that ended before `since`: its looks aren't among the snips exported)
        cur, search, look = None, None, None
        for line in text.splitlines():
            m = re.match(r"Ch (\d+) room (\d+)", line)
            if m:
                cur, look = (int(m[1]), int(m[2])), None
                continue
            if line.startswith("=== opening the store"):
                search, look = f"{os.path.basename(path)}: {line[4:]}", None
                continue
            if line.startswith(("===", "Room ", "Channel ")):
                look = None
                continue
            s = line.strip()
            if s.startswith("space in room") and cur:
                look = {"channel": cur[0], "room": cur[1], "space": s, "lines": [], "search": search}
                looks.append(look)
            elif s.startswith("space: our name tag") and cur:
                looks.append({"channel": cur[0], "room": cur[1], "space": s, "lines": [], "search": search})
            elif look is not None and s.startswith(("spot ", "rule now", "a shop", "no store permit", "can't see")):
                look["lines"].append(s)
    return looks


def snips(day, since, until, root=ROOT):
    """The day's snips (by file time), oldest first: [(path, time 'HH:MM:SS', channel, room)]."""
    out = []
    for path in glob.glob(os.path.join(root, "captures", "store_space", "*.png")):
        m = NAME.search(os.path.basename(path))
        t = datetime.fromtimestamp(os.path.getmtime(path))
        if not m or t.strftime("%Y-%m-%d") != day or not since <= t.strftime("%H:%M:%S") <= until:
            continue
        out.append((t, path, f"{m[1][:2]}:{m[1][2:4]}:{m[1][4:]}", int(m[2]), int(m[3])))
    return [x[1:] for x in sorted(out)]


FLOOR_OF_Y = {455: "rock", 548: "bottom floor", 207: "middle floor", 5: "top floor", 490: "ground floor",
              247: "second floor", 35: "third floor", 430: "first step", 305: "second step"}
SPOT = re.compile(r"spot (\d+) \(sign x (\d+), y (\d+)[^)]*\): (.*)")


def _side(dx, dy):
    """'40 px to the left, 30 px higher' for a store's sign (dx, dy) from where ours would be."""
    out = f"{abs(dx)} px to the {'left' if dx < 0 else 'right'}" if abs(dx) > 3 else "right where we stood"
    if abs(dy) > 15:
        out += f", {abs(dy)} px {'higher' if dy < 0 else 'lower'}"
    return out


def _pairs(text):
    return [(int(a), int(b)) for a, b in re.findall(r"\[?\(?\[?(-?\d+), (-?\d+)\]?\)?", text)]


def explain(lines, shots):
    """In plain words, from a walk-over's log lines: what it did at each spot and why no store opened there (owner,
    2026-10-13: "for each of the walked over can you give an explanation from the logs what it did and why it didn't
    open shop")."""
    out, stepped = [], {}
    for l in lines:
        if l.startswith("(a screenshot on a spot"):
            what = re.search(r"spot, (.+?):", l)
            out.append("It went back to the spot its store had last opened at (from before), and the game "
                       + ("refused it: someone else must be there now." if what and "refused" in what[1]
                          else f"answered '{what[1] if what else '?'}'."))
            continue
        m = SPOT.match(l)
        if not m:
            continue
        k, x, y, rest = int(m[1]), int(m[2]), int(m[3]), m[4]
        floor = FLOOR_OF_Y.get(y, f"floor at y {y}")
        where = f"Spot {k} ({floor}, x {x}): "
        near = rest.split("around us:")[-1] if "around us:" in rest else ""
        shops = _pairs(near.split("players")[0]) if near else []
        players = _pairs(near.split("players")[1]) if "players" in near else []
        players = [p for p in players if not (abs(p[0]) <= 3 and -50 <= p[1] <= -45)]   # (our own name tag)
        nearest = (f" Nearest store: {_side(*min(shops, key=lambda d: abs(d[0]) + abs(d[1])))}." if shops else
                   " No store or player was seen near it." if not players else "")
        if players and "refused" in rest:
            pl = min(players, key=lambda d: abs(d[0]))
            nearest += f" A player stood {abs(pl[0])} px away."
        if "stepped" in rest:
            g = re.search(r"a shop (\d+) px aside: stepped (\d+) px away", rest)
            stepped[k] = f"a store was {g[1]} px aside, so it stepped {g[2]} px further away; " if g else ""
            continue
        pre = stepped.pop(k, "")
        if "named and Enter: the game took it" in rest or rest.startswith("taken"):
            out.append(where + pre + ("the game took it: a space test, so the store was closed again at once."
                                      if "space test" in rest else "the game took it: OUR STORE OPENED HERE."))
        elif "the name box came" in rest:
            out.append(where + pre + "the game was taking it (the name box came): a space test, cancelled there.")
        elif rest.startswith("refused after naming"):
            out.append(where + pre + "the game accepted the permit but refused once the store was named." + nearest)
        elif rest.startswith("refused"):
            out.append(where + pre + "the game said a store can't be opened here." + nearest
                       + (" Why isn't in the log: nothing it measured was in the way (the same place opened in another"
                          " room today)." if y == 5 and x >= 940 else ""))
        elif rest.startswith("nothing"):
            out.append(where + pre + "using the permit did nothing (no name box, no refusal)."
                       + (" This is the far right end of the middle floor, past its down portal: the permit did nothing"
                          " there all 5 times today, so it's likely not a place a store can stand." if y == 207 and x >= 1150
                          else nearest))
        elif "within the rule from here" in rest:
            ds = _pairs(rest.split("from here")[1])
            d = min(ds, key=lambda v: abs(v[0]) + abs(v[1])) if ds else (0, 0)
            why = (" Its sign sits above the top of the entrance view, so the room looked free from the entrance (a store"
                   " out of sight, likely a balloon one)." if y in (5, 35) else
                   " It wasn't seen from the entrance (hidden behind something there, or it opened meanwhile).")
            out.append(where + pre + f"once there, a store stood {_side(*d)}, closer than the 130 px rule: not tried."
                       + why)
        elif "couldn't walk there" in rest:
            out.append(where + pre + "it couldn't walk there: the spot is past the end of that floor (it walked off it).")
        elif "balloon" in rest or "player stands near" in rest:
            out.append(where + pre + "a player stood near on the top floor, so a balloon store is likely there: not tried.")
        else:
            out.append(where + pre + rest)
    for k, txt in stepped.items():
        out.append(f"Spot {k}: {txt.rstrip('; ')}.")
    if not out and shots:
        out = [f"A screenshot on the spot: {s['what']}." for s in shots]
    return " ".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", default=datetime.now().strftime("%Y-%m-%d"))
    ap.add_argument("--since", default="00:00:00")
    ap.add_argument("--until", default="23:59:59")
    ap.add_argument("--source", action="append", default=[], help="another PC: name=folder")
    a = ap.parse_args()
    sources = [("desk2", ROOT)] + [tuple(x.split("=", 1)) for x in a.source]
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(os.path.join(OUT, "img"))
    entries, all_looks, unmatched = [], [], 0
    for machine, root in sources:
        looks, shots = log_looks(a.day, a.since, root), snips(a.day, a.since, a.until, root)
        all_looks += [dict(x, machine=machine) for x in looks]
        k = 0
        for path, hhmmss, ch, room in shots:
            # (the log's looks are in the snips' order: the next one of this channel and room, a few ahead at most;
            # a look whose name tag wasn't seen saved no snip)
            info = None
            for j in range(k, min(k + 6, len(looks))):
                if (looks[j]["channel"], looks[j]["room"]) == (ch, room) and looks[j]["space"].startswith("space in room"):
                    info, k = looks[j], j + 1
                    break
            unmatched += info is None
            sid = ("" if machine == "desk2" else machine + "_") + f"{a.day}_{os.path.basename(path)[:-4]}"
            im = cv2.imread(path)
            if im is None:
                continue
            cv2.imwrite(os.path.join(OUT, "img", sid + ".jpg"), im, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
            entries.append({"id": sid, "machine": machine, "time": hhmmss, "channel": ch, "room": room,
                            "space": info["space"] if info else None, "lines": info["lines"] if info else [],
                            "search": (f"{machine}: " + info["search"]) if info and info["search"] else machine})
        # The screenshots taken standing on a spot it walked to (store.save_try / the not-tried ones: captures/
        # store_tries/<MMDD>_<HHMMSS>_ch<c>_fm<r>_<what>.png), each with the look it came from: same channel and room,
        # taken within 3 min after it (owner, 2026-10-13: "the times it found a possible spot and walked over and the
        # screenshots for that as well")
        mine = [e for e in entries if e["machine"] == machine]
        n_try = 0
        for path in sorted(glob.glob(os.path.join(root, "captures", "store_tries", f"{a.day[5:7]}{a.day[8:]}_*.png"))):
            m = TRY_NAME.search(os.path.basename(path))
            if not m:
                continue
            t, c, r, what = f"{m[1][:2]}:{m[1][2:4]}:{m[1][4:]}", int(m[2]), int(m[3]), m[4].replace("_", " ")
            if not a.since <= t <= a.until:
                continue
            look = max((e for e in mine if (e["channel"], e["room"]) == (c, r) and e["time"] <= t <= _plus(e["time"], 180)),
                       key=lambda e: e["time"], default=None)
            tid = ("" if machine == "desk2" else machine + "_") + f"{a.day}_{m[1]}_ch{c}_fm{r}"
            im = cv2.imread(path)
            if im is None:
                continue
            cv2.imwrite(os.path.join(OUT, "img", tid + ".jpg"), im, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
            shot = {"id": tid, "time": t, "what": what}
            if look is not None:
                look.setdefault("try_shots", []).append(shot)
            else:
                entries.append({"id": tid, "machine": machine, "time": t, "channel": c, "room": r, "space": None,
                                "lines": [f"(a screenshot on a spot, {what}: no entrance look matched)"],
                                "search": machine, "try_shots": [shot]})
            n_try += 1
        print(f"  {machine}: {len(shots)} snips, {len(looks)} looks in its logs, {n_try} screenshots on spots")
    entries.sort(key=lambda e: (e["time"], e["machine"]))
    for e in entries:
        if e["lines"] or e.get("try_shots"):
            e["why"] = explain(e["lines"], e.get("try_shots", []))
    looks = all_looks
    skipped = [{"channel": x["channel"], "room": x["room"], "why": x["space"], "search": f"{x['machine']}: {x['search']}"}
               for x in looks if not x["space"].startswith("space in room")]
    with open(os.path.join(OUT, "index.json"), "w", encoding="utf-8") as f:
        json.dump({"day": a.day, "made": datetime.now().astimezone().isoformat(timespec="seconds"),
                   "looks": entries, "not_looked": skipped,
                   "legend": {"red": "a store seen (its sign)", "green": "a free spot the search found",
                              "magenta": "a player's name tag"}}, f, ensure_ascii=False, indent=0)
    print(f"{len(entries)} snips of {a.day} ({unmatched} without a log line), {len(skipped)} looks with no snip -> {OUT}")


if __name__ == "__main__":
    main()
