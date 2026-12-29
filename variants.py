"""The Variants tab (owner, 2026-12-11): every equipment variant (an item's copies with the same stats and slots left,
equip_feed.copy_key) in one list (index; those never seen sold: never_sold.py), and one variant's chart (chart): its
sales, its offers (each an unsold listing at a shop's first read) and its fair over time.

The fair line is the blend, what our store lists a copy at to begin with (equip_feed.price's "blend"), at each sale and offer
on what was known then, drawn smoothed as the server's refresh moves it (smoothed(); OWNER_DECISIONS 332, 336, 337); its last
point is now's (equip_feed.price_held).
"""
import bisect
import functools
import json
import math
import statistics
import time

import equip_feed as EF
import fair_formula as F
import trade_items

ORDER = ["STR", "DEX", "INT", "LUK", "HP", "MP", "WATK", "MATK", "WDEF", "MDEF", "ACC", "EVA", "SPD", "JMP"]   # the tooltip's


RANK = {n: i for i, n in enumerate(ORDER)}


@functools.lru_cache(maxsize=200_000)   # (the lists' 68,000 copies are the same ones at every refresh)
def read_key(vkey):
    """(a variant's stats as the game lists them: "INT 12, WDEF 21, MDEF 9, ACC 3", its slots left)."""
    stats, left = json.loads(vkey)
    return ", ".join([f"{n} {v:g}" for n, v in sorted(stats, key=lambda s: (RANK.get(s[0], 99), s[0]))]), left


def label(vkey):
    return read_key(vkey)[0]


JOBS = ((1, "Warrior"), (2, "Magician"), (4, "Bowman"), (8, "Thief"), (16, "Pirate"))


def classes(req_job):
    """Who can wear an item, from game_items.req_job (bit flags): "All" at 0 (Beginner too); None: not known."""
    if req_job is None:
        return None
    return ", ".join(n for b, n in JOBS if req_job & b) or "All"


def q_used(g, kept=None):
    """(quotes the quote median read, its half: each quote counts half as much as the one `half` newer) of a group: every
    one kept, the newest fair_formula.keep(QUOTES) (300) at most, those the cut then leaves out too (fair_formula.CUT). At a
    quote N of 300 or more that many were kept (each counts 1 at its time, less later); under it the count kept is needed
    (kept: the refresh's state's, None: not known)."""
    if not g.get("q"):
        return 0, None
    n, most = g.get("nq") or 0.0, F.keep(F.QUOTES)
    half = F.half_n(n, F.QUOTES)
    if n >= most:
        return most, half
    return (min(kept, most) if kept is not None else None), half


