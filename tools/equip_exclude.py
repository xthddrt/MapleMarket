"""Equipment too little traded to buy (owner, 2026-12-02: "for the filter lets build this at 2M and just one time remove
all the currently filtered equipments out of the tradable list. but not a recurring updated one. i'll manually update it
when i want"): every regular (not NX) equipment item whose market sales over the last DAYS days, all its variants
together, came to under CUTOFF mesos (our own stores' sales left out: trade_items.OUR_SELLERS), written to
equip_excluded.json. equip_feed.decide never buys those (a buy to sell to an NPC still can: buyer.npc_offer). Run by
hand only, when the owner wants the list made again; commit the file it writes.

    .venv/bin/python tools/equip_exclude.py                    the server's whole sales list, now
    .venv/bin/python tools/equip_exclude.py --sales sales.json an /api/sales download already on disk
    options: --cutoff 2000000 --days 14 --out equip_excluded.json

The sales list is ~70 MB gzipped (~550 MB as JSON): downloaded to a temp file and read row by row (~0.5 GB of memory).
The item list is the game's (game_items in this PC's market.db): category Equip, not cash, not untradeable; an item
with no sale in the window counts 0 mesos and is excluded too.
"""
import argparse
import gzip
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
import urllib.request
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import trade_items  # noqa: E402

CUTOFF = 2_000_000
DAYS = 14
OUT = os.path.join(ROOT, "equip_excluded.json")


def download_sales(path):
    """The server's /api/sales (every sale; gzipped on the wire) saved to `path`."""
    import sync_client
    cfg = sync_client.load_config()
    req = urllib.request.Request(cfg["server"].rstrip("/") + "/api/sales",
                                 headers={"Authorization": f"Bearer {cfg['token']}", "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=600) as r, open(path, "wb") as f:
        src = gzip.GzipFile(fileobj=r) if r.headers.get("Content-Encoding") == "gzip" else r
        shutil.copyfileobj(src, f, 1 << 20)


def sales_rows(path, want):
    """The rows of an /api/sales file ({"cols": [...], "rows": [[...], ...]}) one at a time, as dicts of the `want`
    columns, without holding the whole list in memory."""
    dec = json.JSONDecoder()
    with open(path, "r", encoding="utf-8") as f:
        buf = f.read(1 << 20)
        i = buf.index('"cols":') + 7
        while buf[i] in " \r\n\t":
            i += 1
        cols, end = dec.raw_decode(buf, i)
        ix = {c: k for k, c in enumerate(cols)}
        buf = buf[buf.index("[", buf.index('"rows":', end) + 7) + 1:]
        while True:
            k = 0
            while True:
                while k < len(buf) and buf[k] in " \r\n\t,":
                    k += 1
                if k < len(buf) and buf[k] == "]":
                    return
                try:
                    row, k = dec.raw_decode(buf, k)
                except json.JSONDecodeError:
                    break   # (a row cut at the chunk's end: read on)
                yield {c: row[ix[c]] for c in want}
            more = f.read(1 << 22)
            if not more:
                return
            buf = buf[k:] + more


def equipment(db):
    """{item_id: name} of the game's regular equipment: category Equip, not cash, not untradeable, not a hair or skin
    style (trade_items.NOT_ITEMS: in the game's Equip table, never items)."""
    return {int(i): n for i, n, sub in db.execute(
        "SELECT item_id, name, sub_category FROM game_items WHERE category = 'Equip' AND COALESCE(is_cash, 0) = 0 "
        "AND COALESCE(untradeable, 0) = 0 AND item_id >= 1000000") if sub not in trade_items.NOT_ITEMS}


def volumes(rows, items, since, until):
    """{item_id: [mesos, sales]} of the market's sales of `items` seen in [since, until) (epoch s), our stores' left out."""
    ours = {s.lower() for s in trade_items.OUR_SELLERS}
    out = {i: [0, 0] for i in items}
    for r in rows:
        iid = r["item_id"]
        if iid not in out or not r["seen_at"] or (r["seller"] or "").lower() in ours:
            continue
        t = datetime.fromisoformat(r["seen_at"].replace("Z", "+00:00")).timestamp()
        if since <= t < until:
            out[iid][0] += r["mesos"] or 0
            out[iid][1] += 1
    return out


def build(rows, items, cutoff=CUTOFF, days=DAYS, now=None):
    """The file's content: the items under `cutoff` mesos in the `days` before `now`."""
    now = time.time() if now is None else now
    vol = volumes(rows, items, now - days * 86400, now)
    excluded = {str(i): [items[i], m, n] for i, (m, n) in sorted(vol.items()) if m < cutoff}
    return {"made": datetime.fromtimestamp(now).astimezone().isoformat(timespec="seconds"), "cutoff_mesos": cutoff,
            "days": days, "rule": "regular equipment (not NX) whose market sales, all variants together and our own "
                                  "stores' left out, came to under cutoff_mesos in the days before 'made': never "
                                  "bought by the equipment rule (equip_feed.decide); [name, mesos, sales] each",
            "kept": len(items) - len(excluded), "excluded": excluded}


def write(out, path):
    """The file, one excluded item a line (sorted by id), the rest as plain JSON: easy to read and to edit by hand."""
    head = {k: v for k, v in out.items() if k != "excluded"}
    lines = [f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in out["excluded"].items()]
    text = json.dumps(head, indent=1, ensure_ascii=False)[:-2] + ',\n "excluded": {\n' + ",\n".join(lines) + "\n }\n}\n"
    json.loads(text)   # (written only as valid JSON)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--sales", help="an /api/sales file already downloaded (default: download it now)")
    ap.add_argument("--cutoff", type=int, default=CUTOFF)
    ap.add_argument("--days", type=float, default=DAYS)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--db", default=os.path.join(ROOT, "market.db"), help="for the game's item list (game_items)")
    args = ap.parse_args(argv)
    items = equipment(sqlite3.connect(f"file:{args.db}?mode=ro", uri=True))
    path, tmp = args.sales, None
    if not path:
        fd, tmp = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        print("downloading the sales list ...", flush=True)
        download_sales(tmp)
        path = tmp
    try:
        rows = sales_rows(path, ("item_id", "mesos", "seller", "seen_at"))
        out = build(rows, items, args.cutoff, args.days)
    finally:
        if tmp:
            os.remove(tmp)
    write(out, args.out)
    print(f"{len(items)} equipment items: {len(out['excluded'])} under {args.cutoff:,} mesos in {args.days:g} days "
          f"(excluded), {out['kept']} kept -> {args.out}")


if __name__ == "__main__":
    main()
