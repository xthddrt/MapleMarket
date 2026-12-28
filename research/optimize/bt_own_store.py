"""Our own store's selling speed (owner, 2026-10-17: "the sell speed as a seller at each factor"): from the money
accounts' store logs (pc_log), each listing's price / fair when listed and how many of its units had sold by the store's
next plan (a relist or reopen on the same machine, nothing traded in between):

    in the next plan with fewer units   -> sold = listed - left
    held but not relisted ("not in the 18 slots")  -> sold somewhere in 0 .. listed - 1
    gone from the next plan entirely    -> sold all (by an unknown time in the interval)

Each listing's units sell as a Poisson process at lam_own = exp(alpha + beta (r - 1)) x lam_market(r, F) (the market
model, bt_liq.py / or_simple.lam): alpha the level, beta how much more steeply than the market our sales fall with price;
per kind by maximum likelihood (beta only with SLOPE_MIN intervals, else 0). Writes research/optimize/bt_own_store.json
{adj: {kind: {alpha, beta}}, n, per-listing rows} and prints observed vs expected sold by price/fair band.

    .venv-research/Scripts/python.exe research/optimize/bt_own_store.py
"""
import json
import os
import re
import sqlite3
import sys

import numpy as np
from scipy.optimize import minimize, minimize_scalar
from scipy.stats import poisson

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import or_simple  # noqa: E402

OUT = os.path.join(HERE, 'bt_own_store.json')
PLAN = re.compile(r'PLAN: \d+ listings, priced at')
ROW = re.compile(r'^\s*(NX|scroll)\s+(.+?)\s+x(\d+)\s+at\s+([\d,]+) \(fair ([\d,]+)')
NOTE = re.compile(r'note: (.+?): not in the \d+ slots')
BREAK = ('SWAP', 'giving the stock', 'taking the stock', 'store is closed', 'back to scraping', 'the stock is with')
#   (a swap or the store given up between two plans: that interval is dropped; a runner restart keeps an open store)
MAX_GAP_H = 6.0
BANDS = False   # the market's plain curve (a + b (r-1) + c L + d (r-1) L per kind), scaled to our store
SLOPE_MIN = 60   # intervals of a kind needed to fit its slope (fewer: the level only)


def load_log():
    c = sqlite3.connect('file:' + os.path.join(REPO, 'central', 'research.db').replace(os.sep, '/') + '?mode=ro', uri=True)
    rows = c.execute("SELECT machine, at, line FROM pc_log ORDER BY machine, id").fetchall()
    out, seen = {}, set()
    for m, at, line in rows:
        if (m, at, line) in seen:   # (pc_log holds some lines two or three times)
            continue
        seen.add((m, at, line))
        out.setdefault(m, []).append((at, line))
    return out


def jd(at):
    from datetime import datetime, timezone
    return datetime.strptime(at[:19], '%Y-%m-%dT%H:%M:%S').replace(tzinfo=timezone.utc).timestamp() / 3600.0


def sessions(lines):
    """A machine's plans in order: [{h, opened (hours; None: never opened), rows {name: (kind, units, price, fair)}, held
    (names not listed), brk (a BREAK line before it)}]."""
    plans, cur, brk = [], None, False
    for at, line in lines:
        if PLAN.search(line):
            if cur:
                plans.append(cur)
            cur = {'h': jd(at), 'opened': None, 'rows': {}, 'held': set(), 'brk': brk}
            brk = False
            continue
        if any(b in line for b in BREAK):
            brk = True
            if cur:
                plans.append(cur)
                cur = None
            continue
        if cur is None:
            continue
        g = ROW.match(line)
        if g and cur['opened'] is None:
            k, name, u, p, f = g.groups()
            cur['rows'][name.strip()] = ('nx' if k == 'NX' else 'scroll', int(u), float(p.replace(',', '')),
                                         float(f.replace(',', '')))
            continue
        g = NOTE.search(line)
        if g and cur['opened'] is None:
            cur['held'].add(g.group(1).strip())
            continue
        if line.strip() == 'OPENED' and cur['opened'] is None:
            cur['opened'] = jd(at)
    if cur:
        plans.append(cur)
    return plans


