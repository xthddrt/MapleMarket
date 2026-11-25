"""The website's Fair price, Deviation and Equipment deviation tabs brought up to the database's newest scan, from where
the last run left them (owner, 2026-11-24: "froze every fair from when we last did it and only update with new data ...
literally minimize all calculations and memory usage and time it takes. and then implement it in the actual centralized
server to automatically update it every 6 hours or so").

    python research/lean/refresh.py --db /srv/market/data/central.db --state /srv/market/lean --out /srv/market/data

One process on the database itself (read-only, one read transaction: the server goes on writing): no copy of it, no
upload. Each tab's rule is its export's (research/fairprice/export_fair.py, research/optimize/export_equip_deviation.py,
export_deviation.py); fair.py and equip.py say what is kept between runs and when it is all built again.
"""
import argparse
import os
import resource
import sqlite3
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import deviation  # noqa: E402
import equip  # noqa: E402
import fair  # noqa: E402
import feed  # noqa: E402


def refresh(db_path, state, out, log=print, whole=False, pred_seed=None, with_feed=False):
    t0 = time.time()
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, isolation_level=None)
    st = fair.open_state(state)
    try:
        db.execute("BEGIN")
        eq = equip.Equip(db, st, log, os.path.join(out, "equip_deviation_web"))
        r = fair.run_on(db, st, os.path.join(out, "fair_web"), eq, log, whole, pred_seed)
        m = eq.meta
        log(f"equipment deviation: {m['n']:,} offers ({m['since']} - {m['until']})")
        t1 = time.time()
        m = deviation.write(db, st, os.path.join(out, "fair_web"), os.path.join(out, "deviation_web"))
        log(f"deviation: {m['n']:,} offers ({m['since']} - {m['until']}) in {time.time() - t1:.1f} s")
        if with_feed:   # the PCs' pricing feed: the Fair tab's table again, in the buyers' shape (a fresh one lets them buy)
            t1 = time.time()
            m = feed.write(db, st, os.path.join(out, "fair_web"), os.path.join(out, "feed_web"))
            log(f"pricing feed: {m['n_items']:,} items in {time.time() - t1:.2f} s")
        log(f"=== done in {time.time() - t0:.0f} s; peak memory {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.0f} MB")
        return r
    finally:
        db.close()
        st.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--db", required=True)
    ap.add_argument("--state", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--whole", action="store_true", help="from the start, whatever is kept")
    ap.add_argument("--feed", action="store_true", help="also the PCs' pricing feed, <out>/feed_web (a fresh one lets them buy)")
    a = ap.parse_args()
    stamp = lambda m: print(time.strftime("%Y-%m-%d %H:%M:%S"), m, flush=True)   # noqa: E731
    refresh(a.db, a.state, a.out, stamp, a.whole, with_feed=a.feed)