def index(table, names, kept=None, level=None, now_ms=None, jobs=None, life=None, levels=None):
    """Every variant of the buyers' table (equip_feed.json: the ones with a sale), a dict each (key: "item id|copy key"):
    fair: what we'd list a copy at now; q_med: its quote median; low: its cheapest live offer;
    s_n, s_med, q_n, s_out, s_used, s_half: the fair's sales N, sales median, quotes N, sales cut from the median, sales it read
        and its half (equip_feed.price's, as the Fair tab shows them); None when its fair is a nearer variant's;
    q_used, q_half: q_used(), with kept {key: quotes kept} (the refresh's state's);
    m7: the mesos of its sales in the last 7 days, from the table's newest 60 ("s0" + "s"); m7_more: all 60 are inside the 7
        days, so it's at least that;
    m_all: every sale's mesos, life[key] (level_store.lifetime); cls: classes() of jobs {item id: req_job}; lvl: the level
        needed to wear it, levels {item id: req_level} (0: none). None: not known;
    pay, pay_why: the most we'd pay for a copy and what sets it, by level: (item id, copy key, its own equip_feed.price
        numbers or None) -> buy_level.copy_level's answer; no level: None."""
    rows, since = [], (time.time() * 1000 if now_ms is None else now_ms) - 7 * 864e5
    for iid, groups in ((table or {}).get("items") or {}).items():
        for vk, g in groups.items():
            p = EF.price_held(groups, vk, None, None)
            s = g.get("s") or []
            key = f"{iid}|{vk}"
            own = p if p and not p.get("near") else None   # (a nearer variant's fair: its N and medians aren't this one's)
            qu, qh = q_used(g, (kept or {}).get(key))
            lv = level(int(iid), vk, own) if level else None
            kept_s = (g.get("s0") or []) + s
            in7 = [r[0] for r in kept_s if len(r) > 3 and r[3] and r[3] >= since]
            rows.append({"key": key, "item": int(iid), "name": names.get(int(iid)) or iid, "cls": classes((jobs or {}).get(int(iid))),
                         "lvl": (levels or {}).get(int(iid)), "variant": label(vk),
                         "left": read_key(vk)[1], "fair": round(p["blend"]) if p and p.get("blend") else None,
                         "sales": len(s), "m7": sum(in7), "m7_more": len(in7) >= F.keep(F.SALES) or None,
                         "m_all": round(life.get(key, 0)) if life is not None else None,
                         "last_sale": s[-1][3] if s else None,
                         "last_price": s[-1][0] if s else None, "q_med": g.get("q"),
                         "low": min((a[0] for a in g.get("a") or ()), default=None),
                         "s_n": own and round(own["s_n"], 2), "s_med": own and round(own["s_med"]),
                         "q_n": own and own["q_n"] and round(own["q_n"], 2),
                         # (the sales under the median / 1.5: fair_formula.CUT)
                         "s_out": own and own["s_out"] or None,
                         "s_used": own and own.get("s_used"), "s_half": own and own.get("s_half") and round(own["s_half"], 2),
                         "q_used": qu, "q_half": qh and round(qh, 2), "pay": lv and round(lv["pay"]), "pay_why": lv and lv["why"]})
    return rows


def fair_line(sales, quotes, key=None):
    """The fair (equip_feed.price) after every sale and offer, from the first sale on, on what was known at its time:
    [[t, fair]]. sales [(t ms, price, seller, serial)], quotes [(t ms, price)], each in time order. key: the group's (item|copy key), for what is its own (fair_formula.one_off)."""
    most = F.PRICE_MAX.get(key, math.inf)
    ev = sorted([(t, 0, i) for i, (t, p, *_) in enumerate(sales) if p <= most] + [(t, 1, i) for i, (t, p) in enumerate(quotes) if p <= most])
    known, q_lps, line = [], [], []
    ns = nt = nqt = None
    nq = 0.0

    def now(t):
        if not known:
            return None
        g = {"s": known, "a": [], "w": [], "ns": ns, "nt": nt, **F.one_off(key)}
        if q_lps:   # (sales_fair.quote_fields)
            q, kept, _ = F.cut_quotes(q_lps[-F.keep(F.QUOTES):], nq)
            g.update(q=10 ** q, nq=nq * kept, nqt=nqt)
        p = EF.price(g, None, None, t, (), min_n=1)
        return p and p.get("blend")

    for t, kind, i in ev:
        if kind == 0:
            _, price, seller, serial, *_ = sales[i]
            known.append([price, seller, serial, t])
            ns, nt = F.add_n(ns or 0.0, nt, t)
        else:
            q_lps.append(math.log10(quotes[i][1]))
            nq, nqt = F.add_n(nq, nqt, t)
        f = now(t)
        if f is not None:
            line.append([t, f])
    return line


def offers_line(quotes, premium):
    """The fair of a thing never seen sold after each of its offers [(t ms, log10 price)] (time order), on the offers up to
    then: [[t, fair]]. By the formula without a sale (fair_formula.fair): the quote median over the kind's premium (owner,
    2026-12-23). Not smoothed: the refresh keeps no fair of such a group to smooth from."""
    lps, nq, nqt, out = [], 0.0, None, []
    for t, lp in quotes:
        lps.append(lp)
        nq, nqt = F.add_n(nq, nqt, t)
        out.append([t, 10 ** F.fair(None, 0.0, F.cut_quotes(lps[-F.keep(F.QUOTES):], nq)[0], nq, premium)])
    return out


def steps(line):
    """A line [[t, fair, ...]] as a step line: each holds until the next."""
    out = []
    for t, *v in line:
        if out:
            out.append([t, *out[-1][1:]])
        out.append([t, *v])
    return out


