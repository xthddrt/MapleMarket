"""Web data for the website's Backtest tab (review/backtest.html, served by review_server.py at /backtest).

    <repo>/.venv/bin/python <repo>/research/backtest/export_web.py
        [--out central/backtest_web]   where to write (default: MM_WORK/backtest_web when MM_WORK is set, else
                                       central/backtest_web, MARKET_ROOT locally)
        [--source scalp|outputs]       scalp (default): run the Scalp strategy (research/optimize/strategy.py) on
                                       the latest 12 h with unlimited slots, exactly the Scalp tab's recent
                                       window run, so the two tabs agree; outputs: read a run.py run's files
        [--outputs research/backtest/outputs]   (--source outputs) the backtest run to read
        [--context-h 24]               hours before the test window kept for context (owner, 2026-10-11; was 12)
        [--swap dir|link]              how the finished folder replaces --out (see swap_in; link: the server)
        [--allow-fair-drift]           publish even when the chart's fair line differs from the run's (> 1e-6)

Writes (no seller names: only times, prices, quantities and the backtest's own numbers) to a temporary folder next
to --out; every check runs on it, and only then is it swapped in (a failure leaves --out as it was):
    items.json        {"meta": {...}, "items": [one row per item key of the run, and per key with sales in the test
                      window that isn't in it (no backtest numbers)]}
    item/<file>.json  one item's time series (file = item_file(key)): quote observations, sales, the fair line
                      with its +-1 sigma band, our buys, our listing asks per lot, our fills. Each file carries the
                      export's generated_ms (the page reloads items.json when they differ).

Times are unix milliseconds (julian day - 2440587.5) x 86 400 000. Prices are mesos per item.

Market edge (round_trips; the owner's definition, 2026-10-10, made optimal: review 1.4), per item, over the test
window's sales (all kinds, recorded quantities, fat fingers too), in time order (seen_at, then sale id), with fair =
the chart's fair just before each sale's seen_at (predict uses only what was known strictly before): the most a
perfect trader could have made buying units that printed below fair and selling them where a later sale printed
above fair, after the 3% fee (sell price x 0.97 - buy price per matched unit), each sale's units used at most once.
It is solved exactly (a heap with "takeover" entries: a later, higher sale can take a unit already matched to an
earlier one), not greedily; the earlier greedy match was a lower bound (14% low over the Backtest tab).
capture = our realized / market edge (None when market edge is 0). Sold-on-first-sight quantities are often
assumed (1 bundle) and their time is when they were seen; equipment is one item over all stat rolls. Sales the
model can't price are left out (mkt_unpriced).
Our edge (our trades): sum over our buys of (fair at the buy - price paid each) x units, plus sum over our fills of
(our ask - fair at the fill's t, the sale's seen_at) x units; signed, gross (before the 3% fee, which is in realized
and net). A buy or fill the model can't price is left out (meta.our_edge_unpriced).

The fair line is fair_v3 (research/fairprice), evaluated every 10 minutes and at its own event times
(FairModel.path); with --source scalp it is the very object the run decided with (fitted on data before the
window's start). It is checked against the values the run recorded at its decision times (meta.fair_check): a
difference above 1e-6 stops the export unless --allow-fair-drift (then the page flags it). Keys the model can't price
get the run's recorded points instead (fair_src "history"), or no line.
"""
import argparse
import heapq
import json
import math
import os
import re
import shutil
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(HERE)
if RESEARCH not in sys.path:
    sys.path.append(RESEARCH)
import mm_paths  # noqa: E402  (REPO, MM_WORK)

REPO = mm_paths.REPO
FAIRPRICE = os.path.join(RESEARCH, "fairprice")
OPTIMIZE = os.path.join(RESEARCH, "optimize")
OUT = os.path.join(mm_paths.WORK, "backtest_web") if mm_paths.WORK else os.path.join(REPO, "central", "backtest_web")
JD_UNIX = 2440587.5
DAY_MS = 86_400_000
KIND = {"sold": "s", "partial": "p", "sold_on_first_sight": "f", "partial_on_first_sight": "pf"}   # (pf: 2026-11-15, sales.py)
FEE = 0.03   # the market's sales fee, as in the backtest (fee=0.03)
FAIR_TOL = 1e-6   # the chart's fair line may differ from the run's recorded values by at most this (relative)
AT_FAIR = 1e-9    # a sale within this (relative) of fair is AT fair: neither below nor above it (market edge). fair_v3
                  # can equal an observed price (e.g. 15,000) up to float noise; without this the side such a sale
                  # took depended on the 12th digit, and the published file (fair to 10 digits) disagreed with it
EDGE_DEF = ("Market edge: the most a perfect trader could have made in the test window by buying units that real "
            "sales printed below fair and selling them where later real sales printed above fair, after the 3% fee "
            "(sell price x 0.97 - buy price per unit), each sale's units used once. It is the exact best matching (a "
            "later, higher sale can take a unit from an earlier one), not a greedy one. Fair is the chart's fair line "
            "just before each sale was seen. Capture = our realized / market edge.")
