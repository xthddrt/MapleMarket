"""Store-spot research, the test: models (model.py) trained on the earlier crawls, judged on the later ones and on
our own permit tries. Nothing from store.py's spot rules (it's compared at the end, as a baseline only).

  1. Take one out (recall): in each test crawl, every store taken out in turn: is its own place called free given the
     others? (It was: a store stood there.)
  2. Taken next (precision proxy): a test crawl followed by the same channel-room's next crawl within 60 min: of the
     places a model calls free now, how many had a NEW store at the next crawl (someone could open there), against the
     places it calls blocked (if a model is right, ~none of those get a new store while the blockers stay).
  3. Our permit tries (external): both PCs' logs/store_spots.jsonl with the stores seen from the entrance: taken /
     name box = a store could open; refused / refused after naming / nothing = it couldn't.

    MM_DB=<snapshot> .venv-research/Scripts/python.exe research/spotfind/evaluate.py
Writes research/spotfind/results/evaluation_<date>.txt.
"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import data  # noqa: E402
import model as M  # noqa: E402

TEST_SHARE = 0.2
NEXT_MIN = 60
MAX_TEST_CRAWLS = 700


def auc(pos, neg):
    """P(a random positive outranks a random negative), ties half."""
    pos, neg = np.asarray(pos, float), np.asarray(neg, float)
    if not len(pos) or not len(neg):
        return float("nan")
    allv = np.concatenate([pos, neg])
    ranks = pd.Series(allv).rank().values
    return (ranks[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))


def stores_of(d, kind):
    if kind == "seenit":
        return list(zip(d.x.values, d.band.values))
    return d[["x", "yc"]].values


def main():
    t0 = time.time()
    P, C, bands = data.load()
    cut = C.t.quantile(1 - TEST_SHARE)
    train, test = P[P.t < cut], P[P.t >= cut]
    out = [f"crawls: {len(C):,} ({P.t.min():.2f}..{P.t.max():.2f} julian); train {train.crawl_id.nunique():,} crawls "
           f"before {cut:.3f}, test {test.crawl_id.nunique():,} after; floors {({L: [round(v) for v in b] for L, b in bands.items()})}"]
    sp = M.Spacing(train, bands)
    out.append("learned exclusion |dx| by |dy| (10 px bins): " + ", ".join(f"{i * 10}:{v:.0f}" for i, v in enumerate(sp.excl.dx[:20])))
    models = {"spacing": sp, "support": M.Support(sp), "seenit": M.SeenIt(train, bands)}
    rng = np.random.default_rng(1)
    test_ids = list(test.crawl_id.unique())
    if len(test_ids) > MAX_TEST_CRAWLS:
        test_ids = list(rng.choice(test_ids, MAX_TEST_CRAWLS, replace=False))
    T = {cid: d for cid, d in test.groupby("crawl_id") if cid in set(test_ids)}

    # 1. take one out
    loo = {k: [] for k in models}
    for cid, d in T.items():
        L = d.layout.iloc[0]
        for i in range(len(d)):
            r = d.iloc[i]
            if not (M.EDGE <= r.x <= 1366 - M.EDGE):
                continue
            rest = d.drop(d.index[i])
            for k, m in models.items():
                loo[k].append(m.score(L, stores_of(rest, k), int(r.band), [r.x])[0])
    out.append("\n1. Take one out (a store's own place, the others staying): share called free (score > 0)")
    for k in models:
        v = np.array(loo[k])
        out.append(f"   {models[k].name}: {np.mean(v > 0):.1%} of {len(v):,}")

    # 2. taken next
    C2 = C.sort_values("t")
    nxt = {}
    for (ch, room), g in C2.groupby(["channel", "room"]):
        ids, ts = g.crawl_id.values, g.t.values
        for a, b, ta, tb in zip(ids[:-1], ids[1:], ts[:-1], ts[1:]):
            if (tb - ta) * 1440 <= NEXT_MIN:
                nxt[a] = b
    byid = {cid: d for cid, d in P.groupby("crawl_id")}
    res = {k: {"pos": [], "neg": [], "free_taken": [0, 0], "blocked_taken": [0, 0]} for k in models}
    n_pairs = 0
    for cid, d in T.items():
        if cid not in nxt:
            continue
        d2 = byid[nxt[cid]]
        n_pairs += 1
        L = d.layout.iloc[0]
        for b in range(len(bands[L])):
            if (L, b) in data.censored_bands(P, bands):
                continue
            grid = sp.places.grid
            on_now = d[d.band == b].x.values
            on_next = d2[d2.band == b].x.values
            new = np.array([(np.abs(on_next - x) <= M.BIN).any() and not (np.abs(on_now - x) <= M.BIN * 3).any() for x in grid])
            empty_now = np.array([not (np.abs(on_now - x) <= M.BIN).any() for x in grid])
            if not empty_now.any():
                continue
            for k, m in models.items():
                s = m.score(L, stores_of(d, k), b, grid)
                res[k]["pos"] += list(s[empty_now & new])
                res[k]["neg"] += list(s[empty_now & ~new])
                f = (s > 0) & empty_now
                res[k]["free_taken"][0] += int((f & new).sum())
                res[k]["free_taken"][1] += int(f.sum())
                bl = (s <= 0) & empty_now
                res[k]["blocked_taken"][0] += int((bl & new).sum())
                res[k]["blocked_taken"][1] += int(bl.sum())
    out.append(f"\n2. Taken next ({n_pairs} test crawls with the same room crawled again within {NEXT_MIN} min): "
               "of the empty places, those that had a NEW store next time")
    for k, m in models.items():
        r = res[k]
        ft, bt = r["free_taken"], r["blocked_taken"]
        out.append(f"   {m.name}: called free {ft[1]:,} -> {ft[0]:,} taken next ({ft[0] / max(1, ft[1]):.2%}); called blocked "
                   f"{bt[1]:,} -> {bt[0]:,} taken ({bt[0] / max(1, bt[1]):.3%}); AUC (score ranks the taken ones) "
                   f"{auc(r['pos'], r['neg']):.3f}")

    # 3. our permit tries
    tries = []
    for f in ("desk1", "desk2"):
        p = os.path.join(HERE, "external", f"{f}_store_spots.jsonl")
        if os.path.exists(p):
            tries += [dict(json.loads(l), pc=f) for l in open(p, encoding="utf-8") if l.strip()]
    out.append("\n3. Our permit tries (the stores seen from the entrance, the spot's entrance-view sign point)")
    rows = []
    for t in tries:
        if t.get("sign_x") is None or not t.get("stores_from_entrance_dx_dy") and t.get("measured") != "from the entrance":
            continue
        L = data.LAYOUT[t["room"]]
        yb = bands[L]
        b = int(np.abs(np.array(yb) - t["sign_y"]).argmin())
        if abs(yb[b] - t["sign_y"]) > 30:
            continue
        offs = t.get("stores_from_entrance_dx_dy") or []
        st = np.array([[t["sign_x"] + dx, t["sign_y"] + dy] for dx, dy in offs]) if offs else np.zeros((0, 2))
        stb = [(x, int(np.abs(np.array(yb) - y).argmin())) for x, y in st]
        ok = t["result"] in ("taken", "name box (not confirmed)")
        sc = {k: (m.score(L, stb if k == "seenit" else st, b, [t["sign_x"]])[0]) for k, m in models.items()}
        rows.append((t["pc"], t["at"], t["room"], t["sign_x"], t["sign_y"], t["result"], ok, sc))
    for k, m in models.items():
        tp = sum(1 for r in rows if r[6] and r[7][k] > 0)
        fn = sum(1 for r in rows if r[6] and r[7][k] <= 0)
        fp = sum(1 for r in rows if not r[6] and r[7][k] > 0)
        tn = sum(1 for r in rows if not r[6] and r[7][k] <= 0)
        out.append(f"   {m.name}: of {tp + fn} that opened, called free {tp}; of {fp + tn} refused, called blocked {tn}")
    for r in rows:
        out.append(f"     {r[0]} {r[1]} room {r[2]} sign ({r[3]}, {r[4]}) {r[5]:24} " + "  ".join(f"{k} {v:.2f}" for k, v in r[7].items()))
    out.append(f"\n({time.time() - t0:.0f} s)")
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    path = os.path.join(HERE, "results", f"evaluation_{time.strftime('%Y-%m-%d')}.txt")
    open(path, "w", encoding="utf-8").write("\n".join(out))
    print("\n".join(out))


if __name__ == "__main__":
    main()
