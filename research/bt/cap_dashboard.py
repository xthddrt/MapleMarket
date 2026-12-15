"""The new fair and the same fair with ask caps (2x, 3x), side by side, for a copy of the website's Fair and Variants tabs
(owner, 2026-12-15: "create a dashboard for me where it replicates the existing website but one it has just live fair
new and other it has 2x cap line. for both fair and variants tab").

Both lines are replayed on the market tape (tools/market_tape.py) with fair_formula's settings (OWNER_DECISIONS 215):
the sales median (newest 60, half every N/8 inside 2-10) and the quote median (newest 300, 3-50), N halving every day,
fair = S^w x (Q / premium)^(1 - w), w = Ns / (Ns + 0.05 Nq). Each cap line drops a quote over x times its group's sales
median as of its time (none before a sale: kept), out of the quote median and Nq (WORK's rule, 2026-12-14). Fair tab: the
non-equipment items (an equipment item's own row has no quotes: the cap can't move it); Variants tab: every equipment
copy group of the buyers' table, from its first sale. Each line is worked out at each sale, every 20 minutes (items) or
at each sale and offer (variants) over the last DAYS days, steps kept where either line moves.

    MM_TAPE=... .venv/bin/python research/bt/cap_dashboard.py <items.json> <equip_feed.json> <out folder> --cap 2 15 1.057,1.038,1.095,1.089 --cap 3 20 1.060,1.038,1.100,1.091
(items.json: the server's fair_web/items.json; equip_feed.json: its equip_deviation_web/equip_feed.json)
Writes <out>/fair.json, <out>/variants.json (the lists) and <out>/f/NN.json, <out>/v/NN.json (the charts, by chunk).
"""
import hashlib
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, ROOT]
import fair_formula as F  # noqa: E402
import fair_rows as R  # noqa: E402
import equip_feed as EF  # noqa: E402
import trade_items  # noqa: E402
import variants as V  # noqa: E402

T = R.T
DAYS, GRID = 14.0, 20 / 1440                # the window, the items' line every 20 min
EPS = 1e-6                                  # days: a query just after its event takes the event in
CHUNKS = {"f": 16, "v": 48}
MOVE = 5e-4                                 # a step kept when any line moves 0.05%
# the cap lines, each with its own premiums and quote say (owner, 2026-12-15: "did you recalibrate what the premium is ...
# you should recalibrate the premium"; "replot the dashboard with also the 3x cap"): its refit (half_life_grid.py --fit),
# set by --cap X C p_stackable,p_scroll,p_NX,p_equipment (once per cap, in rising X)
CAPS = []   # [(x, say, {kind: premium})]
# only what the owner trades (owner, 2026-12-15: "lets reduce this fair and variant list to what i care about. equipments
# are ones i trade that has a fair of 250k or more, items are things i trade with fairs 100k or more"): the website's fair
# now; items on trade_items.buy_ids, equipment not on equip_feed.excluded() (equipment items' own Fair-tab rows dropped:
# sales only, the caps can't move them; their copies are on the Variants tab)
ITEM_MIN, EQUIP_MIN = 100_000, 250_000
KINDS = ("stackable", "scroll", "NX", "equipment")


def ms(jd):
    return np.round((np.asarray(jd, np.float64) - 2440587.5) * 86_400_000).astype(np.int64)


def keep_n(n):
    return lambda cnt, H, N: np.minimum(cnt, n).astype(np.int64)


def asof(side, qg, qt, limits, n, t0, step=1_000_000):
    """(median, N) of a side (g, t, lp, N sorted by group and time) as of each query (rows strictly before), chunked."""
    g, t, lp, N = side
    med, nn = np.full(len(qg), np.nan, np.float32), np.zeros(len(qg), np.float32)
    for a in range(0, len(qg), step):
        m, x, _, _ = R.asof(g, t, lp, N, qg[a:a + step], qt[a:a + step], limits, t0, F.N_PER, keep_n(n))
        med[a:a + step], nn[a:a + step] = m, x
    return med, nn


def blend(S, Ns, Q, Nq, prem, need_sale, say=F.Q_SAY):
    """fair_formula.fair, vectorised (log10 in, mesos out; NaN: none)."""
    S, Ns, Q, Nq = (np.asarray(x, np.float64) for x in (S, Ns, Q, Nq))
    w = np.where(np.isnan(S), 0.0, np.where(np.isnan(Q), 1.0, Ns / np.maximum(Ns + say * Nq, 1e-12)))
    f = w * np.nan_to_num(S) + (1 - w) * np.nan_to_num(Q - prem)
    bad = (np.isnan(S) & np.isnan(Q)) | (need_sale & np.isnan(S))
    return np.where(bad, np.nan, 10 ** f)


