"""Channel x room tables (owner, 2026-11-16: "the channel, room premium discount table for all 40 channels and 20 rooms
... and another table which is fullness"), since the game's 40-channel / 20-room update (SINCE).

Premium / discount: for each offer (central/fair_web/item/*.json "quotes", one row per offer), its price each against
the item's causal fair price when it was first seen (the "fair" series: the last point at or before then); per cell the
median of log10(price / fair), shown as a percentage (+ premium, - discount). The same from sales ("sales", which
carry the fair price then). Items without a fair price at that time are left out. Every item with a fair price counts
except equips (owner, 2026-11-16: "remove equip data. because equip fair price is still not stable"): use items and
scrolls, etc items, NX (Cash), setup. Each sale and offer counts at most 3x or 1/3 of fair (CLIP): mispriced ones.
Channel x room (owner, 2026-11-16: "a full row and a full column weighted ave by total meso volume and the grids is a
product of the two"): a channel's factor is the mesos paid over the fair value of the same sales, every sale in that
channel (price capped at 3x / 1/3 of fair, quantity counted), so it is the meso-volume-weighted average of price/fair; a
room's factor the same over every sale in that room; a cell is channel x room / the whole market's factor (the level
counted once). The same from offers (mesos asked). No cell's own sales enter its value except through its row and column.
Fullness: per room visit, the game server's shop count (crawls.server_shop_count; the shops found on screen when the
server's count is missing); per cell the mean over visits, and that against the cap (the most shops seen in one room).

Writes {rows, meta}: one row per channel x room; meta carries this script's own text and its inputs (the Room map
dashboard shows them beside the numbers).

    .venv/bin/python research/rooms/room_tables.py [--out research/rooms/room_tables.json]
"""
import argparse
import bisect
import glob
import json
import math
import os
import sqlite3
import statistics
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SINCE = "2026-11-10T16:41:25-06:00"   # (the first crawl on the 2026-11 layout: 40 channels, 20 rooms)
MIN_N = 5                             # a cell's median shown only from this many offers / sales
CLIP = math.log10(3)                  # each sale / offer capped at 3x or 1/3 of fair: a mispriced one (Bronze Ore sold
#   at 100,000 against a fair 65, ch 23 room 20) can't drag a thin cell (2 sales there made it +35% smoothed)
SKIP_CATEGORIES = {"Equip"}           # (items.json "category"; equips' fair price isn't stable yet)


def factors(vol):
    """{(ch, rm): price/fair as channel factor x room factor / market factor} from vol {(ch, rm): [mesos, fair value]}."""
    ch_f = {ch: [0.0, 0.0] for ch in range(1, 41)}
    rm_f = {rm: [0.0, 0.0] for rm in range(1, 21)}
    tot = [0.0, 0.0]
    for (ch, rm), (paid, fair) in vol.items():
        for acc in (ch_f[ch], rm_f[rm], tot):
            acc[0] += paid
            acc[1] += fair
    market = tot[0] / tot[1]
    ratio = lambda acc: acc[0] / acc[1] if acc[1] else market
    cells = {(ch, rm): ratio(ch_f[ch]) * ratio(rm_f[rm]) / market for ch in ch_f for rm in rm_f}
    return cells, {ch: ratio(v) for ch, v in ch_f.items()}, {rm: ratio(v) for rm, v in rm_f.items()}, market


def ms(iso):
    return int(datetime.fromisoformat(iso).timestamp() * 1000)


def premiums(fair_dir, since_ms, until_ms=math.inf):
    offers, sales, offer_vol, sale_vol = {}, {}, {}, {}
    items = 0
    category = {str(it["key"]): it.get("category") for it in json.load(open(os.path.join(fair_dir, "items.json")))["items"]}
    for f in glob.glob(os.path.join(fair_dir, "item", "*.json")):
        d = json.load(open(f))
        if category.get(str(d.get("key"))) in SKIP_CATEGORIES:
            continue
        fair = d.get("fair") or []
        ts = [p[0] for p in fair]
        items += 1
        for t0, _t1, pe, n, _b, ch, rm in d.get("quotes") or []:
            if t0 < since_ms or t0 >= until_ms or not pe:
                continue
            i = bisect.bisect_right(ts, t0) - 1
            if i < 0 or not fair[i][1]:
                continue
            offers.setdefault((ch, rm), []).append(max(-CLIP, min(CLIP, math.log10(pe / fair[i][1]))))
            add(offer_vol, (ch, rm), pe, fair[i][1], n)
        for row in d.get("sales") or []:
            t, pe, q, ch, rm, fv = row[0], row[3], row[4], row[6], row[7], row[8]
            if t < since_ms or t >= until_ms or not pe or not fv:
                continue
            sales.setdefault((ch, rm), []).append(max(-CLIP, min(CLIP, math.log10(pe / fv))))
            add(sale_vol, (ch, rm), pe, fv, q)
    return items, offers, sales, offer_vol, sale_vol