EDGE_CAVEATS = ("Caveats: equipment counts all stat rolls as one item, so a match can pair a bad roll with a good one. "
                "Sold-on-first-sight quantities are often assumed (1 bundle), so volumes and edges are lower bounds, "
                "and their time is when they were seen, not when they sold.")
OUR_EDGE_DEF = ("Our edge (the backtest's trades) = the sum over our buys of (fair at the buy - price paid each) x units, "
                "plus the sum over our fills of (our ask - fair at the fill) x units; signed (a buy above fair or a sell "
                "below it counts against us) and gross, before the 3% fee. Realized: sold units' ask after the fee minus "
                "their price paid. Net: realized plus the unsold units at the end mark minus their cost. J: realized "
                "plus min(0, end mark - cost) for the unsold units (the Scalp tab's J).")


def round_trips(times, ids, prices, qtys, fairs, fee=FEE):
    """The market edge over one item's sales (see the module docstring), solved exactly: (edge, matched units,
    per-sale matched units, per-sale edge earned on its sell side), in the order given.

    A sale below fair is a unit pile one could have bought ([cost = its price, units, buy index, -1]). A sale above
    fair with net = price x (1 - fee) takes the cheapest entries while net - cost > 0: a pile entry is a new round
    trip; an entry [cost = an earlier sale j's net, units, buy, j] moves those units from j to this sale (gain net -
    net_j). Each matched unit then becomes a takeover entry at this sale's net. This is the exact maximum of the
    time-ordered matching (checked against a linear program: research/optimize/test_strategy.py)."""
    n = len(times)
    order = sorted(range(n), key=lambda i: (times[i], ids[i]))
    heap, seq = [], 0                       # [cost, seq, units, buy index, sell index (-1: none yet), buy price]
    edge, units = 0.0, 0.0
    matched, earned = [0.0] * n, [0.0] * n
    for i in order:
        p, q, f = prices[i], qtys[i], fairs[i]
        if not (np.isfinite(f) and np.isfinite(p)) or q <= 0:
            continue
        if p < f * (1 - AT_FAIR):
            heapq.heappush(heap, [float(p), seq, float(q), i, -1, float(p)])
            seq += 1
        elif p > f * (1 + AT_FAIR):
            net, left, took = p * (1 - fee), float(q), []
            while left > 1e-12 and heap and net - heap[0][0] > 0:
                top = heap[0]
                cost, _, avail, b, j, bp = top
                m = min(left, avail)
                if j < 0:                   # a new round trip
                    matched[b] += m
                    units += m
                else:                       # m units of the earlier sale j move to this one
                    matched[j] -= m
                    earned[j] -= m * (cost - bp)
                matched[i] += m
                earned[i] += m * (net - bp)
                edge += m * (net - cost)
                left -= m
                top[2] -= m
                if top[2] <= 1e-12:
                    heapq.heappop(heap)
                took.append((m, b, bp))
            for m, b, bp in took:
                heapq.heappush(heap, [net, seq, m, b, i, bp])
                seq += 1
    return edge, units, matched, earned


def item_file(key):
    """The file name of a key's series: item_ids as they are; a stat-bucketed key (v1, '1442004|+') spelled
    with letters ('1442004_p'). review_server.backtest_file does the same and accepts nothing else."""
    k = str(key)
    m = re.fullmatch(r"(\d{1,9})(?:\|([-0+]))?", k)
    if not m:
        raise ValueError(f"unexpected key {k!r}")
    return m.group(1) + ({"-": "_m", "0": "_0", "+": "_p"}[m.group(2)] if m.group(2) else "")


def ms(jd):
    return None if jd is None or not np.isfinite(jd) else int(round((float(jd) - JD_UNIX) * DAY_MS))


def rnd(x, sig=4):
    """x to sig significant digits (whole mesos at and above 10^sig), None for NaN."""
    if x is None:
        return None
    x = float(x)
    if not math.isfinite(x):
        return None
    if x == 0:
        return 0
    d = max(0, sig - 1 - int(math.floor(math.log10(abs(x)))))
    v = round(x, d)
    return int(v) if d == 0 or v == int(v) else v


def num(row, col, sig=6):
    """A column of a row, rounded, or None when the column is missing (read the outputs defensively)."""
    return rnd(row[col], sig) if col in row.index and pd.notna(row[col]) else None


# ------------------------------------------------------------------ publishing (shared with export_scalp.py)
def _alive(pid):
    if sys.platform == "win32":
        import ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        h = k32.OpenProcess(0x1000, False, int(pid))   # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ctypes.get_last_error() == 5        # access denied: it runs (another user's); else: no such process
        try:
            code = ctypes.c_ulong()
            return not k32.GetExitCodeProcess(h, ctypes.byref(code)) or code.value == 259   # STILL_ACTIVE
        finally:
            k32.CloseHandle(h)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def clean_leftovers(out):
    """Remove what a killed export left next to out: <out>.tmp<pid>, <out>.old<pid> and .<out>.link<pid> of a pid
    that no longer runs (review 2.7). Returns the names removed."""
    parent, base = os.path.split(os.path.abspath(out))
    pat = re.compile(rf"(?:{re.escape(base)}\.(?:tmp|old)|\.{re.escape(base)}\.link)(\d+)")
    gone = []
    for d in os.listdir(parent) if os.path.isdir(parent) else []:
        m = pat.fullmatch(d)
        if not m or _alive(int(m.group(1))):
            continue
        p = os.path.join(parent, d)
        if os.path.islink(p) or os.path.isfile(p):
            os.remove(p)
        else:
            shutil.rmtree(p, ignore_errors=True)
        gone.append(d)
    return gone