def lines(sales, quotes, qg, qt, kinds, need_sale):
    """The fairs at each query (qg, qt): the new one, then each of CAPS; and each quote's level (0 kept by every cap,
    else the most x of the caps that drop it). sales, quotes: (g, t, lp) of one set; kinds: each query's premium kind
    (the new fair at live's premiums, each cap at its own)."""
    t0 = min(sales[1].min(), quotes[1].min()) - 1
    ss = R.side(*sales)[1:]
    S_at_q = asof(ss, quotes[0], quotes[1], F.SALES, F.keep(F.SALES), t0)[0]   # (the caps' sales median, causal)
    level = np.zeros(len(quotes[0]), np.float32)
    for x, _, _ in CAPS:   # (rising x: a quote over 3x is over 2x too)
        level[~np.isnan(S_at_q) & (quotes[2] > S_at_q + math.log10(x))] = x
    del S_at_q
    S, Ns = asof(ss, qg, qt, F.SALES, F.keep(F.SALES), t0)
    del ss
    out = []
    for x, say, prems in [(None, F.Q_SAY, F.PREMIUM)] + CAPS:
        keep = None if x is None else level < x
        qs = R.side(*(quotes if keep is None else (a[keep] for a in quotes)))[1:]
        Q, Nq = asof(qs, qg, qt, F.QUOTES, F.keep(F.QUOTES), t0)
        prem = np.log10([prems[k] for k in kinds]) if not isinstance(kinds, str) else math.log10(prems[kinds])
        out.append(blend(S, Ns, Q, Nq, prem, need_sale, say))
        del qs
    return out, level


def steps(t, *ls):
    """[[t ms, new, cap, ...]] keeping a point where any line moves (the first and last always)."""
    out, last = [], None
    for i, (x, *v) in enumerate(zip(t, *ls)):
        if all(math.isnan(y) for y in v):
            continue
        if last is None or i == len(t) - 1 or any(abs(y / z - 1) > MOVE for y, z in zip(v, last)):
            out.append([int(x)] + [rnd(y) for y in v])
            last = v
    return out


def now_cols(line, nq, nd):
    """A row's fair now of each line and quotes dropped by each cap: new, cap (2x), cap3, ... drop14, drop14_3, ..."""
    r = {"new": line[-1][1] if line else None, "q14": nq}
    for j, (x, _, _) in enumerate(CAPS):
        sfx = "" if x == 2 else f"{x:g}".replace(".", "_")
        r["cap" + sfx] = line[-1][2 + j] if line else None
        r["drop14" + ("_" + sfx if sfx else "")] = nd[j]
    return r


def rnd(v):
    return None if v is None or math.isnan(v) else (round(v, 2) if v < 100 else round(v))


def gid(key):
    """market_tape's equipment group of a variant key "item|copy_key"."""
    return int.from_bytes(hashlib.blake2b(key.encode(), digest_size=8).digest(), "little", signed=True)


