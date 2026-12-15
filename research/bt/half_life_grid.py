"""The medians' half-life settings against the blended fair's miss (owner, 2026-12-14: "H = N/8, kept between 3 and 20 for
sales and 3 and 50 for quotes. can we test this to see what is the best fit over all the data we have now ... the 6*H
points limit i again feel like its arbitary. and the limit of 3 and 20. can we test no limit, or limit of 1.5 or 2 as a
min"; "also yes test faster half-lives").

A spec overrides live's settings, comma-separated:
  sd, qd   H = N / d for sales / quotes (live 8, 8)
  sf, qf   H's floor (live 3, 3; 0: none, the newest point alone at a tiny N)
  sc, qc   H's cap (live 20, 50; inf: none)
  hd       N's half-life in days, both sides (live 4)
  sh, qh   N's half-life in days for the sales / quotes side only (overrides hd for that side)
  w        the window: live max(6H, 20); 6h: 6H, no 20 floor (a point 6 half-lives back weighs 1.6%); k: the newest 6 x the
           side's cap (the fair of 2026-12-14, OWNER_DECISIONS 215: 60 sales, 300 quotes)
  qx       the ask cap (WORK for the owner, 2026-12-14: "ask it to backtest all data with it across all items we trade"): a
           quote over qx x its group's sales median as of its time (this spec's sales settings; none before a sale) is
           dropped, out of the quote median and Nq
e.g. "sd16,sf1.5" or "hd2". Each spec's medians and N's are saved in <out>/<spec>.npz (a spec already there is not worked
out again), then every spec in <out> is scored: the blended fair (C 10, live premiums) against each sale of a traded
item, mesos-weighted at the going price of live's sales median: mean / 95th pct / bias, by kind, and on the first and
the second half of the days.

    MM_TAPE=... .venv/bin/python research/bt/half_life_grid.py <out folder> <spec> ... [--fit <spec> ...]
(no spec: score only; --fit: refit C, premiums and a shift per kind for those specs)
"""
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "premium"))
import c_grid  # noqa: E402
import fair_rows as R  # noqa: E402
import premium as P  # noqa: E402

T = R.T
LIVE = {"sd": 8.0, "sf": 3.0, "sc": 20.0, "qd": 8.0, "qf": 3.0, "qc": 50.0, "hd": 4.0, "sh": 0.0, "qh": 0.0, "w": "live", "qx": 0.0}
TINY = 1e-3   # (a floor of 0: H this small reads the newest point alone)


def parse(spec):
    p = dict(LIVE)
    for part in filter(None, spec.split(",")):
        k, v = part[:2], part[2:] if part[:1] != "w" else part[1:]
        if k.startswith("w"):
            p["w"] = v
        else:
            p[k] = float(v)
    return p


def win_of(kind, cap=None):
    if kind == "live":
        return None
    if kind == "k":
        return lambda cnt, H, N: np.minimum(cnt, int(6 * cap)).astype(np.int64)
    return lambda cnt, H, N: np.minimum(cnt, np.maximum(1, np.ceil(6 * H))).astype(np.int64)