def swap_in(tmp, out, how):
    """Put the finished folder tmp at out (the server never reads half a copy). how: "dir" (this PC): the old
    folder is renamed away and the new one renamed in; "link" (the server): tmp becomes <out>.v<time> next to out
    and the symlink out is switched to it in one rename (atomic); the version before stays for requests already
    reading it, older ones are removed."""
    if how == "dir":
        old = out + f".old{os.getpid()}"
        if os.path.exists(out):
            os.replace(out, old)
        try:
            os.replace(tmp, out)
        except OSError:
            if os.path.exists(old) and not os.path.exists(out):
                os.replace(old, out)
            raise
        shutil.rmtree(old, ignore_errors=True)
        return
    parent, base = os.path.split(os.path.abspath(out))
    stem, n = f"{base}.v{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}", 0
    ver = stem
    while os.path.lexists(os.path.join(parent, ver)):   # (two exports by one process within a second)
        n += 1
        ver = f"{stem}-{n}"
    os.replace(tmp, os.path.join(parent, ver))
    link = os.path.join(parent, f".{base}.link{os.getpid()}")
    if os.path.lexists(link):
        os.remove(link)
    os.symlink(ver, link)                        # relative: the folder next to it
    prev = os.readlink(out) if os.path.islink(out) else None
    if os.path.isdir(out) and not os.path.islink(out):
        # the first time: a real folder is there (copied by deploy/push_backtest.py); a moment without one
        old = os.path.join(parent, f"{base}.old{os.getpid()}")
        os.replace(out, old)
        os.replace(link, out)
        shutil.rmtree(old, ignore_errors=True)
    else:
        os.replace(link, out)                    # rename(2) of a symlink over a symlink: atomic
    for d in os.listdir(parent):                 # older versions (the one just replaced stays, for open requests)
        if d.startswith(base + ".v") and d not in (ver, prev) and not os.path.islink(os.path.join(parent, d)):
            shutil.rmtree(os.path.join(parent, d), ignore_errors=True)


def check_folder(folder):
    """An export folder is complete: items.json has generated_ms, every row's item file exists and carries the same
    generated_ms, and there is no other item file. Raises AssertionError (explicitly: also under python -O)."""
    with open(os.path.join(folder, "items.json"), encoding="utf-8") as fh:
        d = json.load(fh)
    gen = d["meta"].get("generated_ms")
    if not gen:
        raise AssertionError("items.json has no generated_ms")
    want = {item_file(r["key"]) + ".json" for r in d["items"]}
    have = set(os.listdir(os.path.join(folder, "item")))
    if want != have:
        raise AssertionError(f"item files and items.json differ: {len(want - have)} missing, {len(have - want)} extra")
    tag = f'{{"generated_ms":{gen},'.encode()
    for f in have:
        with open(os.path.join(folder, "item", f), "rb") as fh:
            if fh.read(len(tag)) != tag:
                raise AssertionError(f"item/{f} is not from this export (generated_ms)")
    return len(have)


def publish(out, how, write):
    """write(tmp) fills a fresh temporary folder next to out (tmp/item exists) and runs every check, raising on a
    failure; then the folder is checked (check_folder) and only then swapped in. On any failure the temporary
    folder is removed and out stays as it was (review 2.2 / 2.9). Returns write's result."""
    out = os.path.abspath(out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    gone = clean_leftovers(out)
    if gone:
        print(f"removed leftovers of killed exports: {', '.join(gone)}", flush=True)
    tmp = f"{out}.tmp{os.getpid()}"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(os.path.join(tmp, "item"))
    try:
        result = write(tmp)
        check_folder(tmp)
    except BaseException:   # leave no half-written folder behind (the old out stays as it was)
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    try:
        swap_in(tmp, out, how)
    except BaseException:   # (not swapped in: no temporary folder left behind either)
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return result


def write_json(path, obj):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, separators=(",", ":"), ensure_ascii=False)


# ------------------------------------------------------------------ one item's series
def read_params(outputs):
    """The default run's parameters and window from run_log.txt (None where it doesn't say)."""
    params, window = {}, None
    path = os.path.join(outputs, "run_log.txt")
    if not os.path.exists(path):
        return params, window
    text = open(path, encoding="utf-8").read()
    m = re.search(r"window \[([\d.]+),\s*([\d.]+)\]", text)
    if m:
        window = (float(m.group(1)), float(m.group(2)))
    m = re.search(r"^default run:.*?config:\s*(.*)$", text, re.M)
    if m:
        for part in m.group(1).split(", "):
            k, _, v = part.partition("=")
            if k.strip():
                params[k.strip()] = v.strip()
    m = re.search(r"^market-maker backtest run, ([^;(]+?)\s*(?:\(([^)]*)\))?;", text, re.M)
    if m:
        params["_run_at"], params["_spec"] = m.group(1).strip(), (m.group(2) or "").strip()
    return params, window


