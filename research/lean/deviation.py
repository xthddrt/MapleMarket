"""The Deviation tab (research/optimize/export_deviation.py: its rule, its file) from the lean refresh's own pieces: the
Fair tab's table and lines just made (fair.py's files), the items ever listed more than one to a slot and each item's
10th sale kept between runs, the last WINDOW_H hours' listings by the scans' time index. The same rows in the same file.
"""
import bisect
import json
import math
import os
import sys
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
for _p in (os.path.join(os.path.dirname(HERE), "optimize"), REPO):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import export_deviation as XD  # noqa: E402  (its constants and item kinds; stdlib only)
import fair  # noqa: E402

BR = XD.BR


def _stackable(db, st):
    """export_deviation.stackable, the items listed more than one to a slot kept and added to from the new listings."""
    last = db.execute("SELECT MAX(id) FROM listings").fetchone()[0] or 0
    seen = set(fair.meta(st, "d_stack", []))
    seen |= {i for (i,) in db.execute("SELECT DISTINCT item_id FROM listings WHERE id > ? AND quantity > 1 AND item_id IS NOT NULL",
                                      (fair.meta(st, "d_last_listing", 0),))}
    fair.set_meta(st, "d_stack", sorted(seen))
    fair.set_meta(st, "d_last_listing", last)
    return ({i for i, c, m in db.execute("SELECT item_id, category, max_stack FROM game_items")
             if c in ("Etc", "Use", "Setup") and str(m) not in ("1", "1.0")} | seen)


def _tenth_sale(db, st):
    """{item: when its MIN_SALES-th sale was seen (ms)} of the items that have that many: an offer is shown only when its
    item had MIN_SALES sales known before it. Kept, with the sale times of the items still under that many; only the sales
    added since the last run are read."""
    t10 = {int(k): v for k, v in fair.meta(st, "d_tenth", {}).items()}
    few = {int(k): v for k, v in fair.meta(st, "d_few", {}).items()}
    last = fair.meta(st, "d_last_sale", 0)
    for sid, iid, at in db.execute("SELECT id, item_id, seen_at FROM sales WHERE id > ? AND item_id IS NOT NULL AND seen_at IS NOT NULL",
                                   (last,)):
        last = max(last, sid)
        if iid not in t10:
            v = few.setdefault(iid, [])
            v.append(XD.iso_ms(at))
            if len(v) >= BR.MIN_SALES:
                t10[iid] = sorted(v)[BR.MIN_SALES - 1]
                del few[iid]
    for k, v in (("d_tenth", {str(k): v for k, v in t10.items()}), ("d_few", {str(k): v for k, v in few.items()}), ("d_last_sale", last)):
        fair.set_meta(st, k, v)
    return t10


