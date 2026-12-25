"""The Variants tab (owner, 2026-12-11: "variant tab should just have all the equipment variants split out and each having
their own graphing of sales, fair line"; "can you also add offers points. not just sales points"): every equipment
variant (an item's copies with the same stats and slots left, equip_feed.copy_key) in one list, and for one variant its
chart: every sale and every offer kept in the refresh's own state (research/lean/sales_fair.py: a group's sales, its last
300 quotes: an unsold listing at a shop's first read, our own stores' left out) and its fair over time.

The fair line is the blend, what our store lists a copy at to begin with (equip_feed.price's "blend"; pricing.py, our
store's price), worked out again at each sale and offer on what was known then: the sales up to it, the quote median of
the offers up to it; its last point is now's (equip_feed.price_held). From fair_formula.SMOOTH_FROM_MS on the line is the
smoothed blend (OWNER_DECISIONS 332; smoothed()): the blend of then at each 15 minutes, moved as the server's refresh moves it.
"""
import bisect
import functools
import json
import math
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
    """Who can wear an item (owner, 2026-12-15: "a column which is by class"), from game_items.req_job (bit flags): "All"
    at 0 (Beginner too); None: not known."""
    if req_job is None:
        return None
    return ", ".join(n for b, n in JOBS if req_job & b) or "All"


def q_used(g, kept=None):
    """(quotes the quote median read, its half: each quote counts half as much as the one `half` newer) of a group: every
    one kept, the newest fair_formula.keep(QUOTES) (300) at most since 2026-12-14, half = an eighth of its quote N at its
    newest quote, 3 to 25 (fair_formula.half_n, cut_quotes; owner, 2026-12-12: "the number of data points used, so the min
    3, max 20 and 50. what exactly is the number used"). At an N of 300 or more that many were kept (each counts 1 at
    its time, less later); under it the count kept is needed (kept: the refresh's state's, None: not known)."""
    if not g.get("q"):
        return 0, None
    n, most = g.get("nq") or 0.0, F.keep(F.QUOTES)
    half = F.half_n(n, F.QUOTES)
    if n >= most:
        return most, half
    return (min(kept, most) if kept is not None else None), half


def index(table, names, kept=None, level=None, now_ms=None, jobs=None, life=None, levels=None):
    """Every variant of the buyers' table (equip_feed.json: the ones with a sale): [{key, item, name, variant, left,
    fair (what we'd list a copy at now), sales, last_sale, last_price, q_med (quote median), low (its cheapest live
    offer), s_n, s_med, q_n (the fair's sales N, sales median and quotes N, its own group's: equip_feed.price's, as the
    Fair tab shows them; None when its fair is a nearer variant's), s_used, s_half, q_used, q_half (the points each
    median read and its half: q_used)}] (owner, 2026-12-12: "can you on variants tab include sales N, sales median,
    quotes N, quotes median"). kept: {key: quotes kept} (the refresh's state's, for the groups under a quote N of 300).
    level: (item id, copy key, its own equip_feed.price numbers or None) -> buy_level.copy_level's answer: "pay" the most
    we'd pay for a copy and "pay_why" what sets it (owner, 2026-12-15); None: both None. m7: the mesos of its sales in
    the last 7 days (owner, 2026-12-15: "total mesos 7 days"), from the table's newest 60 ("s0" + "s"); m7_more: all 60
    inside the 7 days, so it's at least that (the refresh keeps no more of an equipment group's). cls: classes() of
    jobs {item id: req_job}; m_all: life[key] (level_store.lifetime), every sale's mesos; None without them. lvl: the level
    the item needs to be worn, levels {item id: req_level} (game_items'; 0: none; None: not known; owner, 2026-12-21: "on
    variants tab, I want to add one more column for all items which is the level required")."""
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
                         # (the sales out of the median, under it / 1.5: fair_formula.CUT)
                         "s_out": own and own["s_out"] or None,
                         "s_used": own and own.get("s_used"), "s_half": own and own.get("s_half") and round(own["s_half"], 2),
                         "q_used": qu, "q_half": qh and round(qh, 2), "pay": lv and round(lv["pay"]), "pay_why": lv and lv["why"]})
    return rows


