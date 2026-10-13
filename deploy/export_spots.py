"""The Store spots tab's data: every room look of the store search (store.look_for_space saves each to
captures/store_space/<HHMMSS>_ch<channel>_fm<room>.png, marked: red = the stores seen, green = the free spots it
found, magenta = players) from one day, each with what the crawl log said about it, for the owner to mark where a
store could have opened (owner, 2026-10-13: the search found no space anywhere in an hour; "i will review all the room
snips you have from tonight and tell you if i think a shop might been able to open there").

Writes central/spots_web/index.json and central/spots_web/img/<id>.jpg; deploy/push_backtest.py spots copies them to
the server (the page: review/spots.html, deployed with deploy/push_server.py; the owner's marks are kept on the
server in review/spot_feedback.json).

    python deploy/export_spots.py [--day 2026-10-13] [--since 00:00] [--until 23:59:59]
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


def log_looks(day, since="00:00:00"):
    """Every room look in the day's crawl logs, in order: {channel, room, space (the 'space in room' line), lines (what
    followed it: the spots tried and their answers), search (which store search: its '=== opening the store' line)}."""
    looks = []
    for path in sorted(glob.glob(os.path.join(ROOT, "logs", f"crawl_{day}_*.log"))):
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


def snips(day, since, until):
    """The day's snips (by file time), oldest first: [(path, time 'HH:MM:SS', channel, room)]."""
    out = []
    for path in glob.glob(os.path.join(SNIPS, "*.png")):
        m = NAME.search(os.path.basename(path))
        t = datetime.fromtimestamp(os.path.getmtime(path))
        if not m or t.strftime("%Y-%m-%d") != day or not since <= t.strftime("%H:%M:%S") <= until:
            continue
        out.append((t, path, f"{m[1][:2]}:{m[1][2:4]}:{m[1][4:]}", int(m[2]), int(m[3])))
    return [x[1:] for x in sorted(out)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", default=datetime.now().strftime("%Y-%m-%d"))
    ap.add_argument("--since", default="00:00:00")
    ap.add_argument("--until", default="23:59:59")
    a = ap.parse_args()
    looks, shots = log_looks(a.day, a.since), snips(a.day, a.since, a.until)
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(os.path.join(OUT, "img"))
    entries, k, unmatched = [], 0, 0
    for path, hhmmss, ch, room in shots:
        # (the log's looks are in the snips' order: the next one of this channel and room, a few ahead at most; a
        # look whose name tag wasn't seen saved no snip)
        info = None
        for j in range(k, min(k + 6, len(looks))):
            if (looks[j]["channel"], looks[j]["room"]) == (ch, room) and looks[j]["space"].startswith("space in room"):
                info, k = looks[j], j + 1
                break
        unmatched += info is None
        sid = f"{a.day}_{os.path.basename(path)[:-4]}"
        im = cv2.imread(path)
        if im is None:
            continue
        cv2.imwrite(os.path.join(OUT, "img", sid + ".jpg"), im, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
        entries.append({"id": sid, "time": hhmmss, "channel": ch, "room": room,
                        "space": info["space"] if info else None, "lines": info["lines"] if info else [],
                        "search": info["search"] if info else None})
    skipped = [{"channel": x["channel"], "room": x["room"], "why": x["space"], "search": x["search"]}
               for x in looks if not x["space"].startswith("space in room")]
    with open(os.path.join(OUT, "index.json"), "w", encoding="utf-8") as f:
        json.dump({"day": a.day, "made": datetime.now().astimezone().isoformat(timespec="seconds"),
                   "looks": entries, "not_looked": skipped,
                   "legend": {"red": "a store seen (its sign)", "green": "a free spot the search found",
                              "magenta": "a player's name tag"}}, f, ensure_ascii=False, indent=0)
    print(f"{len(entries)} snips of {a.day} ({unmatched} without a log line), {len(skipped)} looks with no snip -> {OUT}")


if __name__ == "__main__":
    main()
