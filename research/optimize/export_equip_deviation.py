"""The website's Equipment deviation tab (owner, 2026-11-17: "create another deviations page just for equipments. and have
just the std and price vs fair multiple as buy trigger toggles. i want to see if we see any good deal equipment
trades"), the live buyer's equipment price table, and the Fair price tab's equipment factors and labels: one pass over
the snapshot, identical-copy prices only (owner, 2026-11-24: "build it where it is minimal needed for equipment tab actual
needed work. remove all the excess formulation and calculation that is not used"; the ladder and the formula,
research/equip_scrolled/model.py, and equip_value.py's labels no longer run in the refresh). Run by refresh_scalp.py
--fair before the Fair export; deploy/push_backtest.py equip_deviation copies the tab's data to the server.

    <repo>/.venv-research/bin/python research/optimize/export_equip_deviation.py [--out central/equip_deviation_web]

A copy's group: same item, same stats and slots left (the game server's, data.py's TIP). Its fair price at a time, from
what was read before it: the group's last LAST_N sales (owner, 2026-11-24: "switch it to last 20 sales log"), less its
own seller's and its own copy's; 3 or more left (IDENT_MIN): half their weighted median (each sale weighing half as much
as the one 5 newer) and half the 10th percentile of the group's live asks by other sellers when 3 or more of them (fewer:
the sales alone), in logs. Fewer than 3: no price (not traded, not shown). The buyer runs the same rule on the same
numbers (equip_feed.price on equip_feed.json). Against every earlier sale (the model before): miss 14.9% either way on
the 51,706 such sales of the 3 days to 2026-11-23 23:00. A live ask: a listed copy's latest reading in the LIVE_H hours
before, its shop not read again without it since, never the copy itself. Only items with 3 or more clean sales (their
normal copy is known: the copy's kind and the factor below).

Writes
  <out>/quotes.json {"meta", "cols", "rows", "sales", "cells"}: every equipment copy first seen listed, and every one
      seen sold, in the last WINDOW_H hours, with a price (left out: our own accounts' offers, time-limited copies and
      copies with no price, counted in meta), with its seller and shop (owner, 2026-11-17). sd = log10(price / fair) /
      sigma; sigma: the spread of the priced sales' misses (half the 16th-84th percentile gap) of that kind of copy.
  <out>/equip_feed.json: the buyer's table (equip_feed.py): per item and group with 3+ sales, its last LAST_N sales and
      its live asks now.
  central/equip_fair.pkl {"sale": {sale id: (factor, "ident")}, "listing": {listing id: (factor, "ident")}, "labels":
      ({sale id: (factor or None, label)}, {listing id: (factor or None, label)}, {item: its normal copy in words})}:
      factor = the copy's fair / the item's clean normal price then (a clean normal copy: 1), for the Fair tab's
      equipment line (priced copies only) and its Stat-adjusted switch and tables; stamped with the snapshot
      (mm_paths.stamp_pickle): export_fair.py uses it only for the snapshot it was made from.
"""
import argparse
import json
import math
import os
import pickle
import sqlite3
import sys
from array import array
from datetime import datetime

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(HERE)
REPO = os.path.dirname(RESEARCH)
sys.path[:0] = [RESEARCH, os.path.join(RESEARCH, "equip_scrolled")]
import mm_paths  # noqa: E402
import data as ED  # noqa: E402  (research/equip_scrolled/data.py: the stats' names, the scroll families, the middle copy)
sys.path.insert(0, REPO)
import equip_feed as EF  # noqa: E402

IDENT_HL, MIN_ASKS, ASK_Q = 5, 3, 10   # (this older model's own; equip_feed's until 2026-12-14, OWNER_DECISIONS 219)
import trade_items  # noqa: E402  (OUR_SELLERS)

OUT = os.path.join(REPO, "central", "equip_deviation_web")
FACTORS = os.path.join(REPO, "central", "equip_fair.pkl")
WINDOW_H = 24
LAST_N = 20         # the group's last sales a fair price is from (None: every earlier one, the model before 2026-11-24)
LIVE_H = 6          # a reading counts as a live ask this long (cells.LIVE_H)
H = 3600 * 1000
BASE_N = 50         # the item's clean normal price: the median of its last 50 clean normal sales (fundamental.clean_price)
MIN_SIGMA_N = 30    # a kind of copy with fewer priced sales takes every priced sale's sigma
ASKS_SHOWN = 8      # the cheapest identical listings shown beside a fair price (the evidence; the 10th percentile is among them)
OURS = trade_items.OUR_SELLERS      # (as export_deviation.py)
KINDS = ("clean", "clean, odd stats", "finished", "slots left", "no points")
COLS = ["seen", "pc", "ch", "rm", "item", "copy", "kind", "price", "fair", "sd", "sigma_pct", "src", "n", "s24",
        "iid", "t", "cell", "sn", "kn", "ev", "seller", "shop", "c1", "sold"]
