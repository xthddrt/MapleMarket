"""Compare packet_shop's readings of a client-server recording with what the scraper saved for the same shops.

    .venv/bin/python tools/check_packet_shops.py ~/client-server/captures/proxy-<time>.jsonl

Each shop opened in the recording is matched to the scan saved for it (the seller's name in the server's header, the
scan started within 6 s of the server's message), and its slots are compared field by field. Read-only.
"""
import collections
import json
import os
import sqlite3
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import packet_shop as ps  # noqa: E402
import shop_reader as sr  # noqa: E402


def opens(path):
    """Every shop opened (time_ns, header body, list body), read as packet_shop's Feed reads them: by the numbers of
    the build each connection names, or of the recording's time (packet_numbers.py)."""
    feed, out = ps.Feed("/nonexistent"), []
    for line in ps.open_recording(path):
        if not any(k in line for k in ps.LINE_KEYS):
            continue
        last = feed.opens[-1] if feed.opens else None
        try:
            feed._take(json.loads(line), path)
        except ps.BAD_LINE:
            continue
        if feed.opens and feed.opens[-1] is not last:
            out.append(feed.opens[-1])
    return out


def main(path):
    db = sqlite3.connect(f"file:{sr.DB_PATH}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    c, diffs, unknown = collections.Counter(), [], collections.Counter()
    for t_ns, head, body in opens(path):
        c["shops opened"] += 1
        try:
            header, slots = ps.parse_header(head), ps.parse_items(body)
            items = [ps.listing(s, k) for k, s in enumerate(slots)]
        except ps.Unknown as e:
            unknown[str(e)] += 1
            continue
        c["shops understood"] += 1
        t = datetime.fromtimestamp(t_ns / 1e9).astimezone()
        scan = db.execute("SELECT * FROM scans WHERE seller = ? AND abs(julianday(started_at) - julianday(?)) * 86400 < 6 "
                          "ORDER BY id DESC LIMIT 1", (header["seller"], t.isoformat())).fetchone()
        if scan is None:
            continue
        c["matched to a scan"] += 1
        if scan["title_checked"]:
            c["titles read exactly: same"] += scan["shop_title"] == header["title"]
            c["titles read exactly"] += 1
        rows = db.execute("SELECT * FROM listings WHERE scan_id = ? ORDER BY position", (scan["id"],)).fetchall()
        if len(rows) != len(items):
            c["shops with another slot count"] += 1
            continue
        for it, r in zip(items, rows):
            c["slots"] += 1
            for key in ("item_id", "price", "quantity", "bundle_size"):
                same = it[key] == r[key]
                c[f"same {key}"] += same
                if not same and len(diffs) < 30:
                    diffs.append(f"{header['seller']} slot {r['position'] + 1}: {key} server {it[key]!r} "
                                 f"({it['item_name']}), scraper {r[key]!r} ({r['item_name']})")
            c["same sold"] += it["sold"] == bool(r["sold"])
            if r["stats"] and r["stats_checked"] and it["stats"]:
                read = json.loads(r["stats"])
                c["stats hovered"] += 1
                c["stats hovered: same values"] += all(read.get(k, {}).get("value") == v["value"]
                                                      for k, v in it["stats"].items() if isinstance(v, dict))
    for k, v in c.items():
        print(f"{v:>7}  {k}")
    for k, v in unknown.items():
        print(f"{v:>7}  not understood: {k}")
    for d in diffs:
        print("  " + d)


if __name__ == "__main__":
    main(os.path.expanduser(sys.argv[1]))
