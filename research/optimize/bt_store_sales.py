"""Our store's sales, listing by listing (owner, 2026-10-17: "use all sales data we have ... nx pieces and scrolls sell
equally as fast when priced the way i have it now"). Each store opening of research/optimize/store_history_<machine>.json
(tools/store_history.py: what was listed, units and price) is paired with its stock record on the server (central/ops.db
inventory: 'store opening (before listing)', the same machine, units and item count) and with that machine's next
record when that is a relist or a close (a swap's record can be after its trade: stock moved, not sold).
Between the two the shop only sells, so an item's units sold = what it held at the opening - what it holds at the next
record (at most what was listed). Per listing: kind, fair (the hourly fair, bt_inputs.pkl), price / fair, hours listed,
units listed and sold.

From the store sales tracker (store.record_store_rows: the shop's list at each opening and hourly check, kept on the
server as 'store rows' stock records), exactly: two records of one store in a row (no relist or swap between) give
each row's units sold at its own price and fair; from a machine's first tracker record on, those replace the backfill.

THE SLOT CHARGES (owner, 2026-10-17: "pull and run the slot analysis very easily ... all in the centralized server"):
a slot-hour is worth what a listing-hour earned (units sold x (0.97 x price - cost), cost = what we pay / fair, the
median of the buys in pc_log, x fair, over listing-hours), and a unit's slot charge = that x the hours a unit holds the
slot (listing-hours / units sold) per kind, at prices near our list price (BAND). Printed next to buy_rule's settings.

    .venv-research/Scripts/python.exe research/optimize/bt_store_sales.py --fetch   (the server's data first)
"""
import glob
import json
import os
import pickle
import re
import sqlite3
from datetime import datetime

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
OPEN_LAG_H = 3 / 60          # (the store opens ~3 min after its stock record: the listing takes that long)
FEE = 0.03
BAND = (0.88, 0.96)          # list price / fair counted as "near our list price" (fair x 0.92) for the slot charges
BUY_LINE = re.compile(r"BUY bought: (.+?) slot \d+: (\d+) x ([\d,]+) \(.*?fair ([\d,]+)")


def ts(s):
    return datetime.fromisoformat(s).timestamp()


def load():
    D = pickle.load(open(os.path.join(HERE, 'bt_inputs.pkl'), 'rb'))
    jd0 = D['hours'][0]
    name_key = D['sales'].drop_duplicates('key').set_index('name').key.to_dict()

    def fair_at(key, t):
        g = D['fair_grid'].get(key)
        if g is None:
            return None
        g = np.asarray(g, dtype=float)
        h = min(max(int(np.floor((t / 86400 + 2440587.5 - jd0) * 24)), 0), len(g) - 1)
        ok = np.where(np.isfinite(g[:h + 1]) & (g[:h + 1] > 0))[0]
        return float(g[ok[-1]]) if len(ok) else None

    ops = sqlite3.connect('file:' + os.path.join(REPO, 'central', 'ops.db').replace(os.sep, '/') + '?mode=ro', uri=True)
    snaps = {}
    for m, t, r, it in ops.execute("SELECT machine, taken_at, reason, items FROM inventory "
                                   "WHERE reason IS NULL OR reason NOT LIKE 'store rows%' ORDER BY id"):
        items = json.loads(it or '[]')
        snaps.setdefault(m, []).append({'t': ts(t), 'reason': r or '', 'n': len(items),
                                        'units': sum(int(x.get('units') or 0) for x in items), 'held': by_id(items)})
    swaps = {}
    mp = os.path.join(REPO, 'central', 'money.db')
    if os.path.exists(mp):   # (deploy/fetch_central.py's copy of the server's money.db: each swap's posted stocks)
        mdb = sqlite3.connect('file:' + mp.replace(os.sep, '/') + '?mode=ro', uri=True)
        for sid, ca, info in mdb.execute("SELECT id, created_at, info FROM swaps"):
            i = json.loads(info or '{}')
            swaps[int(sid)] = {'t': ts(ca.replace('Z', '+00:00')),
                               'giver': by_id((i.get('giver') or {}).get('stock') or []) if (i.get('giver') or {}).get('stock') else None,
                               'receiver': by_id((i.get('receiver') or {}).get('stock') or [])
                               if (i.get('receiver') or {}).get('stock') else None}
    return D, name_key, fair_at, snaps, swaps


def by_id(items):
    held = {}
    for x in items:
        if x.get('item_id') is not None:
            k = str(int(x['item_id']))
            held[k] = held.get(k, 0) + int(x.get('units') or 0)
    return held


STOCK = re.compile(r"stock recorded \(store opening \(before listing\)\): (\d+) units of (\d+) items")
ROW = re.compile(r"^\s*(?:NX|scroll)\s+(.+?)\s+x(\d+)\s+at\s+([\d,]+) \(fair")