# (sold: 1 for a copy seen sold, priced as when it sold (owner, 2026-11-21: "include sold copies in the equipments tab": most
#  bargains are bought before a visit sees them listed, so they are seen only sold), 0 for one seen listed)
# (c1: the cheapest identical copy other sellers listed when the offer was seen, any number of them; none: null. The page's
#  conservative fair is the lower of fair and c1: reselling, that copy is the one to undercut; owner, 2026-11-17)
# (iid, t ms, cell, sn / kn: the item, when, which group, the seller's and the copy's numbers: the page finds the sales
#  the fair price used in "sales" below, without the same seller's or the same copy's)
local = lambda t: datetime.fromtimestamp(t / 1000).strftime("%m-%d %H:%M")
SHOP = "s.seller || '|' || s.channel || '|' || s.room"


def ms(iso):
    return int(datetime.fromisoformat(iso).timestamp() * 1000)


def parse(stats):
    """(type, slots left, {stat: value}) of a copy's stats JSON (data.build's)."""
    s = json.loads(stats)
    left = s.get("Remaining Enhancements")
    left = left.get("value") if isinstance(left, dict) else None
    return s.get("Type"), left, {ED.TIP[k]: v["value"] for k, v in s.items() if k in ED.TIP and isinstance(v, dict)
                                 and isinstance(v.get("value"), (int, float))}


def copy_label(final, L, N, typ):
    """'+6 WATK, -1 DEX · 2/5 slots': the copy's stats against the item's normal clean copy, and its slots left."""
    d = [(s, final.get(s, 0) - typ.get(s, 0)) for s in sorted(set(final) | set(typ))]
    return (", ".join(f"{v:+g} {s}" for s, v in d if v) or "normal stats") + f" · {L}/{N} slots"


def wmedian(v, w):
    o = np.argsort(v)
    c = np.cumsum(w[o])
    return v[o][np.searchsorted(c, c[-1] / 2)]