def main(items_path, equip_path, out):
    R.HALF_D = F.HALF_D
    web = json.load(open(items_path))
    with T.meta() as db:
        gi = {i: (n, c, x) for i, n, c, x in db.execute("SELECT item_id, name, category, is_cash FROM game_items")}
        traded = trade_items.buy_ids(db)
    names = {i: v[0] for i, v in gi.items()}
    out_eq = EF.excluded()
    vrows = [r for r in V.index(json.load(open(equip_path)), names)   # (the table itself not kept: memory)
             if (r["fair"] or 0) >= EQUIP_MIN and r["item"] not in out_eq]
    keys = {gid(r["key"]): r for r in vrows}
    gids = np.array(sorted(keys), np.int64)
    rows = [r for r in web["items"] if r.get("kind") != "equipment" and str(r["key"]).isdigit()
            and (r.get("fair") or 0) >= ITEM_MIN and int(r["key"]) in traded]
    print(f"kept: {len(rows):,} traded items at {ITEM_MIN:,}+, {len(vrows):,} equipment variants at {EQUIP_MIN:,}+", flush=True)
    ids = np.array(sorted(int(r["key"]) for r in rows), np.int64)
    # only the two sets' sales and quotes kept (memory: the whole quote table is ~14M rows)
    q = T.quotes()
    end = float(q["t"].max())
    qq = ~q["equip"] & np.isin(q["item"], ids)
    quotes = (q["item"][qq], q["t"][qq], q["lp"][qq].astype(np.float64))
    qq = q["equip"] & np.isin(q["group"], gids)
    vquotes = (q["group"][qq], q["t"][qq], q["lp"][qq].astype(np.float64))
    del q, qq
    s = T.sales()
    end = max(end, float(s["t"].max()))
    start = end - DAYS
    ss = ~s["equip"] & np.isin(s["item"], ids)
    sales, sm = (s["item"][ss], s["t"][ss], s["lp"][ss]), s["m"][ss]
    ss = s["equip"] & np.isin(s["group"], gids)
    vsales, vsm = (s["group"][ss], s["t"][ss], s["lp"][ss]), s["m"][ss]
    del s, ss
    for d in ("f", "v"):
        os.makedirs(os.path.join(out, d), exist_ok=True)

    # ---- Fair tab: the non-equipment items
    grid = np.arange(start, end, GRID)
    qg = np.concatenate([np.repeat(ids, len(grid)), sales[0][sales[1] >= start]])
    qt = np.concatenate([np.tile(grid, len(ids)), sales[1][sales[1] >= start] + EPS])
    qg, qt = np.append(qg, ids), np.append(qt, np.full(len(ids), end + EPS))
    o = np.lexsort((qt, qg))
    qg, qt = qg[o], qt[o]
    kinds = np.array([F.kind(g, *gi.get(g, (None, None, None))[1:]) for g in ids.tolist()])[np.searchsorted(ids, qg)]   # (the server's: sales_fair.fkind)
    fairs, level = lines(sales, quotes, qg, qt, kinds, False)
    inwin = quotes[1] >= start
    nq = np.bincount(np.searchsorted(ids, quotes[0][inwin]), minlength=len(ids))
    nd = [np.bincount(np.searchsorted(ids, quotes[0][inwin & (level >= x)]), minlength=len(ids)) for x, _, _ in CAPS]
    sw = sales[1] >= start
    s_by = {}
    for g, t, lp, m in zip(sales[0][sw], ms(sales[1][sw]), sales[2][sw], sm[sw]):
        pe = 10 ** lp
        s_by.setdefault(int(g), []).append([int(t), rnd(pe), max(1, round(m / pe))])
    charts, lst = [{} for _ in range(CHUNKS["f"])], {}
    bounds = np.searchsorted(qg, ids), np.searchsorted(qg, ids, "right")
    for i, g in enumerate(ids.tolist()):
        a, b = bounds[0][i], bounds[1][i]
        line = steps(ms(qt[a:b]), *(f[a:b] for f in fairs))
        c = g % CHUNKS["f"]
        charts[c][str(g)] = {"f": line, "s": s_by.get(g, [])}
        lst[str(g)] = {"c": c, **now_cols(line, int(nq[i]), [int(d[i]) for d in nd])}
    for c, d in enumerate(charts):
        json.dump(d, open(os.path.join(out, "f", f"{c:02d}.json"), "w"), separators=(",", ":"))
    for r in rows:
        r.update(lst.get(str(r["key"]), {"c": None}))
    meta = {**web["meta"], "start_ms": int(ms(start)), "end_ms": int(ms(end)), "days": DAYS,
            "new_fit": {"C": 1 / F.Q_SAY, "p": F.PREMIUM}, "caps": [{"x": x, "C": 1 / say, "p": p} for x, say, p in CAPS]}
    json.dump({"meta": meta, "items": rows}, open(os.path.join(out, "fair.json"), "w"), separators=(",", ":"))
    agree = [abs(lst[str(r["key"])]["new"] / r["fair"] - 1) for r in rows
             if r.get("fair") and lst.get(str(r["key"]), {}).get("new")]
    print(f"fair tab: {len(ids):,} items; replayed new fair now vs the website's: median miss "
          f"{100 * np.median(agree):.2f}%, within 1% {np.mean(np.array(agree) < .01):.0%}, within 5% "
          f"{np.mean(np.array(agree) < .05):.0%}; quotes dropped in {DAYS:g} d "
          + ", ".join(f"{x:g}x {d.sum() / max(nq.sum(), 1):.1%}" for (x, _, _), d in zip(CAPS, nd)), flush=True)
    del sales, quotes, sm, qg, qt, fairs, level, charts, s_by

    # ---- Variants tab: every copy group of the buyers' table
    sales, quotes, sm = vsales, vquotes, vsm
    print(f"variants: {len(vrows):,} in the table, {len(np.unique(sales[0])):,} with a sale on the tape", flush=True)
    sw, qw = sales[1] >= start, quotes[1] >= start
    qg = np.concatenate([sales[0][sw], quotes[0][qw], gids, gids])
    qt = np.concatenate([sales[1][sw] + EPS, quotes[1][qw] + EPS, np.full(len(gids), start), np.full(len(gids), end + EPS)])
    o = np.lexsort((qt, qg))
    qg, qt = qg[o], qt[o]
    fairs, level = lines(sales, quotes, qg, qt, "equipment", True)
    s_by, q_by = {}, {}
    for g, t, lp, m in zip(sales[0][sw], ms(sales[1][sw]), sales[2][sw], sm[sw]):
        pe = 10 ** lp
        s_by.setdefault(int(g), []).append([int(t), rnd(pe), max(1, round(m / pe))])
    for g, t, lp, x in zip(quotes[0][qw], ms(quotes[1][qw]), quotes[2][qw], level[qw]):
        q_by.setdefault(int(g), []).append([int(t), rnd(10 ** lp), rnd(float(x))])   # (0 kept; else the most x dropping it)
    charts = [{} for _ in range(CHUNKS["v"])]
    bounds = np.searchsorted(qg, gids), np.searchsorted(qg, gids, "right")
    for i, g in enumerate(gids.tolist()):
        a, b = bounds[0][i], bounds[1][i]
        line = steps(ms(qt[a:b]), *(f[a:b] for f in fairs))
        r = keys[g]
        c = i % CHUNKS["v"]
        qs = q_by.get(g, [])
        charts[c][r["key"]] = {"f": line, "s": s_by.get(g, []), "q": qs[-300:]}
        r.update(c=c, **now_cols(line, len(qs), [sum(1 for p in qs if p[2] >= x) for x, _, _ in CAPS]))
    for c, d in enumerate(charts):
        json.dump(d, open(os.path.join(out, "v", f"{c:02d}.json"), "w"), separators=(",", ":"))
    json.dump({"meta": meta, "rows": vrows}, open(os.path.join(out, "variants.json"), "w"), separators=(",", ":"))
    print(f"variants: {sum(1 for r in vrows if r.get('new')):,} with a fair now; quotes dropped in {DAYS:g} d "
          + ", ".join(f"{x:g}x {(level[qw] >= x).sum() / max(qw.sum(), 1):.1%}" for x, _, _ in CAPS), flush=True)


