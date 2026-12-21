"""Sales and offers of the last 7 days at 500k+ under the fair that our buy rules would NOT have bought even if we'd had
the chance (owner, 2026-12-20: "all sale and trades that has occurred that their fair at time - price is >=500k for all
items and equipment variants ... the list of sales or quotes that we would NOT have traded even if we had a chance to trade
it. Not things we did buy or didn't see but would buy").

Candidates from the tape: every sale and every offer (a shop session's first read; one listing seen again at the same
price by the same seller counted once) with fair - price each >= GAP_MIN, the fair as build.py replays it (the live rule,
every 15 min). Then each is judged by the server's own buy line (buy_level.db, level_store: today's rules at every moment,
the same line the Fair and Variants tabs draw): the point at or before it. Pay under the price (or 0), or no line at all
(an item that could never be bought), is a "would not"; the gap is then taken on the line's own fair where it has one.

    .venv/bin/python research/deals_7d/would_not.py <out folder> [--days 7]
Writes <out>/would_not.json. Reads the server read-only (one ssh).
"""
import argparse
import json
import os
import shlex
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import build as Bd  # noqa: E402
from build import F, T, ROOT  # noqa: E402,F401

GAP_MIN = 500_000
PRE = 0.8          # replayed gap this share of GAP_MIN or more: asked of the server (its fair can differ a little)
SSH = ["ssh", "-i", os.path.expanduser("~/.ssh/maple-lightsail.pem"), "-o", "BatchMode=yes", "ubuntu@maplestory-market.com"]
REMOTE = r'''
import json, sqlite3, sys, bisect
sys.path.insert(0, "/srv/market/app")
import level_store
want = json.load(sys.stdin)
s = sqlite3.connect("file:/srv/market/data/buy_level.db?mode=ro", uri=True, timeout=30)
out = {}
for key, ts in want.items():
    pts = level_store.points(s, key)
    if not pts:
        out[key] = None
        continue
    tt = [p[0] for p in pts]
    out[key] = [pts[i - 1] if i else None for i in (bisect.bisect_right(tt, t) for t in ts)]
json.dump(out, sys.stdout)
'''


