"""Web data for the website's Fair price tab (review/fair.html, served by review_server.py at /fair): every item's fair
price (fair_v3, the settled model) with its ±1 sigma band over the item's whole history, and every sale and quote seen.

    <repo>/.venv-research/Scripts/python <repo>/research/fairprice/export_fair.py [--out central/fair_web] [--step-min 10]
(research/optimize/refresh_scalp.py runs it after the caches are rebuilt; deploy/push_backtest.py fair copies it.)

The fair line is causal (each point uses only what was known before its time), with the model's constants fitted on
all the data up to the snapshot's end (this tab shows history, it doesn't backtest). Prices are mesos per item, not
logs. Writes (no seller names) items.json {"meta", "items"} and item/<key>.json in the Backtest/Scalp series format
(export_web.item_series: q, s, fair; buys / lots / fills empty) plus two tables: every sale ("sales") and every quote
("quotes", one row per offer: first and last seen), with channel and room. Written to a temporary folder, checked,
then swapped in (export_web.publish).
"""
import argparse
import gc
import multiprocessing
import os
import pickle
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(HERE, "harness"), RESEARCH, os.path.join(RESEARCH, "backtest")]
import mm_paths  # noqa: E402
import data as H  # noqa: E402  (the harness: every item's sales and quotes)
import fair_v3  # noqa: E402
import fair_simple  # noqa: E402
import export_web as W  # noqa: E402
import fair_store  # noqa: E402  (the frozen history, a group of items at a time)

OUT = os.path.join(mm_paths.WORK, "fair_web") if mm_paths.WORK else os.path.join(mm_paths.REPO, "central", "fair_web")
KIND_LABEL = {"s": "sold", "p": "partial", "f": "first sight"}


PERM = set()   # items the game server's data has shown permanent (H.permanent_items), set by main
EQUIP_FACTORS = os.path.join(mm_paths.REPO, "central", "equip_fair.pkl")
FACTORS = None   # the equipment step's (equip_factors), set by main
LABELS = None    # its labels: ({sale id: (factor, label)}, {listing id: (factor, label)}, {item: its normal copy}), set by main


def equip_factors():
    """The equipment step's copy factors and labels (owner, 2026-11-17: "merge this into maplemarket fairpricing model for
    equipments. so now the stat-adjusted toggle in fair price page accurately reflects that"; 2026-11-24: equip_value's
    labels removed): (({sale id: (factor, "ident")}, {listing id: (factor, "ident")}), labels), factor = the copy's fair
    / the item's clean normal price then, for the copies priced from 3+ identical sales (research/optimize/
    export_equip_deviation.py). From this snapshot, or from an earlier state of it (the equipment step runs every few
    hours, refresh_scalp.py --equip-every: the ids it priced are the same rows now; a copy read since has no factor yet
    and waits out of the line for the next run). (None, None) when they are of another snapshot: equipment items are
    drawn then as read, without copy details."""
    try:
        if not mm_paths.earlier_state(EQUIP_FACTORS, mm_paths.fingerprint()):
            print("equipment: no factors for this snapshot (export_equip_deviation.py not run on it): equipment items "
                  "drawn as read", flush=True)
            return None, None
        with open(EQUIP_FACTORS, "rb") as fh:
            d = pickle.load(fh)
        return (d["sale"], d["listing"]), d["labels"]
    except Exception as e:   # noqa: BLE001  (the tab is made either way)
        print(f"equipment: factors not read ({type(e).__name__}: {e}): equipment items drawn as read", flush=True)
        return None, None


def clean_equivalent(sales, quotes, q2l, keys):
    """The fair line's input for equipment: only copies priced from 3+ identical sales (owner, 2026-11-21: "only use
    copies with 3+ identical sales in the fair line"), each price brought to the item's clean normal copy (price /
    factor); every other equipment copy left out of the line (the tab's tables keep them). Other items as read."""
    by_sale, by_listing = FACTORS
    equip_keys = set(keys.key[(keys.category == "Equip") & (pd.to_numeric(keys.is_cash, errors="coerce") != 1)].astype(str))   # (NX is not equipment, as data._segment)
    out = []
    for df, f in ((sales, sales.sale_id.map(lambda i: by_sale.get(i, (np.nan, ""))[0] if by_sale.get(i, (0, ""))[1] == "ident" else np.nan)),
                  (quotes, quotes.quote_id.map(q2l).map(lambda i: by_listing.get(i, (np.nan, ""))[0] if by_listing.get(i, (0, ""))[1] == "ident" else np.nan))):
        f = f.to_numpy(float)
        m = np.isfinite(f) & (f > 0)
        equip = df.key.astype(str).isin(equip_keys).to_numpy()
        keep = m | ~equip
        df, m, f = df[keep].reset_index(drop=True), m[keep], f[keep]
        df.loc[m, "price_each"] = df.loc[m, "price_each"].to_numpy() / f[m]
        df.loc[m, "lp"] = df.loc[m, "lp"].to_numpy() - np.log10(f[m])
        out.append(df)
    return out

