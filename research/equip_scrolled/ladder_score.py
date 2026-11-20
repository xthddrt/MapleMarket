"""Score walk-forward runs (ladder.py, implied.py: {rows, pred, cuts}) against the website formula on the sales all of
them priced: price-weighted mean |log miss| and the typical (median) miss, by section. The runs' prices are held
between the better and the worse copies' sale prices first (the formula's rule 3, its own bounds), as the formula's are.

    python research/equip_scrolled/ladder_score.py central/research.db ladder.pkl [implied.pkl ...]
The sections' kinds are the first run's.
"""
import collections
import json
import math
import os
import pickle
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model  # noqa: E402

L10 = math.log(10)


def main(db, paths):
    m = model.run(db, offers=False, old=True)      # (the benchmark: the formula before the ladder)
    rule3 = np.where(m["lo"] <= m["hi"], np.clip(m["G"], m["lo"], m["hi"]), m["G"])
    F = {r["id"]: (rule3[i], m["lo"][i], m["hi"][i]) for i, r in enumerate(m["rows"]) if m["real"][i] and np.isfinite(rule3[i])}
    runs = [pickle.load(open(p, "rb")) for p in paths]
    names = ["formula"] + [os.path.basename(p).replace(".pkl", "") for p in paths]
    seen, S = collections.Counter(), []
    for c in runs[0]["rows"]:
        k = (c["item"], json.dumps(c["final"], sort_keys=True), c["L"])
        n = seen[k]
        seen[k] += 1
        ps = [r["pred"].get(c["id"]) for r in runs]
        if c["id"] not in F or any(p is None or not np.isfinite(p) for p in ps) or any(c["t"] < r["cuts"][0] for r in runs):
            continue
        f, lo, hi = F[c["id"]]
        y = math.log10(c["price"])
        e = [y - f] + [y - (p / L10 if lo > hi else min(max(p / L10, lo), hi)) for p in ps]
        kind = ("clean, normal roll" if c["normal"] else "clean, odd roll" if c["k"] == 0 and c["f"] == 0 else
                "clean, slots failed" if c["k"] == 0 else "scrolled, finished" if c["L"] == 0 else "scrolled, slots left")
        S.append((e, c["price"], n, kind, c["type"]))
    tot = sum(s[1] for s in S)
    print(f"{len(S)} sales, {tot / 1e9:.2f}B mesos; price-weighted miss / typical miss")
    print(f"{'':30s} {'sales':>6s} mesos  " + "  ".join(f"{n[:14]:>14s}" for n in names))

    def line(name, sel):
        if len(sel) < 20:
            return
        w = np.array([s[1] for s in sel], float)
        out = []
        for j in range(len(names)):
            e = np.abs([s[0][j] for s in sel])
            out.append(f"{10 ** (np.sum(w * e) / w.sum()) - 1:6.1%} {10 ** np.median(e) - 1:6.1%}")
        print(f"{name:30s} {len(sel):6d} {w.sum() / tot:5.0%}  " + "  ".join(out))

    line("every sale", S)
    for nm, f in (("no identical earlier sale", lambda s: s[2] == 0), ("1-2 identical", lambda s: 1 <= s[2] <= 2), ("3+ identical", lambda s: s[2] >= 3)):
        line(nm, [s for s in S if f(s)])
    for k in ("clean, normal roll", "clean, odd roll", "clean, slots failed", "scrolled, finished", "scrolled, slots left"):
        line(k, [s for s in S if s[3] == k])
        line("   no identical earlier sale", [s for s in S if s[3] == k and s[2] == 0])
    mesos = collections.Counter()
    for s in S:
        mesos[s[4]] += s[1]
    for ty, _ in mesos.most_common():
        line(ty, [s for s in S if s[4] == ty])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
