"""The website's Fair price tab and the PCs' pricing tables brought up to the database's newest scan, from where
the last run left them; with --tabs the Deviation and Equipment deviation tabs instead, from what that run left (owner, 2026-11-24: "froze every fair from when we last did it and only update with new data ...
literally minimize all calculations and memory usage and time it takes. and then implement it in the actual centralized
server to automatically update it every 6 hours or so").

    python research/lean/refresh.py --db /srv/market/data/central.db --state /srv/market/lean --out /srv/market/data [--feed | --tabs]

One process on the database itself (read-only, one read transaction: the server goes on writing): no copy of it, no
upload. Each tab's rule is its export's (research/fairprice/export_fair.py, research/optimize/export_equip_deviation.py,
export_deviation.py); fair.py and equip.py say what is kept between runs and when it is all built again.
"""
import argparse
import gc
import json
import os
import resource
import sqlite3
import sys
import time
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import deviation  # noqa: E402
import feed  # noqa: E402
import sales_fair  # noqa: E402


def refresh(db_path, state, out, log=print, whole=False, pred_seed=None, with_feed=False, drop_late=False, tabs=False):
    """sales_fair.py since 2026-12-06 (owner: "a fully no link sales framework and sales only pricing logic
    for all items including unique equipments ... only incrementally updated by the data of the last 1 hour"), on the one
    formula of sales and quotes since 2026-12-07 (fair_formula.py; owner: "lets keep this one formula"): the Fair
    price tab, the buyer's equipment table and the pricing feed. fair.py and equip.py: the model before.
    tabs: none of that; the Deviation and Equipment deviation tabs (the offers of the last day against the fairs the
    last run left), made only when asked for from their pages (owner, 2026-12-06: "deviations and equipments page we
    only refresh if i click it and request it"; the Deviation tab took ~200 s of each hourly run on the server).
    pred_seed, drop_late: the model before's, not used."""
    t0 = time.time()
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, isolation_level=None)
    st = sales_fair.open_state(state)
    try:
        db.execute("BEGIN")
        if tabs:
            r = {"rows": sales_fair.tabs(db, st, out, log)}
            t1 = time.time()
            m = deviation.write(db, st, os.path.join(out, "fair_web"), os.path.join(out, "deviation_web"))
            log(f"deviation: {m['n']:,} offers ({m['since']} - {m['until']}) in {time.time() - t1:.1f} s")
        else:
            r = sales_fair.run(db, st, out, log, whole)
        if with_feed and not tabs:   # the PCs' pricing feed: the Fair tab's table again, in the buyers' shape (a fresh one lets them buy)
            t1 = time.time()
            m = feed.write(db, st, os.path.join(out, "fair_web"), os.path.join(out, "feed_web"))
            log(f"pricing feed: {m['n_items']:,} items in {time.time() - t1:.2f} s")
        t1 = time.time()
        st.execute("PRAGMA wal_checkpoint(PASSIVE)")   # (the state's writes into its file, the slow part of them: the tables above are out already)
        log(f"the state into its file in {time.time() - t1:.1f} s")
        log(f"=== done in {time.time() - t0:.0f} s; processor {time.process_time():.1f} s; peak memory {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.0f} MB")
        return r
    finally:
        db.close()
        st.close()


TABS_STATE = os.path.join("tabs_refresh", "state.json")   # (under --out: review_server.ask_tabs asks, this answers)


def tabs_asked(db_path, state, out, log=print):
    """The two tabs made for a request from their pages: its state file says running, then done or failed."""
    path = os.path.join(out, TABS_STATE)
    now = lambda: datetime.now().astimezone().isoformat(timespec="seconds")   # noqa: E731
    try:
        with open(path, encoding="utf-8") as fh:
            cur = json.load(fh)
    except (OSError, ValueError):
        cur = {}

    def put(**kw):
        cur.update(kw)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(cur, fh, indent=1)
        os.replace(path + ".tmp", path)
    put(state="running", started_at=now(), message=None)
    try:
        refresh(db_path, state, out, log, tabs=True)
    except BaseException as e:
        put(state="failed", finished_at=now(), message=f"{type(e).__name__}: {e}"[:300])
        raise
    put(state="done", finished_at=now())


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--db", required=True)
    ap.add_argument("--state", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--whole", action="store_true", help="every sale read again from the first: only when the owner says so (the first run does it by itself)")
    ap.add_argument("--drop-late", action="store_true", help="the owner's call: the rows left out (held.json's late) stay out")
    ap.add_argument("--feed", action="store_true", help="also the PCs' pricing feed, <out>/feed_web (a fresh one lets them buy)")
    ap.add_argument("--tabs", action="store_true", help="the Deviation and Equipment deviation tabs only, as asked for from their pages")
    a = ap.parse_args()
    gc.disable()   # (one short run, nothing in it refers to itself: looking for such things again and again took a sixth of its time)
    stamp = lambda m: print(time.strftime("%Y-%m-%d %H:%M:%S"), m, flush=True)   # noqa: E731
    if a.tabs:
        tabs_asked(a.db, a.state, a.out, stamp)
    else:
        refresh(a.db, a.state, a.out, stamp, a.whole, with_feed=a.feed, drop_late=a.drop_late)