def fair_model_name(trades, epochs, params):
    for df in (trades, epochs):
        if "fair_src" in df.columns and df.fair_src.notna().any():
            return str(df.fair_src.dropna().mode().iloc[0])
    return params.get("fair") or ("v3" if os.path.exists(os.path.join(FAIRPRICE, "fair_v3.py")) else "v2")


def load_model(name):
    mod = {"v2": "fair_v2", "v3": "fair_v3", "simple": "fair_simple"}.get(name)
    if mod is None or not os.path.exists(os.path.join(FAIRPRICE, mod + ".py")):
        return None
    if FAIRPRICE not in sys.path:
        sys.path.insert(0, FAIRPRICE)
    import importlib
    return importlib.import_module(mod).FairModel.from_db()


def read_csv(outputs, name, **kw):
    path = os.path.join(outputs, name)
    return pd.read_csv(path, dtype={"key": str}, low_memory=False, **kw) if os.path.exists(path) else pd.DataFrame()


EQUIP = None   # equip_value.copy_labels of the snapshot, set by load_equip_labels(): equipment details in the item files


def load_equip_labels():
    """Every regular-equipment copy's stats label and factor (equip_value.copy_labels), for item_series (owner,
    2026-10-11: the tabs show each copy's stats and fair, not one price for all copies)."""
    global EQUIP
    import sqlite3
    if REPO not in sys.path:
        sys.path.insert(0, REPO)
    import equip_value
    EQUIP = equip_value.copy_labels(sqlite3.connect(mm_paths.ro_uri(), uri=True))


def equip_details(key, q, s):
    """series["eq"] for a regular-equipment item (None otherwise): the typical copy in words and, parallel to the
    series' q and s lists (same order), each point's copy factor (None: not known) and stats label. q needs listing_id,
    s sale_id."""
    if EQUIP is None:
        return None
    by_sale, by_listing, typical = EQUIP
    try:
        iid = int(str(key).split("|")[0])
    except ValueError:
        return None
    lid = q["listing_id"] if "listing_id" in q else pd.Series([None] * len(q), index=q.index)
    qi = [by_listing.get(int(x)) if pd.notna(x) else None for x in lid]
    si = [by_sale.get(int(x)) for x in (s["sale_id"] if "sale_id" in s else [])]
    if iid not in typical and not any(qi) and not any(si):
        return None
    f = lambda i: rnd(i[0], 4) if i and i[0] is not None else None
    return {"typical": typical.get(iid), "qf": [f(i) for i in qi], "qd": [i[1] if i else None for i in qi],
            "sf": [f(i) for i in si], "sd": [i[1] if i else None for i in si]}


