"""Market-maker backtest engine (research only; read-only on central/research.db).

Implements research/backtest/SPEC.md as changed by SPEC_v2.md and the owner's decisions of 2026-10-10 (v2):
  - selling is market-wide: default fill rule C2_any, ask capped at market_min - 1 (lots are not tied to a channel);
  - one universe, key = item_id for everything (equipment with different stats is the same item); rechargeables
    and Pet excluded; results by group Etc / Use / Setup / Cash/NX / Equip plus 'all';
  - pluggable fair price: an object with predict(key, times) -> (fair_log10, sigma_log10), causal
    (research/fairprice/fair_v2.py / fair_v3.py FairModel), or the built-in SPEC v1 blend / owner's literal mean-std.
Everything is per item key: a key's buys, book, fair price, listings and fill tape never touch another key, so the
simulation runs key by key (deterministic, event driven).

    data = load_data()                 # once (cached in research/backtest/cache/prepared.pkl)
    res  = run(data, config)           # one backtest run; config = dict(DEFAULT, **overrides)

Switching the fair price: config fair="v3" (or "v2", "blend", "literal", or any name given to register_fair_model).

Times are julian days everywhere. Prices are mesos per item (price_each = price / bundle_size, float).

Event order inside a key (a min-heap on (time, priority, seq)):
    0 epoch start   (listing at t_buy + delay, then a reprice every `reprice_min`)    -- first at equal times
    1 tape sale     (processed at its assignment time, see below; credited at seen_at)
    2 buy decision  (a usable scan's scanned_at inside the decision window)
A tape sale is ASSIGNED to the epoch containing its window midpoint (or its sold_after in the 'certain' timing
variant). It is PROCESSED at min(max(assign, sold_after + 2 min), seen_at): sold_after is the previous look's
started_at, which can be ~35 s before that look's scanned_at (the instant we may have lifted the quote); the
2 minutes make sure a lift at that look is processed (and its displaced sales removed) before the sale is.

Book timing (fix round 1): a reading leaves the book at valid_until_hard, the first moment a live trader knows it is
stale (_hard_valid_until). Queue ahead is consumed only by the part of a tape sale our lots did not take.

Code review fixes (2026-10-10, research/CODE_REVIEW.md):
  - fill="A_rank" (review 1.1): every qualifying sale gives a lot p(k) x the sale's units (expected units, capped by
    what the lot holds), k = other sellers' live offers below our ask at the epoch start (market-wide as-of book,
    our lifted lineages out: the same book as market_min); p(k) is a per-sale capture table fitted by
    research/optimize/fill_check.py on real listing intervals that END before its cutoff (cfg fill_table; a table
    whose cutoff is after buy_start is refused).
  - a tape sale fills our cheapest ask first (fill_priority="ask"; "fifo" = the old buy order) (1.5);
  - the double-counted sales are found by content (mm_paths.duplicate_sales), not by stale ids (1.7);
  - sales_evidence.csv is joined on (listing_id, scan_id), with item and price checked (1.10);
  - a listing starts at least list_min_s (1 s) after its buy, so a delay-0 epoch sees the scan just read (1.12
    ENG-7); a buy decision drops from the as-of book the lineages read in the current scan (ENG-10);
  - every cache is stamped with mm_paths.fingerprint() and rebuilt (prepared.pkl) or refused (quote_events.pkl)
    when it does not match the snapshot (2.3); quote_events.pkl follows MM_TAG (2.4);
  - fair_t_fit: the fair object's fit cutoff, which must be <= buy_start (1.6); key_start <= buy_start (2.10);
    horizon_end: fills, tape and the end mark stop there (scores a window on data up to its own end);
    sofs_max_h is read from the config (ENG-8); 'literal' honours ask_cap (ENG-9).
LEGACY holds the switches that reproduce the engine before these fixes exactly (regression check).
"""
import bisect
import heapq
import importlib
import inspect
import json
import math
import os
import pickle
import sqlite3
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.dirname(HERE)
if RESEARCH not in sys.path:
    sys.path.append(RESEARCH)
import mm_paths  # noqa: E402  (REPO, the snapshot, MM_WORK / MM_DB / MM_TAG)

REPO = mm_paths.REPO
DD = os.path.join(RESEARCH, "deepdive")
CACHE = os.path.join(mm_paths.work_dir(HERE, "backtest"), "cache")
DB_URI = mm_paths.ro_uri()          # MM_DB: another snapshot file (default central/research.db, or MM_WORK/research.db)
SALES_EVIDENCE = os.path.join(mm_paths.work_dir(os.path.join(DD, "sales_evidence"), "sales_evidence"),
                              "sales_evidence.csv")   # optional: only the sofs_tape variant uses it

T_END = mm_paths.last_scan_jd()     # last scan of the snapshot, read from it (was 2461324.2639930556 for the 2026-10-10 12:20 snapshot)
T_START = T_END - 0.5               # test window start (last 12 h)
DUP_EXPECT = 0                      # double-counted sales known (a change fails loudly): none since sales.py finds a later visit
                                    # under a misread seller name (2026-10-11; were 26087, 26088, 78253: "Shma" read "Shmat")
# double count from a misread seller name, found by content (sale ids are renumbered between snapshots: in
# research_s1.db these are 46676/46677, in the 2026-10-10 research.db 26087/26088). Kept as a name for the audit scripts.
DROP_SALES = tuple(mm_paths.duplicate_sales(mm_paths.DB))
PLACEHOLDER = 10_000_000            # price per bundle >= this: placeholder, never in any statistic, never lifted
GROUPS = ("Etc", "Use", "Setup", "Cash/NX", "Equip")    # report groups; 'all' = the headline total
FUNGIBLE_CATS = ("Etc", "Use", "Setup", "Cash")          # SPEC v1 "fungible" universe (_universe; kept for key_v1)
FAIRPRICE = os.path.join(RESEARCH, "fairprice")
FAIR_BUILTIN = ("blend", "literal")  # SPEC v1 blend, owner's literal mean/std (computed inside the engine)
FAIR_LOADERS = {"v2": ("fair_v2", "FairModel"), "v3": ("fair_v3", "FairModel"),
                "simple": ("fair_simple", "FairModel")}   # (simple: stat scrolls / NX, the rest as v3; owner 2026-10-11)   # research/fairprice modules
FILL_SRC = {"prev_scan", "prev_scan_same_room", "room_absent", "prev_scan_other_room"}   # sales_evidence t_lo sources
TRIM = math.log10(3)
PROC_LAG = 2 / 1440                 # see module docstring
EPS = 1e-9
FILL_RULES = ("C2_any", "A_any", "C2_chan", "A_chan", "A_rank")
# A_rank (review 1.1): the capture table's k bins (lower bounds: 0, 1-2, 3-4, 5-9, 10-19, 20+) and the definition of
# k shared with research/optimize/fill_check.py (a table fitted on another definition is refused)
K_BINS = (0, 1, 3, 5, 10, 20)
K_LABELS = ("0", "1-2", "3-4", "5-9", "10-19", "20+")
K_DEF = "k_cheaper/v1: rows of the as-of book (liftable, no placeholders, valid_until_hard, <= book_age_h old, " \
        "scan time < t) priced strictly below the ask, our lifted lineages (or the listing's own lineage) excluded"

DEFAULT = dict(
    min_slot_gain=None,      # owner, 2026-10-11: an offer is bought only if a full store slot of it at its edge makes at
    slot_units=None,         #   least this, (fair - price) x slot_units[key] (units in one slot: the stack limit, 1 for a
                             #   piece), before the fee and on the copy's fair (strategy.BUY_FILTER_SLOT_GAIN); None: off
    min_roi_keys=None,       # keys (a set) whose buys also need price <= fair / (1 + min_roi): owner, 2026-10-11, the
    min_roi=0.0,             #   equipment pieces at 50% ROI before fees (strategy.MIN_ROI_KIND); applied on the copy's fair
    equip_stats=False,       # True (owner, 2026-10-11): regular equipment priced by each copy's stats (equip_value.py):
                             # a listing is bought against item fair x its copy factor (unscrolled, verified stats only),
                             # our ask is our copy's fair, and a market sale counts toward our fills when it sold at or
                             # above ITS copy's fair (stats unknown: as a typical copy). threshold_only only.
    min_edge=0.0,            # the buy threshold is at most fair x (1 - min_edge) (owner, 2026-10-11: 0.25)
    cap_units_fn=None,       # callable(key, avg units sold per 12 h known before t) -> max units held of the key
                             # (a units cap; None = none). Applied after the mesos cap.
    mark_rule="sigma",       # end mark of unsold stock: "sigma" = 0.97 x fair x 10^(-sigma) (conservative quick
                             # sale); "fair_fee" = 0.97 x fair (fair less the fee; owner's ROI view)
    name="default",
    a=1.0, b=1.0, K=10,      # b = 1 since the volume_depth rule (owner: "1 std + fair"); v1 / next_best used 0.5
    fee=0.03,
    delay_min=30, reprice_min=120,
    buy_rule="volume_depth", # volume_depth (owner, default): (1) price <= fair*10^(-a*sigma) AND the depth quote Q*
                             # (the first offer above the V cheapest units of the book left after the sweep) > fair
                             # AND 0.97 * min(fair*10^(b*sigma), Q* - 1) > price; the ask is capped at Q*_t - 1 too |
                             # next_best: (1) AND the next best other offer after the sweep > fair (ask cap market_min)
                             # | threshold_only (v1: condition (1) and the planned ask with the market_min cap)
    vol_frac=0.10,           # V = vol_frac x average units sold per 12 h (all sales of the key known before t)
    vol_min_cover_h=6.0,     # with less than 24 h since the key's first known sale, scale by the covered span (>= this)
    fill="C2_any",           # C2_any (v2 default: market-wide queue) | A_any | C2_chan (v1: channel queue) | A_chan
                             # | A_rank (review 1.1: per-sale capture p(k) from fill_table, k = cheaper live offers)
    fill_table=None,         # A_rank: the capture table (a path to fill_check.py's JSON, or that dict); its cutoff
                             # must be <= buy_start (no look-ahead)
    fill_table_strict=True,  # A_rank: also refuse a table fitted on another snapshot file (fingerprint realpath), one
                             # fitted without fill_check's coverage / censoring rules (fit_version < 2), and a run whose
                             # epochs reach a k bin fitted on fewer than the table's min_bin intervals. False: only
                             # for deliberate tests (a constant or cross-snapshot table)
    fill_priority="ask",     # a tape sale fills our cheapest ask first (review 1.5); "fifo": buy order (before)
    list_min_s=1.0,          # a lot is listed at t_buy + max(delay, this many seconds): a delay-0 epoch then sees the
                             # scan just read (review ENG-7; 0 before)
    scan_dedup=True,         # a buy decision drops from the as-of book any reading whose lineage is read in the
                             # current scan (a misread seller name; review ENG-10; False before)
    horizon_end=T_END,       # fills (sale seen_at), reprices and the end mark stop here (default the snapshot's end)
    fair_t_fit=None,         # a fair object's fit cutoff (FairModel.from_db(t_fit=...)); None = its module default;
                             # run() refuses a fit cutoff after buy_start
    ask_scope="auto",       # where the ask's cap (lowest other offer - 1) is taken: auto = the channel the lot was
                             # bought in under a *_chan fill rule, market-wide otherwise (and always for 'literal');
                             # or force "any" / "chan"
    fill_scale=1.0,          # 0.5: half of each qualifying fill (expected units, fractional)
    timing="mid",            # mid | certain (sold_after >= epoch start)
    sofs_tape=False,         # True: add sold_on_first_sight sales with a bounded window <= sofs_max_h to the tape
    sofs_max_h=3.0,
    cap=None,                # inventory cap per key, mesos at cost (None = none)
    buy_start=T_START, buy_end=T_END,
    fair="v3",               # a fair-price object's name: "v3" (research/fairprice/fair_v3.py, the default) | "v2"
                             # (fair_v2.py, the earlier stand-in) | any name given to register_fair_model(); or the
                             # built-ins "blend" (SPEC v1) | "literal" (owner's mean/std)
    fair_fallback=None,      # None: a key the fair object cannot price (NaN) is not traded; "blend": use the SPEC v1
                             # blend for it (e.g. regular equipment under fair_v3, or item_id equipment keys under v2)
    book_age_h=3.0, q_pct=0.20, w_sales=0.6, min_book=3,
    snipe_ratio=0.25,
    valid_until="hard",      # hard: a reading leaves the book when that is KNOWN (see _hard_valid_until)
                             # quote_book: quote_events' valid_until (v1 engine; small look-ahead)
    data_lag_min=0.0,        # decision inputs (book readings, supersessions, sales) known only this many minutes
                             # after their scan (upload latency); the lifted quote itself is read live
    q_keep_lifted=False,     # True: Q (fair price) keeps the quotes we lifted (an outsider's view of the book);
                             # channel minimum and queue ahead still exclude them
    ask_cap=True,            # False: the ask is fair*10^(b*sigma) (never below the floor), without the market cap
                             # (lowest offer - 1 / depth quote Q* - 1) (owner, 2026-10-10: sell at fair + b/2 sigma)
    sell_loc=None,           # set (owner, 2026-10-12: 0.94, fair - 6%): our ask is the live store's price,
                             # buy_rule.store_price(our copy's fair, sell_loc) (rounded down to ...99 / ...999), even
                             # below cost (no floor), without the market cap; None: fair*10^(b*sigma) as above
    liq_k=1.0,               # liquidity-capped mark: leftover units beyond liq_k x the key's observed 12 h tape
                             # volume are marked at min(mark, cost)
    record=False,            # keep every fair computation / epoch (history_fair, epochs output)
)
# the engine before the code-review fixes (regression: these switches reproduce its results exactly on the same data)
LEGACY = dict(fill_priority="fifo", list_min_s=0.0, scan_dedup=False)