def fair_line(sales, quotes, key=None):
    """The fair (equip_feed.price) after every sale and offer, from the first sale on, on what was known at its time:
    ([[t, fair]], each sale's fair just before it). sales [(t ms, price, seller, serial)], quotes [(t ms, price)], each in
    time order. key: the group's (item|copy key), for its one-off (fair_formula.SALES_HALF_FIXED)."""
    ev = sorted([(t, 0, i) for i, (t, *_) in enumerate(sales)] + [(t, 1, i) for i, (t, _) in enumerate(quotes)])
    known, q_lps, line, before = [], [], [], [None] * len(sales)
    ns = nt = nqt = None
    nq = 0.0

    def now(t):
        if not known:
            return None
        g = {"s": known, "a": [], "w": [], "ns": ns, "nt": nt, **F.half_fixed(key)}
        if q_lps:   # (sales_fair.quote_fields)
            q, kept, _ = F.cut_quotes(q_lps[-F.keep(F.QUOTES):], nq)
            g.update(q=10 ** q, nq=nq * kept, nqt=nqt)
        p = EF.price(g, None, None, t, (), min_n=1)
        return p and p.get("blend")

    for t, kind, i in ev:
        if kind == 0:
            before[i] = now(t)
            _, price, seller, serial, *_ = sales[i]
            known.append([price, seller, serial, t])
            ns, nt = F.add_n(ns or 0.0, nt, t)
        else:
            q_lps.append(math.log10(quotes[i][1]))
            nq, nqt = F.add_n(nq, nqt, t)
        f = now(t)
        if f is not None:
            line.append([t, f])
    return line, before


def offers_line(quotes, premium):
    """The fair of a thing never seen sold after each of its offers [(t ms, log10 price)] (time order), on the offers up to
    then: [[t, fair]]. By the formula without a sale (fair_formula.fair): the quote median over the kind's premium (owner,
    2026-12-23: "Make sure you have fair for these items. Which would just be based on offer median"). Not smoothed: the
    refresh keeps no fair of such a group to smooth from, its first with a sale starts at the formula's own."""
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


def drawn_before(was, sales, quotes):
    """A variant's fair line as its chart had it before 2026-12-25's redraw, for the dashed one: [[t, fair]] up to fair_formula.OLD_UNTIL_MS.
    was: level_store.drawn_before's; sales, quotes: rows with their time first."""
    line = [[p[0], p[2]] for p in was or () if p[2]]
    return smoothed(line, [x[0] for x in sales], [x[0] for x in quotes], F.OLD_UNTIL_MS)


