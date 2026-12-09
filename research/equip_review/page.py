"""The review page from review.py's output and our equipment buy orders (owner, 2026-12-09: "make this a dashboard with
one after the other where i can click a radio box and comment"). Thinned for the chart: at most CAP of a variant's
sales and of its offers the trigger didn't take (every one it took, every sale under the bid, kept); sellers are not
written. Answers go to the artifact's database (collection reviews, one document a variant).

    python3 research/equip_review/page.py <review.json> <orders.json> <out.html> [<review>_assess.json]

The chart draws one rule's bid and calls at a time (a switch: live, proposal 1 = no unsold-copy cap, A = proposal 1 with
the chance on N as of the newest sale, B = proposal 1 without the chance, C = A on the fair; ab.py), the live bid beside it.
"""
import bisect
import datetime as dt
import json
import os
import sys
import zlib

CAP = 700
WHY = (("too little traded", "on the not-traded list"), ("not read", "stats not read"), ("identical sales", "too few identical sales"),
       ("under 60,000", "our list fair under 60k"), ("over the bid", "over the bid"), ("brings", "profit under the minimum"),
       ("buys it", "the trigger fires"))


def why_code(w):
    if w is None:
        return None
    for i, (part, _) in enumerate(WHY):
        if part in w:
            return i
    return None


def thin(rows, keep, cap):
    must = [r for r in rows if keep(r)]
    rest = [r for r in rows if not keep(r)]
    step = max(1, -(-len(rest) // max(cap, 1)))
    return sorted(must + rest[::step], key=lambda r: r[0]), len(rest) - len(rest[::step])


def main(review, orders_path, out, assess=None):
    d = json.load(open(review))
    orders = json.load(open(orders_path))
    t_end = d["generated"]
    t0 = t_end - d["show"] * 86_400_000
    r0 = t_end - d["days"] * 86_400_000
    mn = lambda t: round((t - t0) / 60000)   # noqa: E731
    rules = (("live", 3, 2), ("p1", 9, 10), ("A", 10, 11), ("B", 11, 12), ("C", 12, 13))   # (name, line point's bid, offer's call)
    tests = {"live": "live+line", "p1": "prop1+line", "A": "A+line", "B": "B+line", "C": "C+line"}
    vs, tot = [], {"offers": 0, "bought": 0, "missed": 0, **{f"{n}_{x}": 0 for n, _, _ in rules for x in ("take", "line", "under")}}
    a = json.load(open(assess)) if assess else {}
    test = a.get("by_key") or {}
    for rank, v in enumerate(d["variants"], 1):
        line = [r for r in v["line"] if r[1] is not None]
        ts = [r[0] for r in line]
        at = lambda t: line[bisect.bisect_right(ts, t) - 1] if bisect.bisect_right(ts, t) else None   # noqa: E731
        under = {n: 0 for n, _, _ in rules}
        sales = []
        for t, p, ours, sk in v["sales"]:
            r, u = at(t), False
            for n, li, _ in rules:
                if not ours and r and r[li] and p <= r[li]:
                    under[n] += 1
                    u = True
            sales.append([mn(t), round(p), 1 if ours else 0, int(u)])
        sales, s_cut = thin(sales, lambda r: r[2] or r[3], CAP)
        sales = [x[:3] for x in sales]
        offers = [[mn(o[0]), round(o[1]), why_code(o[3]), None if o[2] is None else int(o[2]), o[10], o[11], o[12],
                   o[13], o[9] and round(o[9])] for o in v["offers"]]
        c = {n: [sum(1 for o in v["offers"] if o[oi] is not None and int(o[oi]) == 1),
                 sum(1 for o in v["offers"] if o[oi] == 2)] for n, _, oi in rules}
        judged = sum(1 for o in offers if o[3] is not None)
        offers, o_cut = thin(offers, lambda r: r[3] == 1 or any(x for x in r[4:8]), CAP)
        mine = sorted((o for o in orders if o["key"] == v["key"] and o["created_at"]), key=lambda o: o["created_at"])
        ob = []
        for o in mine:
            t = int(dt.datetime.fromisoformat(o["created_at"].replace("Z", "+00:00")).timestamp() * 1000)
            if t < t0:
                continue
            res = (o["result"] or o["status"] or "")[:60]
            ob.append([mn(t), round(o["price"] / max(o["bundle_size"] or 1, 1)), 1 if res.startswith("bought") else 0, res])
        last = line[-1] if line else None
        vs.append({"id": f"{v['item']}-{zlib.crc32(v['key'].encode()):08x}", "rank": rank, "key": v["key"], "name": v["name"],
                   "label": v["label"], "ex": v["excluded"], "n_all": v["n_all"], "n7": v["n7"], "m7": round(v["mesos7"]),
                   "L": [[mn(r[0]), r[1]] + [r[li] for _, li, _ in rules] for r in line], "S": sales, "O": offers, "B": ob,
                   "cut": [s_cut, o_cut], "judged": judged, "c": c, "under": under,
                   "test": {n: [len(x), round(sum(y[2] if y[2] is not None else -y[1] for y in x))]
                            for n, r in tests.items() for x in [test.get(r, {}).get(v["key"], [])]},
                   "last": None if not last else {"fair": last[1], "sell": last[2], "N": last[7],
                                                  "bids": {n: last[li] for n, li, _ in rules}}})
        tot["offers"] += judged
        for n, _, _ in rules:
            tot[f"{n}_take"] += c[n][0]
            tot[f"{n}_line"] += c[n][1]
            tot[f"{n}_under"] += under[n]
        tot["bought"] += sum(1 for b in ob if b[0] >= mn(r0) and b[2])
        tot["missed"] += sum(1 for b in ob if b[0] >= mn(r0) and not b[2])
    # the two lists (owner, 2026-12-09: "i wanted the top 50 in terms of fair value as well")
    for name, flag, by in (("tm", "top_mesos", lambda x: -x["m7"]), ("tf", "top_fair", lambda x: -(x["last"] or {}).get("fair", 0))):
        got = sorted((x for x, v in zip(vs, d["variants"]) if v.get(flag, flag == "top_mesos" and "top_fair" not in v)), key=by)
        for i, x in enumerate(got, 1):
            x[name] = i
    data = {"t0": t0, "r0": mn(r0), "end": mn(t_end), "days": d["days"], "show": d["show"], "tot": tot,
            "why": [w for _, w in WHY], "v": vs, "test": a.get("summary"), "test_days": a.get("days"), "test_stop": a.get("stop")}
    tpl = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "page.html"), encoding="utf-8").read()
    html = tpl.replace("/*DATA*/null", json.dumps(data, separators=(",", ":")).replace("<", "\\u003c"))
    open(out, "w", encoding="utf-8").write(html)
    print(f"{out}: {len(html) / 1e6:.2f} MB, {len(vs)} variants; {tot}")


if __name__ == "__main__":
    main(*sys.argv[1:5])