class Data:
    """The sales (the queries) and both sides, sorted by group and time, per N half-life."""

    def __init__(self):
        q, s = T.quotes(), T.sales()
        with T.meta() as db:
            cash = {i for (i,) in db.execute("SELECT item_id FROM game_items WHERE COALESCE(is_cash, 0) != 0")}
        self.raw, self.qry, self.drops = {}, {}, {}
        self.cash = np.array(sorted(cash), np.int64)
        rows = {"g": [], "item": [], "kind": [], "t": [], "lp": [], "m": []}
        for name, ss, qs in (("items", ~s["equip"], ~q["equip"]),
                             ("equip", s["equip"] & (s["group"] != 0), q["equip"] & (q["group"] != 0))):
            g, item, t, lp, m = s["group"][ss], s["item"][ss], s["t"][ss], s["lp"][ss], s["m"][ss]
            kind = (np.full(len(g), 3) if name == "equip" else
                    np.where(np.isin(item, list(cash)), 2, np.where(item // 10000 == 204, 1, 0)))
            o = np.lexsort((t, g))
            self.raw[name] = ((g, t, lp), (q["group"][qs], q["t"][qs], q["lp"][qs].astype(np.float32)),
                              min(t.min(), q["t"][qs].min()) - 1)
            self.qry[name] = (g[o], t[o])
            for k, v in zip(rows, (g, item, kind, t, lp, m)):
                rows[k].append(v[o])
        del q, s
        self.rows = {k: np.concatenate(v) for k, v in rows.items()}
        self.sides, self.cache = {}, {}

    def side(self, name, which, hd):
        """(g, t, lp, N) of one side (0 sales, 1 quotes) sorted by group and time, N at half-life hd days (one hd kept
        per side: memory)."""
        k = (name, which)
        if k not in self.sides or self.sides[k][0] != hd:
            self.sides.pop(k, None)
            R.HALF_D = hd
            self.sides[k] = (hd, R.side(*self.raw[name][which])[1:])
        return self.sides[k][1]


def work(data, p, spec=""):
    """{S, Ns, Q, Nq} of every sale under spec p (a side at live's settings worked out already in this run: reused)."""
    out = {}
    for side, (d_, f_, c_), cols, h in ((0, (p["sd"], p["sf"], p["sc"]), ("S", "Ns"), p["sh"] or p["hd"]),
                                        (1, (p["qd"], p["qf"], p["qc"]), ("Q", "Nq"), p["qh"] or p["hd"])):
        key = (side, d_, f_, c_, h, p["w"])
        if side == 1 and p["qx"]:
            key += (p["qx"], p["sd"], p["sf"], p["sc"], p["sh"] or p["hd"])
        if key not in data.cache:
            parts = []
            for name in ("items", "equip"):
                if side == 1 and p["qx"]:
                    g, t, lp, N = capped(data, name, p, h, spec)
                else:
                    g, t, lp, N = data.side(name, side, h)
                sg, st = data.qry[name]
                R.HALF_D = h                     # (asof fades N to the sale's time at R.HALF_D)
                med, Nn, _, _ = R.asof(g, t, lp, N, sg, st, (max(f_, TINY), c_), data.raw[name][2], d_, win_of(p["w"], c_))
                parts.append((med, Nn))
            r = tuple(np.concatenate([x[i] for x in parts]) for i in (0, 1))
            live = (LIVE["sd"], LIVE["sf"], LIVE["sc"]) if side == 0 else (LIVE["qd"], LIVE["qf"], LIVE["qc"])
            if (d_, f_, c_) != live:   # (memory: only live's settings are kept for reuse)
                out[cols[0]], out[cols[1]] = r
                continue
            data.cache[key] = r
        out[cols[0]], out[cols[1]] = data.cache[key]
    return out


def capped(data, name, p, h, spec):
    """The quote side (g, t, lp, N sorted) of `name` with the ask cap: each quote over p["qx"] x its group's sales median as
    of its time (strictly earlier sales, this spec's sales settings) left out; the dropped share by kind into data.drops."""
    hs = p["sh"] or p["hd"]
    data.sides.pop((name, 1), None)   # (memory: the uncapped quote side goes)
    g0, t0s, lp0, N0 = data.side(name, 0, hs)
    qg, qt, qlp = data.raw[name][1]
    R.HALF_D = hs
    keep, step = np.ones(len(qg), bool), 2_000_000   # (memory: asof's arrays per query, in chunks)
    for a in range(0, len(qg), step):
        sq = R.asof(g0, t0s, lp0, N0, qg[a:a + step], qt[a:a + step], (max(p["sf"], TINY), p["sc"]), data.raw[name][2],
                    p["sd"], win_of(p["w"], p["sc"]))[0]
        keep[a:a + step] = np.isnan(sq) | (qlp[a:a + step] <= sq + np.log10(p["qx"]))
    kq = (np.full(len(qg), 3) if name == "equip" else
          np.where(np.isin(qg, data.cash), 2, np.where(qg // 10000 == 204, 1, 0)))
    d = data.drops.setdefault(spec, {})
    for k in np.unique(kq):
        sel = kq == k
        d[int(k)] = (int((~keep[sel]).sum()), int(sel.sum()))
    R.HALF_D = h
    out = R.side(qg[keep], qt[keep], qlp[keep])[1:]
    return out


def score_cap(folder, rows, base, specs):
    """The new fair (C 20, live premiums) against each sale of a traded item, base vs each capped spec: the mesos-weighted
    miss (all, by kind, the two halves of the days), the 95th percentile, the median sale / fair; then by item: how many
    improve or worsen and the 10 that move the total most each way."""
    lp, kind, item = rows["lp"].astype(np.float64), rows["kind"], rows["item"]
    S0 = np.load(os.path.join(folder, "live.npz"))["S"].astype(np.float64)
    keep = c_grid.traded(dict(rows, S=S0))
    m = np.where(np.isnan(S0), rows["m"], rows["m"] / 10 ** lp * 10 ** np.nan_to_num(S0))
    day = np.floor(rows["t"])
    half = day < np.median(day[keep])
    prem = np.log10(np.array(P.LIVE))[kind]
    pc = P.pc
    errs = {}
    for spec in [base] + specs:
        v = np.load(os.path.join(folder, spec + ".npz"))
        S, Q, Ns, Nq = (v[k].astype(np.float64) for k in ("S", "Q", "Ns", "Nq"))
        w = np.where(np.isnan(S), 0.0, np.where(np.isnan(Q), 1.0, Ns / np.maximum(Ns + 0.05 * Nq, 1e-12)))
        errs[spec] = lp - (w * np.nan_to_num(S) + (1 - w) * np.nan_to_num(Q - prem))
    ok = keep & ~np.isnan(errs[base]) & ~(np.isnan(np.load(os.path.join(folder, base + ".npz"))["S"]) &
                                         np.isnan(np.load(os.path.join(folder, base + ".npz"))["Q"]))
    print(f"\n=== ask cap on the new fair (C 20, premiums 1.05/1.04/1.10/1.10): {ok.sum():,} sales of traded items, "
          f"{m[ok].sum() / 1e9:.1f}B mesos; mean miss %, mesos-weighted")
    print(f"{'spec':<30} {'all':>6} {'1st hf':>6} {'2nd hf':>6} {'p95':>6} {'sale/fair':>9} | "
          + " ".join(f"{n[:9]:>9}" for n in P.KINDS) + " | quotes dropped by kind")
    for spec in [base] + specs:
        a = np.abs(errs[spec])
        mean = lambda sel: pc((a[sel] * m[sel]).sum() / m[sel].sum())   # noqa: E731
        d = data_drops.get(spec, {})
        dr = " ".join(f"{P.KINDS[k][:5]} {x / max(n, 1):.1%}" for k, (x, n) in sorted(d.items())) if d else ""
        print(f"{spec:<30} {mean(ok):6.2f} {mean(ok & half):6.2f} {mean(ok & ~half):6.2f} {pc(P.wq(a[ok], m[ok], .95)):6.1f} "
              f"{10 ** P.wq(errs[spec][ok], m[ok], .5):9.3f} | " + " ".join(f"{mean(ok & (kind == k)):9.2f}" for k in range(4))
              + f" | {dr}", flush=True)
    with T.meta() as db:
        names = dict(db.execute("SELECT item_id, name FROM game_items"))
    tot = m[ok].sum()
    for spec in specs:
        ids, inv = np.unique(item[ok], return_inverse=True)
        mb = np.bincount(inv, m[ok] * np.abs(errs[base][ok]))
        mc = np.bincount(inv, m[ok] * np.abs(errs[spec][ok]))
        mm = np.bincount(inv, m[ok])
        gain = mb - mc
        better, worse = gain > 1e-9 * mm, gain < -1e-9 * mm
        print(f"\n--- {spec} vs {base}, by item: {better.sum():,} better ({mm[better].sum() / tot:.0%} of mesos), "
              f"{worse.sum():,} worse ({mm[worse].sum() / tot:.0%}), {(~better & ~worse).sum():,} the same; "
              f"total {pc(gain.sum() / tot):+.3f} pts (positive: the cap misses less)")
        for lab, o in (("most better", np.argsort(-gain)[:10]), ("most worse", np.argsort(gain)[:10])):
            print(f"  {lab}: item, pts of the total, its miss % before -> after, its share of mesos")
            for i in o:
                print(f"    {ids[i]:>8} {str(names.get(int(ids[i]), '?'))[:34]:<34} {pc(gain[i] / tot):+7.3f}  "
                      f"{pc(mb[i] / mm[i]):6.2f} -> {pc(mc[i] / mm[i]):6.2f}  {mm[i] / tot:6.2%}")


data_drops = {}


def score_all(folder, rows):
    specs = sorted(f[:-4] for f in os.listdir(folder) if f.endswith(".npz"))
    base = dict(np.load(os.path.join(folder, "live.npz")))
    d = dict(rows, S=base["S"].astype(np.float64))
    keep = c_grid.traded(d)
    m = np.where(np.isnan(d["S"]), d["m"], d["m"] / 10 ** d["lp"] * 10 ** np.nan_to_num(d["S"]))
    day = np.floor(d["t"])
    half = day < np.median(day[keep])
    pc, prem = P.pc, np.log10(np.array(P.LIVE))[d["kind"]]
    print(f"traded sales with a fair: (per spec, the sales with either median); days {d['t'].min():.2f}-{d['t'].max():.2f}")
    print(f"{'spec':<22} {'sales':>9} | {'mean':>6} {'p95':>6} {'bias':>6} | {'1st hf':>6} {'2nd hf':>6} | "
          + " ".join(f"{n[:9]:>9}" for n in P.KINDS))
    order = ["live"] + [s for s in specs if s != "live"]
    for spec in order:
        v = np.load(os.path.join(folder, spec + ".npz"))
        S, Q, Ns, Nq = (v[k].astype(np.float64) for k in ("S", "Q", "Ns", "Nq"))
        q = Q - prem
        w = np.where(np.isnan(S), 0.0, np.where(np.isnan(Q), 1.0, Ns / np.maximum(Ns + Nq / 10.0, 1e-12)))
        f = w * np.nan_to_num(S) + (1 - w) * np.nan_to_num(q)
        ok = keep & ~(np.isnan(S) & np.isnan(Q))
        e = np.abs(d["lp"] - f)
        mean = lambda sel: pc((e[sel] * m[sel]).sum() / m[sel].sum())   # noqa: E731
        bias = pc(((d["lp"] - f)[ok] * m[ok]).sum() / m[ok].sum())
        print(f"{spec:<22} {ok.sum():>9,} | {mean(ok):6.2f} {pc(P.wq(e[ok], m[ok], .95)):6.1f} {bias:+6.2f} | "
              f"{mean(ok & half):6.2f} {mean(ok & ~half):6.2f} | "
              + " ".join(f"{mean(ok & (d['kind'] == k)):9.2f}" for k in range(4)), flush=True)


def score_sides(folder, rows):
    """Each side alone as the fair (owner, 2026-12-14: "i want to have a quotes fair as optimal as it can be and a sales
    fair as optimal as you can have it. assuming you only can use one of the two"): the sales median S against the next
    sale, and the quote median over its kind's premium, Q / p (p each kind's best for this spec: the mesos-weighted
    median of log Q - log price, exact for the mean miss; fitted on the first half too, scored on the second). The
    same sales for every spec (those with a sale / a quote before them: the settings don't change which)."""
    specs = sorted(f[:-4] for f in os.listdir(folder) if f.endswith(".npz"))
    base = dict(np.load(os.path.join(folder, "live.npz")))
    d = dict(rows, S=base["S"].astype(np.float64))
    keep = c_grid.traded(d)
    m = np.where(np.isnan(d["S"]), d["m"], d["m"] / 10 ** d["lp"] * 10 ** np.nan_to_num(d["S"]))
    day = np.floor(d["t"])
    half = day < np.median(day[keep])
    pc, kinds = P.pc, d["kind"]
    for side in ("S", "Q"):
        print(f"\n=== {'sales median alone' if side == 'S' else 'quote median / premium alone'} "
              f"(mean / 95th pct / bias; first half, second half{'' if side == 'S' else ' at the first half premium'}; by kind)")
        print(f"{'spec':<14} {'sales':>9} | {'mean':>6} {'p95':>6} {'bias':>6} | {'1st hf':>6} {'2nd hf':>6} | "
              + " ".join(f"{n[:9]:>9}" for n in P.KINDS) + ("" if side == "S" else "  premiums"))
        mine = [x for x in specs if x == "live" or x[:1] in ("h", "w") or x[:1] == ("s" if side == "S" else "q")]
        for spec in ["live"] + [x for x in mine if x != "live"]:
            v = np.load(os.path.join(folder, spec + ".npz"))[side].astype(np.float64)
            ok = keep & ~np.isnan(v)
            f, f1 = v.copy(), v.copy()
            prem = ""
            if side == "Q":
                ps = []
                for k in range(4):
                    sel, sel1 = ok & (kinds == k), ok & (kinds == k) & half
                    lk = P.wq((v - d["lp"])[sel], m[sel], .5) if sel.any() else 0.0
                    l1 = P.wq((v - d["lp"])[sel1], m[sel1], .5) if sel1.any() else lk
                    f[kinds == k] -= lk
                    f1[kinds == k] -= l1
                    ps.append(10 ** lk)
                prem = "  " + "/".join(f"{x:.3f}" for x in ps)
            e, e1 = np.abs(d["lp"] - f), np.abs(d["lp"] - f1)
            mean = lambda sel, e=e: pc((e[sel] * m[sel]).sum() / m[sel].sum())   # noqa: E731
            bias = pc(((d["lp"] - f)[ok] * m[ok]).sum() / m[ok].sum())
            print(f"{spec:<14} {ok.sum():>9,} | {mean(ok):6.2f} {pc(P.wq(e[ok], m[ok], .95)):6.1f} {bias:+6.2f} | "
                  f"{mean(ok & half):6.2f} {mean(ok & ~half, e1):6.2f} | "
                  + " ".join(f"{mean(ok & (kinds == k)):9.2f}" for k in range(4)) + prem, flush=True)


def fit_specs(folder, rows, specs):
    """C and the premiums refit for each spec (c_grid.fit: exact premiums per C), then a shift per kind (the fair x a
    constant: the mesos-weighted median of log price - log fair), each fitted on the first half of the days and scored
    on the second; beside them the all-days miss at live's C 10 + premiums and at the all-days refit (in-sample)."""
    base = np.load(os.path.join(folder, "live.npz"))
    lp, kind = rows["lp"].astype(np.float64), rows["kind"]
    S0 = base["S"].astype(np.float64)
    keep = c_grid.traded(dict(rows, S=S0))
    m = np.where(np.isnan(S0), rows["m"], rows["m"] / 10 ** lp * 10 ** np.nan_to_num(S0))
    day = np.floor(rows["t"])
    half = day < np.median(day[keep])
    pc = P.pc
    print(f"\n=== C + premiums refit, then a shift per kind (fit on the 1st half of the days, scored on the 2nd)")
    print(f"{'spec':<24} | {'C20 live p':>10} {'2nd hf':>6} | {'refit C':>7} {'all':>6}  premiums                | "
          f"{'1st-hf C':>8} {'2nd hf':>6} | {'+shift':>6}  shifts % (stack/scroll/NX/equip)")
    for spec in specs:
        v = np.load(os.path.join(folder, spec + ".npz"))
        d = {k: v[k].astype(np.float64) for k in ("S", "Ns", "Q", "Nq")}
        d.update(lp=lp, m=m, kind=kind)
        ok = keep & ~(np.isnan(d["S"]) & np.isnan(d["Q"]))

        def fair(c, ps):
            S, Q = d["S"], d["Q"] - np.log10(np.asarray(ps, np.float64))[kind]
            w = np.where(np.isnan(S), 0.0, np.where(np.isnan(Q), 1.0, d["Ns"] / np.maximum(d["Ns"] + d["Nq"] / c, 1e-12)))
            return w * np.nan_to_num(S) + (1 - w) * np.nan_to_num(Q)

        def miss(f, sel):
            return pc((np.abs(lp - f)[sel] * m[sel]).sum() / m[sel].sum())

        def best(sel):
            r = c_grid.fit(d, np.flatnonzero(sel & ~np.isnan(d["Q"])))
            c = min(r, key=lambda x: r[x][1])
            return c, r[c][0]

        f0 = fair(20, P.LIVE)   # (live: C 20, Q_SAY 0.05, since 2026-12-14)
        c, ps = best(ok)
        c1, ps1 = best(ok & half)
        f1 = fair(c1, ps1)
        sh = np.array([P.wq((lp - f1)[ok & half & (kind == k)], m[ok & half & (kind == k)], .5) for k in range(4)])
        print(f"{spec:<24} | {miss(f0, ok):10.2f} {miss(f0, ok & ~half):6.2f} | {c:7g} {miss(fair(c, ps), ok):6.2f}  "
              + "/".join(f"{x:.3f}" for x in ps) + f"  | {c1:8g} {miss(f1, ok & ~half):6.2f} | "
              f"{miss(f1 + sh[kind], ok & ~half):6.2f}  " + "/".join(f"{pc(x):+.1f}" for x in sh), flush=True)


def main(folder, specs):
    caps = specs[specs.index("--cap") + 1:] if "--cap" in specs else []
    specs = specs[:specs.index("--cap")] if "--cap" in specs else specs
    fits = specs[specs.index("--fit") + 1:] if "--fit" in specs else []
    specs = specs[:specs.index("--fit")] if "--fit" in specs else specs
    os.makedirs(folder, exist_ok=True)
    data = Data()
    for spec in ["live"] + specs:
        path = os.path.join(folder, spec + ".npz")
        if os.path.exists(path):
            continue
        p = parse("" if spec == "live" else spec)
        r = work(data, p, spec)
        np.savez(path, **{k: v.astype(np.float32) for k, v in r.items()})
        print(f"worked out {spec}", flush=True)
    data_drops.update(data.drops)
    if caps:   # (--cap base spec ...: only the cap's table, then --fit's)
        score_cap(folder, data.rows, caps[0], caps[1:])
    else:
        score_all(folder, data.rows)
        score_sides(folder, data.rows)
    if fits:
        fit_specs(folder, data.rows, fits)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