def ms(jd):
    return int(round((jd - 2440587.5) * 86_400_000))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--days", type=float, default=7.0)
    a = ap.parse_args()
    t0 = time.time()
    import equip_feed as EF
    import trade_items
    s, q = T.sales(), T.quotes()
    with T.meta() as db:
        info = {i: (F.kind(i, c, x), n) for i, c, x, n in db.execute("SELECT item_id, category, is_cash, name FROM game_items")}
    eq_groups = set(s["group"][s["equip"]].tolist()) | set(q["group"][q["equip"]].tolist())
    prem_of = lambda g: F.PREMIUM["equipment"] if g in eq_groups else F.PREMIUM[info.get(g, ("NX",))[0]]  # noqa: E731
    end = max(s["t"].max(), q["t"].max())
    lo = end - a.days
    ok_s, ok_q = s["group"] != 0, q["group"] != 0
    want_s, want_q = (s["t"] >= lo) & ok_s, (q["t"] >= lo) & ok_q
    sel_s, sel_q = np.flatnonzero(ok_s), np.flatnonzero(ok_q)
    fs, fq, _, _, ns_s, ns_q = Bd.fairs(s["group"][sel_s], s["t"][sel_s], s["lp"][sel_s], q["group"][sel_q], q["t"][sel_q],
                                        q["lp"][sel_q], prem_of, want_s[sel_s], want_q[sel_q])
    print(f"fairs replayed in {time.time() - t0:.0f} s", flush=True)

    # candidates: (side, tape row, fair, sales before)
    cand, quote_only = [], 0
    for side, d, sel, want, f, ns in (("sale", s, sel_s, want_s, fs, ns_s), ("offer", q, sel_q, want_q, fq, ns_q)):
        k = np.flatnonzero(want[sel] & ~np.isnan(f))
        gap = 10 ** f[k] - 10 ** d["lp"][sel[k]]
        for kk in k[gap >= PRE * GAP_MIN].tolist():
            if ns[kk] < 1:
                quote_only += 1   # (no sale of it yet: its fair is the quotes' alone, placeholders and all)
                continue
            cand.append((side, int(sel[kk]), 10 ** f[kk], int(ns[kk])))
    print(f"{len(cand):,} candidates ({quote_only:,} more with no sale before: left out)", flush=True)

    # where and who, and the equipment copy key from the row's stats
    Ls = T.load("listings", ("id", "scan_id", "bundle_size", "quantity"))
    Ss = T.load("sales", ("id", "seller", "channel", "room", "bundle_size"))
    sc = T.load("scans", ("id", "seller", "channel", "room"))
    sell_s, sell_c = T.values("sales", "seller"), T.values("scans", "seller")
    lid, sid, cid = (np.asarray(x["id"], np.int64) for x in (Ls, Ss, sc))
    rows = []
    for side, r, fair, nsb in cand:
        d = s if side == "sale" else q
        it, each = int(d["item"][r]), float(10 ** d["lp"][r])
        tab, ids = ("sales", sid) if side == "sale" else ("listings", lid)
        pos = int(np.searchsorted(ids, d["id"][r]))
        ck = EF.copy_key(T.texts(tab, "stats", [pos])[0] or "{}") if d["equip"][r] else None
        if side == "sale":
            seller, ch, rm, units = sell_s[Ss["seller"][pos]] if Ss["seller"][pos] >= 0 else None, int(Ss["channel"][pos]), int(Ss["room"][pos]), 1
        else:
            ci = int(np.searchsorted(cid, Ls["scan_id"][pos]))
            seller = sell_c[sc["seller"][ci]] if sc["seller"][ci] >= 0 else None
            ch, rm, units = int(sc["channel"][ci]), int(sc["room"][ci]), max(1, int(Ls["quantity"][pos]))
        rows.append({"side": side, "id": int(d["id"][r]), "item_id": it, "name": info.get(it, (None, str(it)))[1],
                     "kind": "equipment" if d["equip"][r] else info.get(it, ("?",))[0], "ck": ck,
                     "key": f"{it}|{ck}" if ck else str(it), "t": float(d["t"][r]), "each": round(each), "units": units,
                     "fair_replay": round(fair), "sales_before": nsb, "seller": seller, "channel": ch, "room": rm,
                     "traded": not trade_items.not_traded(it)})
    seen, uniq = set(), []
    for r in sorted(rows, key=lambda r: r["t"]):   # (an offer read again: once)
        k = (r["side"], r["seller"], r["key"], r["each"]) if r["side"] == "offer" else (r["side"], r["id"])
        if k not in seen:
            seen.add(k)
            uniq.append(r)

    # the server's line at each
    want = {}
    for r in uniq:
        want.setdefault(r["key"], []).append(ms(r["t"]))
    got = json.loads(subprocess.run(SSH + ["cd /srv/market/app && sudo -n -u market python3 -c " + shlex.quote(REMOTE)], input=json.dumps(want), capture_output=True, text=True,
                                    check=True, timeout=1800).stdout)
    idx = {k: 0 for k in want}
    out = []
    for r in uniq:
        line = got.get(r["key"])
        pt = line[idx[r["key"]]] if line else None
        idx[r["key"]] += 1
        fair = (pt[5] if pt and len(pt) > 5 and pt[5] else r["fair_replay"])
        r.update(fair=round(fair), gap=round(fair - r["each"]), pay=round(pt[1]) if pt else 0,
                 why=(pt[2] if pt else ("no line: never bought" if r["traded"] else "never: not traded")))
        if r["gap"] >= GAP_MIN and r["pay"] < r["each"]:
            out.append(r)
    json.dump({"end_jd": float(end), "days": a.days, "rows": out, "candidates": len(uniq), "quote_only": quote_only},
              open(os.path.join(a.out, "would_not.json"), "w"))
    print(f"{len(uniq):,} unique candidates; {len(out):,} at {GAP_MIN:,}+ under fair we'd not buy ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