def item_series(key, name, model, fair_name, run_fair, c0, w0, w1, step_min, q, s, kb, kf, ke, hf=None,
                generated_ms=None, lot_end=None):
    """One item's chart series (the item/<key>.json dict) and its numbers. q: its quote observations (t,
    price_each, quantity); s: its sales (_t = seen_at, sale_id, sold_after, price_each, quantity, kind,
    quantity_assumed, fat_finger); kb / kf: our buys / fills (t, lot_id, ...; a fill's t is its credit time); ke: our
    lots' epochs (lot_id, start, ask); hf: the run's recorded fair values (key, t, fair, sigma_log10, fair_src).
    Everything from c0 on is drawn; the market edge and our edge count the window [w0, w1]. generated_ms: the
    export's stamp (the file's first field). lot_end(lot_id): the end of the run a lot belongs to (default w1).
    Shared by export_web.py (the Backtest tab) and research/optimize/export_scalp.py (the Scalp tab)."""
    worst, checked = 0.0, 0

    def chart_fair(times):
        times = np.asarray(times, float)
        if model is None or not len(times):
            return np.full(len(times), np.nan)
        fl, _ = model.predict(key, times)
        return 10 ** np.asarray(fl, float)
    # --- the fair line
    fair, src = [], None
    if model is not None:
        p = model.path(key, c0, w1 + 1e-6, step_min=step_min).astype(float)
        p = p[np.isfinite(p.fair_log10) & np.isfinite(p.sigma_log10)]
        if len(p):
            src = fair_name
            fair = [[ms(t), rnd(10 ** fl), rnd(10 ** (fl - s)), rnd(10 ** (fl + s))]
                    for t, fl, s in zip(p.t, p.fair_log10, p.sigma_log10)]
            h = hf
            if fair_name == run_fair and h is not None and len(h) and "fair_src" in h and (h.fair_src == fair_name).any():
                h = h[h.fair_src == fair_name]
                fl, _ = model.predict(key, h.t.values.astype(float))
                ok = np.isfinite(fl) & (h.fair.values > 0)
                if ok.any():
                    worst = max(worst, float(np.max(np.abs(10 ** fl[ok] / h.fair.values[ok] - 1))))
                    checked += int(ok.sum())
    if not fair and hf is not None and len(hf):   # the model can't price it: the run's own recorded values
        h = hf.sort_values("t")
        h = h[(h.t >= c0) & np.isfinite(h.fair) & np.isfinite(h.sigma_log10)]
        if len(h):
            src = "history"
            fair = [[ms(t), rnd(v), rnd(v * 10 ** -s), rnd(v * 10 ** s)] for t, v, s in zip(h.t, h.fair, h.sigma_log10)]
    # --- market observations (no seller names, no shop places)
    q = q.sort_values("t")
    s = s.sort_values(["_t", "sale_id"] if "sale_id" in s else "_t")
    qty_q = q["quantity"] if "quantity" in q else pd.Series(1, index=q.index)
    # market edge: the best matching over the window's sales, against fair just before each was seen
    col0 = lambda c, d: s[c] if c in s else pd.Series(d, index=s.index)
    sf = chart_fair(s._t.values)
    inw = ((s._t >= w0) & (s._t <= w1)).values
    mkt_unpriced = int((inw & ~np.isfinite(sf)).sum())
    wi = np.flatnonzero(inw)
    mkt, munits, mq, me = round_trips(s._t.values[wi].tolist(), col0("sale_id", 0).values[wi].tolist(),
                                      s.price_each.values[wi].astype(float).tolist(), s.quantity.values[wi].tolist(),
                                      sf[wi].tolist())
    matched_q, matched_e = np.zeros(len(s)), np.zeros(len(s))
    matched_q[wi], matched_e[wi] = mq, me
    flags = ["".join(x) for x in zip(np.where(col0("quantity_assumed", 0).values == 1, "a", ""),
                                     np.where(col0("fat_finger", 0).values == 1, "x", ""))]
    series = {
        "generated_ms": generated_ms, "key": key, "name": name, "fair_src": src,
        "q": [[ms(t), rnd(pe, 6), int(n)] for t, pe, n in zip(q.t, q.price_each, qty_q)],
        # [seen_at, sold_after, price each, quantity, kind, fair at seen_at, flags: a = quantity assumed,
        #  x = fat finger, units matched in a round trip (as the buy below fair, or the sell above), edge earned as the sell]
        "s": [[ms(t), ms(sa) if pd.notna(sa) else None, rnd(pe, 6), int(n), KIND.get(kd, kd), rnd(fv, 10), fl,
               rnd(mu, 6), rnd(mg, 6)]
              for t, sa, pe, n, kd, fv, fl, mu, mg in zip(s._t, col0("sold_after", np.nan), s.price_each, s.quantity,
                                                          s.kind, sf, flags, matched_q, matched_e)],
        "fair": fair,
        "buys": [], "lots": [], "fills": [],
    }
    eq = equip_details(key, q, s)
    if eq is not None:
        series["eq"] = eq
    by_l = EQUIP[1] if EQUIP is not None and eq is not None else {}
    kb = kb.sort_values("t")
    kf = kf.sort_values("t")
    fb, ff = chart_fair(kb.t.values), chart_fair(kf.t.values)
    eb = (fb - kb.price_each.values) * kb.units.values
    es = (kf.ask.values - ff) * kf.units.values if len(kf) else np.zeros(0)
    unpriced = int((~np.isfinite(eb)).sum() + (~np.isfinite(es)).sum())
    buy_edge, sell_edge = float(np.nansum(eb)), float(np.nansum(es))
    for (_, b), fc, e in zip(kb.iterrows(), fb, eb):
        series["buys"].append({"fair_chart": rnd(fc, 5), "edge": rnd(e, 6), "t": ms(b.t), "lot": b.lot_id, "price": num(b, "price_each"), "units": num(b, "units"),
                               "fair": num(b, "fair", 5), "sigma": num(b, "sigma", 3), "threshold": num(b, "threshold", 5),
                               "next_best": num(b, "next_best"), "planned_ask": num(b, "planned_ask"),
                               "floor": num(b, "floor", 5), "ch": num(b, "ch"), "lot_pnl": num(b, "lot_pnl", 7),
                               **({"cf": num(b, "copy_factor", 4),
                                   "stats": (by_l.get(int(b.listing_id)) or (None, None))[1] if pd.notna(b.get("listing_id")) else None}
                                  if eq is not None else {})})
    lot_cf = {x["lot"]: x.get("cf") for x in series["buys"]}
    for (_, x), fc, e in zip(kf.iterrows(), ff, es):
        series["fills"].append({"fair_chart": rnd(fc, 5), "edge": rnd(e, 6), "t": ms(x.t), "lot": x.lot_id, "ask": num(x, "ask"), "units": num(x, "units"),
                                "pnl": num(x, "pnl", 7), "kind": KIND.get(x.get("sale_kind"), x.get("sale_kind")),
                                "k": num(x, "k_cheaper"), "p_fill": num(x, "p_fill", 3),
                                **({"cf": lot_cf.get(x.lot_id)} if eq is not None else {}),
                                "sale_after": ms(x.sale_sold_after) if "sale_sold_after" in x and pd.notna(x.sale_sold_after) else None})
    # --- our asks: each epoch runs to the next one, or to the lot's sell-out (its last fill), or its run's end
    for lot, g in ke.groupby("lot_id") if len(ke) else []:
        g = g.sort_values("start")
        bought = kb[kb.lot_id == lot].units.sum()
        lf = kf[kf.lot_id == lot]
        lend = w1 if lot_end is None else lot_end(lot)
        end = lf.t.max() if len(lf) and lf.units.sum() >= bought - 1e-9 else lend
        starts = list(g.start) + [end]
        series["lots"].append({"lot": lot, "sold_out": bool(end < lend), "epochs": [
            [ms(a), ms(max(a, e)), rnd(ask, 6), num(r, "k_cheaper"), num(r, "p_fill", 3)]
            for (a, e, ask), (_, r) in zip(zip(starts[:-1], starts[1:], g.ask), g.iterrows())]})
    return series, dict(fair_src=src, fair_worst=worst, fair_checked=checked, mkt_edge=mkt, matched_units=munits,
                        mkt_unpriced=mkt_unpriced, our_buy_edge=buy_edge, our_sell_edge=sell_edge, our_unpriced=unpriced,
                        fair_end=float(chart_fair([w1])[0]))


