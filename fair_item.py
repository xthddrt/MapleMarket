"""An item's whole series on the Fair price tab, put together from the files the lean refresh keeps
(research/lean/fair.py: its recent file, written again at every run, and its history file, only ever added to), as
research/fairprice/export_fair.py's item/<key>.json. The central server answers /api/fair/item with it (review_server.py):
standard library only.
"""
import json
import os


def forward(pts):
    """The fair line's points [t ms, fair, low, high] in place, each at its own time or the newest one's before it, if later:
    a run's points for sales uploaded late carry those sales' first sight, hours before the line it adds to (2430045, run
    19 on 2026-12-06: points at 01:48 UTC after 19:58, the chart running back flat; owner: "the fair line goes horizontal
    multiple times? thats a bug right"). The fair is drawn where it was known, never back in time. Returns pts."""
    m = 0
    for p in pts:
        p[0] = m = max(p[0], m)
    return pts


def assemble(out, key, asks=True):
    """export_fair.py's item/<key>.json from the item's history lines and its recent file; None: no such item. asks False:
    the sales and the fair line only, no quote points, offers or time-limited offers (the Fair tab, owner 2026-12-03: "it
    no longer shows asks. it just shows sales. that way loading it should be much faster"; ~2/3 of a busy item's 7 days)."""
    try:
        with open(os.path.join(out, "item", f"{key}.json"), encoding="utf-8") as fh:
            recent = json.load(fh)
    except (OSError, ValueError):
        return None
    parts = []
    try:
        with open(os.path.join(out, "hist", f"{key}.jsonl"), encoding="utf-8") as fh:
            for line in fh:
                if line.endswith("\n"):          # (a line still being written has no end yet)
                    d = json.loads(line)
                    if d["r"] <= recent["r"]:    # (a later run's line: its recent file isn't in yet)
                        parts.append(d)
    except OSError:
        pass
    parts.append(recent)
    has_eq = bool(recent.get("has_eq"))
    q, fair, sales, timed, offers, tq = [], [], [], [], {}, {}
    eqq, eqs = [], []
    none = (None, None, 0)
    for p in parts:
        fair += p.get("f", ())
        sales += p.get("s", ())
        timed += p.get("ts", ())
        if has_eq:
            eqs += p.get("es") or [none] * len(p.get("s", ()))
        if not asks:
            continue
        q += p.get("q", ())
        if has_eq:
            eqq += p.get("eq") or [none] * len(p.get("q", ()))
        eo = p.get("eo")
        for i, row in enumerate(p.get("o", ())):
            cur = offers.get(row[0])
            if cur is None:
                offers[row[0]] = [row[1], row, eo[i] if eo else none]
            else:
                cur[0] = min(cur[0], row[1])
                if row[1] >= cur[1][1]:   # (the offer's latest reading: when it was last seen, its price and quantity then)
                    cur[1], cur[2] = row, eo[i] if eo else none
        for row in p.get("tq", ()):
            if row[0] not in tq or row[1] >= tq[row[0]][1]:
                tq[row[0]] = row
    order = sorted(offers, key=lambda c: (offers[c][0], c))
    out_d = {"generated_ms": recent["generated_ms"], "key": recent["key"], "name": recent["name"], "fair_src": recent.get("fair_src"),
             "q": q, "fair": forward(fair), "buys": [], "fills": [], "sales": sales,
             "quotes": [[offers[c][0]] + offers[c][1][2:] for c in order],
             "timed": sorted(timed + [[r[1], "offer"] + r[2:] for r in tq.values()])}
    if has_eq:
        out_d["eq"] = {"typical": recent.get("typical"), "qf": [x[0] for x in eqq], "qd": [x[1] for x in eqq],
                       "sf": [x[0] for x in eqs], "sd": [x[1] for x in eqs], "sp": [x[2] for x in eqs], "qp": [x[2] for x in eqq]}
        if q:
            out_d["eq"]["of"] = [offers[c][2][0] for c in order]
            out_d["eq"]["od"] = [offers[c][2][1] for c in order]
    return out_d


def line_since(out, key, since_ms):
    """The item's fair line points [t ms, fair, low, high] from the last one at or before since_ms on (the Deviation tab:
    the fair when an offer was seen), read from the end of its files."""
    try:
        with open(os.path.join(out, "item", f"{key}.json"), encoding="utf-8") as fh:
            recent = json.load(fh)
    except (OSError, ValueError):
        return []
    pts = recent.get("f", [])
    if pts and pts[0][0] <= since_ms:
        return forward(pts)
    try:
        with open(os.path.join(out, "hist", f"{key}.jsonl"), "rb") as fh:
            lines = fh.read().split(b"\n")
    except OSError:
        return forward(pts)
    for line in reversed(lines):
        if line:
            d = json.loads(line)
            if d["r"] <= recent["r"]:
                pts = d.get("f", []) + pts
                if pts and pts[0][0] <= since_ms:
                    break
    return forward(pts)


DAY_MS = 86_400_000


def trim(d, since_ms):
    """assemble's item cut to what a chart from since_ms on needs (owner, 2026-12-02: the Fair tab "by default 7 days so
    less history is loaded each time"; the busiest item, Orange Potion, was 10.3 MB whole): the quote points, sales and
    time-limited rows from since_ms, the fair line from its last point before it, the offers still seen at or after it,
    each one's equipment columns with it. In place; returns d."""
    keep = lambda rows, at: [i for i, r in enumerate(rows) if r[at] is not None and r[at] >= since_ms]
    kq, ks = keep(d["q"], 0), keep(d["sales"], 0)
    ko = [i for i, r in enumerate(d["quotes"]) if r[1] is None or r[1] >= since_ms]   # (no last sight: still up)
    f = d["fair"]
    k = next((i for i, p in enumerate(f) if p[0] >= since_ms), len(f))
    d["fair"] = f[max(0, k - 1):]
    if d.get("fair_old"):   # (the line as drawn before 2026-12-25: level_store.redrawn)
        o = d["fair_old"]
        d["fair_old"] = o[max(0, next((i for i, p in enumerate(o) if p[0] >= since_ms), len(o)) - 1):]
    d["q"] = [d["q"][i] for i in kq]
    d["sales"] = [d["sales"][i] for i in ks]
    d["quotes"] = [d["quotes"][i] for i in ko]
    d["timed"] = [r for r in d.get("timed") or [] if r[0] >= since_ms]
    eq = d.get("eq")
    if eq:
        for name, idx in (("qf", kq), ("qd", kq), ("qp", kq), ("sf", ks), ("sd", ks), ("sp", ks), ("of", ko), ("od", ko)):
            if name in eq:
                eq[name] = [eq[name][i] for i in idx]
    d["since_ms"] = since_ms
    return d


def since_for(d, days):
    """The cut for a chart of the last `days` days from the export's time, an hour more (the chart's window ends at the
    data's snapshot, a little before the export; each sale carries its own sold-after time, the fair line its point
    before the cut)."""
    return int(d["generated_ms"] - float(days) * DAY_MS - 3_600_000)