def build(db, st, fair_out, hours=XD.WINDOW_H):
    XD.FAIR = fair_out   # (its items(): the Fair tab's table just made)
    buy = {int(i) for i in XD.trade_items.buy_ids(db)}
    stack = _stackable(db, st)
    XD.stackable = lambda _db: stack
    fi = XD.items(db, buy)
    untr = {r[0] for r in db.execute("SELECT item_id FROM nx_trade_reads GROUP BY item_id HAVING max(untradable) = 1")}
    mf = dict(BR.SAVED)
    last = db.execute("SELECT max(scanned_at) FROM scans").fetchone()[0]
    since = (datetime.fromisoformat(last) - timedelta(hours=hours)).isoformat()[:16]
    since_ms = XD.iso_ms(last) - int(hours * 3600 * 1000) - 60_000
    # (the scans by their time index; only the items shown: the rows export_deviation.py reads and then leaves out are not read)
    rows = db.execute(
        "SELECT s.id, s.scanned_at, s.machine, s.seller, l.item_id, l.item_name, l.price, l.bundle_size, l.quantity, l.expires_at "
        "FROM scans s CROSS JOIN listings l ON l.scan_id = s.id WHERE julianday(s.scanned_at) >= ? AND s.scanned_at >= ? AND "
        "l.item_id IN (SELECT value FROM json_each(?)) AND l.price > 0 AND l.sold = 0 ORDER BY s.scanned_at",
        ((since_ms + 210866760000000) / 86400000.0 - 1.0, since, json.dumps(sorted(fi))))
    perm = set(fair.meta(st, "perm", []))
    offers, out, timed = {}, [], []
    for scan, t, m, seller, iid, name, price, b, q, expires in rows:
        if seller in XD.OURS or iid not in fi or iid in untr:
            continue
        r = fi[iid]
        sig = r.get("sigma_log10")
        if not sig or float(sig) <= 0 or not r.get("fair"):
            continue
        each, units = (price, 1) if r["kind"] == "R" else (price / (b or 1), (q or 1) * (b or 1))
        o = offers.get((seller, iid, each))
        if o is None:
            offers[(seller, iid, each)] = [scan, t, m, name, expires, units]
        elif o[0] == scan:
            o[5] += units
    t10 = _tenth_sale(db, st)
    lines = {}
    seen = ([(iid, each, v, 0) for (seller, iid, each), v in offers.items()]
            + [(iid, each, v, 1) for iid, each, v in XD.sales_seen(db, last, hours, since, fi, untr)])   # (the sold rows)
    for iid, each, (_, t, m, name, expires, units), was_sold in seen:
        if not (iid in t10 and t10[iid] < XD.iso_ms(t)):
            continue
        r = fi[iid]
        sig = r["sigma_log10"]
        if expires and iid in perm:
            if not was_sold:
                timed.append([t[5:16].replace("T", " "), m, name, round(each), expires])
            continue
        kind, F = r["kind"], float(r["fair"])
        if iid not in lines:
            pts = fair.line_since(fair_out, iid, since_ms)
            L = [(int(a), float(f), math.log10(h / f)) for a, f, lo, h in pts if f and h and f > 0 and h > f]
            lines[iid] = (L, [p[0] for p in L])
        L, at = lines[iid]
        k = bisect.bisect_right(at, XD.iso_ms(t)) if L else 0
        if k:
            _, F, sig = L[k - 1]
        sell = BR.store_price(F, BR.LIST_AT)   # (what our store lists at: 2% under fair, rounded down)
        out.append([t[5:16].replace("T", " "), m, name, kind, round(each), round(F),
                    round(math.log10(each / F) / float(sig), 2), round(100 * (10 ** float(sig) - 1), 1), round(sell),
                    round(100 * (0.97 * sell - each) / each, 1), r.get("sales_24h") or 0, units,
                    round(BR.new_nx_share(r.get("new_seen"), XD.iso_ms(t)), 3), was_sold])
    out.sort(key=lambda x: x[6])
    meta = {"since": since, "until": last[:16], "hours": hours, "n": sum(1 for x in out if not x[-1]),
            "n_sold": sum(x[-1] for x in out),
            "generated": datetime.now().astimezone().isoformat(timespec="seconds"),
            "live_curve": ({"hi": BR.S_CEILING, **{k: {**dict(zip(("lo", "mid", "g"), BR.S_CURVE[s])), "top": getattr(BR, "S_TOP", {}).get(s, BR.S_CEILING)}
                                                                for k, s in (("S", True), ("N", False))}}
                           if getattr(BR, "USE_S_CURVE", False) else None),
            "live_min": XD.LIVE_MIN, "fee": mf["fee"]}
    return {"meta": meta, "cols": XD.COLS, "rows": out, "timed": timed}


def write(db, st, fair_out, out):
    st.execute("BEGIN")
    data = build(db, st, fair_out)
    st.execute("COMMIT")
    os.makedirs(out, exist_ok=True)
    tmp = os.path.join(out, "quotes.json.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(data, separators=(",", ":")))
    os.replace(tmp, os.path.join(out, "quotes.json"))
    return data["meta"]
