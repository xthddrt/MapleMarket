"""The lean refresh's Fair price tab as it was before 2026-12-06 (research/lean/fair.py; now sales_fair.py makes it)
against export_fair.py's of the same snapshot, item for item.

    .venv-research/bin/python tools/lean_compare.py --ref central/lean_test/ref_A/fair_web --lean central/lean_test/out_A/fair_web

Rows seen at the same moment have no order of their own in export_fair.py's files (pandas sorts them by time alone), so
those lists are compared in a fixed order, each row with its equipment details.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "research", "lean"))
import fair  # noqa: E402


def _key(x):
    return json.dumps(x, sort_keys=True, default=str)


def canon(d):
    eq = d.get("eq") or {}
    n_q, n_s, n_o = len(d["q"]), len(d["sales"]), len(d["quotes"])
    col = lambda k, n: eq.get(k) or [None] * n   # noqa: E731
    out = {k: d.get(k) for k in ("key", "name", "fair_src", "fair", "buys", "fills", "timed")}
    out["q"] = sorted(zip(d["q"], col("qf", n_q), col("qd", n_q), col("qp", n_q)), key=_key)
    out["sales"] = list(zip(d["sales"], col("sf", n_s), col("sd", n_s), col("sp", n_s)))
    out["quotes"] = sorted(zip(d["quotes"], col("of", n_o), col("od", n_o)), key=_key)
    out["eq"] = None if "eq" not in d else {"typical": eq.get("typical"), "keys": sorted(eq)}
    return out


def equip(ref, lean, show):
    """The Equipment deviation tab's file and the buyer's table: the rows matched by what they are (item, time, price,
    sold or listed, seller, shop, channel, room), then what was worked out for each."""
    r = json.load(open(os.path.join(ref, "quotes.json"), encoding="utf-8"))
    l = json.load(open(os.path.join(lean, "quotes.json"), encoding="utf-8"))
    C = {c: i for i, c in enumerate(r["cols"])}
    print("equipment meta:", {k: (r["meta"].get(k), l["meta"].get(k)) for k in ("since", "until", "n", "n_timed", "n_unpriced", "sales", "listed", "spread")
                              if r["meta"].get(k) != l["meta"].get(k)} or "the same")
    key = lambda x: (x[C["iid"]], x[C["t"]], x[C["price"]], x[C["sold"]], x[C["seller"]], x[C["shop"]], x[C["ch"]], x[C["rm"]])   # noqa: E731
    a, b = {}, {}
    for d, rows in ((a, r["rows"]), (b, l["rows"])):
        for x in rows:
            d.setdefault(key(x), []).append(x)
    only_r, only_l = [k for k in a if k not in b], [k for k in b if k not in a]
    print(f"equipment rows: ref {len(r['rows']):,}, lean {len(l['rows']):,}; only ref {len(only_r)}, only lean {len(only_l)}")
    for k in only_r[:show]:
        print("    only ref", a[k][0][:17])
    for k in only_l[:show]:
        print("    only lean", b[k][0][:17])
    diff = {}
    for k in a:
        if k in b:
            x, y = a[k][0], b[k][0]
            for c in ("copy", "kind", "fair", "sd", "sigma_pct", "n", "s24", "c1", "ev", "item", "pc"):
                if x[C[c]] != y[C[c]]:
                    diff.setdefault(c, []).append((x[C[c]], y[C[c]], x[C["item"]], x[C["t"]]))
    print("equipment rows matched:", {c: len(v) for c, v in diff.items()} or "every column the same")
    for c, v in diff.items():
        print("   ", c, v[:show])
    if "fair" in diff:
        import statistics
        rel = sorted(abs(y / x - 1) for x, y, _, _ in diff["fair"])
        print(f"    fair off by: median {100 * statistics.median(rel):.2f}%, 90th {100 * rel[int(0.9 * len(rel))]:.2f}%, max {100 * rel[-1]:.1f}%")
    sr = {k: [x[:2] + x[5:] for x in v] for k, v in r["sales"].items()}
    sl = {k: [x[:2] + x[5:] for x in v] for k, v in l["sales"].items()}
    bad = [k for k in set(sr) | set(sl) if sorted(map(str, sr.get(k, []))) != sorted(map(str, sl.get(k, [])))]
    print(f"equipment sales lists: {len(sr)} items ref, {len(sl)} lean; differing {len(bad)} {bad[:5]}")
    bad = [k for k in set(r["cells"]) | set(l["cells"]) if sorted(r["cells"].get(k, [])) != sorted(l["cells"].get(k, []))]
    print(f"equipment groups' labels: differing items {len(bad)} {bad[:5]}")
    fr = json.load(open(os.path.join(ref, "equip_feed.json"), encoding="utf-8"))["items"]
    fl = json.load(open(os.path.join(lean, "equip_feed.json"), encoding="utf-8"))["items"]
    n = ds = da = 0
    for item in set(fr) | set(fl):
        for g in set(fr.get(item, {})) | set(fl.get(item, {})):
            x, y = fr.get(item, {}).get(g), fl.get(item, {}).get(g)
            n += 1
            if x is None or y is None or x["s"] != y["s"]:
                ds += 1
            elif sorted(map(str, x["a"])) != sorted(map(str, y["a"])):
                da += 1
    print(f"buyer's table: {n:,} groups; {ds} with other sales, {da} with other live asks")


def deviation(ref, lean, show):
    r = json.load(open(os.path.join(ref, "quotes.json"), encoding="utf-8"))
    l = json.load(open(os.path.join(lean, "quotes.json"), encoding="utf-8"))
    a, b = sorted(map(json.dumps, r["rows"])), sorted(map(json.dumps, l["rows"]))
    meta = {k: (r["meta"].get(k), l["meta"].get(k)) for k in r["meta"] if k != "generated" and r["meta"].get(k) != l["meta"].get(k)}
    print(f"deviation: ref {len(a):,} rows, lean {len(b):,}; meta {meta or 'the same'}; rows {'the same' if a == b else 'DIFFER'}; "
          f"timed {'the same' if sorted(map(str, r['timed'])) == sorted(map(str, l['timed'])) else 'DIFFER'}")
    if a != b:
        sa, sb = set(a), set(b)
        print("    only ref", len(sa - sb), sorted(sa - sb)[:show])
        print("    only lean", len(sb - sa), sorted(sb - sa)[:show])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", required=True)
    ap.add_argument("--lean", required=True)
    ap.add_argument("--show", type=int, default=3)
    ap.add_argument("--keys", default="")
    ap.add_argument("--all", action="store_true", help="--ref and --lean are data folders: the three tabs")
    a = ap.parse_args()
    if a.all:
        equip(os.path.join(a.ref, "equip_deviation_web"), os.path.join(a.lean, "equip_deviation_web"), a.show)
        if os.path.exists(os.path.join(a.lean, "deviation_web", "quotes.json")):
            deviation(os.path.join(a.ref, "deviation_web"), os.path.join(a.lean, "deviation_web"), a.show)
        a.ref, a.lean = os.path.join(a.ref, "fair_web"), os.path.join(a.lean, "fair_web")
    ref_items = json.load(open(os.path.join(a.ref, "items.json"), encoding="utf-8"))
    lean_items = json.load(open(os.path.join(a.lean, "items.json"), encoding="utf-8"))
    rk = {r["key"]: r for r in ref_items["items"]}
    lk = {r["key"]: r for r in lean_items["items"]}
    print(f"items: ref {len(rk)}, lean {len(lk)}; only ref {sorted(set(rk) - set(lk))[:10]}, only lean {sorted(set(lk) - set(rk))[:10]}")
    bad_rows = {}
    for k in sorted(set(rk) & set(lk)):
        for f in rk[k]:
            if rk[k][f] != lk[k].get(f):
                bad_rows.setdefault(f, []).append((k, rk[k][f], lk[k].get(f)))
    print("table rows:", {f: len(v) for f, v in bad_rows.items()} or "the same")
    for f, v in bad_rows.items():
        print("   ", f, v[:a.show])
    for f in ("snapshot_ms", "first_ms", "n_priced", "fair_model"):
        if ref_items["meta"].get(f) != lean_items["meta"].get(f):
            print("  meta", f, ref_items["meta"].get(f), lean_items["meta"].get(f))
    bad = {}
    keys = a.keys.split(",") if a.keys else sorted(set(rk) & set(lk))
    for k in keys:
        ref = canon(fair.assemble(a.ref, k) if os.path.isdir(os.path.join(a.ref, "hist")) else
                    json.load(open(os.path.join(a.ref, "item", f"{k}.json"), encoding="utf-8")))
        got = fair.assemble(a.lean, k)
        if got is None:
            bad.setdefault("missing", []).append((k, None))
            continue
        got = json.loads(json.dumps(canon(got)))
        ref = json.loads(json.dumps(ref))
        for f in ref:
            if ref[f] != got[f]:
                if isinstance(ref[f], list):
                    n = min(len(ref[f]), len(got[f]))
                    i = next((i for i in range(n) if ref[f][i] != got[f][i]), n)
                    note = (len(ref[f]), len(got[f]), i, ref[f][i] if i < len(ref[f]) else None, got[f][i] if i < len(got[f]) else None)
                else:
                    note = (ref[f], got[f])
                bad.setdefault(f, []).append((k, note))
    print(f"item files: {len(keys)} compared;", {f: len(v) for f, v in bad.items()} or "all the same")
    for f, v in bad.items():
        for k, note in v[:a.show]:
            print("   ", f, k, str(note)[:600])
    return 1 if bad or bad_rows else 0


if __name__ == "__main__":
    sys.exit(main())