def run(db_path):
    """Every equipment sale and every listed copy (once per serial and stats, at its first reading) of the items with 3+
    clean sales, priced from their group's earlier sales and live asks: a dict of arrays over the rows (the sales, then
    the copies) and what the outputs need."""
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    gi = {i: (name, n) for i, name, n in db.execute("SELECT item_id, name, upgrade_slots FROM game_items WHERE "
                                                     "category = 'Equip' AND is_cash = 0 AND upgrade_slots > 0")}
    fam_all, touched = ED.families(db), {}

    def touch(typ_):   # the stats a scroll of this type raises (data.build's fams_of)
        if typ_ not in touched:
            pre = ED.ARMOR_PREFIX.get(typ_, typ_.lower())
            touched[typ_] = {f["stat"] for name, f in fam_all.items() if name.startswith(pre + " ")}
        return touched[typ_]
    sales, itype = [], {}    # (itype: an item's type, its first sale's)
    for sid, item, st, p, at, seller, serial in db.execute(
            "SELECT id, item_id, stats, unit_price, seen_at, seller, serial FROM sales WHERE stats_checked = 1 AND stats IS "
            "NOT NULL AND unit_price > 0 AND item_id IS NOT NULL"):
        if item in gi:
            typ_, L, final = parse(st)
            if L is not None and L <= gi[item][1] and typ_:
                touch(typ_)
                itype.setdefault(item, typ_)
                sales.append((sid, item, typ_, L, final, ms(at), p, seller, EF.serial_key(serial)))
    clean = {}
    for s in sales:
        if s[3] == gi[s[1]][1]:
            clean.setdefault(s[1], []).append(s[4])
    typ = {i: {s: ED._middle([c.get(s, 0) for c in v]) for s in {s for c in v for s in c}} for i, v in clean.items() if len(v) >= 3}
    del clean
    sellers, serials = {}, {}          # name / serial -> number (None: -1 for a serial, nobody's)
    reg, finals = {}, {}               # (item, stats, slots left) -> cell; item -> [(final, L)] by cell

    def cell(item, final, L):
        k = (item, tuple(sorted(final.items())), L)
        c = reg.get(k)
        if c is None:
            c = reg[k] = len(finals.setdefault(item, []))
            finals[item].append((final, L))
        return c
    R = {k: array(t) for k, t in (("id", "q"), ("item", "q"), ("t", "q"), ("price", "d"), ("cell", "l"), ("seller", "l"),
                                  ("serial", "l"))}
    sn = lambda k: -1 if k is None else serials.setdefault(k, len(serials))   # noqa: E731
    for sid, item, typ_, L, final, t, p, seller, serial in sales:
        if item in typ:
            for k, v in (("id", sid), ("item", item), ("t", t), ("price", p), ("cell", cell(item, final, L)),
                         ("seller", sellers.setdefault(seller, len(sellers))), ("serial", sn(serial))):
                R[k].append(v)
    n_sales = len(R["id"])
    del sales
    # every listed copy's readings: the asks, and each copy (serial, stats) at its first reading
    rd = {k: array(t) for k, t in (("lid", "q"), ("item", "q"), ("t", "q"), ("y", "d"), ("serial", "l"), ("shop", "l"),
                                   ("seller", "l"), ("cell", "l"), ("row", "q"))}
    shops, parsed, copies = {}, {}, {}
    first_lid, last_ms = array("q"), array("q")
    for lid, item, st, p, serial, at, seller, shop in db.execute(
            f"SELECT l.id, l.item_id, l.stats, l.price, l.serial, s.scanned_at, s.seller, {SHOP} FROM listings l JOIN scans s "
            "ON s.id = l.scan_id WHERE l.stats_checked = 1 AND l.stats IS NOT NULL AND l.price > 0 AND l.serial IS NOT NULL "
            "AND l.sold = 0 AND s.excluded IS NULL ORDER BY s.scanned_at, l.id"):
        if item not in typ:
            continue
        h = hash(st)
        pc = parsed.get((item, h))
        if pc is None:     # (an ask: any read slots left; a copy to price: its type's scrolls known too, as data.build)
            typ_, L, final = parse(st)
            pc = parsed[(item, h)] = (cell(item, final, L) if L is not None and L <= gi[item][1] else -1, typ_ in touched)
        c, priced = pc
        if c < 0:
            continue
        t, sno, wno = ms(at), sn(EF.serial_key(serial)), sellers.setdefault(seller, len(sellers))
        q = copies.get((sno, h)) if priced else -1
        if q is None:      # (a copy scrolled between two readings is another copy)
            q = copies[(sno, h)] = len(R["id"])
            for k, v in (("id", -(len(first_lid) + 1)), ("item", item), ("t", t), ("price", p), ("cell", c), ("seller", wno),
                         ("serial", sno)):
                R[k].append(v)
            first_lid.append(lid), last_ms.append(t)
        if q >= 0:
            last_ms[q - n_sales] = t
        for k, v in (("lid", lid), ("item", item), ("t", t), ("y", math.log10(p)), ("serial", sno),
                     ("shop", shops.setdefault(shop, len(shops))), ("seller", wno), ("cell", c), ("row", q)):
            rd[k].append(v)
    del parsed, copies
    R = {k: np.frombuffer(v, dtype=v.typecode) for k, v in R.items()}
    rd = {k: np.frombuffer(v, dtype=v.typecode) for k, v in rd.items()}
    # a reading is gone from its shop's next good scan after the copy's (serial's) last reading
    scans = array("q")
    for shop, at in db.execute(f"SELECT {SHOP}, s.scanned_at FROM scans s WHERE s.excluded IS NULL AND s.complete IS NOT 0"):
        k = shops.get(shop)
        if k is not None:
            scans.append((k << 42) | ms(at))
    scans = np.sort(np.frombuffer(scans, np.int64))
    o = np.lexsort((np.arange(len(rd["t"])), rd["t"], rd["serial"], rd["item"]))
    end = np.r_[np.flatnonzero((np.diff(rd["item"][o]) != 0) | (np.diff(rd["serial"][o]) != 0)), len(o) - 1]
    last = o[end]
    j = np.searchsorted(scans, (rd["shop"][last] << 42) | rd["t"][last], "right")
    nxt = scans[np.minimum(j, len(scans) - 1)]
    g_last = np.where((j < len(scans)) & ((nxt >> 42) == rd["shop"][last]), nxt & ((1 << 42) - 1), np.iinfo(np.int64).max)
    G = np.empty(len(o), np.int64)
    G[o] = np.repeat(g_last, np.diff(np.r_[-1, end]))
    o = np.lexsort((np.arange(len(rd["t"])), rd["t"], rd["item"]))
    b = np.r_[0, np.flatnonzero(np.diff(rd["item"][o])) + 1, len(o)]
    asks = {int(rd["item"][o[a]]): tuple(x[o[a:z]] for x in (rd["t"], rd["y"], rd["serial"], G, rd["seller"], rd["cell"]))
            for a, z in zip(b[:-1], b[1:])}
    del G, o
    n = len(R["id"])
    real = np.arange(n) < n_sales
    y = np.log10(R["price"])
    # the kind of copy (cells.Data.seg) and which cells are the item's clean normal copy
    seg_of, normal = {}, {}
    for item, cs in finals.items():
        N, tt = gi[item][1], touched[itype[item]]
        for c, (final, L) in enumerate(cs):
            pts = any(final.get(s, 0) != typ[item].get(s, 0) for s in tt)
            normal[(item, c)] = L == N and not pts
            seg_of[(item, c)] = 0 if normal[(item, c)] else 1 if L == N else 4 if not pts else 3 if L > 0 else 2
    seg = np.array([seg_of[(i, c)] for i, c in zip(R["item"].tolist(), R["cell"].tolist())], np.int8)

    def live(item, t, own):
        """(log10 price, seller, cell) of each live ask of the item at t (cells.Data.live)."""
        a = asks.get(item)
        if a is None:
            return np.zeros(0), np.zeros(0, int), np.zeros(0, int)
        T, P, S, Gn, W, C = a
        lo, hi = np.searchsorted(T, t - LIVE_H * H), np.searchsorted(T, t)
        idx = np.arange(lo, hi)[(Gn[lo:hi] >= t) & (S[lo:hi] != own)]
        if len(idx):
            _, k = np.unique(S[idx][::-1], return_index=True)
            idx = idx[len(idx) - 1 - k]
        return P[idx], W[idx], C[idx]
    # each row's group's earlier sales: the last LAST_N, less its seller's and its copy's
    fair, S, A = np.full(n, np.nan), np.full(n, np.nan), np.full(n, np.nan)
    ns, na = np.zeros(n, int), np.zeros(n, int)
    o = np.lexsort((np.arange(n), R["t"], R["cell"], R["item"]))
    b = np.r_[0, np.flatnonzero((np.diff(R["item"][o]) != 0) | (np.diff(R["cell"][o]) != 0)) + 1, n]
    w0 = 0.5 ** (np.arange(10 ** 6)[::-1] / IDENT_HL) if LAST_N is None else None
    for a, z in zip(b[:-1], b[1:]):
        g = o[a:z]
        sold = g[real[g]]
        if len(sold) < EF.IDENT_MIN:
            continue
        ts = R["t"][sold]
        for i, k in zip(g.tolist(), np.searchsorted(ts, R["t"][g]).tolist()):
            if k < EF.IDENT_MIN:
                continue
            e = sold[max(0, k - LAST_N):k] if LAST_N else sold[:k]
            e = e[(R["seller"][e] != R["seller"][i]) & ~((R["serial"][e] == R["serial"][i]) & (R["serial"][i] >= 0))]
            ns[i] = len(e)
            if len(e) >= EF.IDENT_MIN:
                S[i] = wmedian(y[e], 0.5 ** (np.arange(len(e))[::-1] / IDENT_HL) if w0 is None else w0[-len(e):])
    ident = ns >= EF.IDENT_MIN
    # the identical live asks, the price, and the item's clean normal price then (for the factor)
    c1, base = np.full(n, np.nan), np.full(n, np.nan)
    hist = {}
    for i in np.flatnonzero(real & (seg == 0))[np.argsort(R["t"][real & (seg == 0)], kind="stable")]:
        hist.setdefault(int(R["item"][i]), []).append(i)
    hist = {k: (R["t"][v], y[v]) for k, v in hist.items()}
    for i in np.flatnonzero(ident).tolist():
        item, c = int(R["item"][i]), int(R["cell"][i])
        P, W, C = live(item, int(R["t"][i]), int(R["serial"][i]))
        p = P[(C == c) & (W != R["seller"][i])]
        if len(p):
            c1[i] = p.min()
        if len(p) >= MIN_ASKS:
            A[i], na[i] = np.percentile(p, ASK_Q), len(p)
        tg, yg = hist.get(item, ((), ()))
        k = np.searchsorted(tg, R["t"][i])
        if k:
            base[i] = np.median(yg[max(k - BASE_N, 0):k])
        else:
            m = np.array([normal[(item, x)] for x in C.tolist()], bool)
            if m.sum() >= 3:
                base[i] = np.percentile(P[m], 25)
    fair = np.where(ident, np.where(np.isfinite(A), 0.5 * S + 0.5 * A, S), np.nan)
    # sigma: the priced sales' own misses, by kind of copy
    res, ok = y - fair, real & ident
    half = lambda m: float(np.subtract(*np.percentile(res[m], [84, 16])) / 2) if m.any() else np.nan   # noqa: E731
    every = half(ok)
    sig = {g: half(ok & (seg == g)) if (ok & (seg == g)).sum() >= MIN_SIGMA_N else every for g in range(len(KINDS))}
    return {"n_sales": n_sales, "real": real, "y": y, "seg": seg, "ident": ident, "fair": fair, "S": S, "A": A, "ns": ns,
            "na": na, "c1": c1, "base": base, "sigma": np.array([sig[g] for g in seg]), "sig": sig, **R,
            "lid": rd["lid"], "lrow": rd["row"], "first_lid": np.frombuffer(first_lid, np.int64),
            "last_ms": np.frombuffer(last_ms, np.int64), "asks": asks, "live": live, "finals": finals, "typ": typ, "gi": gi,
            "sellers": [k for k, _ in sorted(sellers.items(), key=lambda kv: kv[1])],
            "serials": [k for k, _ in sorted(serials.items(), key=lambda kv: kv[1])]}