def add(vol, key, price, fair, qty):
    """Mesos paid (the price capped at 3x / 1/3 of fair) and fair value, times the quantity, into vol[key]."""
    acc = vol.setdefault(key, [0.0, 0.0])
    qty = max(int(qty or 1), 1)
    acc[0] += min(max(price, fair / 3), fair * 3) * qty
    acc[1] += fair * qty


def fullness(db_path, since):
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    rows = db.execute("SELECT channel, room, COALESCE(server_shop_count, shops_found) FROM crawls "
                      "WHERE started_at >= ? AND COALESCE(server_shop_count, shops_found) IS NOT NULL", (since,)).fetchall()
    last = db.execute("SELECT channel, room, COALESCE(server_shop_count, shops_found), MAX(started_at) FROM crawls "
                      "WHERE started_at >= ? AND COALESCE(server_shop_count, shops_found) IS NOT NULL "
                      "GROUP BY channel, room", (since,)).fetchall()
    per = {}
    for ch, rm, n in rows:
        per.setdefault((ch, rm), []).append(n)
    return per, {(ch, rm): (n, t) for ch, rm, n, t in last}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "research", "rooms", "room_tables.json"))
    a = ap.parse_args()
    items, offers, sales, offer_vol, sale_vol = premiums(os.path.join(ROOT, "central", "fair_web"), ms(SINCE))
    full, last = fullness(os.path.join(ROOT, "central", "central.db"), SINCE)
    pct = lambda logs: round((10 ** statistics.median(logs) - 1) * 100, 1) if len(logs) >= MIN_N else None
    cap = max(max(v) for v in full.values())
    sale_s, sale_ch, sale_rm, sale_mkt = factors(sale_vol)
    offer_s, offer_ch, offer_rm, offer_mkt = factors(offer_vol)
    rows = []
    for ch in range(1, 41):
        for rm in range(1, 21):
            o, s_, f = offers.get((ch, rm), []), sales.get((ch, rm), []), full.get((ch, rm), [])
            lst = last.get((ch, rm), (None, None))
            rows.append({"channel": ch, "room": rm, "sale_pct": pct(s_), "sales": len(s_), "offer_pct": pct(o),
                         "offers": len(o), "sale_smooth": round((sale_s[(ch, rm)] - 1) * 100, 1), "offer_smooth": round((offer_s[(ch, rm)] - 1) * 100, 1),
                         "sale_ch_f": round((sale_ch[ch] - 1) * 100, 2), "sale_rm_f": round((sale_rm[rm] - 1) * 100, 2), "shops_avg": round(sum(f) / len(f), 1) if f else None,
                         "full_pct": round(100 * sum(f) / len(f) / cap) if f else None, "shops_max": max(f) if f else None,
                         "visits": len(f), "shops_last": lst[0], "last_visit": lst[1]})
    allo = [v for vs in offers.values() for v in vs]
    alls = [v for vs in sales.values() for v in vs]
    fair_ms = json.load(open(os.path.join(ROOT, "central", "fair_web", "items.json")))["meta"].get("generated_ms")
    meta = [
        {"label": "room_tables.py", "value": open(os.path.abspath(__file__)).read(), "type": "code", "lang": "python"},
        {"label": "Input: prices", "value": f"central/fair_web (the Fair price tab's export, fair_v3; built "
                                            f"{datetime.fromtimestamp(fair_ms / 1000).isoformat(timespec='minutes')}): "
                                            f"{items} items (equips left out), {len(allo)} offers, {len(alls)} sales since {SINCE}"},
        {"label": "Input: room visits", "value": f"central/central.db crawls (the server's database, fetched by "
                                                 f"deploy/fetch_central.py): {sum(len(v) for v in full.values())} visits since {SINCE}"},
        {"label": "Channel x room", "value": f"cell = channel factor x room factor / market factor, each the mesos paid "
                                              f"over the fair value of its sales (capped 3x / 1/3 of fair); market: sales "
                                              f"{round((sale_mkt - 1) * 100, 2)}%, offers {round((offer_mkt - 1) * 100, 2)}%"},
        {"label": "Whole market", "value": f"median offer {round((10 ** statistics.median(allo) - 1) * 100, 1)}% over fair, "
                                           f"median sale {round((10 ** statistics.median(alls) - 1) * 100, 1)}%; cap {cap} shops"},
    ]
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    json.dump({"rows": rows, "meta": meta}, open(a.out, "w"))
    print(meta[1]["value"]); print(meta[2]["value"]); print(meta[3]["value"])


if __name__ == "__main__":
    main()