# ------------------------------------------------------------------ the two sources
def collect_outputs(args):
    """A run.py run's files (--source outputs)."""
    items = read_csv(args.outputs, "items_default.csv")
    trades = read_csv(args.outputs, "trades_default.csv")
    epochs = read_csv(args.outputs, "epochs_default.csv")
    sales = read_csv(args.outputs, "history_sales.csv.gz")
    quotes = read_csv(args.outputs, "history_quotes.csv.gz")
    hfair = read_csv(args.outputs, "history_fair.csv.gz")
    if "placeholder" in quotes:   # price >= 10M a bundle: never in any statistic, never lifted (engine.PLACEHOLDER)
        quotes = quotes[quotes.placeholder != 1]
    params, window = read_params(args.outputs)
    if window is None:   # the engine's own constants
        sys.path.insert(0, HERE)
        import engine
        window = (engine.T_START, engine.T_END)
    run_fair = fair_model_name(trades, epochs, params)   # what the run decided with
    model = load_model(args.fair)
    sales = sales.assign(_t=sales.get("seen_at", sales.get("t_known")))
    return dict(items=items, buys=trades[trades.event == "buy"] if "event" in trades else trades.iloc[0:0],
                fills=trades[trades.event == "fill"] if "event" in trades else trades.iloc[0:0], epochs=epochs,
                sales=sales, quotes=quotes, hfair=hfair, window=window, model=model, fair_name=args.fair,
                run_fair=run_fair, run_at=params.pop("_run_at", None), spec=params.pop("_spec", None),
                params={k: (ms(float(v)) if k in ("buy_start", "buy_end") and re.fullmatch(r"[\d.]+", v) else v)
                        for k, v in params.items()},
                label="Market-maker backtest (research/backtest/run.py, default run)", extra_meta={})


def market_frames(data):
    """The market observations of engine.load_data()'s data, universe rows only (as the engine), no seller names:
    (sales: _t = seen_at, key, sale_id, sold_after, price_each, quantity, kind, quantity_assumed, fat_finger,
    item_name, group; quotes: key, t, price_each, quantity)."""
    su = data["sales"][data["sales"].universe.notna()]
    sales = pd.DataFrame(dict(key=su.key, _t=su.t_seen, sale_id=su.id, sold_after=su.t_after, price_each=su.price_each,
                              quantity=su.quantity, kind=su.kind, quantity_assumed=su.quantity_assumed,
                              fat_finger=su.fat_finger.astype(int), item_name=su.item_name, group=su.universe))
    eu = data["ev"][data["ev"].universe.notna() & ~data["ev"].placeholder]
    quotes = pd.DataFrame(dict(key=eu.key, t=eu.t, price_each=eu.price_each, quantity=eu.qty_items,
                               listing_id=eu.listing_id))   # (listing_id: equipment details, equip_details)
    return sales, quotes


def scalp_params(cfgs, table):
    """The parameter chips both tabs show for a Scalp run (strings; the fill table and fair fit times are shown
    with the windows)."""
    import engine
    import strategy as ST
    p = {**{k: str(v) for k, v in {**ST.PRICING, **ST.FILL}.items()}, "fee": str(engine.DEFAULT["fee"]),
         "reprice_min": str(ST.PRICING.get("reprice_min", engine.DEFAULT["reprice_min"])), "fair": ST.FAIR,
         "units_cap_x12h_volume_min_1": str(ST.CAP_FRAC),
         **{f"{x}_{kd.replace(' ', '_')}": str(v if x == "a" else v * ST.SELL_FRAC) for kd, v in ST.B_KIND.items()
            for x in ("a", "b")}}
    return p