def factors(m):
    """{"sale", "listing", "labels"} for central/equip_fair.pkl (see the top): factor = fair / the item's clean normal
    price then; a clean normal copy is the item's clean normal copy: 1 (owner's line, 2026-11-22)."""
    f = np.where(m["seg"] == 0, 1.0, 10 ** (m["fair"] - m["base"]))
    f = np.where(m["ident"] | (m["seg"] == 0), f, np.nan)
    lab = {}
    tup = []    # (factor or None, label) per row, one tuple per copy shared by its readings
    for i, (item, c) in enumerate(zip(m["item"].tolist(), m["cell"].tolist())):
        if (item, c) not in lab:
            final, L = m["finals"][item][c]
            lab[(item, c)] = copy_label(final, L, m["gi"][item][1], m["typ"][item])
        tup.append((float(f[i]) if np.isfinite(f[i]) else None, lab[(item, c)]))
    ok = m["ident"] & np.isfinite(f)
    ids = m["id"].tolist()
    sale = {ids[i]: (float(f[i]), "ident") for i in np.flatnonzero(ok[:m["n_sales"]]).tolist()}
    listing = {lid: (float(f[q]), "ident") for lid, q in zip(m["lid"].tolist(), m["lrow"].tolist()) if ok[q]}
    by_sale = {ids[i]: tup[i] for i in range(m["n_sales"])}
    by_listing = {lid: tup[q] for lid, q in zip(m["lid"].tolist(), m["lrow"].tolist())}
    typical = {item: (", ".join(f"{v:g} {s}" for s, v in sorted(t.items()) if v) or "no stats") + f" · {m['gi'][item][1]} slots"
               for item, t in m["typ"].items()}
    return {"sale": sale, "listing": listing, "labels": (by_sale, by_listing, typical)}


