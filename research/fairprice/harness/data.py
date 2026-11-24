"""Event streams per item key for fair-price forecasters (read-only on research.db).

    import sys; sys.path.insert(0, '<repo>/research/fairprice/harness')
    from data import load_events, T_END, T_START
    ev = load_events()                 # cached in harness/cache/events.pkl (first build ~15 s)
    s = ev.sales_of('4000021')         # DataFrame, time-ordered by t_known
    q = ev.quotes_of('4000021')        # DataFrame, time-ordered by t
    a = ev.sales_arrays('4000021')     # dict of numpy arrays (fast path)

Everything is in log10(price per item) ("lp") and julian days.

SALES (ev.sales, one row per recorded sale)
    sale_id, key, item_id, t_known (= julianday(seen_at): the sale is KNOWN from then on, never earlier),
    t_after (= julianday(sold_after), NaN if unknown; it sold in [t_after, t_known]; do not use it as
    a knowledge time), lp, price_each, kind (sold / partial / sold_on_first_sight), seen (1 = sold or
    partial, i.e. the sale was seen happening), quantity, quantity_assumed (1 = one bundle assumed:
    a lower bound), bundle_size, channel, room, category, is_cash, segment, main_delta (regular
    equipment only), fat_finger (running and causal: > 10x off the median of the key's sales known
    strictly earlier, >= 3 of them; flagged sales are not added to that running history).
    Dropped: the sales counted twice (mm_paths.duplicate_sales: a shop listing compared twice, found by
    content, not by id: 26087/26088 in the 2026-10-10 research.db, 46676/46677 in research_s1.db), regular
    equipment without stats or scrolled (the equipment model prices those), time-limited copies (expires_at;
    KEEP_TIMED), rows without an item_id. Kept (owner, 2026-11-18: "no nothing should be dropped. and for
    rechargables it is just price per 1 unit. the charge amount doesn't matter"; until then dropped): pets, and
    rechargeable stars/bullets (item_id // 10000 in 207, 233), priced per set: a listing is one unit at its full
    price, whatever its charge (recharge_unit).

QUOTES (ev.quotes, one row per OBSERVATION of an unsold listing row at a usable scan)
    obs_id (= listing_id), key, item_id, t (scan time: known from then on), valid_until (when this
    reading was superseded: the shop's next look, or the complete room crawl that found the shop
    gone; NaN = never superseded within the snapshot), lp, price_each, bundle_size, qty (items
    available), qty_bundles, quote_id (= session_id:position, stable inside one shop listing),
    lineage_id (carries the quote across relists/reprices), shop_session, channel, room, liftable,
    segment, main_delta.
    IMPORTANT: valid_until is itself information that only becomes known AT valid_until. At time t
    a reading is in the book iff t_obs < t and not (valid_until < t). Never use valid_until > t to
    "know" a reading will survive. ev.truncate(t) masks it for you (valid_until >= t -> NaN).
    Dropped: regular equipment without stats or scrolled, time-limited copies, rows without an item_id. Kept (owner,
    2026-11-18: "i think no ask should be treated as placeholders they are all valid asks"; until then an ask of
    10,000,000 or more a bundle was dropped as a placeholder): every ask, pets, rechargeables (one set a unit). Next-look outcome columns of quote_book are
    deliberately not exposed (they are future information).

KEYS (ev.keys, one row per key; static attributes only, nothing computed from the future)
    key, item_id, item_name, category, is_cash, item_type, segment, bucket ('' or '-', '0', '+').
    Segment: 'Cash/NX' (is_cash = 1: Cash items and NX equipment), 'Equip' (regular equipment),
    'Etc', 'Use', 'Setup'. Key = item_id, or item_id|sign(main stat delta) for regular equipment
    (research/deepdive/item_identity/item_key.py). ev.keys_of_item(item_id) lists the buckets of one
    item_id for pooling (hedonic links).

CACHES (code review 2.3): every cache here is stamped with the snapshot's fingerprint (mm_paths.fingerprint:
real path, last scan, row counts, content sums, MM_LEAN, keying) plus the cache's own version, in
<cache>.stamp.json. A cache whose stamp is missing or differs is rebuilt (cached() below; the reason goes
to stderr), so a cache from another snapshot, a lean/full mix-up or a half-finished refresh never loads.
"""
import bisect
import os
import pickle
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(os.path.dirname(HERE))
if RESEARCH not in sys.path:
    sys.path.append(RESEARCH)
import mm_paths  # noqa: E402  (REPO, the snapshot, MM_WORK / MM_DB / MM_TAG)