def collect_scalp(args):
    """The Scalp strategy on the last 24 h as one run (strategy.BACKTEST_WINDOW; owner, 2026-10-11), unlimited slots
    (--source scalp). If that window isn't measurable yet (no fill table fitted before its start), the recent 12 h."""
    sys.path.insert(0, HERE)
    sys.path.insert(0, OPTIMIZE)
    import engine
    import strategy as ST
    wname = ST.BACKTEST_WINDOW[0]
    try:
        ST.load_table(wname)
    except ST.NotMeasurable as e:
        print(f"the {ST.BACKTEST_WINDOW[1]} isn't measurable ({e}): the recent 12 h instead", flush=True)
        wname = "recent"
    name, label, w0, w1, hours = ST.window(wname)
    data = engine.load_data(key_start=w0)
    kind, stack = ST.kinds(data)
    sales, quotes = market_frames(data)
    load_equip_labels()
    data["sales"] = data["ev"] = None          # (memory: the runs read only the per-key structures)
    model = engine.warm_fair_model(ST.FAIR, data, t_fit=w0)
    res = ST.run_window(data, wname, kind, record=True)
    items = res["items"].assign(kind=lambda x: x.key.map(kind), J=lambda x: x.net_mark_le_cost)
    items["a"] = items.kind.map(ST.B_KIND)
    items["b"] = items.a * ST.SELL_FRAC   # (the label only: the run sells at fair x 10^(b sigma), SELL_FRAC 0 = at fair)
    table = ST.load_table(wname)
    print(f"scalp run, {label}: {len(res['buys'])} buys, J {items.J.sum():,.0f}, realized {items.realized.sum():,.0f}",
          flush=True)
    return dict(items=items, buys=res["buys"], fills=res["fills"].assign(t=res["fills"].t_credit)
                if len(res["fills"]) else res["fills"].assign(t=[]), epochs=res["epochs"], sales=sales, quotes=quotes,
                hfair=res["fair"], window=(w0, w1), model=model, fair_name=ST.FAIR, run_fair=ST.FAIR, run_at=None, spec=None,
                params=scalp_params(res["cfg"], table),
                label=f"Scalp strategy on the {label} (unlimited slots, one run)" + (
                    f": the same run as the Scalp tab's {label} window" if wname in [w[0] for w in ST.WINDOWS] else ""),
                extra_meta={"source": "scalp", "kinds": {k: int((items.kind == k).sum()) for k in ST.KINDS},
                            "fill_table": {"cutoff_ms": ms(table["cutoff"]), "labels": table["labels"],
                                           "p": [rnd(x, 3) for x in table["p"]], "thin_bins": table["thin_bins"]}})


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--source", choices=("scalp", "outputs"), default="scalp")
    ap.add_argument("--outputs", default=os.path.join(HERE, "outputs"))
    ap.add_argument("--context-h", type=float, default=24.0)
    ap.add_argument("--step-min", type=float, default=10.0)
    ap.add_argument("--fair", default="v3" if os.path.exists(os.path.join(FAIRPRICE, "fair_v3.py")) else "v2",
                    help="(--source outputs) the fair model drawn on the chart (default fair_v3, the owner's model; "
                         "the page warns when the backtest run decided with another one)")
    ap.add_argument("--swap", choices=("dir", "link"), default="dir")
    ap.add_argument("--allow-fair-drift", action="store_true",
                    help="publish even when the chart's fair line differs from the run's recorded values")
    args = ap.parse_args(argv)
    t0 = time.time()
    X = collect_scalp(args) if args.source == "scalp" else collect_outputs(args)
    print(f"fair model: {X['fair_name']}, run's: {X['run_fair']} ({'loaded' if X['model'] else 'not available'}); "
          f"{time.time() - t0:.0f} s", flush=True)
    res = publish(args.out, args.swap, lambda tmp: write(args, tmp, X))
    print(f"{res['n']} items -> {args.out} ({res['size'] / 1e6:.1f} MB of item files, largest {res['largest'] / 1e3:.0f} "
          f"kB); fair check: {res['checked']} recorded values, max relative difference {res['worst']:.2e}; "
          f"market edge {res['mkt_edge']:,.0f}; {time.time() - t0:.0f} s")