STEP = 15 * 60_000   # (the server's refresh: every 15 minutes)


def smoothed(line, now):
    """The fair line [[t, fair]] (time order) as the server's refresh would have shown it from its first point on by the rule of
    now (owner, 2026-12-25; OWNER_DECISIONS 337): at every 15 minutes a step towards the blend standing then (the line's last point
    up to it; fair_formula.smooth). No floor: the line doesn't hold the lower median (the server's own fair, the last point, has it)."""
    if not line:
        return line
    out, ts, sf, T = [], [p[0] for p in line], None, (line[0][0] // STEP + 1) * STEP
    while T <= now:
        f = F.smooth(sf, math.log10(line[bisect.bisect_right(ts, T) - 1][1]))
        if f != sf:
            out.append([T, 10 ** f])
        sf, T = f, T + STEP
    return out


def saved_line(pts):
    """The fair line [[t, fair]] out of the saved buy-level line (buy_level.replay's points, the fair their 6th number), or
    None: the line has no fair from its start (saved before 2026-12-15's rebuild)."""
    line = [[p[0], p[5]] for p in pts or () if len(p) > 5 and p[5]]
    return line if line and len(pts[0]) > 5 else None   # (a first point's None: no fair yet then)


def chart(st, table, key, names, now_ms=None, hist=None):
    """One variant's chart in review/chart.js's shapes: {"q": [[t, price, 1]] its offers, "s": [[t, None, price, qty,
    "s" or "ours" (our own sale), fair before, "", 0, 0]] its sales, "fair": [[t, fair, fair, fair]] (a step line), "sales":
    [{t, price, qty, ours, fair}] the table's, ...}; None: no such variant. st: the refresh's state (sales_fair.db). hist:
    {"sales", "quotes" (level_store.history's), "pts" (its saved buy-level line)}: its whole past, the fair line the saved
    line's (one replay for both); without it (or no fair in the saved line) the refresh's kept sales and quotes, the line
    worked out on them alone."""
    iid, vk = key.split("|", 1)
    r = st.execute("SELECT g FROM grp WHERE key = ?", (key,)).fetchone()
    q = st.execute("SELECT pts FROM quote WHERE key = ?", (key,)).fetchone()
    groups = ((table or {}).get("items") or {}).get(iid) or {}
    if not r and not q and vk not in groups:
        return None
    kept = json.loads(r[0])["s"] if r else []
    sales = [(t, round(10 ** lp), seller, serial, qty) for t, lp, qty, seller, serial, *_ in kept]
    offers = [(t, lp) for t, _, lp, *_ in (json.loads(q[0]) if q else [])]
    quotes = [(t, round(10 ** lp)) for t, lp in offers]
    line = hist and hist.get("sales") and saved_line(hist.get("pts"))
    if line:
        sales = [(t, round(pe), seller, serial, 1) for t, pe, seller, serial in hist["sales"]]
        quotes = [(t, round(pe)) for t, pe in hist["quotes"]]
    else:
        line = fair_line([s[:4] for s in sales], quotes, key)
    p = EF.price_held(groups, vk, None, None) if groups else None
    near = p["blend"] if p and p.get("near") else None   # (never seen sold: what our store would list one at, the nearest
    p = None if near else p                              #  sold variant's, said beside its own fair; never_sold.py)
    offers_only = bool(q) and not sales and vk not in groups   # (its fair by its offers alone: offers_line, the last the state's)
    now = time.time() * 1000 if now_ms is None else now_ms
    if offers_only:
        premium = EF.P.KINDS[EF.K]["premium"]
        qn = st.execute("SELECT q, n FROM quote WHERE key = ?", (key,)).fetchone()
        p = {"blend": 10 ** F.fair(None, 0.0, qn[0], qn[1], premium)}
        line = offers_line(offers, premium)
    else:
        line = smoothed(line, now)
    ts = [x[0] for x in line]   # (each sale's fair just before it, the smoothed one)
    before = [line[i - 1][1] if i else None for i in (bisect.bisect_left(ts, x[0]) for x in sales)]
    if p and p.get("blend"):
        line.append([now, p["blend"]])
    step = steps([[t, f, f, f] for t, f in line])   # (each point holds until the next one)
    ours = set(trade_items.OUR_SELLERS)
    return {"key": key, "item": int(iid), "name": names.get(int(iid)) or iid, "variant": label(vk), "left": json.loads(vk)[1],
            "now": now, "fair_now": p and p.get("blend"), "near": near, "offers_only": offers_only, "q": [[t, price, 1] for t, price in quotes],
            "s": [[t, None, price, qty, "ours" if seller in ours else "s", fv, "", 0, 0]
                  for (t, price, seller, _, qty), fv in zip(sales, before)],
            "fair": step, "buys": [], "fills": [],
            "sales": [{"t": t, "price": price, "qty": qty, "ours": seller in ours, "fair": fv}
                      for (t, price, seller, _, qty), fv in zip(sales, before)]}


# ---------- the Fair tab's equipment: an item is its most-sold copy ----------
# Its numbers and its chart are that copy's own, the ones it is bought and listed by (owner, 2026-12-28, a Bardiche whose bid line
# stood over its fair line: "How can you have the bid line above fair line"; OWNER_DECISIONS 349). Until then every copy's sales went
# into one line, each at what the copy most sold until then would have cost, and the line jumped whenever that was another copy.
MIXED = ("fair", "lo", "hi", "sigma_pct", "chg_24h", "med_24h", "last_sale", "last_price", "s_med", "s_n", "q_med", "q_n", "s_w")   # (a row's numbers: none rather than the mixed ones)
LAST = 12   # (quarter hours with something new a fair a day ago is worked out over: each moves it a quarter of the way, from the blend of then)


def copy_name(vkey):
    """"WATK 69, 7 slots left": a copy in words, as the Fair tab names it."""
    stats, left = read_key(vkey)
    return f"{stats or 'no stats'}, {left} slots left"


def own_line(key, sales, quotes, pts, until):
    """The fair line [[t, fair]] of a copy with a sale ("item id|copy key"), from its first sale up to until: its saved buy-level
    line's (pts, as the Variants tab draws it), or, with none saved (a copy too cheap to ever buy, or no longer bought), the
    formula's over all its sales and offers [(t ms, price)] (fair_formula.line)."""
    saved = pts and pts[-1][2] != "never" and saved_line(pts)
    if saved:
        return smoothed(saved, until)
    logs = lambda rows: [(t, math.log10(p)) for t, p, *_ in rows]   # noqa: E731
    got = F.line_of(key, logs(sales), logs(quotes), EF.P.KINDS[EF.K]["premium"], until=until)
    return [[t, 10 ** f] for t, f in got if sales and t > sales[0][0]]


def day_ago(key, kept, quotes, pts, at):
    """The copy's fair at `at` (ms), for the list's 24 h change: own_line's, over the end of the line alone. kept, quotes: the
    refresh's state's rows (its last 60 sales, 300 offers). None: no sale yet by then, or too few of the rows kept are that old."""
    saved = pts and pts[-1][2] != "never" and saved_line(pts)
    if saved:
        i = bisect.bisect_right([p[0] for p in saved], at - 12 * 3_600_000) - 1
        line = smoothed([[max(t, at - 12 * 3_600_000), f] for t, f in saved[max(0, i):] if t <= at], at)
        return line[-1][1] if line else None
    s, q = [(r[0], r[1]) for r in kept if r[0] <= at], [(r[0], r[2]) for r in quotes if r[0] <= at]
    if not s or (len(kept) >= F.keep(F.SALES) and len(s) < 20) or (len(quotes) >= F.keep(F.QUOTES) and len(q) < 100):
        return None
    line = list(F.line_of(key, s, q, EF.P.KINDS[EF.K]["premium"], last=LAST, until=at))
    return 10 ** line[-1][1] if line else None


def fair_rows(st, table, rows, points, now, snap):
    """The Fair tab's equipment rows (sales_fair.run's) made their most-sold copy's own, in place: its fair (the Variants tab's), its
    medians, its sales, "copy" its name. Returns {item key: copy key}. st: the refresh's state; table: the buyers' equipment table;
    points("item id|copy key"): the copy's saved buy-level line or None; now, snap: ms, the last 24 hours end at snap."""
    group = lambda k: (r := st.execute("SELECT g FROM grp WHERE key = ?", (k,)).fetchone()) and json.loads(r[0])   # noqa: E731
    out = {}
    for r in rows:
        if r.get("kind") != "equipment":
            continue
        r.update(dict.fromkeys(MIXED), sales_24h=0, units_24h=0, mesos_24h=0)
        r.pop("s_out", None)
        vk = ((group(r["key"]) or {}).get("top") or [None])[0]
        key = f"{r['key']}|{vk}"
        g = vk and group(key)
        if not g or not g["s"]:
            continue
        day = [round(10 ** x[1]) for x in g["s"] if x[0] > snap - 864e5]
        r.update(copy=copy_name(vk), sales=g["n"], sales_24h=len(day), units_24h=len(day), mesos_24h=sum(day),
                 med_24h=statistics.median(day) if day else None, last_sale=g["s"][-1][0], last_price=round(10 ** g["s"][-1][1]), first_seen=g["first"])
        out[r["key"]] = vk
        p = EF.price_held(((table or {}).get("items") or {}).get(r["key"]) or {}, vk, None, None)
        if p and not p.get("near"):
            q = st.execute("SELECT pts FROM quote WHERE key = ?", (key,)).fetchone()
            was = day_ago(key, g["s"], json.loads(q[0]) if q else [], points(key), now - 864e5)
            r.update(fair=round(p["blend"]), chg_24h=was and round(100 * (p["blend"] / was - 1), 1) + 0.0, s_med=round(p["s_med"]), s_n=round(p["s_n"], 3),
                     q_med=p["q_med"], q_n=round(p["q_n"], 3), s_w=round(p["s_w"], 3), **({"s_out": p["s_out"]} if p["s_out"] else {}))
    return out


def fair_chart(row, key, sales, quotes, pts, generated_ms):
    """The Fair tab's chart of an equipment item (fair_item.assemble's shape), its most-sold copy's (key: "item id|copy key"): each of
    that copy's sales [(t ms, price, seller, ...)] at its own price, and its fair up to the list's (row, fair_rows'). quotes, pts:
    own_line's. Its offers aren't drawn: the Variants tab has them."""
    ours = {s.lower() for s in trade_items.OUR_SELLERS}
    line = own_line(key, sales, quotes, pts, generated_ms)
    ts = [t for t, _ in line]
    before = [line[i - 1][1] if i else None for i in (bisect.bisect_left(ts, s[0]) for s in sales)]
    if row.get("fair"):
        line.append([max(generated_ms, ts[-1] if ts else 0), row["fair"]])
    return {"generated_ms": generated_ms, "key": row["key"], "name": row["name"], "fair_src": "sales", "copy": row["copy"], "variant": key,
            "q": [], "fair": steps([[t, round(f), round(f), round(f)] for t, f in line]), "buys": [], "fills": [],
            # (kind "f": a sale's hollow dot on the Fair tab, as another seller's; "o": our own store's)
            "sales": [[t, None, "f", round(pe), 1, 1, None, None, fv and round(fv), "o" if (seller or "").lower() in ours else ""]
                      for (t, pe, seller, *_), fv in zip(sales, before)],
            "quotes": [], "timed": []}


def selfcheck():
    assert label('[[["WDEF", 21], ["INT", 12], ["ACC", 3], ["MDEF", 9]], 0]') == "INT 12, WDEF 21, MDEF 9, ACC 3"
    line = fair_line([(1000, 100, "a", "x"), (2000, 200, "b", "y"), (3000, 150, "c", "z")], [(500, 1000), (2500, 110)])
    assert line[0][0] == 1000, line   # (no fair before the first sale)
    assert all(f > 0 for _, f in line) and len(line) == 4, line
    T = time.time() * 1000
    tab = {"items": {"1002128": {'[[["INT", 3]], 7]': {"s": [[4000, "a", "x", T - 2e8], [5000, "b", "y", T - 1e8]], "a": [[4500, "c", "z"]],
                                                     "w": [], "q": 4800, "nq": 2.0, "nqt": T - 1e8}}}}
    (r,) = index(tab, {1002128: "Hat"})
    assert r["name"] == "Hat" and r["variant"] == "INT 3" and r["left"] == 7 and r["sales"] == 2 and r["low"] == 4500, r
    assert r["fair"] and r["last_price"] == 5000, r
    assert 0 < r["s_n"] <= 2 and 4000 <= r["s_med"] <= 5000 and 0 < r["q_n"] <= 2 and r["q_med"] == 4800, r
    assert r["s_used"] == 2 and r["s_half"] == 2 and r["q_used"] is None and r["q_half"] == 3, r   # (2 quotes N: count not known)
    assert r["m7"] == 9000 and r["m7_more"] is None, r   # (both sales inside 7 days)
    (r,) = index(tab, {}, now_ms=T + 5e8)
    assert r["m7"] == 5000, r   # (by then the older one is 8.1 days back, the newer 6.9)
    (r,) = index(tab, {}, kept={'1002128|[[["INT", 3]], 7]': 7})
    assert r["q_used"] == 7, r
    assert r["cls"] is None and r["m_all"] is None and r["lvl"] is None, r
    (r,) = index(tab, {}, jobs={1002128: 9}, life={'1002128|[[["INT", 3]], 7]': 21000.4}, levels={1002128: 35})
    assert r["cls"] == "Warrior, Thief" and r["m_all"] == 21000 and r["lvl"] == 35, r
    assert index(tab, {}, levels={1002128: 0})[0]["lvl"] == 0   # (0: no level needed, not "not known")
    assert classes(0) == "All" and classes(2) == "Magician" and classes(None) is None
    assert q_used({"q": 1, "nq": 100.0}) == (None, 12.5) and q_used({"q": 1, "nq": 900.0}) == (300, 25)
    assert q_used({"q": 1, "nq": 100.0}, 120) == (120, 12.5) and q_used({"q": 1, "nq": 5.0}, 400) == (300, 3)
    assert q_used({}) == (0, None)
    # the whole past (central_server._variant_history): the saved line's fair, every sale's fair before it from it; a
    # saved line without the fair from its start: the refresh's kept rows and the line worked out on them
    import sqlite3
    st = sqlite3.connect(":memory:")
    st.executescript("CREATE TABLE grp (key TEXT, g TEXT); CREATE TABLE quote (key TEXT, pts TEXT);")
    k = '1002128|[[["INT", 3]], 7]'
    T = 1_797_603_600_000
    st.execute("INSERT INTO grp VALUES (?, ?)", (k, json.dumps({"s": [[T - 1e8, math.log10(5000), 1, "b", "y"]]})))
    hs = [(T - 4e8, 4000.0, "a", "w"), (T - 3e8, 4200.0, "c", "x"), (T - 1e8, 5000.0, "b", "y")]
    pts = [[T - 5e8, 0, "sales", None, None, None], [T - 4e8, 0, "sales", None, None, 4000], [T - 3e8, 0, "sales", None, None, 4100], [T - 1e8, 3000, "cap", 4500, 0.9, 4500]]
    d = chart(st, tab, k, {}, now_ms=T, hist={"sales": hs, "quotes": [(T - 2e8, 4800.0)], "pts": pts})
    assert [x["price"] for x in d["sales"]] == [4000, 4200, 5000] and [x["fair"] and round(x["fair"]) for x in d["sales"]] == [None, 4000, 4092], d["sales"]   # (from 4,000 to within 0.23% of 4,100: fair_formula.SETTLED)
    assert d["q"] == [[T - 2e8, 4800, 1]] and round(d["fair"][0][1]) == 4000, d
    d = chart(st, tab, k, {}, now_ms=T, hist={"sales": hs, "quotes": [], "pts": [p[:5] for p in pts]})
    assert [x["price"] for x in d["sales"]] == [5000], d["sales"]
    return True


if __name__ == "__main__":
    print("ok" if selfcheck() else "FAIL")