# The items by this many forked processes. A worker copies a page of the parent's memory when it touches an object on
# it, and reading a row's text touches it: with a string of its own on every quote row (the quote and lineage ids, 2.6 M
# and 1.7 M of them) each worker copied ~1 GB of the parent's 3.4 (2 workers 5.5 GB, 5 over 8 GB, killed, 2026-11-22).
# Those ids are numbers before the fork now (lean_for_workers), so the workers share the tables as they are.
WORKERS = int(os.environ.get("MM_FAIR_WORKERS", "8"))


def _map(fn, keys, chunk=4, fresh=False):
    """[fn(key) for key in keys], in order, by WORKERS forked processes where the OS forks (Windows: one by one). fn
    and all it reads (the model, the events) are the parent's, inherited at the fork. fresh: a new process for each
    chunk (a group of items' memory given back when it's done: 8 workers kept 300-400 MB each, 2026-11-23)."""
    if not hasattr(os, "fork") or WORKERS <= 1:
        return [fn(k) for k in keys]
    global _FN
    _FN = fn
    gc.freeze()   # (the parent's objects left out of the workers' garbage collection: their memory stays shared)
    with multiprocessing.get_context("fork").Pool(WORKERS, maxtasksperchild=1 if fresh else None) as pool:
        return pool.map(_call, keys, chunksize=chunk)


def keep_shared(tables):
    """The values of these {id: (factor, text)} tables, and what they hold, made immortal (CPython 3.12+: an immortal
    object's reference count is never written). A forked worker looks every copy's factor and label up in them, and
    each lookup counted a reference: a write, so the worker copied the page, 332 MB for a sixth of the items
    (2026-11-22). Returns False where it can't be done (an older Python): the workers then copy, and fewer are used."""
    import ctypes
    if sys.implementation.name != "cpython" or sys.version_info < (3, 12) or ctypes.sizeof(ctypes.c_void_p) != 8 or sys.byteorder != "little":
        return False
    for t in tables:
        for v in t.values():
            ctypes.memset(id(v), 0xFF, 4)        # (the low half of the count at its top: immortal, as None is)
            for x in v:
                if x is not None:
                    ctypes.memset(id(x), 0xFF, 4)
    return True


def lean_for_workers(ev_all, q2l, unreadable):
    """ev_all's quote ids as numbers (the same quotes under the same numbers in q2l and unreadable), and the columns with
    a text per row that the items don't read dropped: the quote table then holds no object of its own per row.
    Returns (q2l as an array: quote number -> listing id, unreadable re-keyed). What the items write is the same: no id
    of a quote is in it."""
    codes, uniq = pd.factorize(ev_all.quotes.quote_id)
    # (.copy(): each table as whole blocks. pandas puts a table's columns together at its first row lookup, and did
    #  so in every worker: a copy of the whole table each)
    ev_all.quotes = ev_all.quotes.assign(quote_id=codes).drop(columns=["lineage_id", "segment"], errors="ignore").copy()
    ev_all.sales = ev_all.sales.drop(columns=["segment"], errors="ignore").copy()
    code_of = {u: i for i, u in enumerate(uniq)}
    # (q2l as an array by quote number: a Series looked up by .map builds its hash table in every worker, 2.6 M entries)
    return q2l.reindex(uniq).values, {(code_of[a], b) for a, b in unreadable if a in code_of}


LIVE = None     # fair_store.update()'s live rows and keys, set by main
GROUPS = None   # every item's group (fair_simple), set by main


