"""Store-spot research, the test: models (model.py) trained on the earlier crawls, judged on the later ones and on
our own permit tries. Nothing from store.py's spot rules.

v2 (2026-10-13, the owner: "there is space that counts as can't overlap as well ... it includes portals ... i expect
you think rooms 1-6 has more slots is your not factorign that in right"): three Spacing models side by side:
  v1          as published: data.py v1's floors only (it never saw the stores on rooms 1-6's two small floors by the
              cave, data.py), no zones;
  all floors  v1's model on data.py v2's floors;
  v2          all floors + the no-store zones per room (model.Zones).
The tests:
  1. Take one out (recall): in each test crawl, every store taken out in turn: is its own place called free given the
     others? (It was: a store stood there.)
  2. Taken next (precision proxy): a test crawl followed by the same channel-room's next crawl within 60 min: of the
     places a model calls free now, how many had a NEW store at the next crawl (someone could open there), against the
     places it calls blocked (if a model is right, ~none of those get a new store while the blockers stay).
  3. Our permit tries (external): both PCs' logs/store_spots.jsonl with the stores seen from the entrance: taken /
     name box = a store could open; refused / refused after naming / nothing = it couldn't.
  4. Free places in every past crawl (models trained on all crawls, a free place = score >= TAKE_MIN on a floor that
     isn't censored): v1 against v2 by layout, room, channel and floor; the places v1 called free that v2 doesn't,
     and why.
  5. The no-store zones v2 learned (per floor; each room's own edges).
  6. Store kinds (only with MM_KINDS=<a sighting_kind csv: crawl_id, x, y, kind, kind_source>): the spacing for each
     pair of kinds and where each kind stands.

    MM_DB=<snapshot> [MM_KINDS=<csv>] .venv-research/Scripts/python.exe research/spotfind/evaluate.py
Writes research/spotfind/results/evaluation_v2_<date>.txt, free_places_by_crawl_v2_<date>.csv,
free_places_removed_v2_<date>.csv and spot_model_v2_<date>.json (v1's files are kept).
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
TAKE_MIN = 0.15      # a place is free when its score (the take rate, 0 if blocked) is at least this
V1_SHARE = 0.03      # data.py v1's floor rule: the floors it kept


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
    if kind == "v1":
        d = d[d.v1]
    return d[["x", "yc"]].values


def floor_name(L, bands, b):
    return f"{'rooms 1-6' if L == 'A' else 'rooms 7-11'} y{round(bands[L][b])}"


def main():
    t0 = time.time()
    date = time.strftime("%Y-%m-%d")
    P, C, bands = data.load()
    share = P.groupby(["layout", "band"]).size() / P.groupby("layout").size()
    v1_floors = {k for k, v in share.items() if v >= V1_SHARE}
    P["v1"] = [(L, b) in v1_floors for L, b in zip(P.layout, P.band)]
    cens = data.censored_bands(P, bands)
    cut = C.t.quantile(1 - TEST_SHARE)
    train, test = P[P.t < cut], P[P.t >= cut]
    out = [f"crawls: {len(C):,} ({P.t.min():.2f}..{P.t.max():.2f} julian), {len(P):,} store sightings; train "
           f"{train.crawl_id.nunique():,} crawls before {cut:.3f}, test {test.crawl_id.nunique():,} after",
           f"floors (sign y): {({L: [round(v) for v in b] for L, b in bands.items()})}; v1's floors: "
           f"{sorted((L, round(bands[L][b])) for L, b in v1_floors)}; censored: {sorted((L, round(bands[L][b])) for L, b in cens)}; "
           f"signs on the floors v1 dropped: {int((~P.v1).sum()):,}; cut off at the left edge: {int(P.cut.sum()):,}"]
    ex = M.Exclusion(train)
    models = {"v1": M.Spacing(train[train.v1], bands), "allfloors": M.Spacing(train, bands, excl=ex),
              "v2": M.Spacing(train, bands, zones=True, excl=ex)}
    models["v1"].name = "Spacing v1 (v1's floors, no zones)"
    models["allfloors"].name = "Spacing, every floor, no zones"
    models["support"] = M.Support(models["v2"])
    models["seenit"] = M.SeenIt(train, bands)
    out.append("learned exclusion |dx| by |dy| (10 px bins), v1's floors: " +
               ", ".join(f"{i * 10}:{v:.0f}" for i, v in enumerate(models["v1"].excl.dx[:20])))
    out.append("learned exclusion |dx| by |dy| (10 px bins), every floor: " +
               ", ".join(f"{i * 10}:{v:.0f}" for i, v in enumerate(ex.dx[:20])))
    rng = np.random.default_rng(1)
    test_ids = list(test.crawl_id.unique())
    if len(test_ids) > MAX_TEST_CRAWLS:
        test_ids = list(rng.choice(test_ids, MAX_TEST_CRAWLS, replace=False))
    T = {cid: d for cid, d in test.groupby("crawl_id") if cid in set(test_ids)}

    # 1. take one out
    loo = {k: [] for k in models}
    loo_v1f = []
    for cid, d in T.items():
        L, room = d.layout.iloc[0], int(d.room.iloc[0])
        for i in range(len(d)):
            r = d.iloc[i]
            if not (M.EDGE <= r.x <= 1366 - M.EDGE):
                continue
            rest = d.drop(d.index[i])
            loo_v1f.append(bool(r.v1))
            for k, m in models.items():
                loo[k].append(m.score(L, stores_of(rest, k), int(r.band), [r.x], room)[0])
    loo_v1f = np.array(loo_v1f)
    out.append("\n1. Take one out (a store's own place, the others staying): share called free (score > 0); "
               "and at the take-rate floor (score >= 0.15)")
    for k in models:
        v = np.array(loo[k])
        out.append(f"   {models[k].name}: {np.mean(v > 0):.1%} of {len(v):,} (>= 0.15: {np.mean(v >= TAKE_MIN):.1%}); "
                   f"on v1's floors {np.mean(v[loo_v1f] > 0):.1%} of {loo_v1f.sum():,}; on the 2 small floors "
                   f"{np.mean(v[~loo_v1f] > 0) if (~loo_v1f).any() else float('nan'):.1%} of {(~loo_v1f).sum():,}")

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
    grid = models["v2"].places.grid
    for cid, d in T.items():
        if cid not in nxt:
            continue
        d2 = byid[nxt[cid]]
        n_pairs += 1
        L, room = d.layout.iloc[0], int(d.room.iloc[0])
        for b in range(len(bands[L])):
            if (L, b) in cens:
                continue
            on_now = d[d.band == b].x.values
            on_next = d2[d2.band == b].x.values
            new = np.array([(np.abs(on_next - x) <= M.BIN).any() and not (np.abs(on_now - x) <= M.BIN * 3).any() for x in grid])
            empty_now = np.array([not (np.abs(on_now - x) <= M.BIN).any() for x in grid])
            if not empty_now.any():
                continue
            for k, m in models.items():
                s = m.score_grid(L, stores_of(d, k), b, grid, room)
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
        pf, pb = ft[0] / max(1, ft[1]), bt[0] / max(1, bt[1])
        out.append(f"   {m.name}: called free {ft[1]:,} -> {ft[0]:,} taken next ({pf:.2%}); called blocked "
                   f"{bt[1]:,} -> {bt[0]:,} taken ({pb:.3%}); lift {pf / pb if pb else float('nan'):.0f}x; "
                   f"AUC (score ranks the taken ones) {auc(r['pos'], r['neg']):.3f}")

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
        sc = {k: (m.score(L, stb if k == "seenit" else st, b, [t["sign_x"]], t["room"])[0]) for k, m in models.items()}
        why = models["v2"].zones.why_not(L, t["room"], b, t["sign_x"])
        rows.append((t["pc"], t["at"], t["room"], t["sign_x"], t["sign_y"], t["result"], ok, sc, why))
    for k, m in models.items():
        tp = sum(1 for r in rows if r[6] and r[7][k] > 0)
        fn = sum(1 for r in rows if r[6] and r[7][k] <= 0)
        fp = sum(1 for r in rows if not r[6] and r[7][k] > 0)
        tn = sum(1 for r in rows if not r[6] and r[7][k] <= 0)
        tn15 = sum(1 for r in rows if not r[6] and r[7][k] < TAKE_MIN)
        tp15 = sum(1 for r in rows if r[6] and r[7][k] >= TAKE_MIN)
        out.append(f"   {m.name}: of {tp + fn} that opened, called free {tp} (>= 0.15: {tp15}); of {fp + tn} refused, "
                   f"called blocked {tn} (< 0.15: {tn15})")
    for r in rows:
        out.append(f"     {r[0]} {r[1]} room {r[2]} sign ({r[3]}, {r[4]}) {r[5]:24} " +
                   "  ".join(f"{k} {v:.2f}" for k, v in r[7].items()) + (f"   v2: {r[8]}" if r[8] else ""))

    # 4. free places in every past crawl (trained on all crawls)
    out.append(f"\n4. Free places in all {len(C):,} past crawls (models trained on all of them; free = score >= "
               f"{TAKE_MIN} on a floor that isn't censored, x {M.EDGE}..{1366 - M.EDGE})")
    exa = M.Exclusion(P)
    full = {"v1": M.Spacing(P[P.v1], bands), "allfloors": M.Spacing(P, bands, excl=exa),
            "v2": M.Spacing(P, bands, zones=True, excl=exa)}
    v2 = full["v2"]
    grid = v2.places.grid
    rows4, removed, added, freepl = [], [], [], []
    for cid, d in P.groupby("crawl_id"):
        L, room, ch = d.layout.iloc[0], int(d.room.iloc[0]), int(d.channel.iloc[0])
        rec = {"crawl": cid, "layout": L, "room": room, "ch": ch}
        small = d[~d.v1][["x", "yc"]].values
        for k, m in full.items():
            rec[f"free_{k}"] = False
            rec[f"n_{k}"] = 0
        best, fl = (0.0, None, None), {k: [] for k in full}
        for b in range(len(bands[L])):
            if (L, b) in cens:
                continue
            s = {k: m.score_grid(L, stores_of(d, k), b, grid, room) >= TAKE_MIN for k, m in full.items()}
            for k in full:
                rec[f"free_{k}"] |= bool(s[k].any())
                rec[f"n_{k}"] += int(s[k].sum())
                if s[k].any():
                    fl[k].append(str(round(bands[L][b])))
                    freepl += [(k, cid, L, round(bands[L][b]), int(x)) for x in grid[s[k]]]
            if s["v2"].any():
                sv = v2.score_grid(L, stores_of(d, "v2"), b, grid, room)
                j = int(sv.argmax())
                if sv[j] > best[0]:
                    best = (float(sv[j]), round(bands[L][b]), int(grid[j]))
            gone = s["v1"] & ~s["v2"]
            if gone.any():
                xs = grid[gone]
                by_small = v2.excl.blocked(xs, np.full(len(xs), bands[L][b]), small)
                for x, bs in zip(xs, by_small):
                    zone = v2.zones.why_not(L, room, b, x)
                    low = v2.places.take_rate(L, b, [x])[0] < TAKE_MIN
                    reason = (zone if zone else "a store on rooms 1-6's small floors by the cave blocks it" if bs
                              else "take rate under 0.15 once those stores count" if low else "other")
                    removed.append((cid, L, room, round(bands[L][b]), int(x), reason, bool(bs), zone or "", bool(low)))
            new = s["v2"] & ~s["v1"]
            for x in grid[new]:
                added.append((cid, L, room, round(bands[L][b]), int(x)))
        for k in full:
            rec[f"{k}_floors"] = " ".join(fl[k])
        rec["v2_best"] = f"y{best[1]} x{best[2]} ({best[0]:.2f})" if best[1] is not None else ""
        rows4.append(rec)
    F = pd.DataFrame(rows4)
    F.to_csv(os.path.join(HERE, "results", f"free_places_by_crawl_v2_{date}.csv"), index=False)
    R = pd.DataFrame(removed, columns=["crawl", "layout", "room", "floor_y", "x", "reason", "blocked_by_small_floor_store",
                                       "zone_or_end", "take_rate_under_0.15"])
    (R.groupby(["layout", "room", "floor_y", "x", "reason"])
      .agg(crawls=("crawl", "nunique"), also_blocked_by_small_floor_store=("blocked_by_small_floor_store", "sum"))
      .reset_index().to_csv(os.path.join(HERE, "results", f"free_places_removed_v2_{date}.csv"), index=False))
    A = pd.DataFrame(added, columns=["crawl", "layout", "room", "floor_y", "x"])

    def tab(by):
        g = F.groupby(by)[["free_v1", "free_allfloors", "free_v2"]].mean()
        g["crawls"] = F.groupby(by).size()
        return g
    F["rooms"] = F.layout.map({"A": "rooms 1-6", "B": "rooms 7-11"})
    out.append("   share of crawls with a free place (v1 = as published; all floors = v1's model on every floor; v2 = + "
               "the no-store zones):")
    t = tab("rooms")
    t.loc["all"] = [F.free_v1.mean(), F.free_allfloors.mean(), F.free_v2.mean(), len(F)]
    out.append(t.to_string(float_format=lambda v: f"{v:.1%}" if v <= 1 else f"{v:.0f}"))
    out.append("   by room:")
    out.append(tab("room").to_string(float_format=lambda v: f"{v:.1%}" if v <= 1 else f"{v:.0f}"))
    out.append("   by channel:")
    out.append(tab("ch").to_string(float_format=lambda v: f"{v:.1%}" if v <= 1 else f"{v:.0f}"))
    out.append("   free places per crawl (grid places, 5 px apart), mean: " +
               ", ".join(f"{k} {F.groupby('rooms')[f'n_{k}'].mean().round(2).to_dict()}" for k in full))
    # by floor: share of the layout's crawls with a free place on that floor
    out.append("   by floor: share of the layout's crawls with a free place on that floor (v1 / all floors / v2)")
    for L in ("A", "B"):
        G = F[F.layout == L]
        for b in range(len(bands[L])):
            if (L, b) in cens:
                out.append(f"     {floor_name(L, bands, b)}: censored, not scored")
                continue
            yk = str(round(bands[L][b]))
            sh = [G[f"{k}_floors"].fillna("").str.split().apply(lambda l: yk in l).mean() for k in full]
            out.append(f"     {floor_name(L, bands, b)}: " + " / ".join(f"{v:.1%}" for v in sh))
    FP = pd.DataFrame(freepl, columns=["model", "crawl", "layout", "floor_y", "x"])
    FP["x50"] = (FP.x // 50 * 50).astype(int)
    nL = F.groupby("layout").size()
    W = FP.groupby(["model", "layout", "floor_y", "x50"]).crawl.nunique().unstack("model").fillna(0)
    W = W.div(nL, level="layout", axis=0)
    out.append("\n   where the free places are: share of the layout's crawls with a free place in that 50 px of that floor "
               "(each layout's 10 most common in v2, then the 8 most common in v1)")
    for L in ("A", "B"):
        out.append(W.xs(L, level="layout", drop_level=False).sort_values("v2", ascending=False).head(10)
                   .to_string(float_format=lambda v: f"{v:.1%}"))
    out.append(W.sort_values("v1", ascending=False).head(8).to_string(float_format=lambda v: f"{v:.1%}"))
    slot = FP[(FP.model == "v2") & (FP.layout == "B") & (FP.floor_y == round(bands["B"][1])) & (FP.x >= 1150)]
    others = FP[(FP.model == "v2") & ~FP.index.isin(slot.index)]
    out.append(f"   rooms 7-11 without the middle floor's slot at x 1151-1154 (our 5 tries logged at 1161 did nothing): "
               f"free in {others[others.layout == 'B'].crawl.nunique() / nL['B']:.1%} of crawls (with it "
               f"{F[F.layout == 'B'].free_v2.mean():.1%}); rooms 1-6 {F[F.layout == 'A'].free_v2.mean():.1%}")
    out.append(f"\n   places v1 called free that v2 doesn't ({len(R):,} crawl-places in {R.crawl.nunique():,} crawls), "
               "by reason (the first that applies: zone / floor end, then a store on the small floors, then the take rate):")
    out.append(R.groupby(["layout", "reason"]).size().rename("places").reset_index().to_string(index=False))
    out.append("   ... of those, also blocked by a store on the small floors: "
               f"{R.blocked_by_small_floor_store.mean():.1%}; take rate under 0.15 in v2: {R['take_rate_under_0.15'].mean():.1%}")
    R["x50"] = (R.x // 50 * 50).astype(int)
    top = R.groupby(["layout", "floor_y", "x50", "reason"]).agg(places=("x", "size"), crawls=("crawl", "nunique"))
    out.append("   the biggest groups (x in 50 px steps):")
    out.append(top.sort_values("places", ascending=False).head(25).to_string())
    lost = F[F.free_v1 & ~F.free_v2]
    out.append(f"   crawls free in v1 but not v2: {len(lost):,} ({(lost.layout == 'A').sum():,} rooms 1-6, "
               f"{(lost.layout == 'B').sum():,} rooms 7-11); free in v2 but not v1: {int((F.free_v2 & ~F.free_v1).sum()):,}")
    out.append(f"   places v2 calls free that v1 didn't: {len(A):,} crawl-places; by floor and 50 px:")
    A["x50"] = (A.x // 50 * 50).astype(int)
    out.append(A.groupby(["layout", "floor_y", "x50"]).agg(places=("x", "size"), crawls=("crawl", "nunique"))
               .sort_values("places", ascending=False).head(12).to_string())

    # the zones' own effect: every floor without zones -> v2
    gone2 = []
    for cid, d in P.groupby("crawl_id"):
        L, room = d.layout.iloc[0], int(d.room.iloc[0])
        for b in range(len(bands[L])):
            if (L, b) in cens:
                continue
            st = stores_of(d, "v2")
            sa = full["allfloors"].score_grid(L, st, b, grid, room) >= TAKE_MIN
            sv = v2.score_grid(L, st, b, grid, room) >= TAKE_MIN
            for x in grid[sa & ~sv]:
                gone2.append((cid, L, room, round(bands[L][b]), int(x), v2.zones.why_not(L, room, b, x) or "other"))
    G2 = pd.DataFrame(gone2, columns=["crawl", "layout", "room", "floor_y", "x", "reason"])
    out.append(f"\n   the zones' own effect (every floor, no zones -> v2): {len(G2):,} crawl-places in {G2.crawl.nunique():,} "
               "crawls no longer free, by reason:")
    out.append(G2.groupby(["layout", "floor_y", "reason"]).agg(places=("x", "size"), crawls=("crawl", "nunique"),
                                                              x_from=("x", "min"), x_to=("x", "max")).to_string())
    lost2 = F[F.free_allfloors & ~F.free_v2]
    out.append(f"   crawls that lose their last free place to the zones: {len(lost2):,} ({lost2.layout.value_counts().to_dict()}); "
               f"by room {lost2.room.value_counts().sort_index().to_dict()}; gained (a cell px the 5 px grid missed): "
               f"{int((F.free_v2 & ~F.free_allfloors).sum()):,}")
    if len(lost2):
        why = G2[G2.crawl.isin(set(lost2.crawl))].groupby(["layout", "floor_y", "reason"]).crawl.nunique()
        out.append("   ... their free places were: " + "; ".join(f"{L} y{y} {r}: {n}" for (L, y, r), n in why.items()))

    # 5. the zones
    Z = v2.zones
    out.append("\n5. The no-store zones v2 learned (all crawls; sign x in the entrance view; per room: that room's edges)")
    for L in ("A", "B"):
        for b in range(len(bands[L])):
            k = (L, b)
            if k not in Z.layout_span:
                continue
            rooms = sorted(r for (r, bb) in Z.span if bb == b and data.LAYOUT[r] == L)
            out.append(f"   {floor_name(L, bands, b)}{' (censored)' if k in cens else ''}: stores from x "
                       f"{Z.layout_span[k][0]} to {Z.layout_span[k][1]}; per room " +
                       ", ".join(f"{r}: {Z.span[(r, b)][0]}-{Z.span[(r, b)][1]}" for r in rooms))
            for z in Z.zones[k]:
                br = z["by_room"]
                w = [z1 - z0 + 1 for z0, z1 in br.values()]
                mids = [(z0 + z1) / 2 for z0, z1 in br.values()]
                out.append(f"     zone {z['x0']}-{z['x1']}: chances {z['chances']} crawls, no store; per room " +
                           ", ".join(f"{r}: {z0}-{z1}" for r, (z0, z1) in sorted(br.items())) +
                           f"; width {min(w)}-{max(w)} px, middle at sign x {min(mids):.0f}-{max(mids):.0f}")
            for z in Z.unseen[k]:
                out.append(f"     never free {z['x0']}-{z['x1']} (chances {z['chances']}): no store ever, but nothing "
                           "says it's a zone")
            for s0, s1, n in Z.strays[k]:
                out.append(f"     stray: {n} sign(s) at x {s0}-{s1}, set apart, not a place")

    # 6. store kinds (optional)
    kp = os.environ.get("MM_KINDS")
    if kp and os.path.exists(kp):
        K = pd.read_csv(kp)
        K = K[K.kind_source.isin(["image", "shot", "seller"])].drop_duplicates(["crawl_id", "x", "y"])
        PK = P.merge(K[["crawl_id", "x", "y", "kind"]], on=["crawl_id", "x", "y"], how="left")
        PK = PK[PK.kind.isin(["booth", "balloon"]) & ~PK.cut & ~PK.set_index(["layout", "band"]).index.isin(list(cens))]
        out.append(f"\n6. Store kinds ({os.path.basename(kp)}; kinds from the room shot or the seller's other shots: "
                   f"{len(PK):,} sightings, {PK.kind.value_counts().to_dict()})")
        for pair in (("booth", "booth"), ("booth", "balloon"), ("balloon", "balloon")):
            dx, dyb = M.learn_exclusion(PK, kinds=pair)
            out.append(f"   exclusion {pair[0]}-{pair[1]} |dx| by |dy| (10 px): " +
                       ", ".join(f"{i * 10}:{v:.0f}" for i, v in enumerate(dx[:20])))
        for kind in ("booth", "balloon"):
            Zk = M.Zones(PK[PK.kind == kind], bands, exa, blockers=P)
            out.append(f"   {kind}s only: " + "; ".join(
                f"{floor_name(L, bands, b)} {Zk.layout_span[(L, b)][0]}-{Zk.layout_span[(L, b)][1]} zones " +
                ",".join(f"{z['x0']}-{z['x1']}" for z in Zk.zones[(L, b)])
                for (L, b) in sorted(Zk.layout_span)))

    # the model, saved
    js = {"made_from": f"{len(C)} complete crawls, {len(P)} store sightings (all crawls)",
          "floors_sign_y": {L: [float(v) for v in b] for L, b in bands.items()},
          "censored_floors": [f"{L}{b}" for L, b in sorted(cens)],
          "exclusion_dx_by_dy_10px": [float(v) for v in exa.dx],
          "take_rate_threshold": TAKE_MIN, "grid_x": [float(v) for v in grid],
          "take_rate": {f"{L}{b}": [round(float(v), 3) for v in v2.places.take_rate(L, b, grid)] for (L, b) in v2.places.stood},
          "ever_stood": {f"{L}{b}": [int(v) for v in v2.places.stood[(L, b)]] for (L, b) in v2.places.stood},
          "zones": {f"{L}{b}": {"stores_from_to": Z.layout_span[(L, b)],
                                "zones": [{"x0": z["x0"], "x1": z["x1"], "chances": z["chances"],
                                           "by_room": {str(r): v for r, v in z["by_room"].items()}} for z in Z.zones[(L, b)]],
                                "never_free": Z.unseen[(L, b)], "strays": Z.strays[(L, b)],
                                "rooms_from_to": {str(r): Z.span[(r, bb)] for (r, bb) in Z.span if bb == b and data.LAYOUT[r] == L}}
                    for (L, b) in Z.layout_span}}
    json.dump(js, open(os.path.join(HERE, "results", f"spot_model_v2_{date}.json"), "w"), indent=1, default=int)
    out.append(f"\n({time.time() - t0:.0f} s)")
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    path = os.path.join(HERE, "results", f"evaluation_v2_{date}.txt")
    open(path, "w", encoding="utf-8").write("\n".join(out))
    print("\n".join(out))


if __name__ == "__main__":
    main()