def observations():
    obs = []
    for m, lines in load_log().items():
        P = sessions(lines)
        for a, b in zip(P, P[1:]):
            if a['opened'] is None or b['brk'] or not a['rows']:
                continue
            T = b['h'] - a['opened']
            if not 0 < T <= MAX_GAP_H:
                continue
            for name, (kind, u, p, f) in a['rows'].items():
                if name in b['rows']:
                    left = b['rows'][name][1]
                    if left > u:
                        continue   # (more than listed: stock came in; not a clean read)
                    lo = hi = u - left
                elif name in b['held']:
                    lo, hi = 0, u - 1
                else:
                    lo = hi = u
                obs.append({'machine': m, 'h': a['opened'], 'T': T, 'name': name, 'kind': kind, 'units': u, 'price': p,
                            'fair': f, 'r': p / f, 'lo': lo, 'hi': hi})
    return obs


def adj(a, r):
    """lam_own / lam_market at price/fair r."""
    return float(np.exp(a['alpha'] + a['beta'] * (r - 1)))


def loglik(a, rows, liq):
    ll = 0.0
    for o in rows:
        mu = max(adj(a, o['r']) * float(or_simple.lam(liq[o['kind']], o['kind'], o['r'], o['fair'])) * o['T'], 1e-9)
        if o['lo'] == o['hi'] < o['units']:
            p = poisson.pmf(o['lo'], mu)
        elif o['lo'] == o['hi'] == o['units']:
            p = poisson.sf(o['units'] - 1, mu)        # (all sold: at least that many)
        else:
            p = poisson.cdf(o['hi'], mu) - (poisson.cdf(o['lo'] - 1, mu) if o['lo'] > 0 else 0.0)
        ll += np.log(max(p, 1e-12))
    return ll


def main():
    liq = or_simple.load_liq({**or_simple.DEFAULT, 'bands': BANDS, 'own': None})   # (the market's curve, plain)
    obs = observations()
    try:   # (pc_log keeps the last PC_LOG_KEEP lines per machine: intervals seen in earlier runs are kept here)
        old = json.load(open(OUT, encoding='utf-8')).get('rows', [])
    except (OSError, ValueError):
        old = []
    seen = {(o['machine'], round(o['h'], 4), o['name']) for o in obs}
    obs += [o for o in old if (o['machine'], round(o['h'], 4), o['name']) not in seen]
    print(f'{len(obs)} listing-intervals from our stores ({sum(o["kind"] == "nx" for o in obs)} NX, '
          f'{sum(o["kind"] == "scroll" for o in obs)} scroll stacks)')
    res = {}
    for kind in ('nx', 'scroll'):
        rows = [o for o in obs if o['kind'] == kind]
        if len(rows) < 5:
            res[kind] = None
            continue
        f = minimize_scalar(lambda al: -loglik({'alpha': al, 'beta': 0.0}, rows, liq), bounds=(-3, 6), method='bounded')
        a = {'alpha': float(f.x), 'beta': 0.0}
        if len(rows) >= SLOPE_MIN:
            g = minimize(lambda x: -loglik({'alpha': x[0], 'beta': x[1]}, rows, liq), [a['alpha'], 0.0],
                         method='Nelder-Mead', options={'xatol': 1e-3, 'fatol': 1e-3})
            a = {'alpha': float(g.x[0]), 'beta': float(g.x[1])}
        fs = [o['fair'] for o in rows]
        a = {**a, 'fair_min': float(min(fs)), 'fair_max': float(max(fs))}   # (applied only where our store has sold)
        res[kind] = a
        print(f'\n{kind}: x{adj(a, 1.0):.2f} the market model at fair, x{adj(a, 0.6):.2f} at 0.6 x fair '
              f'(alpha {a["alpha"]:.2f}, beta {a["beta"]:.2f}), {len(rows)} intervals')
        print(f'  {"r band":>10s} {"n":>4s} {"units":>6s} {"sold (mid)":>10s} {"market model":>12s} {"adjusted":>10s}')
        for lo, hi in ((0, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 2)):
            sel = [o for o in rows if lo <= o['r'] < hi]
            if not sel:
                continue
            e1 = sum(min(o['units'], float(or_simple.lam(liq[kind], kind, o['r'], o['fair'])) * o['T']) for o in sel)
            em = sum(min(o['units'], adj(a, o['r']) * float(or_simple.lam(liq[kind], kind, o['r'], o['fair'])) * o['T'])
                     for o in sel)
            print(f'  {lo:4.1f}-{hi:<4.1f} {len(sel):4d} {sum(o["units"] for o in sel):6d} '
                  f'{sum((o["lo"] + o["hi"]) / 2 for o in sel):10.1f} {e1:12.1f} {em:10.1f}')
    json.dump({'adj': res, 'n': len(obs), 'liq': or_simple.DEFAULT['liq'], 'bands': BANDS, 'rows': obs},
              open(OUT, 'w', encoding='utf-8'), indent=1)
    print(f'-> {OUT}')


if __name__ == '__main__':
    main()