def pclog_openings():
    """{machine: [openings]} from the server's pc_log (every PC's recent lines, with times): the stock record line, then
    the PLAN's rows (item, units, price), then OPENED; the same shape as tools/store_history.py's."""
    db = sqlite3.connect('file:' + os.path.join(REPO, 'central', 'research.db').replace(os.sep, '/') + '?mode=ro', uri=True)
    out, seen = {}, set()
    cur = {}
    for m, at, line in db.execute("SELECT machine, at, line FROM pc_log ORDER BY machine, id"):
        if (m, at, line) in seen:
            continue
        seen.add((m, at, line))
        g = STOCK.search(line)
        if g:
            cur[m] = {'t_min': ts(at.replace('Z', '+00:00')) - 120, 'stock_units': int(g.group(1)),
                      'stock_items': int(g.group(2)), 'listings': [], 'opened': False}
            continue
        o = cur.get(m)
        if o is None:
            continue
        g = ROW.match(line)
        if g and not o['opened']:
            o['listings'].append({'name': g.group(1).strip(), 'units': int(g.group(2)),
                                  'price': int(g.group(3).replace(',', ''))})
        elif line.strip() == 'OPENED' and not o['opened']:
            o['opened'] = True
            out.setdefault(m, []).append(o)
            cur[m] = None
    return out


def tracker_listings(D, snaps):
    """([listing rows], {machine: first tracker time}) from the 'store rows' records: consecutive records of one machine
    with no other stock record between them (a relist, close or swap would reset the list)."""
    ops = sqlite3.connect('file:' + os.path.join(REPO, 'central', 'ops.db').replace(os.sep, '/') + '?mode=ro', uri=True)
    recs = {}
    for m, t, it in ops.execute("SELECT machine, taken_at, items FROM inventory WHERE reason LIKE 'store rows%' ORDER BY id"):
        recs.setdefault(m, []).append((ts(t), json.loads(it or '[]')))
    rows, first = [], {}
    for m, R in recs.items():
        first[m] = R[0][0]
        other = [x['t'] for x in snaps.get(m, [])]
        for (t1, a), (t2, b) in zip(R, R[1:]):
            if any(t1 < x < t2 for x in other) or not 0 < (t2 - t1) / 3600 <= 6:
                continue
            after = {(x.get('item_id'), x.get('price')): int(x.get('units') or 0) for x in b}
            for x in a:
                k = (x.get('item_id'), x.get('price'))
                kind = D['kind'].get(str(x['item_id'])) if x.get('item_id') is not None else None
                if k not in after or kind not in ('nx', 'scroll') or not x.get('fair') or not x.get('price'):
                    continue
                u = int(x.get('units') or 0)
                rows.append({'machine': m, 'opened': t1, 'hours': (t2 - t1) / 3600, 'name': x.get('name'), 'kind': kind,
                             'item_id': int(x['item_id']),
                             'fair': float(x['fair']), 'price': x['price'], 'r': x['price'] / float(x['fair']),
                             'units': u, 'sold': max(0, u - after[k]), 'source': 'tracker'})
    return rows, first


def listings():
    D, name_key, fair_at, snaps, swaps = load()
    rows, first = tracker_listings(D, snaps)
    unmatched, done = 0, set()
    sources = [(json.load(open(p, encoding='utf-8'))) for p in sorted(glob.glob(os.path.join(HERE, 'store_history_*.json')))]
    sources += [{'machine': m, 'openings': o} for m, o in pclog_openings().items()]
    for h in sources:
        m, S = h['machine'], snaps.get(h['machine'], [])
        used = -1
        for o in h['openings']:
            if not o.get('opened'):
                continue
            t_file = o.get('t_min') or (datetime.strptime(o['started'], '%Y-%m-%d %H:%M:%S').timestamp() - 3600
                                        if o.get('started') else 0)
            j = next((j for j in range(used + 1, len(S)) if S[j]['reason'].startswith('store opening')
                      and S[j]['units'] == o['stock_units'] and S[j]['n'] == o['stock_items'] and S[j]['t'] >= t_file), None)
            if j is None:
                unmatched += 1
                continue
            used = j
            if (m, j) in done or S[j]['t'] >= first.get(m, float('inf')):   # (the same opening twice; or the tracker
                continue                                                        #  has this machine's sales from here on)
            done.add((m, j))
            if j + 1 >= len(S):
                continue
            a, b = S[j], S[j + 1]
            end = None
            if b['reason'].startswith('store opening') or b['reason'] == 'store closed':
                end = (b['t'], b['held'])
            else:   # (a swap's record is after its trade: the stock that side POSTED at the swap's start instead)
                g = re.match(r"swap (\d+): (gave|received)", b['reason'])
                sw = swaps.get(int(g.group(1))) if g else None
                side = sw and sw['giver' if g.group(2) == 'gave' else 'receiver']
                if side is not None:
                    end = (sw['t'], side)
            if end is None:
                continue
            T = (end[0] - a['t']) / 3600 - OPEN_LAG_H
            if not 0.1 <= T <= 24:
                continue
            for li in o['listings']:
                nm = li['name']
                key = name_key.get(nm)
                kind = D['kind'].get(key) if key else None
                if kind not in ('nx', 'scroll'):
                    continue
                F = fair_at(key, a['t'])
                if not F:
                    continue
                sold = min(li['units'], max(0, a['held'].get(key, 0) - end[1].get(key, 0)))
                rows.append({'machine': m, 'opened': a['t'], 'hours': T, 'name': nm, 'kind': kind, 'fair': F,
                             'item_id': int(key),
                             'price': li['price'], 'r': li['price'] / F, 'units': li['units'], 'sold': sold,
                             'source': 'backfill'})
    return pd.DataFrame(rows), unmatched