def write(args, tmp, X):
    """Every item file and items.json into tmp; raises when the fair check fails (unless --allow-fair-drift)."""
    gen = int(time.time() * 1000)
    w0, w1 = X["window"]
    c0 = w0 - args.context_h / 24
    items, buys, fills, epochs, sales, quotes, hfair = (X[k] for k in ("items", "buys", "fills", "epochs", "sales",
                                                                        "quotes", "hfair"))
    model, fair_name, run_fair = X["model"], X["fair_name"], X["run_fair"]
    win_sales = sales[(sales._t >= w0) & (sales._t <= w1)]
    win_quotes = quotes[(quotes.t >= w0) & (quotes.t <= w1)]
    vol = win_sales.assign(m=win_sales.price_each * win_sales.quantity).groupby("key").agg(
        vol_units=("quantity", "sum"), vol_mesos=("m", "sum"), n_sales=("quantity", "size"),
        med_price=("price_each", "median"))
    nq = win_quotes.groupby("key").size()
    sales_by = {k: g for k, g in sales[(sales._t >= c0) & (sales._t <= w1)].groupby("key")}
    quotes_by = {k: g for k, g in quotes[(quotes.t >= c0) & (quotes.t <= w1)].groupby("key")}
    hfair_by = {k: g for k, g in hfair.groupby("key")} if len(hfair) else {}
    buys_by = {k: g for k, g in buys.groupby("key")} if len(buys) else {}
    fills_by = {k: g for k, g in fills.groupby("key")} if len(fills) else {}
    epochs_by = {k: g for k, g in epochs.groupby("key")} if len(epochs) else {}

    rows, worst, checked, unpriced, mkt_unpriced, size, largest = [], 0.0, 0, 0, 0, 0, 0
    # keys with sales in the window but no liftable quote (not in the run): market numbers only
    extra = win_sales[~win_sales.key.isin(set(items.key.astype(str)))].groupby("key").agg(
        name=("item_name", "first"), group=("group", "first")).reset_index() if "group" in win_sales else pd.DataFrame()
    all_items = pd.concat([items, extra], ignore_index=True) if len(extra) else items
    for _, it in all_items.iterrows():
        key = str(it.key)
        series, x = item_series(key, it.get("name"), model, fair_name, run_fair, c0, w0, w1, args.step_min,
                                quotes_by.get(key, quotes.iloc[0:0]), sales_by.get(key, sales.iloc[0:0]),
                                buys_by.get(key, buys.iloc[0:0]), fills_by.get(key, fills.iloc[0:0]),
                                epochs_by.get(key, epochs.iloc[0:0]), hfair_by.get(key), generated_ms=gen)
        src, mkt, munits, buy_edge, sell_edge = x["fair_src"], x["mkt_edge"], x["matched_units"], x["our_buy_edge"], x["our_sell_edge"]
        worst, checked = max(worst, x["fair_worst"]), checked + x["fair_checked"]
        unpriced, mkt_unpriced = unpriced + x["our_unpriced"], mkt_unpriced + x["mkt_unpriced"]
        col = lambda c: it[c] if c in it.index and pd.notna(it[c]) else None
        if col("kind") is not None:
            series["kind"], series["a"], series["b"] = col("kind"), col("a"), col("b")
        path = os.path.join(tmp, "item", item_file(key) + ".json")
        write_json(path, series)
        size, largest = size + os.path.getsize(path), max(largest, os.path.getsize(path))
        v = vol.loc[key] if key in vol.index else None
        rows.append({
            "key": key, "name": col("name"), "category": col("group") or col("category"),
            "kind": col("kind"), "a": col("a"), "b": col("b"),
            "mkt_edge": rnd(mkt, 7), "matched_units": rnd(munits, 6),
            "capture": rnd((col("realized") or 0) / mkt, 4) if mkt > 0 else None,
            "our_edge": rnd(buy_edge + sell_edge, 7), "our_buy_edge": rnd(buy_edge, 7), "our_sell_edge": rnd(sell_edge, 7),
            "in_run": bool(col("buys") is not None),
            "vol_units": int(v.vol_units) if v is not None else 0,
            "vol_mesos": rnd(v.vol_mesos, 7) if v is not None else 0,
            "fair_end": rnd(x["fair_end"]),   # the chart's fair at the window end
            "med_price": rnd(v.med_price, 6) if v is not None else None,
            "sales": int(v.n_sales) if v is not None else 0, "quotes": int(nq.get(key, 0)),
            "buys": int(col("buys") or 0), "bought": rnd(col("units_bought") or 0, 6), "sold": rnd(col("units_sold") or 0, 6),
            "sell_through": rnd(col("sell_through"), 3), "cost": rnd(col("cost_bought") or 0, 7),
            "roi": rnd(col("net") / col("cost_bought"), 5) if col("buys") and (col("cost_bought") or 0) > 0 else None,
            "realized": rnd(col("realized") or 0, 7), "net": rnd(col("net") or 0, 7),
            "J": rnd(col("J"), 7) if col("buys") else None, "fair_src": src,
        })
    drift = worst > FAIR_TOL
    if drift and not args.allow_fair_drift:
        raise SystemExit(f"fair check failed: the chart's fair line differs from the run's recorded values by up to "
                         f"{worst:.2e} (> {FAIR_TOL:g}); --allow-fair-drift publishes anyway (the page flags it)")
    tot = lambda c: rnd(sum(r[c] or 0 for r in rows), 8)
    meta = {
        "generated_ms": gen, "snapshot_ms": ms(w1), "window_ms": [ms(w0), ms(w1)],
        "context_ms": ms(c0), "run_at": X["run_at"], "spec": X["spec"], "label": X["label"], "params": X["params"],
        "fair_model": fair_name, "run_fair_model": run_fair, "fair_step_min": args.step_min,
        "fair_check": {"points": checked, "max_rel_diff": worst, "tolerance": FAIR_TOL, "drift": drift},
        "edge_definition": EDGE_DEF, "edge_caveats": EDGE_CAVEATS, "our_edge_definition": OUR_EDGE_DEF,
        "mkt_unpriced": mkt_unpriced, "our_edge_unpriced": unpriced, "extra_items": len(extra),
        "totals": {c: tot(c) for c in ("mkt_edge", "matched_units", "our_edge", "our_buy_edge", "our_sell_edge",
                                       "vol_units", "buys", "bought", "sold", "cost", "realized", "net", "J",
                                       "vol_mesos")},
        **X["extra_meta"],
    }
    write_json(os.path.join(tmp, "items.json"), {"meta": meta, "items": rows})
    return dict(n=len(rows), size=size, largest=largest, checked=checked, worst=worst,
                mkt_edge=meta["totals"]["mkt_edge"])


if __name__ == "__main__":
    main()