def evidence(m, i):
    """What row i's fair price was made from: {"s5": the sales' weighted median, "a": the identical live asks it used
    (other sellers', only when 3 or more: the cheapest ASKS_SHOWN), "an" how many, "ap" their 10th percentile, "b": the
    item's clean normal price then}."""
    ev = {"s5": round(10 ** float(m["S"][i]))}
    if m["na"][i]:
        P, W, C = m["live"](int(m["item"][i]), int(m["t"][i]), int(m["serial"][i]))
        p = np.sort(P[(C == m["cell"][i]) & (W != m["seller"][i])])
        ev["a"], ev["an"], ev["ap"] = [round(10 ** v) for v in p[:ASKS_SHOWN]], len(p), round(10 ** float(m["A"][i]))
    if np.isfinite(m["base"][i]):
        ev["b"] = round(10 ** m["base"][i])
    return ev


def build(m, db_path, hours=WINDOW_H):
    t, real, fair, sig = m["t"], m["real"], m["fair"], m["sigma"]
    until = int(max(t.max(), m["last_ms"].max(initial=0)))
    since = until - hours * H
    win = np.flatnonzero(t >= since)
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    ids = m["id"]
    s24 = {}
    for i in win[real[win]]:
        s24[int(m["item"][i])] = s24.get(int(m["item"][i]), 0) + 1
    # where and when: a sale's from the sale, a copy's from its first reading
    copy_lids = {int(m["first_lid"][-ids[i] - 1]): i for i in win[~real[win]]}
    at = {i: (None, ch, rm, None, title) for i, title, ch, rm in db.execute(
        "SELECT id, shop_title, channel, room FROM sales WHERE id IN (SELECT value FROM json_each(?))",
        [json.dumps([int(ids[i]) for i in win[real[win]]])])}
    for lid, machine, ch, rm, exp, title in db.execute(
            "SELECT l.id, s.machine, s.channel, s.room, l.expires_at, s.shop_title FROM listings l JOIN scans s ON s.id = "
            "l.scan_id WHERE l.id IN (SELECT value FROM json_each(?))", [json.dumps(list(copy_lids))]):
        at[-(copy_lids[lid] + 1)] = (machine, ch, rm, exp, title)
    out, timed, unpriced, used = [], 0, 0, set()
    sellers, serials = m["sellers"], m["serials"]
    for i in win.tolist():
        machine, ch, rm, expires, shop = at.get(int(ids[i]) if real[i] else -(i + 1), (None,) * 5)
        seller = sellers[m["seller"][i]]
        if seller in OURS:
            continue
        if expires:
            timed += 1
        elif not m["ident"][i]:
            unpriced += 1
        else:
            item, c = int(m["item"][i]), int(m["cell"][i])
            final, L = m["finals"][item][c]
            F, price = 10 ** fair[i], float(m["price"][i])
            out.append([local(t[i]), machine, ch, rm, m["gi"][item][0], copy_label(final, L, m["gi"][item][1], m["typ"][item]),
                        KINDS[m["seg"][i]], round(price), round(F), round(float(np.log10(price / F) / sig[i]), 2),
                        round(100 * (10 ** float(sig[i]) - 1), 1), "sales", int(m["ns"][i]), s24.get(item, 0), item, int(t[i]),
                        c, int(m["seller"][i]) if seller is not None else -1, int(m["serial"][i]), evidence(m, i), seller, shop,
                        round(10 ** m["c1"][i]) if np.isfinite(m["c1"][i]) else None, int(real[i])])
            used.add(item)
    out.sort(key=lambda x: x[9])
    # every sale of the items shown, in time order (the page's evidence tables: the sales a fair price used)
    det = {}
    for sid, shop, ch, rm, after in db.execute("SELECT id, shop_title, channel, room, sold_after FROM sales WHERE item_id IN "
                                               "(SELECT value FROM json_each(?))", [json.dumps(sorted(used))]):
        det[sid] = (shop, ch, rm, ms(after) if after else None)
    sales = {}
    for i in np.flatnonzero(real & np.isin(m["item"], list(used)))[np.argsort(t[real & np.isin(m["item"], list(used))], kind="stable")]:
        shop, ch, rm, after = det.get(int(ids[i]), (None,) * 4)
        w = int(m["seller"][i])
        sales.setdefault(int(m["item"][i]), []).append([int(t[i]), round(float(m["price"][i])), int(m["cell"][i]),
                                                        w if sellers[w] is not None else -1, int(m["serial"][i]),
                                                        sellers[w], shop, ch, rm, after])
    cells = {item: [copy_label(f, L, m["gi"][item][1], m["typ"][item]) for f, L in m["finals"][item]] for item in used}
    ok = real & m["ident"]
    spread = {}     # the measured sigma by kind, for the page's note: {kind: {"sales": [sigma %, sales]}}
    for g, kind in enumerate(KINDS):
        k = ok & (m["seg"] == g)
        if k.any():
            spread[kind] = {"sales": [round(100 * (10 ** m["sig"][g] - 1), 1), int(k.sum())]}
    meta = {"since": local(since), "until": local(until), "hours": hours, "n": len(out), "n_timed": timed, "n_unpriced": unpriced,
            "generated": datetime.now().astimezone().isoformat(timespec="seconds"), "fee": 0.03, "spread": spread,
            "sales": int(real.sum()), "listed": int((~real).sum()), "last_n": LAST_N}
    return {"meta": meta, "cols": COLS, "rows": out, "sales": {str(k): v for k, v in sales.items()},
            "cells": {str(k): v for k, v in cells.items()}}