def _group_events(g, line=True, table=True):
    """Group g's events as main and write made them from the whole tables until 2026-11-23, each item's the same:
    (ev_all: every sale and reading; ev: the fair line's (permanent copies; equipment as its clean normal copy), None
    without line; q2l: each quote's last listing; unreadable: the (quote, time) of readings whose shop couldn't be read
    next). table=False: no ev_all nor unreadable (the line reads neither)."""
    sales, quotes = fair_store.group(LIVE, g)
    keys = LIVE.keys[fair_store._shard(LIVE.keys.item_id.values) == g].reset_index(drop=True)
    unreadable = ({(a, round(float(b), 7)) for a, b in quotes.loc[quotes.unread.values.astype(bool), ["quote_id", "t"]].values}
                  if table else None)
    # (a quote's listing: its copy's stats; its last reading's, over every reading of it)
    q2l = LIVE.q2l(pd.unique(quotes.quote_id.values))
    quotes = quotes.drop(columns=["unread", "scan_id"])
    import types
    ev_all = fair_v3.item_events(types.SimpleNamespace(sales=sales, quotes=quotes, keys=keys), equip_stats=False) if table else None
    ev = None
    if line:
        perm = types.SimpleNamespace(sales=sales[~H.timed_apart(sales, PERM)], quotes=quotes[~H.timed_apart(quotes, PERM)],
                                     keys=keys)
        if FACTORS:   # equipment's line: on each copy's clean-normal-equivalent price (the tab's tables keep the prices as read)
            perm.sales, perm.quotes = clean_equivalent(perm.sales, perm.quotes, q2l, keys)
        ev = fair_v3.item_events(perm, equip_stats=False)
    return ev_all, ev, q2l, unreadable


CORE = ("ts", "miss", "mesos", "ticks", "L", "T")   # (what the fair line keeps of an item: fair_simple's _state, predict,
                                                     #  path and the group sigma read only these)


def _cores(g):
    """{item key: fair_simple's _core} of group g's items (no sales: None)."""
    _, ev, _, _ = _group_events(g, table=False)
    m = fair_simple.FairModel(GROUPS, None).prepare(ev)
    out = {}
    for key in sorted({str(i) for i in LIVE.keys.item_id[fair_store._shard(LIVE.keys.item_id.values) == g]}):
        st = m._core(key)
        out[key] = None if st is None else {**{k: st[k] for k in CORE}, "sig": None}
    return out


class _Whole:
    t_known_max = None   # (the model's events: the whole snapshot, as the items' events)


def fit_model(groups, shards, t_fit):
    """fair_simple.FairModel(groups, None) fitted at t_fit on every item's events, each item's line worked out by the
    forked workers a group at a time: the same model, its lines the same numbers."""
    model = fair_simple.FairModel(groups, None)
    model.events = _Whole()
    for part in _map(_cores, shards, chunk=1, fresh=True):
        model._cache.update(part)
    for key in groups:   # (a traded item never seen: no line)
        model._cache.setdefault(str(key).split("|")[0], None)
    return model.fit(model.events, t_fit)


def _call(key):
    return _FN(key)


def kind_of(info):
    if info.get("is_cash"):
        return "NX"
    return "equipment" if info.get("category") == "Equip" else "stackable"