def paid_over_fair():
    """({kind: median of what we paid / fair}, {kind: buys}) over every buy in pc_log (the BUY lines print both)."""
    D = pickle.load(open(os.path.join(HERE, 'bt_inputs.pkl'), 'rb'))
    name_key = D['sales'].drop_duplicates('key').set_index('name').key.to_dict()
    db = sqlite3.connect('file:' + os.path.join(REPO, 'central', 'research.db').replace(os.sep, '/') + '?mode=ro', uri=True)
    r = {'nx': [], 'scroll': []}
    for (line,) in set(db.execute("SELECT line FROM pc_log WHERE line LIKE '%BUY bought%'").fetchall()):
        g = BUY_LINE.search(line)
        k = D['kind'].get(name_key.get(g.group(1))) if g else None
        if k in r:
            r[k].append(float(g.group(3).replace(',', '')) / float(g.group(4).replace(',', '')))
    return {k: float(np.median(v)) if v else 0.6 for k, v in r.items()}, {k: len(v) for k, v in r.items()}


def slot_charges(L):
    """(slot-hour value, {kind: (hours per unit, charge, units sold)}, paid / fair, buys) at prices in BAND."""
    paid, n = paid_over_fair()
    x = L[(L.r >= BAND[0]) & (L.r < BAND[1])].copy()
    x['profit'] = x.sold * (0.97 * x.price - x.kind.map(paid) * x.fair)
    sigma = x.profit.sum() / x.hours.sum()
    out = {}
    for k, y in x.groupby('kind'):
        hpu = y.hours.sum() / max(y.sold.sum(), 1)
        out[k] = (hpu, sigma * hpu, int(y.sold.sum()))
    return sigma, out, paid, n


def main():
    import subprocess
    import sys
    if '--fetch' in sys.argv:   # (the server's ops.db, money.db, central.db; research.db is the feed's frozen copy)
        subprocess.run([sys.executable, os.path.join(REPO, 'deploy', 'fetch_central.py')], cwd=REPO, check=True)
    L, unmatched = listings()
    print(f"{len(L)} listings over {L.machine.nunique()} machine(s) ({unmatched} openings not matched to a stock record); "
          f"{L.hours.sum():,.0f} listing-hours, {L.sold.sum():,.0f} units sold")
    L['band'] = pd.cut(L.r, [0, 0.6, 0.8, 0.88, 0.96, 3], labels=['<0.60', '0.60-0.80', '0.80-0.88', '0.88-0.96', '>=0.96'])
    g = L.groupby(['kind', 'band'], observed=True).agg(listings=('name', 'size'), units=('units', 'sum'),
                                                       sold=('sold', 'sum'), hours=('hours', 'sum'),
                                                       sold_out=('sold', lambda s: 0))
    g['sold_out'] = L.assign(o=L.sold >= L.units).groupby(['kind', 'band'], observed=True).o.mean()
    g['units_per_listing_h'] = g.sold / g.hours
    g['hours_per_unit'] = g.hours / g.sold.replace(0, np.nan)
    print(g.round(3).to_string())
    near = L[(L.r >= 0.88) & (L.r < 0.96)]
    print("\nnear 0.92 x fair (0.88-0.96):")
    for k, x in near.groupby('kind'):
        print(f"  {k:6s}: {len(x)} listings, {x.sold.sum():.0f} of {x.units.sum():.0f} units sold in {x.hours.sum():.0f} "
              f"listing-hours = {x.sold.sum() / x.hours.sum():.3f} units per listing-hour; listings sold out "
              f"{(x.sold >= x.units).mean():.0%}")
    out = os.path.join(HERE, 'store_sales_listings.csv')
    L.to_csv(out, index=False)
    print(f"-> {out}  (sources: {L.source.value_counts().to_dict()})")
    sys.path.insert(0, REPO)
    import buy_rule
    sigma, ch, paid, n = slot_charges(L)
    print(f"\nSLOT CHARGES (listings at {BAND[0]}-{BAND[1]} x fair; cost = what we paid / fair "
          f"{ {k: round(v, 3) for k, v in paid.items()} } from {n} buys):")
    print(f"  a slot-hour earns {sigma:,.0f} mesos")
    now = {'scroll': buy_rule.A_SCROLL_UNIT, 'nx': buy_rule.A_PIECE}
    for k, (hpu, c, u) in ch.items():
        print(f"  {k:6s}: {hpu:.2f} h per unit ({u} units sold) -> charge {c:,.0f}  (buy_rule now: {now[k]:,})")


if __name__ == '__main__':
    main()