def equip_table(m, t_cut, items=None):
    """The live buyer's price table (equip_feed.py) as known just before t_cut (ms): per item and group with IDENT_MIN or
    more sales, its last LAST_N sales, oldest first, and its live asks then, each [price, seller, serial] (a sale: and its time, ms; the buyer
    leaves out the offer's own seller and copy). items: only these item ids (the parity test)."""
    real, t = m["real"], m["t"]
    sel = real & (t < t_cut) & (np.isin(m["item"], list(items)) if items is not None else True)
    sellers, serials = m["sellers"], m["serials"]
    by = {}
    for i in np.flatnonzero(sel)[np.argsort(t[sel], kind="stable")].tolist():
        by.setdefault((int(m["item"][i]), int(m["cell"][i])), []).append(i)
    out = {}
    for (item, c), g in by.items():
        if len(g) >= EF.IDENT_MIN:
            final, L = m["finals"][item][c]
            out.setdefault(item, {})[c] = (EF.key_of(final, L), {"s": [
                [round(float(m["price"][i])), sellers[m["seller"][i]], serials[m["serial"][i]] if m["serial"][i] >= 0 else None,
                 int(m["t"][i])]
                for i in (g[-LAST_N:] if LAST_N else g)], "a": []})
    for item, groups in out.items():
        if item not in m["asks"]:
            continue
        T, P, S, G, W, C = m["asks"][item]
        lo, hi = np.searchsorted(T, t_cut - LIVE_H * H), np.searchsorted(T, t_cut)
        idx = np.arange(lo, hi)[G[lo:hi] >= t_cut]
        if len(idx):
            _, last = np.unique(S[idx][::-1], return_index=True)      # (each copy's latest reading, as live())
            for j in idx[len(idx) - 1 - last]:
                if C[j] in groups:
                    groups[C[j]][1]["a"].append([round(10 ** float(P[j])), sellers[W[j]], serials[S[j]]])
    return {str(item): dict(v for v in groups.values()) for item, groups in out.items()}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--hours", type=float, default=WINDOW_H)
    args = ap.parse_args(argv)
    m = run(mm_paths.DB)
    fac = factors(m)
    with open(FACTORS + ".tmp", "wb") as fh:
        pickle.dump(fac, fh, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(FACTORS + ".tmp", FACTORS)
    mm_paths.stamp_pickle(FACTORS, mm_paths.fingerprint())
    data = build(m, mm_paths.DB, args.hours)
    os.makedirs(args.out, exist_ok=True)
    tmp = os.path.join(args.out, "quotes.json.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, separators=(",", ":"))
    os.replace(tmp, os.path.join(args.out, "quotes.json"))
    # the live buyer's table (equip_feed.py; owner, 2026-11-21: "whatever those logic would have said to bought we buy")
    t_end = int(np.max(m["t"]))
    table = {"meta": {"snapshot_ms": t_end, "generated_ms": int(datetime.now().timestamp() * 1000),
                      "last_n": LAST_N}, "items": equip_table(m, t_end + 1)}
    with open(os.path.join(args.out, "equip_feed.json.tmp"), "w", encoding="utf-8") as fh:
        json.dump(table, fh, separators=(",", ":"))
    os.replace(os.path.join(args.out, "equip_feed.json.tmp"), os.path.join(args.out, "equip_feed.json"))
    print(f"equipment: {m['ident'][:m['n_sales']].sum():,} of {m['n_sales']:,} sales and {m['ident'][m['n_sales']:].sum():,} of "
          f"{len(m['ident']) - m['n_sales']:,} listed copies priced from 3+ identical sales -> {FACTORS}; equipment deviation: "
          f"{data['meta']['n']:,} offers ({data['meta']['since']} - {data['meta']['until']}; {data['meta']['n_timed']} "
          f"time-limited and {data['meta']['n_unpriced']} without a price left out) -> {args.out}", flush=True)


if __name__ == "__main__":
    main()
