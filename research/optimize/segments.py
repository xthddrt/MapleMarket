"""Per-item J in non-overlapping segments: A = old-only [old T_START, new T_START] (old snapshot), B = shared
[new T_START, old T_END] and C = new-only [old T_END, new T_END] (new snapshot). Buys in the segment; fills to the
snapshot's end. Same strategy as best_items.py.
    MM_DB=central/research_s1.db MM_TAG=s1 python segments.py A ;  python segments.py BC
The segment times come from the named snapshots (code review 2.10: they were hardcoded julian days, already stale):
old = central/research_s1.db, new = central/research.db; a segment runs only on its own snapshot, and each seg_<X>.csv
records the snapshot it came from (seg_<X>.csv.meta.json)."""
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "backtest"))
import best_items as B  # noqa: E402  (puts research/ on sys.path)
import mm_paths  # noqa: E402
import strategy as ST  # noqa: E402

OLD_DB, NEW_DB = ST.snapshot_db("research_s1.db"), ST.snapshot_db("research.db")
OLD_END, NEW_END = mm_paths.last_scan_jd(OLD_DB), mm_paths.last_scan_jd(NEW_DB)
OLD_START, NEW_START = OLD_END - 0.5, NEW_END - 0.5
SEG = {"A": (OLD_START, NEW_START), "B": (NEW_START, OLD_END), "C": (OLD_END, NEW_END)}
SNAP = {"A": OLD_DB, "B": NEW_DB, "C": NEW_DB}

if __name__ == "__main__":
    segs = list(sys.argv[1])
    for s in segs:
        if os.path.realpath(mm_paths.DB) != os.path.realpath(SNAP[s]):
            sys.exit(f"segment {s} runs on {SNAP[s]} (MM_DB), not {mm_paths.DB}")
    if not OLD_START < NEW_START < OLD_END < NEW_END:
        sys.exit(f"the snapshots don't overlap as the segments assume: {SEG}")
    wins = {s: SEG[s] for s in segs}
    R = B.run_windows(wins)
    it0 = R[(0.5, segs[0])][0].set_index("key")
    stack = ST.stackable(it0.index)
    kind = ST.kind_of(it0.group.to_dict(), stack)
    info = pd.DataFrame({"name": it0.name, "kind": pd.Series(kind)})
    for s in segs:
        t = B.item_table(B.window_cands(R, s, kind, stack), info)
        out = os.path.join(HERE, f"seg_{s}.csv")
        t.to_csv(out)
        ST.write_meta(out, segment=s, window=SEG[s])
        print(s, len(t), f"J {t.J.sum():,.0f} ({(SEG[s][1] - SEG[s][0]) * 24:.1f} h)")