def write(tmp, model, step_min, gen, shards):
    """Every item's file and its row of items.json, a group of items at a time (_group_events: each item's events as
    from the whole tables). model: the fair line, every item's worked out (main)."""
    T = H.T_END
    W.EQUIP = LABELS   # (each copy's factor and stats label: the equipment step's; W.equip_details)
    group = {}   # (the group a worker is on: its ev_all, q2l, unreadable)

    def one(key):   # (an item's file, and its row in the table)
        ev_all, q2l, unreadable = group["ev_all"], group["q2l"], group["unreadable"]
        info = ev_all.info(key).to_dict()
        s = ev_all.sales_of(key).sort_values(["t_known", "sale_id"])
        q = ev_all.quotes_of(key).sort_values("t")
        # Time-limited copies (the game server's expires_at, 2026-11-15): another product than the permanent item, so
        # out of everything below (the fair line, the tables, the row's numbers) and listed on their own, flagged
        # (only for an item also seen permanent: one only ever time-limited is priced from those, H.permanent_items)
        st = s[H.timed_apart(s, PERM)] if "expires_at" in s else s.iloc[:0]
        qt = q[H.timed_apart(q, PERM)] if "expires_at" in q else q.iloc[:0]
        s, q = s.drop(st.index), q.drop(qt.index)
        q = q.assign(listing_id=q2l[q.quote_id.values])
        t_first = min([v for v in (s.t_known.min() if len(s) else np.nan, q.t.min() if len(q) else np.nan) if np.isfinite(v)], default=T)
        # fair line and band over the whole history
        fair = []
        p = model.path(key, t_first, T + 1e-6, step_min=step_min).astype(float)
        p = p[np.isfinite(p.fair_log10) & np.isfinite(p.sigma_log10)]
        fair = [[W.ms(t), W.rnd(10 ** fl), W.rnd(10 ** (fl - sg)), W.rnd(10 ** (fl + sg))]
                for t, fl, sg in zip(p.t, p.fair_log10, p.sigma_log10)]
        f_at = lambda ts: (10 ** np.asarray(model.predict(key, np.asarray(ts, float))[0], float)) if len(ts) else np.zeros(0)
        sf = f_at(s.t_known.values)
        flags = ["".join(x) for x in zip(np.where(s.quantity_assumed.values == 1, "a", ""), np.where(s.fat_finger.values == 1, "x", ""))]
        k = [W.KIND.get(v, v) for v in s.kind]
        src = "simple" if fair else None   # (every item by fair_simple, owner 2026-10-17)
        series = {
            "generated_ms": gen, "key": key, "name": info["item_name"], "fair_src": src,
            "q": [[W.ms(t), W.rnd(pe, 6), int(n)] for t, pe, n in zip(q.t, q.price_each, q.qty)],
            "s": [[W.ms(t), W.ms(sa) if pd.notna(sa) else None, W.rnd(pe, 6), int(n), kd, W.rnd(fv, 10), fl, 0, 0]
                  for t, sa, pe, n, kd, fv, fl in zip(s.t_known, s.t_after, s.price_each, s.quantity, k, sf, flags)],
            "fair": fair, "buys": [], "fills": [],
            # every sale: [seen, sold after, kind, price each, quantity, bundle, channel, room, fair then, flags]
            "sales": [[W.ms(t), W.ms(sa) if pd.notna(sa) else None, kd, W.rnd(pe, 6), int(n), int(b), int(ch), int(rm), W.rnd(fv, 6), fl]
                      for t, sa, kd, pe, n, b, ch, rm, fv, fl in zip(s.t_known, s.t_after, k, s.price_each, s.quantity, s.bundle_size,
                                                                    s.channel, s.room, sf, flags)],
        }
        # An offer is still up when its room hasn't been visited since its last reading (valid_until NaN, outcome
        # 'censored'); one whose shop was seen again but couldn't be read ('unreadable_next') is last seen at that
        # reading, not up forever (code review 2026-10-11: readings 17-89 h old counted as live; 48 items' "offers now" or
        # "ask now" changed).
        if len(q) and unreadable:
            gone = np.array([(a, round(float(b), 7)) in unreadable for a, b in zip(q.quote_id.values, q.t.values)])
            q = q.assign(valid_until=q.valid_until.where(~(q.valid_until.isna().values & gone), q.t))
        # every offer once: first seen, last seen (its last reading's validity), price each, quantity then, bundle, ch, rm
        offers = []
        if len(q):
            # (last seen: the offer's LATEST reading's validity, NaN = still up; max skipped NaN and showed a censored
            # offer read more than once as gone)
            g = q.groupby("quote_id", sort=False).agg(t0=("t", "min"), t1=("valid_until", lambda v: v.iloc[-1]), pe=("price_each", "last"),
                                                       n=("qty", "last"), b=("bundle_size", "last"), ch=("channel", "last"),
                                                       rm=("room", "last")).sort_values("t0")
            offers = [[W.ms(a), W.ms(z) if np.isfinite(z) else None, W.rnd(pe, 6), int(n), int(b), int(ch), int(rm)]
                      for a, z, pe, n, b, ch, rm in zip(g.t0, g.t1, g.pe, g.n, g.b, g.ch, g.rm)]
        series["quotes"] = offers
        # [seen, "sale" | "offer", price each, quantity, expires_at, ch, rm]: each time-limited sale, and each such offer once
        qt1 = qt.drop_duplicates("quote_id", keep="last") if len(qt) else qt
        series["timed"] = sorted([[W.ms(t), "sale", W.rnd(pe, 6), int(n), str(x), int(ch), int(rm)]
                                  for t, pe, n, x, ch, rm in zip(st.t_known, st.price_each, st.quantity, st.expires_at, st.channel, st.room)]
                                 + [[W.ms(t), "offer", W.rnd(pe, 6), int(n), str(x), int(ch), int(rm)]
                                    for t, pe, n, x, ch, rm in zip(qt1.t, qt1.price_each, qt1.qty, qt1.expires_at, qt1.channel, qt1.room)])
        eq = W.equip_details(key, q, s) if kind_of(info) == "equipment" else None   # (only equipment has copy details)
        if eq is not None:   # each copy's stats and factor: the chart's points, the sales table (same order as s) and offers
            series["eq"] = eq
            if FACTORS:   # each point priced from 3+ identical sales (1) or not (0): only those are drawn (owner, 2026-11-21)
                ok = lambda d, i: int(pd.notna(i) and d.get(int(i), (0, ""))[1] == "ident")
                eq["sp"] = [ok(FACTORS[0], i) for i in s.sale_id]
                eq["qp"] = [ok(FACTORS[1], i) for i in q.listing_id]
            if len(q):
                first = q.sort_values("t").drop_duplicates("quote_id").set_index("quote_id").listing_id
                oi = [W.EQUIP[1].get(int(first[x])) if pd.notna(first.get(x)) else None for x in g.index]
                eq["of"] = [W.rnd(i[0], 4) if i and i[0] is not None else None for i in oi]
                eq["od"] = [i[1] if i else None for i in oi]
        W.write_json(os.path.join(tmp, "item", W.item_file(key) + ".json"), series)
        # the item's row in the table
        f_now = f_at([T])[0] if fair else np.nan
        sg_now = float(p.sigma_log10.iloc[-1]) if fair else np.nan
        f_24 = f_at([T - 1])[0] if fair else np.nan
        d1 = s[s.t_known >= T - 1]
        live = q[q.valid_until.isna() | (q.valid_until >= T - 1e-9)] if len(q) else q   # (no later visit yet: still up)
        # Stock listed now, in days of sales (owner, 2026-10-17: "i really like this stock listed now (days of sales)
        # metric. add that into fair value tab"): the units of every offer still up (its latest reading's quantity), over
        # the units sold a day across the last 7 days (fewer if the item is newer; at least 1 day)
        listed = int(live.groupby("quote_id", sort=False).qty.last().sum()) if len(live) else 0
        # the cheapest ask now, in the fair price's own terms. Equipment: as the clean normal copy (price / factor), of
        # the copies the line is drawn from; the cheapest of every copy, scrolled and worse than normal ones too, stood
        # over 20% under the clean copy's fair for 225 of 552 items (2026-11-22)
        ask_now = W.rnd(live.price_each.min(), 6) if len(live) else None
        if eq is not None and FACTORS and len(live):
            fs = [FACTORS[1].get(int(i), (0, "")) if pd.notna(i) else (0, "") for i in live.listing_id]
            ce = [pe / f for pe, (f, src) in zip(live.price_each, fs) if src == "ident" and f > 0]
            ask_now = W.rnd(min(ce), 6) if ce else None
        span = min(7.0, max(1.0, float(T - s.t_known.iloc[0]))) if len(s) else 7.0
        per_day = float(s[s.t_known >= T - span].quantity.sum()) / span if len(s) else 0.0
        return {
            "key": key, "name": info["item_name"], "category": info.get("category"), "kind": kind_of(info),
            "fair": W.rnd(f_now, 6), "lo": W.rnd(f_now * 10 ** -sg_now, 6) if fair else None,
            "hi": W.rnd(f_now * 10 ** sg_now, 6) if fair else None,
            "sigma_pct": W.rnd(100 * (10 ** sg_now - 1), 3) if fair else None,
            "chg_24h": W.rnd(100 * (f_now / f_24 - 1), 3) if fair and np.isfinite(f_24) and f_24 > 0 else None,
            "sales": int(len(s)),
            "sales_24h": int(len(d1)), "units_24h": int(d1.quantity.sum()),
            "mesos_24h": int((d1.price_each * d1.quantity).sum()),
            "med_24h": W.rnd(float(np.median(d1.price_each)), 6) if len(d1) else None,
            "last_sale": W.ms(s.t_known.iloc[-1]) if len(s) else None,
            "last_price": W.rnd(s.price_each.iloc[-1], 6) if len(s) else None,
            "offers_now": int(live.quote_id.nunique()) if len(live) else 0,
            "ask_now": ask_now,
            "listed_now": listed,
            "listed_days": W.rnd(listed / per_day, 4) if per_day > 0 else None,
            "first_seen": W.ms(t_first),
            "timed": len(series["timed"]),   # time-limited copies' sales and offers, not in the fair price
        }
    shared = keep_shared([t for t in (W.EQUIP[:2] if W.EQUIP else ()) if isinstance(t, dict)])   # (FACTORS: main's)
    global WORKERS
    if not shared:
        WORKERS = min(WORKERS, 2)   # (each copies ~1 GB then: 2 workers 5.5 GB, 5 over 8 GB, 2026-11-22)
    def rows_of(g):
        ev_all, _, q2l, unreadable = _group_events(g, line=False)
        q2l, unreadable = lean_for_workers(ev_all, q2l, unreadable)
        group.update(ev_all=ev_all, q2l=q2l, unreadable=unreadable)
        return [one(key) for key in ev_all.all_keys()]
    # (each group's rows; items.json in key order, as the whole tables' keys)
    rows = sorted((r for part in _map(rows_of, shards, chunk=1, fresh=True) for r in part), key=lambda r: r["key"])
    meta = {"generated_ms": gen, "snapshot_ms": W.ms(T), "fair_model": "simple, every item (owner 2026-10-17; equipment: readings without stats included; since 2026-11-21 only copies priced from 3+ identical sales, each brought to the item's clean normal copy by the equipment model); S the weighted median of the item's sales, each sale once, a sale weighing half as much as the one H sales newer, H = max(5, a tenth of the last 24 h's sales); raw 0.8 S + 0.2 A, every item; smoothed with ALPHA 0.25 (owner 2026-11-19); sigma the item's own, both sides (half the 16th-84th percentile gap of its last 50 sales' misses; owner 2026-11-15), its group's only under 10 sales (causal: each hour from the 3 days of the group's sales before it)",
            "first_ms": min((r["first_seen"] for r in rows), default=W.ms(T)),
            "n_priced": sum(r["fair"] is not None for r in rows)}
    W.write_json(os.path.join(tmp, "items.json"), {"meta": meta, "items": rows})
    return len(rows), meta["n_priced"]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--step-min", type=float, default=10.0, help="minutes between points of the fair line")
    ap.add_argument("--swap", choices=("dir", "link"), default="dir")
    args = ap.parse_args(argv)
    t0 = time.time()
    # Owner, 2026-10-12: every reading, equipment read without its stats too (it isn't hovered since 2026-10-11: the
    # tab's equipment had stopped updating), and no stat adjustment as the baseline: the fair line on the prices as
    # they were. This tab's own events (data.KEEP_NOSTATS), never the shared cache (the feed and backtests keep theirs).
    H.KEEP_NOSTATS = True
    H.KEEP_SCROLLED = True   # (in the totals and tables; the line and dots: only 3+ copies, clean_equivalent / eq.sp)
    H.KEEP_TIMED = True   # (listed on the tab, flagged; the fair price is from the permanent copies only)
    # (owner, 2026-11-23: the history frozen, only what's new or can still change made again; a group of items at a time)
    global PERM, FACTORS, LABELS, LIVE, GROUPS
    LIVE = fair_store.update()
    PERM = LIVE.perm
    FACTORS, LABELS = equip_factors()
    gc.collect()
    keep_shared([t for t in (FACTORS or ()) if isinstance(t, dict)])
    # Every item by fair_simple (owner, 2026-10-17: "move all items to fair_simple methodology"; until then the items we
    # don't trade by fair_v3): the traded ones in their groups (stat scrolls, NX: the feed's), the others grouped by kind
    # for their sigma_group. No fitted constants: every point uses only what was known before it, so a refresh adds the
    # new data's points and never moves the past (sigma_group causal, fair_simple.SG_STEP).
    groups = fair_simple.traded_groups()
    items = LIVE.keys.drop_duplicates("item_id")   # (each item's info: its first key's, as fair_v3.item_events)
    for iid, cat, cash in zip(items.item_id.tolist(), items.category.tolist(), items.is_cash.tolist()):
        k = str(iid)
        if k not in groups:
            groups[k] = "other " + kind_of({"category": cat, "is_cash": cash})
    GROUPS = groups
    shards = sorted({int(g) for g in fair_store._shard(LIVE.keys.item_id.values)})
    model = fit_model(groups, shards, H.T_END + 1e-6)
    gen = int(time.time() * 1000)
    n, priced = W.publish(args.out, args.swap, lambda tmp: write(tmp, model, args.step_min, gen, shards))
    print(f"fair export: {n} items ({priced} priced) -> {args.out} in {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main()