def self_check():
    """The step filter and the blend's edges."""
    assert steps([1, 2, 3, 4], [10, 10.001, 11, 11], [10, 10, 10, 12]) == [[1, 10, 10], [3, 11, 10], [4, 11, 12]]
    assert steps([1, 2, 3], [5, 5, 5], [5, 5, 5], [5, 6, 6]) == [[1, 5, 5, 5], [2, 5, 5, 6], [3, 5, 5, 6]]
    global CAPS
    old, CAPS = CAPS, [(2.0, 0.05, {}), (3.0, 0.05, {})]
    assert now_cols([[0, 1, 2, 3]], 10, [4, 1]) == {"new": 1, "q14": 10, "cap": 2, "drop14": 4, "cap3": 3, "drop14_3": 1}
    CAPS = old
    f = blend([5.0, np.nan, 5.0], [3.0, 0, 3.0], [np.nan, 5.0, 5.2], [0, 10, 30], math.log10(1.1), np.array([False, True, False]))
    w = 3 / (3 + F.Q_SAY * 30)
    assert abs(f[0] - 1e5) < 1e-6 and np.isnan(f[1]) and abs(f[2] - 10 ** (w * 5 + (1 - w) * (5.2 - math.log10(1.1)))) < 1e-6
    assert gid("1040057|x") == gid("1040057|x") and isinstance(gid("a"), int)
    print("ok")


if __name__ == "__main__":
    while "--cap" in sys.argv:
        i = sys.argv.index("--cap")
        CAPS.append((float(sys.argv[i + 1]), 1 / float(sys.argv[i + 2]), dict(zip(KINDS, map(float, sys.argv[i + 3].split(","))))))
        del sys.argv[i:i + 4]
    CAPS.sort(key=lambda c: c[0])
    self_check() if sys.argv[1] == "--check" else main(*sys.argv[1:4])