def smoothed(line, sales_t, quotes_t, now, start=None):
    """The fair line [[t, fair]] (time order) from start (fair_formula.SMOOTH_FROM_MS) on as the server's refresh shows it:
    at every 15 minutes the blend standing then (the line's last point before it) smoothed by the rule of its time on the sales
    (sales_t) and offers (quotes_t) of each quarter hour: from fair_formula.PULL_FROM_MS on a PULL of the way (OWNER_DECISIONS 332), before
    it n / (n + n of the quarter hour before + 1), an offer a twentieth of a sale (290); before start as it is. No floor: the line holds no lower median
    (the server's own fair, the last point, has it)."""
    start = F.SMOOTH_FROM_MS if start is None else start
    if not line or now <= start:
        return line
    out, ts = [p for p in line if p[0] < start], [p[0] for p in line]
    ev = sorted([(t, 1.0) for t in sales_t if t >= start] + [(t, 0.05) for t in quotes_t if t >= start])
    sf, before, j, T = None, 0.0, 0, (start // STEP + 1) * STEP
    while T <= now:
        n = 0.0
        while j < len(ev) and ev[j][0] < T:
            n += ev[j][1]
            j += 1
        i = bisect.bisect_right(ts, T) - 1
        if i >= 0:
            raw = math.log10(line[i][1])
            f = F.smooth(sf, raw, n > 0) if sf is None or T >= F.PULL_FROM_MS else sf + n / (n + before + 1) * (raw - sf)
            if sf is None or f != sf:
                out.append([T, 10 ** f])
            sf = f
        before, T = n, T + STEP
    return out


def saved_line(pts, sales):
    """The fair line out of the saved buy-level line (buy_level.replay's points, the fair their 6th number): ([[t, fair]],
    each sale's fair just before it), or None: the line has no fair from its start (saved before 2026-12-15's rebuild)."""
    line = [[p[0], p[5]] for p in pts or () if len(p) > 5 and p[5]]
    if not line or len(pts[0]) < 6:   # (its first point without the field: saved before; None: no fair yet, under 3 sales
        #                                in a line made before OWNER_DECISIONS 302: the fair from the first sale since)
        return None
    ts = [x[0] for x in line]
    return line, [line[i - 1][1] if i else None for i in (bisect.bisect_left(ts, s[0]) for s in sales)]


def chart(st, table, key, names, now_ms=None, hist=None):
    """One variant's chart in review/chart.js's shapes: {"q": [[t, price, 1]] its offers, "s": [[t, None, price, qty,
    "s" or "ours" (our own sale), fair before, "", 0, 0]] its sales, "fair": [[t, fair, fair, fair]] (a step line), "sales": [{t, price, qty,
    ours, fair}] the table's, ...}; None: no such variant. st: the refresh's state (sales_fair.db). hist: {"sales", "quotes"
    (level_store.history's), "pts" (its saved buy-level line)}: its whole past, the fair line the saved line's (the same
    replay as the buy level: one can't stray from the other; owner, 2026-12-15: "the green line is actually lower than
    green line at one point. is there a bug here"); without it (or no fair in the saved line) the refresh's kept sales and
    quotes, the line worked out on them alone."""
    iid, vk = key.split("|", 1)
    r = st.execute("SELECT g FROM grp WHERE key = ?", (key,)).fetchone()
    q = st.execute("SELECT pts FROM quote WHERE key = ?", (key,)).fetchone()
    groups = ((table or {}).get("items") or {}).get(iid) or {}
    if not r and not q and vk not in groups:
        return None
    kept = json.loads(r[0])["s"] if r else []
    sales = [(t, round(10 ** lp), seller, serial, qty) for t, lp, qty, seller, serial, *_ in kept]
    quotes = [(t, round(10 ** lp)) for t, _, lp, *_ in (json.loads(q[0]) if q else [])]
    saved = hist and hist.get("sales") and saved_line(hist.get("pts"), hist["sales"])
    if saved:
        sales = [(t, round(pe), seller, serial, 1) for t, pe, seller, serial in hist["sales"]]
        quotes = [(t, round(pe)) for t, pe in hist["quotes"]]
        line, before = saved
    else:
        line, before = fair_line([s[:4] for s in sales], quotes, key)
    p = EF.price_held(groups, vk, None, None) if groups else None
    near = p["blend"] if p and p.get("near") else None   # (never seen sold: what our store would list one at, the nearest
    p = None if near else p                              #  sold variant's, said beside its own fair; never_sold.py)
    offers_only = bool(q) and not sales and vk not in groups   # (its fair by its offers alone: offers_line, the last the state's)
    now = time.time() * 1000 if now_ms is None else now_ms
    if offers_only:
        premium = EF.P.KINDS[EF.K]["premium"]
        qn = st.execute("SELECT q, n FROM quote WHERE key = ?", (key,)).fetchone()
        p = {"blend": 10 ** F.fair(None, 0.0, qn[0], qn[1], premium)}
        line = offers_line([(t, lp) for t, _, lp, *_ in json.loads(q[0])], premium)
    elif line:   # (smoothed from its first point on, as the rule of now would have it (OWNER_DECISIONS 331; from 2026-12-18 on
        #          before), each sale's fair before it the smoothed one's)
        line = smoothed(line, [x[0] for x in sales], [x[0] for x in quotes], now, line[0][0])
        ts = [x[0] for x in line]
        before = [line[i - 1][1] if i else None for i in (bisect.bisect_left(ts, x[0]) for x in sales)]
    if p and p.get("blend"):
        line.append([now, p["blend"]])
    step = steps([[t, f, f, f] for t, f in line])   # (the fair holds until the next sale or offer moves it)
    ours = set(trade_items.OUR_SELLERS)
    return {"key": key, "item": int(iid), "name": names.get(int(iid)) or iid, "variant": label(vk), "left": json.loads(vk)[1],
            "now": now, "fair_now": p and p.get("blend"), "near": near, "offers_only": offers_only, "q": [[t, price, 1] for t, price in quotes],
            "s": [[t, None, price, qty, "ours" if seller in ours else "s", fv, "", 0, 0]
                  for (t, price, seller, _, qty), fv in zip(sales, before)],
            "fair": step, "fair_old": steps(drawn_before(hist.get("was"), sales, quotes)) if hist else [], "buys": [], "fills": [],
            "sales": [{"t": t, "price": price, "qty": qty, "ours": seller in ours, "fair": fv}
                      for (t, price, seller, _, qty), fv in zip(sales, before)]}


def selfcheck():
    assert label('[[["WDEF", 21], ["INT", 12], ["ACC", 3], ["MDEF", 9]], 0]') == "INT 12, WDEF 21, MDEF 9, ACC 3"
    line, before = fair_line([(1000, 100, "a", "x"), (2000, 200, "b", "y"), (3000, 150, "c", "z")], [(500, 1000), (2500, 110)])
    assert before[0] is None and line[0][0] == 1000, (line, before)   # (no fair before the first sale)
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
    # saved line without the fair from its start: the refresh's kept rows and the line worked out on them, as before
    import sqlite3
    st = sqlite3.connect(":memory:")
    st.executescript("CREATE TABLE grp (key TEXT, g TEXT); CREATE TABLE quote (key TEXT, pts TEXT);")
    k = '1002128|[[["INT", 3]], 7]'
    T = F.SMOOTH_FROM_MS - 1   # (the smoothed line: 4,000 to 4,100 half way with the sale, a twentieth's share more with the offer)
    st.execute("INSERT INTO grp VALUES (?, ?)", (k, json.dumps({"s": [[T - 1e8, math.log10(5000), 1, "b", "y"]]})))
    hs = [(T - 4e8, 4000.0, "a", "w"), (T - 3e8, 4200.0, "c", "x"), (T - 1e8, 5000.0, "b", "y")]
    pts = [[T - 5e8, 0, "sales", None, None, None], [T - 4e8, 0, "sales", None, None, 4000], [T - 3e8, 0, "sales", None, None, 4100], [T - 1e8, 3000, "cap", 4500, 0.9, 4500]]
    d = chart(st, tab, k, {}, now_ms=T, hist={"sales": hs, "quotes": [(T - 2e8, 4800.0)], "pts": pts})
    assert [x["price"] for x in d["sales"]] == [4000, 4200, 5000] and [x["fair"] and round(x["fair"]) for x in d["sales"]] == [None, 4000, 4052], d["sales"]
    assert d["q"] == [[T - 2e8, 4800, 1]] and round(d["fair"][0][1]) == 4000 and d["fair_old"] == [], d
    d = chart(st, tab, k, {}, now_ms=T, hist={"sales": hs, "quotes": [(T - 2e8, 4800.0)], "pts": pts, "was": [[T - 4e8, 0, 3900], [T - 3e8, 0, 4300]]})
    assert d["fair_old"][0] == [T - 4e8, 3900] and round(d["fair_old"][-1][1]) == 4300, d["fair_old"]   # (as it was drawn, unsmoothed then)
    d = chart(st, tab, k, {}, now_ms=T, hist={"sales": hs, "quotes": [], "pts": [p[:5] for p in pts]})
    assert [x["price"] for x in d["sales"]] == [5000], d["sales"]
    return True


if __name__ == "__main__":
    print("ok" if selfcheck() else "FAIL")