REPO = mm_paths.REPO
_TAG = mm_paths.TAG
CACHE = os.path.join(mm_paths.work_dir(HERE, 'harness'), 'cache' + ('_' + _TAG if _TAG else ''), 'events.pkl')   # MM_TAG
QUOTE_EVENTS = os.path.join(mm_paths.work_dir(os.path.join(RESEARCH, 'deepdive', 'quotes'), 'quotes'),   # (= quote_book.
                            'quote_events.store.pkl' + ('.' + _TAG if _TAG else ''))                  #  store_path())
T_END = mm_paths.last_scan_jd()      # last scan of the snapshot, read from it (was 2461324.2639930556 for the 2026-10-10 12:20 snapshot)
T_START = T_END - 0.5                # test window [T_START, T_END]
T_CUTOFF = T_START                   # hyperparameters may only use what is known before this
ONE_SECOND = 1.0 / 86400
N_DOUBLE_COUNT = 0                   # sales counted twice, as far as known (mm_paths.duplicate_sales checks it): none since sales.py
                                     # finds a later visit under a misread seller name (2026-10-11; were 3, then 11)
EVENTS_VERSION = 'events v5'         # bump when _build changes what it writes (v5: screen-era ids of a shared name onto the server's, same_item_ids; v2: duplicates found by content; v3: no
                                     # sale flagged fat-finger, FAT_FINGER; v4: time-limited copies left out, scrolls
                                     # that took from the game server's data, expires_at)
FAT_FINGER = False   # owner, 2026-10-17: every sale is real ("it is always justified ... make sure there is no sales data that
                     # is dropped out of fair pricing formula"): no sale flagged, so none is left out anywhere (fair_v3,
                     # the eligibility counts) nor crossed out on the Fair tab. True: the >10x flag below, as before
SEGMENTS = ('Etc', 'Use', 'Cash/NX', 'Equip', 'Setup')

sys.path.insert(0, os.path.join(RESEARCH, 'deepdive', 'item_identity'))


def _segment(category, is_cash):
    cat = np.asarray(category, dtype=object)
    cash = np.asarray(pd.to_numeric(is_cash, errors='coerce'), dtype=float) == 1
    return np.where(cash, 'Cash/NX', np.where(cat == 'Equip', 'Equip', cat))