def connect():
    return sqlite3.connect(DB_URI, uri=True)


# ============================================================================================ data loading
def _universe(cat, is_cash, recharge, nostats, scrolled):
    if cat is None or (isinstance(cat, float) and np.isnan(cat)) or cat == "Pet" or bool(recharge):
        return None
    if cat in FUNGIBLE_CATS:
        return "fungible"
    if cat == "Equip":
        if is_cash == 1:
            return "fungible"                    # NX equipment: fungible by id
        if bool(nostats) or bool(scrolled):
            return None
        return "equip"
    return None


def _group(cat, is_cash, recharge):
    """v2 universe (one universe, reported by group): everything except Pet, rechargeable stars/bullets and rows
    without a category. Equipment is in scope whatever its stats (read or not, scrolled or not)."""
    if cat is None or (isinstance(cat, float) and np.isnan(cat)) or cat == "Pet" or bool(recharge):
        return None
    if is_cash == 1 or cat == "Cash":
        return "Cash/NX"                         # Cash items and NX equipment
    if cat == "Equip":
        return "Equip"                           # regular equipment, all stat rolls together
    if cat in ("Etc", "Use", "Setup"):
        return cat
    return None


def _fat_finger_flags(s):
    """The reused running-median rule (eligibility.running_median_flags) on the item_id key, with a stable
    (t_seen, id) order: a sale more than 1.0 log10 off the median of its key's earlier unflagged sales (>= 3)."""
    o = s.sort_values(["t_seen", "id"], kind="mergesort")
    lp = np.log10(o.unit_price_key.clip(lower=1e-3).values)
    flag = np.zeros(len(o), dtype=bool)
    hist = {}                                    # key -> sorted earlier unflagged log prices
    for i, (k, x) in enumerate(zip(o.key.values, lp.tolist())):
        h = hist.setdefault(k, [])
        n = len(h)
        if n >= 3:
            med = h[n // 2] if n % 2 else (h[n // 2 - 1] + h[n // 2]) / 2    # = np.median(h)
            if abs(x - med) > 1:
                flag[i] = True
                continue
        bisect.insort(h, x)
    return pd.Series(flag, index=o.index).reindex(s.index).values


def _rekey(prep):
    """v2 item key (item_id for every item; the v1 stat-bucket key is kept as key_v1) and universe (group), in
    place on the prepared frames; fat-finger flags recomputed on the new key. Idempotent."""
    if "key_v1" in prep["sales"].columns:
        return
    s, ev = prep["sales"], prep["ev"]
    for d in (s, ev):
        d["key_v1"] = d["key"]
        d["key"] = [str(int(i)) if pd.notna(i) else None for i in d.item_id]
        d["universe_v1"] = d["universe"]
        d["universe"] = [_group(c, x, r) for c, x, r in zip(d.category, d.is_cash, d.recharge)]
        d.loc[d.key.isna(), "universe"] = None
    s["fat_finger_v1"] = s["fat_finger"]
    s["fat_finger"] = _fat_finger_flags(s)
    prep["log"].append(f"v2 key = item_id: {s.key.nunique()} sale keys (v1 stat-bucket keys {s.key_v1.nunique()}); "
                       f"fat-finger flags on the item_id key {int(s.fat_finger.sum())} "
                       f"(universe rows {int(s.fat_finger[s.universe.notna()].sum())})")


PREP_VERSION = 2   # what _prepare builds (2: duplicates by content, sales_evidence by (listing_id, scan_id)); bump on change


def _file_id(path):
    """(size, mtime_ns) of an input file, None when it does not exist: part of prepared.pkl's stamp."""
    if not os.path.exists(path):
        return None
    st = os.stat(path)
    return [st.st_size, st.st_mtime_ns]


def _quote_events_path():
    sys.path.insert(0, os.path.join(DD, "quotes"))
    import quote_book      # noqa: E402
    return quote_book.quote_events_path()


def cache_fingerprint():
    """What prepared.pkl is built from: the snapshot's mm_paths.fingerprint (MM_LEAN included), this file's
    PREP_VERSION and the two input files' identities (quote_events.pkl, sales_evidence.csv)."""
    return dict(mm_paths.fingerprint(mm_paths.DB), prep_version=PREP_VERSION,
                quote_events=_file_id(_quote_events_path()), sales_evidence=_file_id(SALES_EVIDENCE))


def _check_quote_events_stamp(path):
    """quote_events.pkl must carry the stamp of this snapshot (quote_book.py writes it); else refuse."""
    fp = mm_paths.fingerprint(mm_paths.DB)
    if not mm_paths.check_stamp(path, fp):
        d = mm_paths.stamp_diff(path, fp)
        why = "missing" if not os.path.exists(path) else ("not stamped" if d is None else
                                                          "stamp differs: " + ", ".join(f"{k} {a} -> {b}" for k, (a, b) in d.items()))
        raise RuntimeError(f"{path} is not from the snapshot {mm_paths.DB} ({why}). Rebuild it with the same MM_DB / "
                           f"MM_TAG / MM_LEAN: python research/deepdive/quotes/quote_book.py --pkl-only")


def _db_quotes(db=None):
    """The quote rows of the snapshot (unsold listing rows on usable scans, as item_key.keyed reads them):
    listing_id and the bundle price."""
    sys.path.insert(0, os.path.join(DD, "item_identity"))
    import load            # noqa: E402
    con = db or connect()
    try:
        q = load.quotes_df(con, quality=False, lean=True)
    finally:
        if db is None:
            con.close()
    return q[["listing_id", "price"]].rename(columns={"price": "price_raw"})


def _check_quotes_vs_db(ev, q, what):
    """The quote table has exactly the snapshot's quote rows, at the same prices (raise, also under python -O)."""
    if not (len(ev) == len(q) and set(ev.listing_id) == set(q.listing_id)):
        raise AssertionError(f"{what} does not match the db: {len(ev)} rows vs {len(q)}, "
                             f"{len(set(ev.listing_id) ^ set(q.listing_id))} listing ids differ")
    chk = ev[["listing_id", "price_bundle"]].merge(q[["listing_id", "price_raw"]], on="listing_id")
    if not (len(chk) == len(ev) and (chk.price_bundle == chk.price_raw).all()):
        raise AssertionError(f"{what} prices differ from the db ({int((chk.price_bundle != chk.price_raw).sum())} rows)")


def _merge_sales_evidence(s, log):
    """First-sight time bounds (t_lo, t_lo_src, win_h) from sales_evidence.csv, joined on (listing_id, scan_id):
    scan and listing ids are stable across snapshots, sale ids are not (review 1.10). Every matched row must have
    the same item_id and unit price as the sale (raise otherwise: rebuild the file with build_evidence.py)."""
    if not os.path.exists(SALES_EVIDENCE):   # (e.g. on the server) no first-sight bounds: sofs_tape adds no sale
        log.append(f"no {SALES_EVIDENCE}: no first-sight time bounds (sofs_tape adds nothing)")
        return s.assign(t_lo=np.nan, t_lo_src=pd.Series([None] * len(s), index=s.index, dtype=object), win_h=np.nan)
    sev = pd.read_csv(SALES_EVIDENCE, usecols=["listing_id", "scan_id", "item_id", "unit_price", "t_lo", "t_lo_src",
                                               "win_h"])
    sev = sev.dropna(subset=["listing_id", "scan_id"])
    sev["_lk"] = sev.listing_id.astype("int64")
    sev["_sk"] = sev.scan_id.astype("int64")
    if sev.duplicated(["_lk", "_sk"]).any():
        raise AssertionError(f"{SALES_EVIDENCE}: (listing_id, scan_id) not unique")
    sev = sev.drop(columns=["listing_id", "scan_id"]).rename(columns={"item_id": "_ev_item", "unit_price": "_ev_price"})
    s = s.assign(_lk=s.listing_id.fillna(-1).astype("int64"), _sk=s.scan_id.fillna(-1).astype("int64"))
    keyed_ = s._lk >= 0
    if s.loc[keyed_].duplicated(["_lk", "_sk"]).any():
        raise AssertionError("two sales share a (listing_id, scan_id)")
    m = s.merge(sev, on=["_lk", "_sk"], how="left", validate="m:1", indicator=True)
    assert len(m) == len(s)
    hit = (m._merge == "both").values & keyed_.values
    same_item = (m._ev_item == m.item_id) | (m._ev_item.isna() & m.item_id.isna())
    same_price = m._ev_price == m.price_raw
    bad = hit & ~(same_item & same_price).values
    if bad.any():
        raise AssertionError(f"{SALES_EVIDENCE}: {int(bad.sum())} rows matched on (listing_id, scan_id) have another "
                             f"item or price (sale ids {m.id[bad].head(5).tolist()}): rebuild it (build_evidence.py)")
    m.loc[~hit, ["t_lo", "win_h"]] = np.nan
    m.loc[~hit, "t_lo_src"] = None
    m.index = s.index
    fs = m.kind.isin(('sold_on_first_sight', 'partial_on_first_sight')).values
    log.append(f"sales_evidence: {int(hit.sum())} of {len(s)} sales matched on (listing_id, scan_id), item and price "
               f"agree; first-sight sales with a usable bound {int((fs & m.t_lo_src.isin(FILL_SRC).values).sum())} "
               f"of {int(fs.sum())}")
    return m.drop(columns=["_lk", "_sk", "_ev_item", "_ev_price", "_merge"])


def _prepare():
    sys.path.insert(0, os.path.join(DD, "item_identity"))
    sys.path.insert(0, os.path.join(DD, "quotes"))
    import item_key        # noqa: E402
    import eligibility     # noqa: E402
    import quote_book      # noqa: E402
    log = []
    db = connect()
    s, q = item_key.keyed(db, lean=mm_paths.LEAN)
    q = q[["listing_id", "price_raw", "key", "recharge", "scrolled", "equip_nostats"]]   # (memory: what is used)
    n0 = len(s)
    drop = mm_paths.duplicate_sales(db)       # by content (review 1.7); a twin that differs still raises
    if len(drop) != DUP_EXPECT:               # (owner, 2026-10-12: dropped and flagged, not a stopped feed)
        try:
            if REPO not in sys.path:
                sys.path.append(REPO)
            import alerts
            alerts.record("double_count", f"{len(drop)} sale(s) counted twice (expected {DUP_EXPECT}): {drop}; "
                                          "dropped, the engine carries on. sales.py needs a fix.")
        except Exception:   # noqa: BLE001
            pass
    gone = s[s.id.isin(drop)]
    s = s[~s.id.isin(drop)].drop(columns=["fat_finger"])
    s = eligibility.running_median_flags(s)          # recomputed without the two double-counted sales
    log.append(f"sales: {n0} in db, {len(s)} after dropping the double-counted {drop} ("
               + ", ".join(f"{r.item_name} x{r.quantity:g} @{r.price_raw:g}" for r in gone.itertuples())
               + f"); fat-finger flags {int(s.fat_finger.sum())}")
    qpath = quote_book.quote_events_path()           # MM_TAG: that snapshot's file (review 2.4)
    _check_quote_events_stamp(qpath)                 # built from this snapshot (review 2.3), else refuse
    ev = pd.read_pickle(qpath)
    # re-check the cached quote table against the snapshot: same rows, same prices
    _check_quotes_vs_db(ev, q[["listing_id", "price_raw"]], what=os.path.basename(qpath))
    ev = ev.merge(q[["listing_id", "key", "recharge", "scrolled", "equip_nostats"]], on="listing_id",
                  how="left", validate="1:1")
    ev["universe"] = [_universe(c, x, r, n, sc) for c, x, r, n, sc in
                      zip(ev.category, ev.is_cash, ev.recharge, ev.equip_nostats, ev.scrolled)]
    ev["placeholder"] = ev.price_bundle >= PLACEHOLDER
    s["universe"] = [_universe(c, x, r, n, sc) for c, x, r, n, sc in
                     zip(s.category, s.is_cash, s.recharge, s.equip_nostats, s.scrolled)]
    # the sale -> quote link (for displaced sales); sales_evidence for first-sight time bounds
    sl = quote_book.link_sales(db, ev)
    lin = dict(zip(ev.quote_id, ev.lineage_id))
    sl["lineage"] = [lin.get(x, x) if x is not None else None for x in sl.quote_id]
    s = _merge_sales_evidence(s, log)
    s = s.merge(sl[["sale_id", "quote_id", "lineage"]].rename(columns={"sale_id": "id"}), on="id", how="left",
                validate="1:1")
    names = pd.read_sql("SELECT item_id, name FROM game_items", db)
    db.close()
    names["item_id"] = pd.to_numeric(names.item_id, errors="coerce")
    names = names.dropna().drop_duplicates("item_id").set_index("item_id").name.to_dict()
    return dict(sales=s, ev=ev, names=names, log=log)


def _hard_valid_until(ev):
    """valid_until as a live trader would know it (no look-ahead), per reading:
      min( the reading's next look (quote_events next_t),
           the shop's next usable scan under the same seller name (wherever it is),
           the FINISH of the room's next complete crawl, if the seller had no scan of any kind before that finish ).
    quote_events' valid_until differs in two ways: (1) a shop found gone expires at the START of the crawl that
    missed it, which is only known when that crawl finishes (median 1.3 min later); (2) a shop that moved stays in
    its old room's book until its next look elsewhere, because quote_events knows that a later look EXISTS.
    Complete crawl = finished_all = 1 and channel not shown wrong (the same crawls quote_events uses)."""
    db = connect()
    crawls = pd.read_sql("SELECT channel, room, julianday(started_at) AS t0, julianday(finished_at) AS t1 FROM crawls "
                         "WHERE finished_all = 1 AND channel_confirmed IS NOT 0 AND finished_at IS NOT NULL", db)
    scans = pd.read_sql("SELECT id AS scan_id, julianday(scanned_at) AS t, lower(seller) AS who, channel, room, "
                        "(excluded IS NULL AND complete IS NOT 0) AS usable FROM scans", db)
    db.close()
    scans = scans.sort_values(["t", "scan_id"], kind="mergesort")
    by_who_u = {w: g.t.values for w, g in scans[scans.usable == 1].groupby("who")}
    by_who_a = {w: g.t.values for w, g in scans.groupby("who")}
    cr = {}
    for k, g in crawls.groupby(["channel", "room"]):
        g = g.sort_values("t0", kind="mergesort")
        cr[k] = (g.t0.values, g.t1.values)

    def sup(t, who, ch, room):
        nxt = np.inf
        a = by_who_u.get(who)
        if a is not None:
            i = bisect.bisect_right(a, t)
            if i < len(a):
                nxt = a[i]
        c = cr.get((ch, room))
        if c is not None:
            j = bisect.bisect_right(c[0], t)
            if j < len(c[0]):
                fin = c[1][j]
                b = by_who_a.get(who)
                k = bisect.bisect_right(b, t) if b is not None else 0
                if not (b is not None and k < len(b) and b[k] <= fin):
                    nxt = min(nxt, fin)
        return nxt

    ss = ev[["scan_id", "t", "who", "channel", "room"]].drop_duplicates("scan_id")
    st = {s: sup(t, w, c, r) for s, t, w, c, r in zip(ss.scan_id, ss.t, ss.who, ss.channel, ss.room)}
    nt = np.where(ev.next_t.isna(), np.inf, ev.next_t.values.astype(float))
    # (a next look at the same moment says nothing: scan 134374, fiya ch2 r1, was saved twice with one scanned_at and
    # its 12 readings' next_t equalled t, which failed the assert below and the hourly item stats with it, 2026-10-14)
    nt = np.where(nt > ev.t.values, nt, np.inf)
    vu = np.minimum(nt, ev.scan_id.map(st).values.astype(float))
    assert (vu > ev.t.values).all()
    return np.where(np.isinf(vu), np.nan, vu)


# MM_LEAN=1 (the server's refresh): the cache keeps only the columns _rekey, build_keys, run and
# research/optimize/export_scalp.py read (less memory; the same results)
LEAN_EV = ("listing_id", "scan_id", "t", "channel", "room", "item_name", "item_id", "category", "is_cash", "bundle_size",
           "price_bundle", "price_each", "qty_items", "qty_bundles", "liftable", "valid_until", "quote_id", "lineage_id",
           "key", "recharge", "scrolled", "equip_nostats", "universe", "placeholder", "valid_until_hard")
LEAN_SALES = ("id", "kind", "quantity", "quantity_assumed", "item_id", "category", "is_cash", "channel", "room", "t_after",
              "t_seen", "price_each", "unit_price_key", "key", "recharge", "scrolled", "equip_nostats", "universe",
              "fat_finger", "t_lo", "t_lo_src", "win_h", "quote_id", "lineage")


def _cache_path():
    # MM_TAG: that snapshot's cache; MM_LEAN: its own file (a lean cache never sits where a full one is expected)
    return os.path.join(CACHE, "prepared.pkl" + ("." + mm_paths.TAG if mm_paths.TAG else "")
                        + (".lean" if mm_paths.LEAN else ""))


def _complete_and_save(prep, path, fp):
    """valid_until_hard, then (MM_LEAN) only the columns used, then the cache file (written to a temporary file and
    moved into place, so a reader never sees half a file) and its stamp (fp, from before the build)."""
    prep["ev"]["valid_until_hard"] = _hard_valid_until(prep["ev"])
    if mm_paths.LEAN:   # (.copy(): one block per dtype, as the export reads it best)
        for name, keep in (("ev", LEAN_EV), ("sales", LEAN_SALES)):
            prep[name] = prep[name][[c for c in prep[name].columns if c in keep]].copy()
    now = cache_fingerprint()
    if now != fp:                                 # the snapshot or an input changed while the cache was built
        raise RuntimeError(f"the inputs of {path} changed during the build: "
                           + ", ".join(k for k in sorted(set(fp) | set(now)) if fp.get(k) != now.get(k)))
    tmp = f"{path}.tmp{os.getpid()}"
    try:
        with open(tmp, "wb") as fh:
            pickle.dump(prep, fh, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    mm_paths.stamp_pickle(path, fp)


def write_cache():
    """Rebuild the cache from the snapshot (load_data(use_cache=False) without the per-key structures:
    research/optimize/refresh_scalp.py's step on the server). Returns the number of sales and quote readings."""
    os.makedirs(CACHE, exist_ok=True)
    fp = cache_fingerprint()
    prep = _prepare()
    _complete_and_save(prep, _cache_path(), fp)
    return len(prep["sales"]), len(prep["ev"])


def load_prepared(use_cache=True):
    """The prepared frames (raw v1 build, then the v2 item key), without the per-key structures. The cache is used
    only when its stamp matches the snapshot and the inputs (cache_fingerprint); otherwise it is rebuilt. On load
    the quote table is re-checked against the snapshot's quote rows."""
    os.makedirs(CACHE, exist_ok=True)
    path = _cache_path()
    fp = cache_fingerprint()
    prep = None
    if use_cache and os.path.exists(path):
        diff = mm_paths.stamp_diff(path, fp)
        if diff == {}:
            with open(path, "rb") as fh:
                prep = pickle.load(fh)
            _check_quotes_vs_db(prep["ev"], _db_quotes(), os.path.basename(path))
        elif diff and "realpath" in diff:   # another snapshot's cache: do not overwrite it, and do not use it
            raise RuntimeError(f"{path} was built from {diff['realpath'][0]}, not {diff['realpath'][1]}: give this "
                               f"snapshot its own cache (MM_TAG=<tag> or MM_WORK=<folder>)")
        else:
            why = "not stamped" if diff is None else "stamp differs: " + ", ".join(sorted(diff))
            print(f"engine: {path} does not match the snapshot {mm_paths.DB} ({why}): rebuilding it", file=sys.stderr)
    if prep is None:
        prep = _prepare()
        _complete_and_save(prep, path, fp)
    prep["fingerprint"] = fp
    _rekey(prep)                                  # after the cache write: the cache keeps the raw (v1) frames
    return prep


def load_data(use_cache=True, key_start=None):
    """Prepared frames + per-key structures. Cached (pickle) under research/backtest/cache/ with a stamp of the
    snapshot it came from (rebuilt when that does not match). key_start: see build_keys (default T_START); it is
    recorded as data['key_start'] and run() refuses a buy_start before it."""
    prep = load_prepared(use_cache)
    prep["keys"] = build_keys(prep, key_start)
    prep["key_start"] = T_START if key_start is None else float(key_start)
    return prep


# ============================================================================================ fair-price objects
_FAIR_MODELS = {}      # (name, t_fit) -> model; a registered object has t_fit None
_FAIR_CUTOFF = {}      # (name, t_fit) -> the time its constants were fitted up to (data strictly before it)


def register_fair_model(name, model, t_cutoff=None):
    """Plug in any fair-price object: model.predict(key, times) -> (fair_log10, sigma_log10) arrays, causal (each
    value uses only data known strictly before its time), NaN where it cannot price. Then run with fair=name.
    t_cutoff: the time its fitted constants use data up to (default model.fit_info['t_cutoff']); run() refuses a
    model without one, or with one after buy_start (pass -inf for an object with nothing fitted)."""
    assert name not in FAIR_BUILTIN
    assert callable(getattr(model, "predict", None)), "a fair model needs predict(key, times)"
    if t_cutoff is None:
        t_cutoff = (getattr(model, "fit_info", None) or {}).get("t_cutoff")
    _FAIR_MODELS[(name, None)] = model
    _FAIR_CUTOFF[(name, None)] = None if t_cutoff is None else float(t_cutoff)


def _loader_default_t_fit(cls):
    """The from_db default fit cutoff (fair_v3: harness data.T_CUTOFF = T_END - 0.5)."""
    d = inspect.signature(cls.from_db).parameters.get("t_fit")
    return None if d is None or d.default is inspect.Parameter.empty else float(d.default)


def fair_model(name, t_fit=None):
    """The fair object `name`: a registered one, or research/fairprice/<module>.FairModel.from_db(t_fit=t_fit) loaded
    on first use and kept per (name, t_fit) (t_fit None: the module's default cutoff). The fit cutoff is recorded
    (fair_cutoff) so that run() can refuse a fit that used data after buy_start (review 1.6)."""
    k = (name, None if t_fit is None else float(t_fit))
    if k not in _FAIR_MODELS:
        if name not in FAIR_LOADERS:
            if (name, None) in _FAIR_MODELS:
                raise ValueError(f"fair model {name!r} is a registered object: it cannot be refitted at t_fit={t_fit}")
            raise AssertionError(f"unknown fair model {name!r} (register it with register_fair_model)")
        mod, cls = FAIR_LOADERS[name]
        if FAIRPRICE not in sys.path:
            sys.path.insert(0, FAIRPRICE)
        C = getattr(importlib.import_module(mod), cls)
        m = C.from_db() if t_fit is None else C.from_db(t_fit=float(t_fit))
        cut = (getattr(m, "fit_info", None) or {}).get("t_cutoff")
        if cut is None:                       # (a module that does not record it yet: the cutoff it was given)
            cut = float(t_fit) if t_fit is not None else _loader_default_t_fit(C)
        elif t_fit is not None and abs(float(cut) - float(t_fit)) > EPS:
            raise AssertionError(f"{name}: fitted up to {cut}, asked for t_fit={t_fit}")
        _FAIR_MODELS[k] = m
        _FAIR_CUTOFF[k] = None if cut is None else float(cut)
    return _FAIR_MODELS[k]


def fair_cutoff(name, t_fit=None):
    """The time the fair object's constants were fitted up to (None: unknown)."""
    fair_model(name, t_fit)
    return _FAIR_CUTOFF[(name, None if t_fit is None else float(t_fit))]


def warm_fair_model(name, data, t_fit=None):
    """Evaluate the fair object once per key so its lazy per-key state is built before a fork pool copies it."""
    m = fair_model(name, t_fit)
    for k in data["keys"]:
        m.predict(k, np.array([T_END]))
    return m


class KeyData:
    """Everything one item key needs, as sorted numpy arrays."""
    pass


class _Cand(tuple):
    """A lift candidate (one liftable reading), read by column name like a dict (o["price_each"]); a tuple takes a
    quarter of a dict's memory."""
    __slots__ = ()
    COLS = ("t", "listing_id", "quote_id", "lineage_id", "price_each", "price_bundle", "bundle_size", "qty_items",
            "qty_bundles", "channel", "room", "scan_id")
    _I = {c: i for i, c in enumerate(COLS)}

    def __getitem__(self, k):
        return tuple.__getitem__(self, _Cand._I[k])


def _prefix_stats(lp):
    """S (median of last 20) and sigma (trimmed std, floored, * sqrt(1+1/n)) for every prefix length n."""
    N = len(lp)
    S = np.full(N + 1, np.nan)
    sig = np.full(N + 1, np.nan)
    for n in range(1, N + 1):
        x = lp[:n]
        S[n] = np.median(lp[max(0, n - 20):n])
        med = np.median(x)
        k = x[np.abs(x - med) <= TRIM]
        sd = k.std(ddof=1) if len(k) >= 2 else 0.03
        sig[n] = max(sd, 0.03) * math.sqrt(1 + 1 / n)
    return S, sig


_SU_COLS = ("key", "universe", "item_id", "fat_finger", "t_seen", "price_each", "quantity", "kind", "t_after", "t_lo",
            "t_lo_src", "id", "channel", "room")             # the sale columns build_keys reads
_BU_COLS = ("key", "universe", "category", "item_id", "recharge", "item_name", "t", "valid_until", "valid_until_hard",
            "price_each", "qty_items", "channel", "lineage_id")
_BU_COLS = tuple(dict.fromkeys(_BU_COLS + _Cand.COLS))      # the reading columns it reads


EQUIP_MIN_TYPICAL = 5   # equip_value.MIN_TYPICAL_SALES: an item's typical copy from at least this many sold copies


def _equip_scores():
    """({listing_id: score}, {sale_id: score}) of regular equipment copies with verified stats and every enhancement
    slot left (equip_value.scrolled False), score = equip_value.score (log10 price units). Others: not in the maps."""
    if REPO not in sys.path:
        sys.path.insert(0, REPO)
    import equip_value as EV
    db = connect()
    slots = EV.load_slots(db)
    out = []
    for table in ("listings", "sales"):
        d = {}
        for i, iid, st in db.execute(f"SELECT id, item_id, stats FROM {table} WHERE stats_checked = 1 AND stats IS NOT NULL "
                                     "AND item_id IS NOT NULL"):
            if iid not in slots:
                continue
            s = json.loads(st)
            if EV.scrolled(s, slots[iid]) is not False:
                continue
            sc = EV.score(s)
            if sc is not None:
                d[int(i)] = sc
        out.append(d)
    db.close()
    return out


def typical_at(kd, t):
    """The item's typical copy's score at t: the median score of its sold copies seen before t (at least
    EQUIP_MIN_TYPICAL), or None (its copies can't be priced then)."""
    i = bisect.bisect_left(kd.typ_t, t)
    return float(np.median(kd.typ_sc[:i])) if i >= EQUIP_MIN_TYPICAL else None


def build_keys(prep, key_start=None):
    """key_start: the first time a buy can happen (default T_START): the keys are those with a liftable quote in
    [key_start, T_END], with their lift candidates from then on (research/optimize/export_scalp.py buys from
    T_END - 1.0; a buy_start before key_start finds nothing to buy)."""
    ks = T_START if key_start is None else key_start
    s, ev = prep["sales"], prep["ev"]
    # sales usable for f: universe keys, not fat fingers (all kinds, one observation per sale)
    # (only the columns read below, and each key's rows taken when it is built: memory)
    su = s.loc[s.universe.notna(), [c for c in _SU_COLS if c in s.columns]].sort_values(["t_seen", "id"],
                                                                                       kind="mergesort")
    # book / lift candidates: universe rows, readings that pass the liftable checks, not placeholders
    bu = ev.loc[ev.universe.notna() & (ev.liftable == 1) & ~ev.placeholder,
                [c for c in _BU_COLS if c in ev.columns]].sort_values(["t", "listing_id"], kind="mergesort")
    keys = {}
    lsc, ssc = _equip_scores()                            # regular equipment copies' scores (equip_stats)
    win_keys = set(bu.loc[(bu.t >= ks) & (bu.t <= T_END), "key"])
    sal_at = su.groupby("key", sort=False).indices          # key -> its rows' positions (as groupby's groups)
    book_at_ = bu.groupby("key", sort=False).indices
    for key in sorted(win_keys):
        b = bu.iloc[book_at_[key]]
        g = su.iloc[sal_at[key]] if key in sal_at else None
        kd = KeyData()
        kd.key = key
        kd.universe = b.universe.iloc[0]               # v2: the report group (Etc, Use, Setup, Cash/NX, Equip)
        kd.category = b.category.iloc[0]
        kd.item_id = int(b.item_id.iloc[0])
        # v2 key rule: the key is the item_id (no stat bucket), one group per key, no excluded rows
        assert key == str(kd.item_id) and "|" not in key, key
        assert kd.universe in GROUPS and b.universe.nunique() == 1, key
        assert not b.recharge.any() and not (b.category == "Pet").any(), key
        assert g is None or (g.item_id.astype(int) == kd.item_id).all() and set(g.universe) == {kd.universe}, key
        kd.name = prep["names"].get(kd.item_id, b.item_name.iloc[0])
        # ---- sales history (clean) for the blend; all sales (incl. fat fingers) for the owner's literal mean
        if g is None:
            g = su.iloc[0:0]
        gc = g[~g.fat_finger]
        kd.ts = gc.t_seen.values.astype(float)
        kd.lp = np.log10(gc.price_each.values.astype(float))
        kd.S_by_n, kd.sig_by_n = _prefix_stats(kd.lp)
        kd.ts_all = g.t_seen.values.astype(float)
        kd.qcum_all = np.concatenate([[0.0], np.cumsum(g.quantity.values.astype(float))])   # V (volume_depth)
        pa = pd.Series(g.price_each.values.astype(float))
        kd.mean_by_n = np.concatenate([[np.nan], pa.expanding().mean().values])
        kd.std_by_n = np.concatenate([[np.nan], pa.expanding().std(ddof=1).fillna(0.0).values])
        # ---- book
        kd.bt = b.t.values.astype(float)
        kd.bvu_qb = np.where(b.valid_until.isna(), np.inf, b.valid_until.values.astype(float))
        kd.bvu_hard = np.where(b.valid_until_hard.isna(), np.inf, b.valid_until_hard.values.astype(float))
        kd.bvu = kd.bvu_hard
        kd.bpe = b.price_each.values.astype(float)
        kd.blp = np.log10(kd.bpe)
        kd.bitems = b.qty_items.values.astype(float)
        kd.bch = b.channel.values.astype(int)
        lins, kd.blin = np.unique(b.lineage_id.values, return_inverse=True)
        kd.lin_names = lins
        kd.lin_code = {l: i for i, l in enumerate(lins)}
        # ---- lift candidates inside the window, grouped by scan instant
        w = b[(b.t >= ks) & (b.t <= T_END)].sort_values(["t", "price_each", "listing_id"], kind="mergesort")
        cand = []
        recs = [_Cand(r) for r in zip(*(w[c].tolist() for c in _Cand.COLS))]   # (as to_dict("records"), smaller)
        for r in recs:                      # group by scan instant (cheapest first inside a scan)
            if cand and cand[-1][0] == r["t"]:
                cand[-1][1].append(r)
            else:
                cand.append((float(r["t"]), [r]))
        kd.cand = cand
        # ---- fill tape: sold + partial (exact quantities), and bounded first-sight sales for the variant
        tp = g[g.kind.isin(["sold", "partial"])].copy()
        tp["sa_eff"] = tp.t_after
        # (every bounded first-sight sale; sim_key keeps those within cfg['sofs_max_h'] under sofs_tape: review ENG-8)
        fs = g[g.kind.isin(('sold_on_first_sight', 'partial_on_first_sight')) & g.t_lo.notna() & g.t_lo_src.isin(FILL_SRC)].copy()
        fs["sa_eff"] = fs.t_lo
        tp["is_sofs"] = False
        fs["is_sofs"] = True
        tape = pd.concat([tp, fs]).sort_values(["t_seen", "id"], kind="mergesort")
        assert tape.sa_eff.notna().all()
        kd.tape = dict(id=tape.id.values.astype(int), kind=tape.kind.values, ch=tape.channel.values.astype(int),
                       room=tape.room.values.astype(int), pe=tape.price_each.values.astype(float),
                       qty=tape.quantity.values.astype(float), sa=tape.sa_eff.values.astype(float),
                       se=tape.t_seen.values.astype(float), sofs=tape.is_sofs.values.astype(bool))
        kd.tape["mid"] = (kd.tape["sa"] + kd.tape["se"]) / 2
        # ---- equipment copies (equip_stats): each book reading's, tape sale's and lift candidate's score (NaN /
        # missing: not known), and the item's sold copies' scores in time order for its typical copy (no look-ahead)
        if kd.universe == "Equip":
            kd.lsc = lsc
            kd.bsc = np.array([lsc.get(int(x), np.nan) for x in b.listing_id], dtype=float)
            kd.tape["sc"] = np.array([ssc.get(int(x), np.nan) for x in kd.tape["id"]], dtype=float)
            tsc = [(float(t_), ssc[int(i_)]) for t_, i_ in zip(g.t_seen.values, g.id.values) if int(i_) in ssc]
            kd.typ_t = np.array([x[0] for x in tsc], dtype=float)
            kd.typ_sc = np.array([x[1] for x in tsc], dtype=float)
        # observed market volume in the test window (sold + partial, every channel, every seller): liquidity cap
        kd.tape_vol_12h = float(tp.loc[(tp.t_seen >= T_START) & (tp.t_seen <= T_END), "quantity"].sum())
        keys[key] = kd
    # ---- displaced-sales index: lineage -> its sales sorted by t_seen (all kinds)
    sl = s[s.lineage.notna()].sort_values(["t_seen", "id"], kind="mergesort")
    prep["lin_sales"] = {l: list(zip(g.t_seen.values, g.id.values, g.quantity.values))
                         for l, g in sl.groupby("lineage", sort=False)}
    return keys


# ============================================================================================ fair price
def book_at(kd, t, lifted_mask, age_h, bvu=None):
    """As-of book at t: readings with scan time < t, not superseded (valid_until > t), <= age_h old, minus the
    lineages we lifted (lifted_mask None: keep them). Returns (index array into the key's book arrays)."""
    bvu = kd.bvu if bvu is None else bvu
    i0 = bisect.bisect_left(kd.bt, t - age_h / 24)
    i1 = bisect.bisect_left(kd.bt, t)
    if i1 <= i0:
        return np.empty(0, dtype=int)
    idx = np.arange(i0, i1)
    m = bvu[i0:i1] > t
    if lifted_mask is not None:
        m &= ~lifted_mask[kd.blin[i0:i1]]
    idx = idx[m]
    # look-ahead guard: everything used was observed strictly before t
    assert len(idx) == 0 or kd.bt[idx[-1]] < t
    return idx


def fair_at(kd, t, bidx, cfg):
    """f(key, t) from data strictly before t. Returns dict or None (no sales known)."""
    n = bisect.bisect_left(kd.ts, t)
    if n == 0:
        return None
    assert kd.ts[n - 1] < t                         # look-ahead guard (sales)
    nb = len(bidx)
    if cfg["fair"] == "literal":
        na = bisect.bisect_left(kd.ts_all, t)
        assert na == 0 or kd.ts_all[na - 1] < t
        mu, sd = kd.mean_by_n[na], kd.std_by_n[na]
        return dict(n=n, n_all=na, nb=nb, S=np.nan, Q=np.nan, fair=mu, sigma=np.nan, std=sd)
    S = kd.S_by_n[n]
    if nb >= cfg["min_book"]:
        Q = float(np.quantile(kd.blp[bidx], cfg["q_pct"]))
        fl = cfg["w_sales"] * S + (1 - cfg["w_sales"]) * Q
    else:
        Q = np.nan
        fl = S
    return dict(n=n, nb=nb, S=S, Q=Q, fair=10 ** fl, sigma=kd.sig_by_n[n], std=np.nan, src="blend")


def model_fair_at(kd, t, bidx, cfg):
    """f(key, t) from a fair-price object (cfg['fair'] names it): (fair_log10, sigma_log10) = predict(key, [t]),
    which uses only data known strictly before t. n (the K rule) is the engine's own count of clean sales known
    before t. A key the object cannot price (NaN, or sigma <= 0) gets the SPEC v1 blend when fair_fallback =
    'blend', else None (no buy; leftovers marked at 0). The object sees the whole observed book, including the
    quotes we lifted (it cannot know our trades); bidx (our book without them) is only used for the fallback."""
    n = bisect.bisect_left(kd.ts, t)
    if n == 0:
        return None
    assert kd.ts[n - 1] < t                         # look-ahead guard (sales)
    fl, sl = fair_model(cfg["fair"], cfg["fair_t_fit"]).predict(kd.key, np.array([t], dtype=float))
    fl, sl = float(np.asarray(fl)[0]), float(np.asarray(sl)[0])
    if not (math.isfinite(fl) and math.isfinite(sl) and sl > 0):
        if cfg["fair_fallback"] == "blend":
            f = fair_at(kd, t, bidx, dict(cfg, fair="blend"))
            if f is not None:
                f["src"] = "blend_fallback"
            return f
        assert cfg["fair_fallback"] is None, cfg["fair_fallback"]
        return None
    return dict(n=n, nb=len(bidx), S=np.nan, Q=np.nan, fair=10 ** fl, sigma=sl, std=np.nan, src=cfg["fair"])


def fair_any(kd, t, bidx, cfg):
    """f(key, t) under the run's fair choice (built-in blend / literal, or a fair-price object)."""
    if cfg["fair"] in FAIR_BUILTIN:
        return fair_at(kd, t, bidx, cfg)
    return model_fair_at(kd, t, bidx, cfg)


def ask_scope(cfg):
    """'any' (market-wide: the v2 default) or 'chan' (the channel the lot was bought in: v1, *_chan fill rules)."""
    if cfg["ask_scope"] != "auto":
        assert cfg["ask_scope"] in ("any", "chan")
        return cfg["ask_scope"]
    if cfg["fair"] == "literal":
        return "any"
    return "chan" if cfg["fill"].endswith("_chan") else "any"


def volume_at(kd, t, cfg):
    """V(key, t) = vol_frac x average units sold per 12 h, from ALL sales of the key known before t (seen_at < t;
    every kind, recorded quantities, fat fingers included). Trailing 24 h window scaled to 12 h; with less than
    24 h since the key's first known sale, the units since then scaled by the covered span (at least
    vol_min_cover_h). No known sale: V = 0. Returns (V, avg_units_per_12h)."""
    n = bisect.bisect_left(kd.ts_all, t)
    if n == 0:
        return 0.0, 0.0
    assert kd.ts_all[n - 1] < t                     # look-ahead guard
    span = t - kd.ts_all[0]
    if span >= 1.0:
        units = kd.qcum_all[n] - kd.qcum_all[bisect.bisect_left(kd.ts_all, t - 1.0)]
        avg12 = units / 2.0
    else:
        cover = max(span, cfg["vol_min_cover_h"] / 24)
        avg12 = kd.qcum_all[n] * 0.5 / cover
    return cfg["vol_frac"] * avg12, avg12


def depth_quote(pes, items, V):
    """Q*: sort the offers by price_each, remove the cheapest V units (a row only partly removed is still the level),
    and return the price of the first offer above that depth; V < 1 gives the cheapest offer; +inf if the book runs
    out."""
    pes = np.asarray(pes, dtype=float)
    if len(pes) == 0:
        return math.inf
    o = np.argsort(pes, kind="mergesort")
    cum = np.cumsum(np.asarray(items, dtype=float)[o])
    j = int(np.searchsorted(cum, V + 1e-9, side="right"))     # first row whose cumulative items exceed V
    return float(pes[o][j]) if j < len(o) else math.inf


def target_ask(f, cfg, scope_min):
    """The market-based ask before the floor (not rounded): min(fair*10^(b*sigma), scope_min - 1), scope_min =
    market_min (v2 default) or channel_min (v1); literal: min(fair + b*std, market-wide lowest offer). With sell_loc:
    the live store's price (buy_rule.store_price), whatever the market."""
    if cfg["sell_loc"] is not None:
        if REPO not in sys.path:
            sys.path.append(REPO)
        import buy_rule       # (the repository's: the one definition of our store's price)
        return float(buy_rule.store_price(f["fair"], cfg["sell_loc"]))
    if cfg["fair"] == "literal":
        tgt = f["fair"] + cfg["b"] * f["std"]
        if scope_min is not None and cfg["ask_cap"]:      # (review ENG-9: ask_cap=False was ignored here)
            tgt = min(tgt, scope_min)
        return tgt
    tgt = f["fair"] * 10 ** (cfg["b"] * f["sigma"])
    if scope_min is not None and cfg["ask_cap"]:
        tgt = min(tgt, scope_min - 1)
    return tgt


def buy_threshold(f, cfg):
    if cfg["fair"] == "literal":
        thr = f["fair"] - cfg["a"] * f["std"]
    else:
        thr = f["fair"] * 10 ** (-cfg["a"] * f["sigma"])
    return min(thr, f["fair"] * (1 - cfg["min_edge"]))   # (and at least min_edge below fair)


def end_mark(f, cfg):
    """Conservative mark per unit at T_END: a quick sale one sigma below fair, after the fee."""
    if f is None:
        return 0.0
    if cfg["mark_rule"] == "fair_fee":          # owner, 2026-10-10: unsold stock is worth fair less the 3% fee
        return (1 - cfg["fee"]) * f["fair"]
    if cfg["fair"] == "literal":
        return (1 - cfg["fee"]) * max(0.0, f["fair"] - f["std"])
    return (1 - cfg["fee"]) * f["fair"] * 10 ** (-f["sigma"])


# ============================================================================================ A_rank capture table
def load_fill_table(spec):
    """The A_rank capture table: a path to research/optimize/fill_check.py's JSON, or that dict. Checked: the k
    definition and bins are this engine's, every p is in [0, 1], and it records its cutoff (the end of the listing
    intervals it was fitted on: every interval ended strictly before it) and the snapshot's fingerprint."""
    if isinstance(spec, (str, os.PathLike)):
        with open(spec) as fh:
            t = json.load(fh)
        t["_path"] = os.fspath(spec)
    elif isinstance(spec, dict):
        t = dict(spec)
    else:
        raise ValueError(f"fill_table must be a path or a dict, not {type(spec).__name__}")
    for k in ("k_def", "bins", "p", "cutoff", "fingerprint", "book_age_h", "valid_until"):
        if k not in t:
            raise ValueError(f"fill table without {k!r}")
    if t.get("valid", True) is False:            # fill_check could not fit every bin (e.g. no full-coverage data)
        raise FillTableUnusable(f"fill table {t.get('_path', '')} is not usable: {t.get('reason')}",
                                reason=f"no usable fill table: {t.get('reason')}")
    if t["k_def"] != K_DEF or tuple(t["bins"]) != K_BINS:
        raise ValueError(f"fill table fitted on another k definition / bins: {t['k_def']!r} {t['bins']}")
    p = [float(x) for x in t["p"]]
    if len(p) != len(K_BINS) or not all(0.0 <= x <= 1.0 for x in p):
        raise ValueError(f"fill table p must be {len(K_BINS)} values in [0, 1]: {t['p']}")
    t["p"] = p
    t["cutoff"] = float(t["cutoff"])
    return t


FILL_TABLE_FIT_VERSION = 2   # fill_check.FIT_VERSION with the coverage / censoring rules


class FillTableUnusable(ValueError):
    """The A_rank table cannot measure this run: fill_check could not fit it (valid False), or the run's epochs reach
    a thin bin. Callers that can (strategy.run_window) report the window as not measurable. .reason: the why,
    without file paths (for a web page)."""

    def __init__(self, msg, reason=None):
        super().__init__(msg)
        self.reason = reason or msg


def thin_bins_reached(table, lots):
    """The k bins this run's epochs reached that the table fitted on fewer than its min_bin intervals."""
    n = table.get("n_intervals")
    if n is None:
        return []
    lo = int(table.get("min_bin", 100))
    reached = {bisect.bisect_right(K_BINS, ep["k_cheaper"]) - 1 for lot in lots for ep in lot.epochs}
    return [K_LABELS[i] for i in sorted(reached) if n[i] < lo]


def p_of_k(table, k):
    """Per-sale capture share for k cheaper live offers."""
    return table["p"][bisect.bisect_right(K_BINS, k) - 1]


# ============================================================================================ simulation
class Lot:
    __slots__ = ("lot_id", "key", "t_buy", "t_list", "ch", "room", "units", "remaining", "cost", "floor",
                 "fair_buy", "sigma_buy", "snipe", "quote_id", "lineage", "listing_id", "starts", "epochs",
                 "fills", "fac")


def _scope_idx(kd, bidx, scope, ch):
    """The part of the as-of book in scope: market-wide ('any') or the channel ch ('chan')."""
    if scope == "chan":
        return bidx[kd.bch[bidx] == ch]
    assert scope == "any"
    return bidx


def sim_key(kd, cfg, lin_sales, table=None):
    """One key's simulation. table: the A_rank capture table (load_fill_table), required under fill="A_rank"."""
    fee = cfg["fee"]
    delay = cfg["delay_min"] / 1440
    lst = max(delay, cfg["list_min_s"] / 86400)  # listing time after a buy (>= 1 s: review ENG-7)
    H = cfg["horizon_end"]                       # fills, reprices and the end mark stop here
    rank = cfg["fill"] == "A_rank"
    assert cfg["fill"] in FILL_RULES, cfg["fill"]
    assert not rank or table is not None, "fill A_rank needs a fill table"
    assert cfg["fill_priority"] in ("ask", "fifo"), cfg["fill_priority"]
    by_ask = cfg["fill_priority"] == "ask"
    rep = cfg["reprice_min"] / 1440
    age = cfg["book_age_h"]
    queue = cfg["fill"].startswith("C2")
    chan_fill = cfg["fill"].endswith("_chan")
    literal = cfg["fair"] == "literal"
    depth_rule = cfg["buy_rule"] == "volume_depth"
    assert cfg["buy_rule"] in ("volume_depth", "next_best", "threshold_only")
    scope = ask_scope(cfg)                       # where the ask's cap is taken: market-wide (v2) or the buy channel
    fill_scope = "chan" if chan_fill else "any"  # where the tape and the queue ahead come from
    lag = cfg["data_lag_min"] / 1440
    eq = bool(cfg["equip_stats"]) and kd.universe == "Equip"   # this key's copies priced by their stats
    assert not cfg["equip_stats"] or cfg["buy_rule"] == "threshold_only", "equip_stats: threshold_only only"

    def scaled(f, x):
        """f for a copy worth x times the item's typical copy (fair and std scaled; sigma, a ratio, unchanged)."""
        return f if x == 1.0 else dict(f, fair=f["fair"] * x, std=f["std"] * x)

    def fac(score, typ):
        """A copy's factor from its score and the typical score; None when either isn't known."""
        return None if typ is None or score is None or score != score else 10 ** (score - typ)
    bvu = {"hard": kd.bvu_hard, "quote_book": kd.bvu_qb}[cfg["valid_until"]]
    qkeep = cfg["q_keep_lifted"]
    lifted = np.zeros(len(kd.lin_names), dtype=bool)
    lifted_names = set()
    lots, buys, fills, fair_rec, checks = [], [], [], [], dict(buy_checks=0, eligible_checks=0, cand_obs=0, eligible_obs=0,
                                                       unpriced_checks=0, thr_pass=0, planned_fail=0,
                                                       nb_rejected=0, nb_rejected_instants=0, planned_sweep_rejected=0,
                                                       depth_rejected=0, depth_rejected_instants=0)
    displaced = {}
    processed = set()
    used = {}                                   # tape sale id -> quantity used (queue + us), assertion
    heap = []
    seq = 0

    def inputs_at(t):
        """Decision inputs at t from data known by t (t - data lag): the book without our lifts (market or channel
        minimum, queue ahead), and the fair price: a fair object's predict(key, [t - lag]) (data strictly before
        it), or the built-in blend (its Q keeps our lifts when q_keep_lifted) / literal."""
        ti = t - lag
        bidx = book_at(kd, ti, lifted, age, bvu)
        bq = book_at(kd, ti, None, age, bvu) if (qkeep and cfg["fair"] == "blend") else bidx
        return bidx, fair_any(kd, ti, bq, cfg)

    def push(t, pr, item):
        nonlocal seq
        heapq.heappush(heap, (t, pr, seq, item))
        seq += 1

    for t, obs in kd.cand:
        if cfg["buy_start"] - EPS <= t <= cfg["buy_end"] + EPS:
            push(t, 2, ("buy", t, obs))
    T = kd.tape
    # sofs_tape: first-sight sales whose bounded window is <= cfg['sofs_max_h'] (review ENG-8: was DEFAULT's)
    sofs_ok = T["sofs"] & ((T["se"] - T["sa"]) * 24 <= cfg["sofs_max_h"] + EPS)
    tape_sel = (~T["sofs"] | sofs_ok) if cfg["sofs_tape"] else ~T["sofs"]
    tape_sel = tape_sel & (T["se"] <= H + EPS)              # a sale counts only once it is seen, by horizon_end
    assign = T["sa"] if cfg["timing"] == "certain" else T["mid"]
    proc = np.minimum(np.maximum(assign, T["sa"] + PROC_LAG), T["se"])
    first_list = cfg["buy_start"] + lst
    for i in np.nonzero(tape_sel & (assign >= first_list - EPS))[0]:
        push(float(proc[i]), 1, ("sale", int(i)))

    def record_fair(t, f, purpose, eligible=np.nan):
        if cfg["record"] and f is not None:
            fair_rec.append(dict(key=kd.key, t=t, purpose=purpose, eligible=eligible, n_sales=f["n"],
                                 n_book=f["nb"], S_log10=f["S"], Q_log10=f["Q"], fair=f["fair"],
                                 sigma_log10=f["sigma"], std_mesos=f["std"], fair_src=f["src"] if "src" in f else
                                 cfg["fair"], lifted_lineages=int(lifted.sum())))

    def inv_units_at(t):
        u = sum(l.units for l in lots)
        u -= sum(x["units"] for x in fills if x["t_credit"] <= t)
        return u

    def inv_cost_at(t):
        c = sum(l.units * l.cost for l in lots)
        c -= sum(x["units"] * x["cost"] for x in fills if x["t_credit"] <= t)
        return c

    while heap:
        t, pr, _, item = heapq.heappop(heap)
        if item[0] == "epoch":
            lot = item[1]
            if lot.remaining <= EPS:
                continue
            bidx, f = inputs_at(t)                     # f at the epoch start (listing or reprice instant)
            assert f is not None, f"no fair price at an epoch of {lot.lot_id} (it had one at the buy)"
            record_fair(t, f, "list" if not lot.starts else "reprice")
            sc = _scope_idx(kd, bidx, scope, lot.ch)
            smin = float(kd.bpe[sc].min()) if len(sc) else None
            V, _ = volume_at(kd, t - lag, cfg)
            qstar = depth_quote(kd.bpe[sc], kd.bitems[sc], V)        # our own units are not in the book
            capref = (qstar if math.isfinite(qstar) else None) if depth_rule else smin
            if not cfg["ask_cap"] or cfg["sell_loc"] is not None:
                capref = None
            tgt = target_ask(scaled(f, lot.fac), cfg, capref)   # (equip_stats: our copy's fair)
            ask = float(math.ceil(max(lot.floor, tgt) - 1e-9))
            assert ask >= lot.floor - EPS
            # the ask never sits above its cap (the depth quote Q* - 1, or the lowest other offer in scope - 1)
            # unless the floor forces it; market-wide scope means the whole book
            if capref is not None:
                cap_ = capref - (0.0 if literal else 1.0)
                assert ask <= math.ceil(max(lot.floor, cap_) - 1e-9) + EPS, "ask above its market cap"
            assert smin is None or qstar >= smin - EPS
            assert scope == "chan" or len(sc) == len(bidx)
            # queue ahead: other sellers' items at <= our ask in the fill scope's book (lifted lineages excluded)
            qa = 0.0
            if queue:
                qs = _scope_idx(kd, bidx, fill_scope, lot.ch)
                qa = float(kd.bitems[qs][kd.bpe[qs] <= ask + EPS].sum())
            # k: other sellers' live offers below our ask, market-wide (lifted lineages out; the book of market_min)
            if eq:   # stat-normalized: an offer of a worse copy at a lower price isn't cheaper (stats unknown: typical)
                typ = typical_at(kd, t - lag)
                fb = np.array([fac(x, typ) or 1.0 for x in kd.bsc[bidx]], dtype=float)
                kc = int((kd.bpe[bidx] / fb < ask / lot.fac - EPS).sum())
            else:
                kc = int((kd.bpe[bidx] < ask - EPS).sum())
            p_fill = p_of_k(table, kc) * cfg["fill_scale"] if rank else np.nan
            ep = dict(lot_id=lot.lot_id, key=kd.key, epoch=len(lot.starts), start=t, fair=f["fair"] * lot.fac,
                      sigma=f["sigma"], std=f["std"], fair_src=f.get("src", cfg["fair"]), scope=scope, scope_min=smin, V=V, qstar=qstar,
                      target=tgt, floor=lot.floor, ask=ask,
                      q_ahead=qa, q_ahead_left=qa, remaining_at_start=lot.remaining, k_cheaper=kc, p_fill=p_fill)
            lot.starts.append(t)
            lot.epochs.append(ep)
            if t + rep < H - EPS:
                push(t + rep, 0, ("epoch", lot))
        elif item[0] == "sale":
            i = item[1]
            sid = int(T["id"][i])
            assert sid not in processed
            processed.add(sid)
            r = T["qty"][i] - displaced.get(sid, 0.0)
            assert r >= -EPS
            if r <= EPS:
                continue
            tau, pe = assign[i], T["pe"][i]
            # equip_stats: the sale's price as its copy's (sale price / its copy factor; stats unknown: typical), so a
            # sale counts toward a lot when it sold at or above its own fair, as our ask is our copy's fair (owner)
            pe_n = pe / (fac(T["sc"][i], typical_at(kd, tau)) or 1.0) if eq else pe
            qual = []
            for lot in lots:                                  # lots are in FIFO (buy) order
                if lot.remaining <= EPS or lot.t_list > tau + EPS or not lot.starts:
                    continue
                if chan_fill and lot.ch != T["ch"][i]:
                    continue
                e = bisect.bisect_right(lot.starts, tau + EPS) - 1
                if e < 0:
                    continue
                ep = lot.epochs[e]
                if pe_n * lot.fac + EPS < ep["ask"]:
                    continue
                qual.append((lot, ep))
            if not qual:
                continue
            if by_ask:          # a buyer takes the cheapest offer: our cheapest ask first (stable: FIFO among equal asks)
                qual.sort(key=lambda z: z[1]["ask"] / z[0].fac)   # (equip_stats: the cheapest copy-normalized ask)
            given = 0.0
            open_ask = math.inf  # lowest ask of a qualifying lot left with units AND sale units it could have taken
            for lot, ep in qual:
                passing = max(0.0, r - ep["q_ahead_left"])
                sc = ep["p_fill"] if rank else cfg["fill_scale"]      # expected share of each sale unit
                give = min(lot.remaining / sc, passing - given) if sc > 0 else 0.0
                if give > EPS:
                    # price priority (review 1.5): no fill at an ask above a cheaper qualifying lot that still had
                    # units and could have taken more of this sale
                    assert not by_ask or ep["ask"] / lot.fac <= open_ask + EPS, "a fill above a cheaper open lot"
                    u = give * sc
                    u = min(u, lot.remaining)
                    lot.remaining -= u
                    given += give
                    assert ep["ask"] >= lot.floor - EPS
                    x = dict(key=kd.key, lot_id=lot.lot_id, epoch=ep["epoch"], sale_id=sid, sale_kind=T["kind"][i],
                             sale_ch=int(T["ch"][i]), sale_room=int(T["room"][i]), sale_pe=pe, sale_mid=T["mid"][i],
                             sale_sold_after=T["sa"][i], t_credit=T["se"][i], units=u, ask=ep["ask"],
                             k_cheaper=ep["k_cheaper"], p_fill=ep["p_fill"],
                             cost=lot.cost, proceeds=(1 - fee) * ep["ask"] * u,
                             pnl=u * ((1 - fee) * ep["ask"] - lot.cost))
                    fills.append(x)
                    lot.fills.append(x)
                if sc > 0 and lot.remaining > EPS and passing - given > EPS:
                    open_ask = min(open_ask, ep["ask"] / lot.fac)
            # the queue is other sellers' stock, shared by our lots: it is consumed only by the part of the sale
            # that our lots did not take (an item a buyer bought from us did not also leave someone else's shop)
            q_used = 0.0
            rest = max(0.0, r - given)
            for lot, ep in qual:
                take = min(ep["q_ahead_left"], rest)
                ep["q_ahead_left"] -= take
                q_used = max(q_used, take)
            used[sid] = given + q_used
            assert given + q_used <= r + 1e-6, "a tape sale was used beyond its quantity (queue + us)"
        else:                                               # buy decision at a scan instant
            _, t, obs = item
            checks["cand_obs"] += len(obs)
            checks["buy_checks"] += 1
            n = bisect.bisect_left(kd.ts_all, t - lag)    # every sale known, fat fingers included (owner, 2026-10-11 night)
            if n < cfg["K"]:
                if cfg["record"] and n > 0:                   # f history at ineligible instants too (not used)
                    record_fair(t, inputs_at(t)[1], "buy_check", eligible=0)
                continue
            checks["eligible_checks"] += 1
            checks["eligible_obs"] += len(obs)
            bidx, f = inputs_at(t)                         # f at the scan instant t: data strictly before t
            if cfg["scan_dedup"] and len(bidx):
                # a lineage read in this scan is not also an older live reading in the book (a misread seller
                # name can leave one: review ENG-10)
                now = np.fromiter((kd.lin_code[o["lineage_id"]] for o in obs), dtype=int)
                bidx = bidx[~np.isin(kd.blin[bidx], now)]
            record_fair(t, f, "buy_check", eligible=1)
            if f is None:                                   # the fair object cannot price this key: no buy
                checks["unpriced_checks"] += 1
                continue
            thr = buy_threshold(f, cfg)
            if cfg["min_roi_keys"] is not None and kd.key in cfg["min_roi_keys"]:
                thr = min(thr, f["fair"] / (1 + cfg["min_roi"]))   # (x the copy factor below, like the rest)
            # equip_stats: each listing's copy factor (None: scrolled, stats unverified / unread, or no typical copy
            # yet: not bought); the threshold scales with it (buy_threshold is linear in fair)
            typ = typical_at(kd, t - lag) if eq else None
            cf = {o["listing_id"]: (fac(kd.lsc.get(int(o["listing_id"])), typ) if eq else 1.0) for o in obs}
            # ---- the sweep (obs are this scan instant's liftable rows of the key, cheapest first)
            avail = [o for o in obs if not lifted[kd.lin_code[o["lineage_id"]]]]
            sweep, seen_lin = [], set()
            for o in avail:
                if cf[o["listing_id"]] is None or not (o["price_each"] <= thr * cf[o["listing_id"]]):   # (1) the threshold
                    continue
                if cfg["min_slot_gain"] is not None and ((f["fair"] * cf[o["listing_id"]] - o["price_each"])
                                                         * (cfg["slot_units"] or {}).get(kd.key, 1)
                                                         < cfg["min_slot_gain"]):   # (1b) the slot filter
                    checks["slot_filtered"] = checks.get("slot_filtered", 0) + 1
                    continue
                if o["lineage_id"] in seen_lin:             # one lineage is bought at most once
                    continue
                seen_lin.add(o["lineage_id"])
                sweep.append(o)
            if not sweep:
                continue
            checks["thr_pass"] += len(sweep)

            def next_best_after(rows):
                """The cheapest OTHER live offer once `rows` are bought: the market-wide as-of book (other sellers,
                placeholders and our lifted lineages excluded; the lineages bought now too) and the other unsold
                rows of this key in the scan being read now."""
                lins = {o["lineage_id"] for o in rows}
                ids = {o["listing_id"] for o in rows}
                rest = [o["price_each"] for o in avail if o["listing_id"] not in ids]
                bk = [kd.bpe[j_] for j_ in bidx if kd.lin_names[kd.blin[j_]] not in lins]
                return float(min(rest + bk)) if (rest or bk) else math.inf
            V, avg12 = volume_at(kd, t - lag, cfg)

            def depth_after(rows):
                """Q* once `rows` are bought: the as-of book in scope (other sellers, placeholders and our lifted
                lineages excluded; the lineages bought now too) plus the scan's other unsold rows of the key, walked
                up past the V cheapest units."""
                lins = {o["lineage_id"] for o in rows}
                ids = {o["listing_id"] for o in rows}
                sc_ = _scope_idx(kd, bidx, scope, avail[0]["channel"])
                keep = [j_ for j_ in sc_ if kd.lin_names[kd.blin[j_]] not in lins]
                others = [o for o in avail if o["listing_id"] not in ids]
                return depth_quote(list(kd.bpe[keep]) + [o["price_each"] for o in others],
                                   list(kd.bitems[keep]) + [float(o["qty_items"]) for o in others], V)

            def market_min_of(o):
                sc_ = _scope_idx(kd, bidx, scope, o["channel"])
                return float(kd.bpe[sc_].min()) if len(sc_) else None

            nb_rule = cfg["buy_rule"] == "next_best"
            if depth_rule:
                # the owner's volume rule: the V cheapest units on offer are assumed to sell anyway; the first offer
                # above them (Q*) must be above fair, and the planned ask min(fair*10^(b sigma), Q* - 1) must beat the
                # price after the fee. Rows that fail the planned test go back on the book and Q* is recomputed.
                rows, take = list(sweep), []
                while rows:
                    qs = depth_after(rows)
                    if not (qs > f["fair"]):
                        checks["depth_rejected"] += len(rows)     # threshold-passing quotes rejected by Q* <= fair
                        checks["depth_rejected_instants"] += 1
                        break
                    planned = math.ceil(target_ask(f, cfg, qs if math.isfinite(qs) else None) - 1e-9)
                    keep = [o for o in rows if (1 - fee) * planned > o["price_each"]]
                    if len(keep) == len(rows):
                        take = [(o, market_min_of(o), planned) for o in rows]
                        break
                    checks["planned_fail"] += len(rows) - len(keep)
                    rows = keep
                if not take:
                    continue
                nb_sweep = next_best_after([o for o, _, _ in take])
            # (2) the next_best rule: after sweeping every row that passes (1), the next best offer must be > fair
            if not depth_rule:
                nb_sweep = next_best_after(sweep)
            if nb_rule and not (nb_sweep > f["fair"]):
                checks["nb_rejected"] += len(sweep)         # threshold-passing quotes rejected by (2)
                checks["nb_rejected_instants"] += 1
                continue
            # the planned ask after the fee must beat the price (SPEC section 4)
            fail = 0
            if not depth_rule:
                take = []
            for o in ([] if depth_rule else sweep):
                sc = _scope_idx(kd, bidx, scope, o["channel"])
                smin = float(kd.bpe[sc].min()) if len(sc) else None
                planned = math.ceil(target_ask(scaled(f, cf[o["listing_id"]]), cfg, smin) - 1e-9)
                if (1 - fee) * planned > o["price_each"]:
                    take.append((o, smin, planned))
                else:
                    fail += 1
            checks["planned_fail"] += fail
            if nb_rule and fail:
                # a partial sweep would leave a row at or below fair on the market: buy nothing of the key now
                checks["planned_sweep_rejected"] += len(take)
                continue
            if not take:
                continue
            next_best = next_best_after([o for o, _, _ in take])
            qstar = depth_after([o for o, _, _ in take])
            # a sweep that passes (2) leaves no other live offer at or below fair; every row taken is below fair
            assert not nb_rule or (next_best == nb_sweep and next_best > f["fair"] and
                                   all(o["price_each"] < f["fair"] for o, _, _ in take))
            # volume_depth: Q* after the purchase is above fair, and Q* >= the next best offer (depth >= 0)
            assert not depth_rule or (qstar > f["fair"] and all(o["price_each"] < f["fair"] for o, _, _ in take))
            assert qstar >= next_best - EPS
            for o, smin, planned in take:
                lc = kd.lin_code[o["lineage_id"]]
                pe = o["price_each"]
                bundles = int(o["qty_bundles"])
                if cfg["cap"] is not None:
                    room_left = cfg["cap"] - inv_cost_at(t)
                    bundles = min(bundles, int(math.floor(room_left / o["price_bundle"] + 1e-9)))
                if cfg["cap_units_fn"] is not None:      # owner, 2026-10-10: a units cap instead of the mesos cap
                    max_u = cfg["cap_units_fn"](kd.key, volume_at(kd, t - lag, cfg)[1])
                    room_u = max_u - inv_units_at(t)
                    bundles = min(bundles, int(math.floor(room_u / int(o["bundle_size"]) + 1e-9)))
                if bundles <= 0:
                    continue
                assert o["lineage_id"] not in lifted_names, "lineage bought twice"
                lifted[lc] = True
                lifted_names.add(o["lineage_id"])
                units = bundles * int(o["bundle_size"])
                # displaced sales: later sales of this lineage beyond what the seller had left
                keep = max(0, int(o["qty_items"]) - units)
                for ts_, sid_, q_ in lin_sales.get(o["lineage_id"], ()):
                    if ts_ <= t:
                        continue
                    from_kept = min(q_, keep)
                    keep -= from_kept
                    if q_ - from_kept > 0:
                        assert sid_ not in processed, "displaced sale already processed"
                        displaced[int(sid_)] = displaced.get(int(sid_), 0.0) + (q_ - from_kept)
                lot = Lot()
                lot.lot_id = f"{kd.key}#{len(lots)}"
                lot.key, lot.t_buy, lot.t_list = kd.key, t, t + lst
                lot.ch, lot.room = int(o["channel"]), int(o["room"])
                lot.units = lot.remaining = float(units)
                lot.cost = pe
                lot.floor = pe / (1 - fee) + 1 if cfg["sell_loc"] is None else 0.0   # (sell_loc: even below cost)
                lot.fac = cf[o["listing_id"]]                     # 1.0 unless equip_stats
                lot.fair_buy, lot.sigma_buy = f["fair"] * lot.fac, f["sigma"]
                lot.snipe = pe < cfg["snipe_ratio"] * lot.fair_buy
                lot.quote_id, lot.lineage, lot.listing_id = o["quote_id"], o["lineage_id"], o["listing_id"]
                lot.starts, lot.epochs, lot.fills = [], [], []
                lot_buy = dict(key=kd.key, lot_id=lot.lot_id, t=t, scan_id=int(o["scan_id"]), listing_id=o["listing_id"], ch=lot.ch,
                               room=lot.room, quote_id=o["quote_id"], lineage_id=o["lineage_id"],
                               bundle_size=int(o["bundle_size"]), bundles=bundles, units=units,
                               qty_items_listed=int(o["qty_items"]), price_each=pe,
                               price_bundle=o["price_bundle"], cost=units * pe, fair=lot.fair_buy, sigma=f["sigma"],
                               item_fair=f["fair"], copy_factor=lot.fac,
                               std=f["std"], n_sales=f["n"], n_book=f["nb"], threshold=thr * lot.fac, scope_min=smin,
                               planned_ask=planned, floor=lot.floor, snipe=bool(lot.snipe),
                               fair_src=f.get("src", cfg["fair"]), ask_scope=scope, next_best=next_best, V=V,
                               vol12h_avg=avg12, qstar=qstar,
                               sweep_rows=len(take))
                lots.append(lot)
                buys.append(lot_buy)
                if lot.t_list < H - EPS:
                    push(lot.t_list, 0, ("epoch", lot))
    # ---- end of window
    # the spec's mark uses f(T_END) under the run's own fair (blend: our lifted lineages out of Q unless
    # q_keep_lifted; a fair object: predict(key, [T_END]), which sees the whole observed book).
    # Alternative marks, always with the section 7 blend formula (1 - fee) x fair x 10^(-sigma) and the v1 blend:
    #   qall  : Q from the T_END book WITH our lifted lineages (the book as it would be without our trading)
    #   S     : sales only (fair = 10^S), no book
    #   blend : the v1 blend mark under the run's lifted rule (the spec mark itself when fair = blend)
    bidx = book_at(kd, H, None if (qkeep and cfg["fair"] == "blend") else lifted, age, bvu)
    fe = fair_any(kd, H, bidx, cfg)
    record_fair(H, fe, "end_mark")
    mark = end_mark(fe, cfg)
    cb = dict(cfg, fair="blend")
    fb = fe if cfg["fair"] == "blend" else fair_at(kd, H, bidx, cb)
    fq = fair_at(kd, H, book_at(kd, H, None, age, bvu), cb)
    marks = dict(spec=mark, blend=end_mark(fb, cb), qall=end_mark(fq, cb),
                 S=(1 - fee) * 10 ** (fb["S"] - fb["sigma"]) if fb is not None else 0.0)
    return dict(lots=lots, buys=buys, fills=fills, fair_end=fe, mark=mark, marks=marks, fair_rec=fair_rec,
                checks=checks, displaced=displaced, used=used)


# ============================================================================================ summaries
def _tape_vol_12h(kd, cfg):
    """Observed sold + partial units of the key in the 12 h before horizon_end (the liquidity cap)."""
    H = cfg["horizon_end"]
    if H == T_END:
        return kd.tape_vol_12h
    T = kd.tape
    m = ~T["sofs"] & (T["se"] >= H - 0.5) & (T["se"] <= H)
    return float(T["qty"][m].sum())


def summarize_key(kd, out, cfg):
    lots, fills = out["lots"], out["fills"]
    mark = out["mark"]
    tape_vol = _tape_vol_12h(kd, cfg)
    lot_pnl = {}
    for lot in lots:
        real = sum(x["pnl"] for x in lot.fills)
        lot_pnl[lot.lot_id] = real + lot.remaining * (mark * lot.fac - lot.cost)   # (equip_stats: our copy's mark)
    units_b = sum(l.units for l in lots)
    units_s = sum(x["units"] for x in fills)
    realized = sum(x["pnl"] for x in fills)
    left_u = sum(l.remaining for l in lots)
    left_c = sum(l.remaining * l.cost for l in lots)
    left_fu = sum(l.remaining * l.fac for l in lots)   # leftover units in typical-copy units (= left_u without equip_stats)
    left_m = left_fu * mark
    net = realized + left_m - left_c
    # alternative marks (see sim_key) and two caps on the spec mark
    alt = {f"net_mark_{k}": realized + left_fu * out["marks"][k] - left_c for k in ("qall", "S", "blend")}
    alt["net_mark_le_cost"] = realized + sum(l.remaining * min(mark * l.fac - l.cost, 0.0) for l in lots)
    phi = min(1.0, cfg["liq_k"] * tape_vol / left_u) if left_u > EPS else 1.0
    alt["net_liq_capped"] = realized + sum(l.remaining * (phi * (mark * l.fac - l.cost)
                                                          + (1 - phi) * min(mark * l.fac - l.cost, 0.0)) for l in lots)
    snipe_ids = {l.lot_id for l in lots if l.snipe}
    # most capital at once (cost of units held; a unit leaves inventory when its fill is credited at seen_at)
    tl = [(l.t_buy, 1, l.units * l.cost) for l in lots] + [(x["t_credit"], 0, -x["units"] * x["cost"]) for x in fills]
    tl.sort()
    cap, mx = 0.0, 0.0
    for _, _, d in tl:
        cap += d
        mx = max(mx, cap)
    fe = out["fair_end"]
    return dict(
        key=kd.key, item_id=kd.item_id, name=kd.name, category=kd.category, group=kd.universe,
        buys=len(lots), units_bought=units_b, cost_bought=sum(l.units * l.cost for l in lots),
        units_sold=units_s, sell_through=(units_s / units_b) if units_b else np.nan,
        proceeds_after_fee=sum(x["proceeds"] for x in fills), realized=realized,
        leftover_units=left_u, leftover_cost=left_c, leftover_mark=left_m, net=net, **alt,
        # without its best lot; an item whose lots all lose keeps its full (negative) net
        net_ex_largest_trade=(net - max(0.0, max(lot_pnl.values()))) if lots else 0.0,
        largest_trade_pnl=max(lot_pnl.values()) if lots else 0.0,
        largest_fill_pnl=max((x["pnl"] for x in fills), default=0.0),
        tape_vol_12h=tape_vol,
        snipe_buys=len(snipe_ids), net_ex_snipes=net - sum(v for k, v in lot_pnl.items() if k in snipe_ids),
        realized_ex_snipes=realized - sum(x["pnl"] for x in fills if x["lot_id"] in snipe_ids),
        tape_sales_filled=len({x["sale_id"] for x in fills}), fills=len(fills), max_capital=mx,
        fair_end=fe["fair"] if fe else np.nan, sigma_end=fe["sigma"] if fe else np.nan,
        mark_per_unit_end=mark, mark_per_unit_qall=out["marks"]["qall"], mark_per_unit_S=out["marks"]["S"],
        buy_checks=out["checks"]["buy_checks"],
        eligible_checks=out["checks"]["eligible_checks"], cand_obs=out["checks"]["cand_obs"],
        eligible_obs=out["checks"]["eligible_obs"], unpriced_checks=out["checks"]["unpriced_checks"],
        thr_pass=out["checks"]["thr_pass"], planned_fail=out["checks"]["planned_fail"],
        nb_rejected=out["checks"]["nb_rejected"], nb_rejected_instants=out["checks"]["nb_rejected_instants"],
        planned_sweep_rejected=out["checks"]["planned_sweep_rejected"],
        depth_rejected=out["checks"]["depth_rejected"], depth_rejected_instants=out["checks"]["depth_rejected_instants"],
        displaced_sales=len(out["displaced"]),
        displaced_items=sum(out["displaced"].values()),
    ), lot_pnl


def check_config(data, cfg):
    """Refuse a run that would use data from after its own decisions, or that cannot buy anything (raises
    ValueError; checked explicitly, also under python -O). Returns (fill table or None, fair fit cutoff or None)."""
    if cfg["fill"] not in FILL_RULES:
        raise ValueError(f"unknown fill rule {cfg['fill']!r} ({FILL_RULES})")
    H = cfg["horizon_end"]
    if not (cfg["buy_start"] <= cfg["buy_end"] + EPS and cfg["buy_end"] <= H + EPS and H <= T_END + EPS):
        raise ValueError(f"need buy_start <= buy_end <= horizon_end <= T_END: {cfg['buy_start']}, {cfg['buy_end']}, "
                         f"{H}, {T_END}")
    ks = data.get("key_start")
    if ks is None:
        raise ValueError("data has no key_start: build it with load_data(key_start=...)")
    if cfg["buy_start"] < ks - EPS:             # review 2.10: a buy window before key_start silently buys nothing
        raise ValueError(f"buy_start {cfg['buy_start']:.6f} is before the data's key_start {ks:.6f}: "
                         f"load_data(key_start=<= buy_start)")
    table = None
    if cfg["fill"] == "A_rank":
        if cfg["fill_table"] is None:
            raise ValueError("fill A_rank needs cfg['fill_table'] (research/optimize/fill_check.py)")
        table = load_fill_table(cfg["fill_table"])
        if table["cutoff"] > cfg["buy_start"] + EPS:          # no look-ahead
            raise ValueError(f"fill table fitted on listing intervals up to {table['cutoff']:.6f}, after buy_start "
                             f"{cfg['buy_start']:.6f}: fit it with a cutoff <= buy_start")
        if float(table["book_age_h"]) != float(cfg["book_age_h"]) or table["valid_until"] != cfg["valid_until"]:
            raise ValueError(f"fill table k was counted on another book (age {table['book_age_h']} h, "
                             f"{table['valid_until']}) than this run's ({cfg['book_age_h']} h, {cfg['valid_until']})")
        if cfg["fill_table_strict"]:
            here = os.path.realpath(mm_paths.DB)
            if table["fingerprint"].get("realpath") != here:
                raise ValueError(f"fill table fitted on {table['fingerprint'].get('realpath')}, not on this run's "
                                 f"snapshot {here}: fit it on this snapshot (fill_table_strict=False for a deliberate "
                                 f"cross-snapshot test)")
            if table.get("fit_version", 1) < FILL_TABLE_FIT_VERSION:
                raise ValueError(f"fill table fit_version {table.get('fit_version', 1)} < {FILL_TABLE_FIT_VERSION}: "
                                 f"fitted without the coverage / censoring rules; run research/optimize/fill_check.py")
    cut = None
    if cfg["fair"] not in FAIR_BUILTIN:         # review 1.6: the fair object's constants are fitted before buy_start
        cut = fair_cutoff(cfg["fair"], cfg["fair_t_fit"])
        if cut is None:
            raise ValueError(f"fair model {cfg['fair']!r} has no known fit cutoff (register it with t_cutoff=...)")
        if cut > cfg["buy_start"] + EPS:
            raise ValueError(f"fair model {cfg['fair']!r} is fitted on data up to {cut:.6f}, after buy_start "
                             f"{cfg['buy_start']:.6f}: pass fair_t_fit <= buy_start")
    return table, cut


def run(data, config=None, keys=None):
    cfg = dict(DEFAULT)
    if config:
        unknown = set(config) - set(DEFAULT)
        assert not unknown, f"unknown config keys {unknown}"
        cfg.update(config)
    table, fair_cut = check_config(data, cfg)
    t0 = time.time()
    rows, buys, fills, fair_rec, epochs, lot_rows = [], [], [], [], [], []
    tl_all = []
    displaced, used = {}, {}
    strict_bins = table is not None and cfg["fill"] == "A_rank" and cfg["fill_table_strict"]
    thin = set()
    for key in (keys or sorted(data["keys"])):
        kd = data["keys"][key]
        out = sim_key(kd, cfg, data["lin_sales"], table)
        if strict_bins:
            thin.update(thin_bins_reached(table, out["lots"]))
        row, lot_pnl = summarize_key(kd, out, cfg)
        rows.append(row)
        displaced.update(out["displaced"])
        used.update(out["used"])
        for b in out["buys"]:
            b = dict(b, group=kd.universe, name=kd.name, lot_pnl=lot_pnl[b["lot_id"]])
            buys.append(b)
        for x in out["fills"]:
            fills.append(dict(x, group=kd.universe, name=kd.name))
        if cfg["record"]:
            fair_rec.extend(out["fair_rec"])
            for lot in out["lots"]:
                epochs.extend(lot.epochs)
        for lot in out["lots"]:
            tl_all.append((lot.t_buy, 1, kd.universe, lot.units * lot.cost))
            lot_rows.append(dict(lot_id=lot.lot_id, remaining=lot.remaining, units=lot.units))
        for x in out["fills"]:
            tl_all.append((x["t_credit"], 0, kd.universe, -x["units"] * x["cost"]))
    if thin:                                     # (raise, not assert: also under python -O)
        raise FillTableUnusable(f"this run's epochs reach k bins {sorted(thin, key=K_LABELS.index)} that the fill table "
                         f"fitted on fewer than {table.get('min_bin', 100)} intervals {table.get('n_intervals')}: "
                         f"not measurable with this table")
    items = pd.DataFrame(rows)
    peak = {}
    tl_all.sort()
    cur = {}
    for _, _, u, d in tl_all:
        for g in (u, "all"):
            cur[g] = cur.get(g, 0.0) + d
            peak[g] = max(peak.get(g, 0.0), cur[g])
    return dict(cfg=cfg, items=items, buys=pd.DataFrame(buys), fills=pd.DataFrame(fills),
                fair=pd.DataFrame(fair_rec), epochs=pd.DataFrame(epochs), peak_capital=peak,
                displaced=displaced, used=used, key_start=data["key_start"], fair_cutoff=fair_cut,
                fill_table=None if table is None else {k: v for k, v in table.items() if k != "fingerprint"},
                seconds=time.time() - t0)


def totals(res):
    """Totals per group for grid.csv / variants.csv: 'all' (the headline: every group, equipment included) and
    each of GROUPS."""
    it = res["items"]
    out = []
    for u in ("all",) + GROUPS:
        x = it if u == "all" else it[it.group == u]
        out.append(dict(
            group=u, keys_tradable=int((x.eligible_obs > 0).sum()), items_traded=int((x.buys > 0).sum()),
            buys=int(x.buys.sum()), snipe_buys=int(x.snipe_buys.sum()),
            units_bought=x.units_bought.sum(), units_sold=x.units_sold.sum(),
            sell_through=x.units_sold.sum() / x.units_bought.sum() if x.units_bought.sum() else np.nan,
            cost_bought=x.cost_bought.sum(), realized=x.realized.sum(),
            realized_ex_snipes=x.realized_ex_snipes.sum(), leftover_units=x.leftover_units.sum(),
            leftover_cost=x.leftover_cost.sum(), leftover_mark=x.leftover_mark.sum(), net=x.net.sum(),
            net_ex_snipes=x.net_ex_snipes.sum(), net_ex_largest_trade_per_item=x.net_ex_largest_trade.sum(),
            net_mark_qall=x.net_mark_qall.sum(), net_mark_S=x.net_mark_S.sum(),
            net_mark_le_cost=x.net_mark_le_cost.sum(), net_liq_capped=x.net_liq_capped.sum(),
            net_mark_blend=x.net_mark_blend.sum(),
            largest_fill_pnl=x.largest_fill_pnl.max() if len(x) else 0.0,
            largest_fill_key=x.key.iloc[int(np.argmax(x.largest_fill_pnl.values))] if len(x) and x.fills.sum() else None,
            realized_ex_largest_fill=x.realized.sum() - (max(0.0, x.largest_fill_pnl.max()) if len(x) else 0.0),
            tape_sales_filled=int(x.tape_sales_filled.sum()), fills=int(x.fills.sum()),
            sum_max_capital_per_item=x.max_capital.sum(), peak_capital_at_once=res["peak_capital"].get(u, 0.0),
            items_net_positive=int((x.net > 0).sum()), items_net_negative=int((x.net < 0).sum()),
            unpriced_checks=int(x.unpriced_checks.sum()), thr_pass=int(x.thr_pass.sum()),
            planned_fail=int(x.planned_fail.sum()), nb_rejected=int(x.nb_rejected.sum()),
            nb_rejected_instants=int(x.nb_rejected_instants.sum()),
            planned_sweep_rejected=int(x.planned_sweep_rejected.sum()),
            depth_rejected=int(x.depth_rejected.sum()), depth_rejected_instants=int(x.depth_rejected_instants.sum()),
            keys_unpriced=int(((x.eligible_checks > 0) & (x.unpriced_checks == x.eligible_checks)).sum()),
        ))
    return out