def _running_fat_finger(keys, t, lp):
    """Causal fat-finger flag: |lp - median(earlier unflagged sales of the key)| > 1 (10x), with at least
    3 of them, using only sales known STRICTLY before (sales seen in the same scan don't see each other).
    Off (FAT_FINGER False, owner 2026-10-17): no sale flagged."""
    if not FAT_FINGER:
        return np.zeros(len(t), dtype=bool)
    order = np.lexsort((t, keys))
    flag = np.zeros(len(t), dtype=bool)
    k_s, t_s, lp_s = keys[order], t[order], lp[order]
    start = 0
    n = len(order)
    while start < n:
        end = start
        while end < n and k_s[end] == k_s[start]:
            end += 1
        hist, n_hist, nan_seen = [], 0, False   # (sorted; NaN kept out of it but counted, as np.median would)
        i = start
        while i < end:
            j = i
            while j < end and t_s[j] == t_s[i]:
                j += 1
            med = None
            if n_hist >= 3:
                h = len(hist)
                med = np.nan if nan_seen else (hist[h // 2] if h % 2 else (hist[h // 2 - 1] + hist[h // 2]) / 2)
            add = []
            for m in range(i, j):
                if med is not None and abs(lp_s[m] - med) > 1:
                    flag[order[m]] = True
                else:
                    add.append(lp_s[m])
            for v in add:
                n_hist += 1
                if v != v:
                    nan_seen = True
                else:
                    bisect.insort(hist, float(v))
            i = j
        start = end
    return flag


_FP = {}


def fingerprint(what):
    """The snapshot's fingerprint (computed once per process) plus what the cache is (its version), for
    mm_paths.stamp_pickle / check_stamp."""
    if 'db' not in _FP:
        _FP['db'] = mm_paths.fingerprint(mm_paths.DB)
    return {**_FP['db'], 'cache': what}


def cached(path, what, build, rebuild=False, load=pd.read_pickle, dump=None):
    """A pickle cache stamped with fingerprint(what): loaded when its stamp matches, else build()-t, written
    atomically (tmp + os.replace) and stamped. dump(obj, path) writes it (default pandas.to_pickle)."""
    fp = fingerprint(what)
    if not rebuild and mm_paths.check_stamp(path, fp):
        return load(path)
    if os.path.exists(path) and not rebuild:
        d = mm_paths.stamp_diff(path, fp)
        why = 'no stamp' if d is None else ', '.join(sorted(d))[:200]
        print(f'stale cache ({why}): rebuilding {path}', file=sys.stderr)
    obj = build()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f'{path}.tmp{os.getpid()}'
    try:
        (dump or (lambda o, p: pd.to_pickle(o, p)))(obj, tmp)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    mm_paths.stamp_pickle(path, fp)
    return obj


def _quote_events_id():
    """Which quote events' store the events are built from (size, mtime_ns; None when missing): part of events.pkl's
    stamp, so a later quote_book.py rebuild (e.g. after an in-place correction) also makes events.pkl stale."""
    if not os.path.exists(QUOTE_EVENTS):
        return None
    st = os.stat(QUOTE_EVENTS)
    return [st.st_size, st.st_mtime_ns]


def events_what():
    """What events.pkl's stamp records besides the snapshot: EVENTS_VERSION and the quote events' store it is from."""
    return {'version': EVENTS_VERSION, 'quote_events': _quote_events_id()}


def check_quote_events():
    """The quote events' store must carry this snapshot's stamp (quote_book.py --pkl-only writes it), as the engine checks
    (engine._check_quote_events_stamp). Raise, not assert: holds under -O."""
    fp = mm_paths.fingerprint(mm_paths.DB)
    if not mm_paths.check_stamp(QUOTE_EVENTS, fp):
        d = mm_paths.stamp_diff(QUOTE_EVENTS, fp)
        why = ('missing' if not os.path.exists(QUOTE_EVENTS) else 'not stamped' if d is None
               else 'stamp differs: ' + ', '.join(sorted(d))[:200])
        raise AssertionError(f'{QUOTE_EVENTS} is not stamped for {mm_paths.DB} ({why}): rebuild it with the same '
                             'MM_DB / MM_TAG / MM_LEAN: python research/deepdive/quotes/quote_book.py --pkl-only')


KEEP_NOSTATS = False   # equipment read without its stats kept (owner, 2026-10-12, the website's Fair tab only:
                       # equipment isn't hovered since 2026-10-11, so every new reading of it has none and the tab's
                       # equipment stopped updating; export_fair.py builds its own events with this on, never the cache)
KEEP_SCROLLED = False  # scrolled equipment kept (owner, 2026-11-21, the website's Fair tab only: its totals count every
                       # sale and offer; its line and dots only the copies the equipment model prices from 3+ identical sales)
KEEP_TIMED = False     # time-limited copies (expires_at, from the game server's data, 2026-11-15) kept: for an item
                       # that also comes permanent they are another product, so never in its fair price; export_fair.py
                       # keeps them to list them (permanent_items says which items that is)


def permanent_items(db_path=None):
    """The items the game server's data has shown permanent (a listing with listed_quantity, i.e. server data, and no
    expires_at): only for these is a time-limited copy another product, set apart. An item only ever seen time-limited
    is priced from those copies, they are the item: on 2026-11-15, 13 NX items (hair/face coupons, Item Megaphone,
    Water of Life, Safety Charm) came only time-limited and none both ways. Empty on a snapshot without the columns."""
    import sqlite3
    db = sqlite3.connect(f"file:{db_path or mm_paths.DB}?mode=ro", uri=True)
    try:
        have = {r[1] for r in db.execute("PRAGMA table_info(listings)")}
        if not {"listed_quantity", "expires_at"} <= have:
            return set()
        return {r[0] for r in db.execute("SELECT DISTINCT item_id FROM listings WHERE listed_quantity IS NOT NULL "
                                         "AND expires_at IS NULL AND item_id IS NOT NULL")}
    finally:
        db.close()


def timed_apart(df, perm):
    """Rows of df (with item_id, expires_at) that are time-limited copies of an item also seen permanent."""
    return df.expires_at.notna() & df.item_id.isin(perm)


MIN_SERVER_READINGS = 20   # same_item_ids: a name the server's data showed at least this often


def name_id_counts(db, after=0, upto=None):
    """{(item name, item id, read from the server's data): listings} of the listings with after < id <= upto (all of
    them by default). They add up: the counts to one listing plus those after it are the whole table's."""
    return {(name, iid, server): n for name, iid, server, n in db.execute(
        "SELECT item_name, item_id, raw_price LIKE '%(server data)', count(*) FROM listings WHERE item_id IS NOT NULL "
        "AND id > ?" + ("" if upto is None else f" AND id <= {int(upto)}") + " GROUP BY 1, 2, 3", (after,))}


def same_item_ids(db_path=None, counts=None):
    """{screen-era id: the server's id} (owner, 2026-11-19: "White Label Ring 1112100 ... no more sales and quotes data
    since nov 15 ... that looks like a bug"): a name several game items share, read from the screen before the server's
    data (2026-11-15), was given the first id that fit (shop_reader.set_game_item: "which of the same-named items it is
    doesn't matter", owner 2026-10-10), e.g. White Label Ring 1112100; the server's data has shown only 1112222 for it
    since. Mapped: an id the server's data never showed, of a name it showed under exactly one id, at least
    MIN_SERVER_READINGS times. 2026-11-19: White Label Ring, Item Megaphone, Megaphone, Super Megaphone."""
    import sqlite3
    db = sqlite3.connect(f"file:{db_path or mm_paths.DB}?mode=ro", uri=True)
    try:
        shared = {r[0] for r in db.execute("SELECT name FROM game_items GROUP BY name HAVING count(*) > 1")}
        seen, n_srv = {}, {}      # name -> ({server ids}, {screen ids}); name -> the server's readings of it
        for (name, iid, server), n in (name_id_counts(db) if counts is None else counts).items():
            if name in shared:
                seen.setdefault(name, (set(), set()))[0 if server else 1].add(iid)
                n_srv[name] = n_srv.get(name, 0) + (n if server else 0)
    finally:
        db.close()
    every_server = set().union(*(a for a, _ in seen.values())) if seen else set()
    # (MIN_SERVER_READINGS: Red Bennis Chainmail, the server's one reading 1041042 (a female top), the screen's 1040035
    #  (the male one): too little to say the screen's were the other)
    return {old: next(iter(srv)) for name, (srv, scr) in seen.items() if len(srv) == 1
            and n_srv[name] >= MIN_SERVER_READINGS for old in scr - every_server}


def onto_server_ids(df, ids):
    """df with its item_id (and key, which starts with it) moved by same_item_ids()."""
    hit = df.item_id.isin(list(ids))
    if not hit.any():
        return df
    df = df.copy()
    old = df.loc[hit, 'item_id'].astype(int)
    new = old.map(ids)
    df.loc[hit, 'key'] = [str(n) + str(k)[len(str(o)):] for k, o, n in zip(df.loc[hit, 'key'], old, new)]
    df.loc[hit, 'item_id'] = new.values
    return df


def recharge_unit(df, price, qty):
    """Rechargeable stars and bullets one set a unit (owner, 2026-11-18: "for rechargables it is just price per 1 unit.
    the charge amount doesn't matter"): price_each = the listing's or sale's full price, bundle_size 1, and the quantity
    in sets (a listing holds one: its 'quantity' is its charge). A part-used set sells as a full one (it is recharged):
    Steely Throwing Knives, 631 stars 10,999,999, 1,000 stars 11,999,999."""
    r = df.recharge.fillna(False).astype(bool).values
    if not r.any():
        return df
    df = df.copy()
    df.loc[r, "price_each"] = df.loc[r, price].astype(float)
    df.loc[r, qty] = 1
    df.loc[r, "bundle_size"] = 1
    if "qty_bundles" in df:
        df.loc[r, "qty_bundles"] = 1
    return df


KEYED_VERSION = 1
KEYED_SETTLED_H = 6.0     # the last hours are keyed again at each build (a scan can still be left out, a late upload land)
QK = ['listing_id', 'key', 'main_delta', 'recharge', 'equip_nostats', 'scrolled', 'item_type', 'expires_at']
KEYED = os.path.join(os.path.dirname(CACHE), 'keyed.pkl')
LISTINGS_AGAIN = 50_000   # same_item_ids' counts are kept to this many listings before the last


def _keyed_check(db, cut):
    """What the kept rows rest on, read from the snapshot as it is now: the usable scans and the sales before cut, the
    game's items. Equal to what it was when they were kept = they are the rows a whole build would make."""
    import hashlib
    import load
    h = hashlib.sha256()
    for row in db.execute("SELECT * FROM game_items ORDER BY item_id, name"):
        h.update(repr(row).encode())
    return {"scans": list(db.execute(f"SELECT COUNT(*), TOTAL(s.id), TOTAL(julianday(s.scanned_at)) FROM scans s WHERE {load.USABLE} "
                                     "AND julianday(s.scanned_at) < ?", (cut,)).fetchone()),
            "sales": list(db.execute("SELECT COUNT(*), TOTAL(id), TOTAL(unit_price), TOTAL(quantity), TOTAL(listing_id) FROM sales "
                                     "WHERE julianday(seen_at) < ?", (cut,)).fetchone()),
            "game_items": h.hexdigest()}


def _keyed():
    """(item_key.keyed's sales, its quotes' key columns QK, same_item_ids): each row's key is its own (the listing, the
    game's item), so the rows of scans and sales from before the last build's cut are kept (KEYED) and only the later
    ones are read and keyed again: 6 h of them, not 13 days (37 + 10 + 7 of the build's 54 s were reading every row
    again, 2026-11-22). Kept only while _keyed_check says they are what a whole build would make, and not across a
    whole copy of the database (deploy/fetch_central.py: rows changed in place)."""
    import sqlite3
    import eligibility
    import item_key
    import load
    if mm_paths.LEAN:   # (the server's lean build, 2 GB of memory: nothing kept, as before)
        s, q = item_key.keyed(lean=True)
        return s, q[QK], same_item_ids()
    db = sqlite3.connect(mm_paths.ro_uri(), uri=True)
    try:
        sig = {"version": KEYED_VERSION, "lean": bool(mm_paths.LEAN), "db": os.path.realpath(mm_paths.DB)}
        old, why = None, "no rows kept yet"
        whole = os.path.join(mm_paths.REPO, "central", "central.db.whole")
        if os.path.exists(KEYED):
            if os.path.exists(whole) and os.path.getmtime(whole) > os.path.getmtime(KEYED):
                why = "the database was copied whole since"
            else:
                try:
                    old = pd.read_pickle(KEYED)
                except Exception as e:   # noqa: BLE001  (a file cut short: the whole build)
                    old, why = None, f"{type(e).__name__}: {e}"
                if old is not None and (old.get("sig") != sig or not old["cut"] <= T_END
                                        or _keyed_check(db, old["cut"]) != old["check"]):
                    old, why = None, "the rows before the cut are not what they were"
        if old is not None:
            try:
                s2, q2 = item_key.keyed(lean=False, since=old["cut"], flags=False)
                s, qk = pd.concat([old["s"], s2], ignore_index=True), pd.concat([old["qk"], q2[QK + ["t"]]], ignore_index=True)
                for df, was in ((s, old["s"]), (qk, old["qk"])):   # (a column's type as the whole table's: a part's own can differ)
                    for c in was.columns:
                        if df[c].dtype != was[c].dtype:
                            df[c] = df[c].astype(was[c].dtype)
                s = s.sort_values("id", kind="stable").reset_index(drop=True)   # (the order a whole read has: by sale id)
                print(f"keyed rows: {len(old['s']):,} sales and {len(old['qk']):,} readings kept, {len(s2):,} and {len(q2):,} keyed "
                      f"again (from {(T_END - old['cut']) * 24:.1f} h before the end)", file=sys.stderr)
                counts_to, counts = old["counts_to"], old["counts"]
                del s2, q2
            except Exception as e:   # noqa: BLE001  (the two parts don't fit together: the whole build)
                old, why = None, f"{type(e).__name__}: {e}"
        if old is None:
            print(f"keyed rows: all read again ({why})", file=sys.stderr)
            s, q = item_key.keyed(lean=False, flags=False)
            qk = q[QK + ["t"]]
            del q                     # (memory: the rest of it isn't used)
            top = db.execute("SELECT MAX(id) FROM listings").fetchone()[0] or 0
            counts_to, counts = max(top - LISTINGS_AGAIN, 0), None
        counts_kept = name_id_counts(db, upto=counts_to) if counts is None else counts
        counts_all = dict(counts_kept)
        for k, n in name_id_counts(db, after=counts_to).items():
            counts_all[k] = counts_all.get(k, 0) + n
        ids = same_item_ids(counts=counts_all)
        cut = T_END - KEYED_SETTLED_H / 24
        top = db.execute("SELECT MAX(id) FROM listings").fetchone()[0] or 0
        new_to = max(top - LISTINGS_AGAIN, counts_to)
        if new_to > counts_to:
            for k, n in name_id_counts(db, after=counts_to, upto=new_to).items():
                counts_kept[k] = counts_kept.get(k, 0) + n
        keep = {"sig": sig, "cut": cut, "check": _keyed_check(db, cut), "s": s[s.t_seen < cut].reset_index(drop=True),
                "qk": qk[qk.t < cut].reset_index(drop=True), "counts": counts_kept, "counts_to": new_to}
    finally:
        db.close()
    os.makedirs(os.path.dirname(KEYED), exist_ok=True)
    tmp = f"{KEYED}.tmp{os.getpid()}"
    try:
        pd.to_pickle(keep, tmp)
        os.replace(tmp, KEYED)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    s = eligibility.running_median_flags(s)
    s["in_test"] = s["t_seen"] >= load.T_TEST
    return s, qk[QK], ids


def _build():
    check_quote_events()      # before anything is built from it (verifier follow-up to review 2.3)
    s, qk, ids = _keyed()
    perm = permanent_items()

    # ---------------- sales (the double count by content: sale ids are renumbered between snapshots)
    # (owner, 2026-10-12: an unexpected double count stopped the feed for 1.5 h. A twin that matches its kept sale is
    # dropped and the feed carries on, flagged at once; a twin that differs still raises in duplicate_sales)
    dup = mm_paths.duplicate_sales(mm_paths.DB)
    print(f'double-counted sales dropped: {dup}', file=sys.stderr)
    if len(dup) != N_DOUBLE_COUNT:
        _alert('double_count', f'{len(dup)} sale(s) counted twice (expected {N_DOUBLE_COUNT}): {dup}; dropped, the feed '
                               'carries on. sales.py needs a fix (the pairs: research/mm_paths.duplicate_sales).')
    print(f'screen-era ids onto the server\'s: {ids}', file=sys.stderr)
    sales, s_k = _sales_frame(s, ids, perm, dup)
    del s

    # ---------------- quotes: quote_book observations + the stat-bucket key of item_key
    sys.path.insert(0, os.path.join(RESEARCH, 'deepdive', 'quotes'))
    import quote_book
    ev = quote_book.read_events(QE_COLS)      # (memory: the columns used)
    if abs(ev.t.max() - T_END) > ONE_SECOND:
        raise AssertionError(f'{QUOTE_EVENTS} ends at {ev.t.max():.6f}, the snapshot at {T_END:.6f}')
    quotes, q_k = _quote_frame(ev, qk, ids, perm)
    del ev
    keys = _keys_frame(pd.concat([s_k, q_k]))
    if mm_paths.LEAN:         # the server's refresh: only what fair_v3 reads (and the summary below)
        sales = sales[['key', 'item_id', 't_known', 'lp', 'kind', 'segment', 'fat_finger']]
        quotes = quotes[['key', 'item_id', 't', 'valid_until', 'lp', 'lineage_id']]
    return sales, quotes, keys


QE_COLS = ['listing_id', 't', 'valid_until', 'price_bundle', 'price_each', 'bundle_size', 'qty_items', 'qty_bundles',
           'quote_id', 'lineage_id', 'session_id', 'channel', 'room', 'liftable', 'item_id', 'category', 'is_cash']


def _sales_frame(s, ids, perm, dup):
    """_build's sales table from item_key.keyed's sales s, and each kept row's (key, item_id, category, is_cash) in s's
    order (for the keys). Each row is made from itself alone (with FAT_FINGER off): any part of the sales gives its part
    of the table (research/fairprice/fair_store.py builds it a part at a time)."""
    s = onto_server_ids(recharge_unit(s, "price_raw", "quantity"), ids)
    s = s[~s.id.isin(dup) & (KEEP_NOSTATS | ~s.equip_nostats) & (KEEP_SCROLLED | ~s.scrolled)
          & (KEEP_TIMED | ~timed_apart(s, perm)) & s.item_id.notna() & (s.price_each > 0) & s.t_seen.notna()].copy()
    s['lp'] = np.log10(s.price_each.astype(float))
    s['segment'] = _segment(s.category, s.is_cash)
    s['fat_finger'] = _running_fat_finger(s.key.values.astype(str), s.t_seen.values, s.lp.values)
    sales = pd.DataFrame({
        'sale_id': s.id.astype(int).values, 'key': s.key.astype(str).values,
        'item_id': s.item_id.astype(int).values, 't_known': s.t_seen.values, 't_after': s.t_after.values,
        'lp': s.lp.values, 'price_each': s.price_each.values.astype(float), 'kind': s.kind.values,
        'seen': s.kind.isin(['sold', 'partial']).astype(int).values,
        'quantity': s.quantity.values, 'quantity_assumed': s.quantity_assumed.fillna(0).astype(int).values,
        'bundle_size': s.bundle_size.values, 'channel': s.channel.values, 'room': s.room.values,
        'category': s.category.values, 'is_cash': s.is_cash.values, 'segment': s.segment.values,
        'main_delta': s.main_delta.values, 'fat_finger': s.fat_finger.values, 'expires_at': s.expires_at.values,
    }).sort_values(['t_known', 'sale_id']).reset_index(drop=True)
    return sales, s[['key', 'item_id', 'category', 'is_cash']].assign(key=s.key.astype(str))


def _quote_frame(ev, qk, ids, perm, extra=()):
    """_build's quotes table from quote_book's readings ev (QE_COLS, and `extra` columns carried along) and item_key's
    key columns qk of their listings, and each kept row's (key, item_id, category, is_cash) in ev's order (for the keys).
    Each row from itself alone, as _sales_frame's."""
    n_ev = len(ev)
    ev = ev.merge(qk, on='listing_id', how='inner')
    if len(ev) != n_ev:       # the quote events of another snapshot (raise, not assert: holds under -O)
        raise AssertionError(f'{n_ev - len(ev)} of {n_ev} readings of {QUOTE_EVENTS} are not listings of '
                             f'{mm_paths.DB}: rebuild it (research/deepdive/quotes/quote_book.py)')
    ev = onto_server_ids(recharge_unit(ev, "price_bundle", "qty_items"), ids)
    ev = ev[(KEEP_NOSTATS | ~ev.equip_nostats)
            & (KEEP_SCROLLED | ~ev.scrolled) & (KEEP_TIMED | ~timed_apart(ev, perm)) & ev.item_id.notna() & (ev.price_each > 0)].copy()
    ev['segment'] = _segment(ev.category, ev.is_cash)
    quotes = pd.DataFrame({
        'obs_id': ev.listing_id.astype(int).values, 'key': ev.key.astype(str).values,
        'item_id': ev.item_id.astype(int).values, 't': ev.t.values, 'valid_until': ev.valid_until.values,
        'lp': np.log10(ev.price_each.values.astype(float)), 'price_each': ev.price_each.values.astype(float),
        'bundle_size': ev.bundle_size.values, 'qty': ev.qty_items.values, 'qty_bundles': ev.qty_bundles.values,
        'quote_id': ev.quote_id.values, 'lineage_id': ev.lineage_id.values,
        'shop_session': ev.session_id.values, 'channel': ev.channel.values, 'room': ev.room.values,
        'liftable': ev.liftable.values, 'segment': ev.segment.values, 'main_delta': ev.main_delta.values,
        'expires_at': ev.expires_at.values, **{c: ev[c].values for c in extra},
    }).sort_values(['t', 'obs_id']).reset_index(drop=True)
    return quotes, ev[['key', 'item_id', 'category', 'is_cash']].assign(key=ev.key.astype(str))


def game_names(db=None):
    """{item_id: (name, item_type)} of the game's items, as _keys_frame reads them."""
    import sqlite3
    own = db is None
    db = db or sqlite3.connect(mm_paths.ro_uri(), uri=True)   # (MM_DB: the same snapshot as everything else)
    gi = pd.read_sql('SELECT item_id, name, item_type FROM game_items', db)
    if own:
        db.close()
    gi['item_id'] = pd.to_numeric(gi.item_id, errors='coerce')
    return gi.dropna(subset=['item_id']).drop_duplicates('item_id').set_index('item_id')


def _keys_frame(k1, gi=None):
    """The keys table (static attributes) from the rows' (key, item_id, category, is_cash), sales first: each key's
    first row."""
    gi = game_names() if gi is None else gi
    keys = k1.drop_duplicates('key').copy()
    keys['item_id'] = keys.item_id.astype(int)
    keys['item_name'] = keys.item_id.map(gi.name)
    keys['item_type'] = keys.item_id.map(gi.item_type)
    keys['segment'] = _segment(keys.category, keys.is_cash)
    keys['bucket'] = [k.split('|')[1] if '|' in k else '' for k in keys.key]
    keys = keys[['key', 'item_id', 'item_name', 'category', 'is_cash', 'item_type', 'segment', 'bucket']]
    return keys.sort_values('key').reset_index(drop=True)


class Events:
    """Time-ordered event streams per key. Treat as read-only."""

    def __init__(self, sales, quotes, keys, t_known_max=None):
        self.sales = sales            # sorted by t_known
        self.quotes = quotes          # sorted by t
        self.keys = keys
        self.t_known_max = t_known_max   # None = full snapshot; else everything known < this time only
        self._index()

    def _index(self):
        def idx(df, tcol):
            o = np.lexsort((df[tcol].values, df.key.values))
            ks = df.key.values[o]
            cuts = np.flatnonzero(ks[1:] != ks[:-1]) + 1
            starts = np.r_[0, cuts]
            ends = np.r_[cuts, len(ks)]
            return o, {ks[a]: (a, b) for a, b in zip(starts, ends)}
        self._s_order, self._s_slice = idx(self.sales, 't_known')
        self._q_order, self._q_slice = idx(self.quotes, 't')
        self._s_arr = {c: self.sales[c].values[self._s_order] for c in self.sales.columns}
        self._q_arr = {c: self.quotes[c].values[self._q_order] for c in self.quotes.columns}
        self._item_keys = self.keys.groupby('item_id').key.apply(list).to_dict()
        self._key_info = self.keys.set_index('key')
        # running count of non-fat-finger sales (eligibility)
        self._elig_t = {}
        for k, (a, b) in self._s_slice.items():
            ff = self._s_arr['fat_finger'][a:b]
            self._elig_t[k] = self._s_arr['t_known'][a:b][~ff]

    # -------- per-key access
    def sales_of(self, key):
        a, b = self._s_slice.get(key, (0, 0))
        return self.sales.iloc[self._s_order[a:b]]

    def quotes_of(self, key):
        a, b = self._q_slice.get(key, (0, 0))
        return self.quotes.iloc[self._q_order[a:b]]

    def sales_arrays(self, key):
        """dict column -> numpy array (time-ordered); views, do not modify."""
        a, b = self._s_slice.get(key, (0, 0))
        return {c: v[a:b] for c, v in self._s_arr.items()}

    def quotes_arrays(self, key):
        a, b = self._q_slice.get(key, (0, 0))
        return {c: v[a:b] for c, v in self._q_arr.items()}

    def keys_of_item(self, item_id):
        return list(self._item_keys.get(int(item_id), []))

    def info(self, key):
        return self._key_info.loc[key]

    def all_keys(self):
        return list(self.keys.key)

    def n_known_sales(self, key, times):
        """Number of non-fat-finger sales of the key known STRICTLY before each time."""
        return np.searchsorted(self._elig_t.get(key, np.array([])), np.asarray(times, float), side='left')

    # -------- what was known before t
    def truncate(self, t):
        """Events as known strictly before t: sales with t_known < t, quote observations with t < t, and
        valid_until values >= t masked to NaN (that supersession is not known yet)."""
        s = self.sales[self.sales.t_known < t]
        q = self.quotes[self.quotes.t < t].copy()
        q.loc[q.valid_until >= t, 'valid_until'] = np.nan
        return Events(s.reset_index(drop=True), q.reset_index(drop=True), self.keys, t_known_max=t)


def _pickle_load(path):
    with open(path, 'rb') as f:
        return pickle.load(f)


def _pickle_dump(obj, path):
    with open(path, 'wb') as f:
        pickle.dump(obj, f, protocol=pickle.HIGHEST_PROTOCOL)


def _timed_build():
    t0 = time.time()
    out = _build()
    print(f'events built in {time.time() - t0:.0f} s -> {CACHE}', file=sys.stderr)
    return out


def check_window(sales, quotes):
    """Nothing in the events is later than the snapshot's last scan (T_END) (raise, not assert: -O). Ending before it
    is only a warning: the snapshot's last scans can hold only items the filters drop (2026-10-12 06:12 and 06:42: a
    first visit of an equipment shop; the feed stopped), and a cache from another snapshot is refused by its stamp."""
    last = max(sales.t_known.max(), quotes.t.max())
    if last > T_END + ONE_SECOND:
        raise AssertionError(f'events end at {last:.6f}, after the snapshot {mm_paths.DB} ({T_END:.6f}): stale cache?')
    if last < T_END - ONE_SECOND:
        print(f"warning: the events end {(T_END - last) * 86400:.0f} s before the snapshot's last scan (its last scans "
              'hold only items the filters drop)', file=sys.stderr)


def _alert(kind, msg):
    """alerts.record (the repository's alerts.py), never failing."""
    try:
        if mm_paths.REPO not in sys.path:
            sys.path.append(mm_paths.REPO)
        import alerts
        alerts.record(kind, msg)
    except Exception as e:   # noqa: BLE001
        print(f'(alert {kind} not recorded: {e}): {msg}', file=sys.stderr)


def load_events(rebuild=False, index=True):
    """The cached events (rebuilt when asked, missing or stamped for another snapshot). index=False: just
    .sales / .quotes / .keys, without the per-key index (for fair_v3.item_events, which builds its own: memory)."""
    sales, quotes, keys = cached(CACHE, events_what(), _timed_build, rebuild=rebuild, load=_pickle_load,
                                 dump=_pickle_dump)
    check_window(sales, quotes)
    if not index:
        import types
        return types.SimpleNamespace(sales=sales, quotes=quotes, keys=keys)
    return Events(sales, quotes, keys)


if __name__ == '__main__':
    ev = load_events(rebuild='--rebuild' in sys.argv, index=False)
    s, q = ev.sales, ev.quotes
    print(f'sales {len(s):,} ({(s.t_known < T_START).sum():,} pre-test), quote observations {len(q):,} '
          f'({(q.t < T_START).sum():,} pre-test), keys {len(ev.keys):,}')
    print(s.groupby(['segment', 'kind']).size().unstack(fill_value=0))
    print('fat-finger flagged sales:', int(s.fat_finger.sum()))
    print('valid_until NaN share:', round(q.valid_until.isna().mean(), 3))
