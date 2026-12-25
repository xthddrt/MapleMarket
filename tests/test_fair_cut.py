"""THE fair without the sales under the sales median / 1.5 and the offers over the offer median x 1.5 (owner, 2026-12-25: "cut
anything below sales median/1.5 and offer above offer median*1.5", "implement that and refit everything with it";
OWNER_DECISIONS 330; fair_formula.CUT).

Through the server's refresh (research/lean/sales_fair.run) on made-up sales and offers in a temp folder, a cap (sales at 2.1M
to 2.5M, offers at 2.5M), an ore and a held ring:
  - two giveaways between ordinary sales and two offers far over: the fair stays; the medians we buy by, the bid and the chance
    count every one
  - its limit: two newest sales at about one low price are most of the median's weight, and the price goes with them
  - nothing is out for good: once most sales are at the low price, that is the price
  - the traders price it the same from the buyers' table (equip_feed.price), the chart's replay (buy_level.Copy) as well
  - a state of the rule before (328: marked sales, no cut offers): every fair worked out again once, at its blend
  - what was only offered: its fair by the offers left
Ends with "FAILURES: n".

    python tests/test_fair_cut.py
"""
import json
import math
import os
import pickle
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "research", "lean"), os.path.join(ROOT, "tests")]
import contextlib  # noqa: E402
import io  # noqa: E402
with contextlib.redirect_stdout(io.StringIO()):   # (its made-up tables; its own checks are its own run's)
    import test_fair_smoothing as T  # noqa: E402
import buy_level as B  # noqa: E402
import equip_feed as EF  # noqa: E402
import fair_formula as F  # noqa: E402
import feed as FEED  # noqa: E402
import never_sold  # noqa: E402
import sales_fair as SF  # noqa: E402

TMP, lg, checks = tempfile.mkdtemp(), math.log10, []
near = lambda a, b, tol=0.002: abs(a / b - 1) <= tol   # noqa: E731
CAP, ORE, RING, NEW, CK = 1002000, 4000000, 1112223, 4000005, EF.copy_key(T.STATS)
db = T.make_db(os.path.join(TMP, "c.db"))
db.execute("INSERT INTO game_items (item_id, name, category, is_cash, max_stack) VALUES (?, 'Ring', 'Equip', 1, '1')", (RING,))
db.execute("INSERT INTO game_items (item_id, name, category, is_cash, max_stack) VALUES (?, 'New Ore', 'Etc', 0, '100')", (NEW,))
for i, p in enumerate((2_100_000, 2_300_000, 2_500_000, 2_200_000, 2_400_000, 2_333_333)):
    T.listing(db, i, CAP, 2_500_000, f"q{i}", T.STATS, f"a{i:015x}")
    T.sale(db, i, CAP, p, seller=f"y{i}", stats=T.STATS, serial=f"b{i:015x}")
    for item, x in ((ORE, 100_000), (RING, 8_000_000)):
        T.listing(db, i, item, x * 1.1, f"r{i}", None, None)
        T.sale(db, i, item, x + i, seller=f"z{i}")
    T.listing(db, i, NEW, 1_000 if i < 4 else 90_000, f"n{i}", None, None)
st, out = SF.open_state(os.path.join(TMP, "st")), os.path.join(TMP, "out")


def run():
    SF.run(db, st, out, log=lambda m: None)
    eq = json.load(open(os.path.join(out, "equip_deviation_web", "equip_feed.json")))["items"][str(CAP)][CK]
    return eq, EF.price(eq, None, None, now_ms=eq["nt"], min_n=1), T.rows(out)


e0, p0, r0 = run()
checks.append(("nothing to cut: the fair's medians are the ones we buy by",
               (p0["l_med"] == p0["s_med"], near(p0["lq_med"], p0["q_med"], 1e-9), e0["kf"], "l_med" in r0[str(ORE)]), (True, True, 1.0, False)))
# two giveaways and two offers far over, ordinary ones after them
for i, p in ((40, 418_888), (60, 650_000)):
    T.sale(db, i, CAP, p, seller=f"g{i}", stats=T.STATS, serial=f"c{i:015x}")
_, pw, _ = run()
checks.append(("the two newest sales the giveaways: the median 650,000, 418,888 out, and again without it: the ordinary sales'", (round(pw["l_med"]), round(pw["s_med"]), pw["l_used"]), (2_200_000, 650_000, 7)))
two = [round(10 ** F.cut_sales([lg(x) for x in (2_300_000,) * 6 + (650_000, p)], 2.0)[0]) for p in (418_888, 600_000)]
checks.append(("... two of about one price are most of the weight: the price goes with them (the rule's limit)", two, [2_300_000, 650_000]))
T.sale(db, 70, CAP, 2_300_000, seller="o1", stats=T.STATS, serial=f"c{70:015x}")
T.sale(db, 71, CAP, 2_333_333, seller="o2", stats=T.STATS, serial=f"c{71:015x}")
for i, p in ((61, 6_000_000), (62, 6_000_000), (63, 2_500_000), (64, 2_500_000)):
    T.listing(db, i, CAP, p, f"h{i}", T.STATS, f"d{i:015x}")
for item, x in ((ORE, 100_000), (RING, 8_000_000)):
    for i, p in ((60, x * 0.3), (61, x * 0.3), (70, x + 7), (71, x + 8)):
        T.sale(db, i, item, p, seller=f"g{i}")
    for i, p in ((62, x * 3), (63, x * 3), (64, x * 1.1), (65, x * 1.1)):
        T.listing(db, i, item, p, f"h{i}", None, None)
e1, p1, r1 = run()
checks.append(("two giveaways of ten sales, two offers of ten far over: the fair's medians without them",
               (near(e1["bl0"], p0["blend"], 0.05), p1["l_used"], p1["s_used"], round(p1["lq_med"]), e1["kf"] < 0.9), (True, 8, 10, 2_500_000, True)))
every = {k: v for k, v in e1.items() if k not in ("qf", "kf")}
pe = EF.price(every, None, None, now_ms=e1["nt"], min_n=1)
checks.append(("... the bid, the chance and the medians we buy by as if none were out",
               [p1[k] for k in ("bid", "chance", "fair_formula", "s_med", "q_med", "s_n", "q_n", "n")], [pe[k] for k in ("bid", "chance", "fair_formula", "s_med", "q_med", "s_n", "q_n", "n")]))
lps = [lg(r[0]) for r in e1["s"]]
checks.append(("... the numbers are fair_formula's", (near(p1["l_med"], 10 ** F.cut_sales(lps, p1["s_half"])[0], 1e-9), near(p1["l_n"], p1["s_n"] * F.cut_sales(lps, p1["s_half"])[1], 1e-9)), (True, True)))
for item, kind in ((ORE, "Etc"), (RING, "NX, held")):
    a, b = r0[str(item)], r1[str(item)]
    checks.append((f"item {item} ({kind}): the same, and the page says both medians", (near(b["fair"], a["fair"], 0.05), b["s_n"] > 9.5, b.get("l_out"), near(b.get("l_med", 0), a["s_med"], 0.001) or b["s_med"]), (True, True, 2 if "l_med" in b else None, True if "l_med" in b else b["s_med"])))
    fr = {x["item_id"]: x for x in FEED.build(db, st, os.path.join(out, "fair_web"))["items"]}[item]
    checks.append(("... our store lists at the fair, we buy on the lower of the whole medians",
                   (near(fr["blend"], b["fair"], 0.01), near(fr["fair"], 10 ** F.fair_min(lg(b["s_med"]), lg(b["q_med"]), 1.06 if item == ORE else 1.10), 0.01)), (True, True)))
# only offered: four at 1,000, two at 90,000
nv = {r["key"]: r for r in never_sold.item_rows(st, set(r1), {NEW: ("New Ore", "Etc", 0)}, {}, e1["nt"])}[str(NEW)]
checks.append(("never sold, four offers at 1,000 and the newest two at 90,000: its fair by the offers left, its line ends there",
               (round(nv["fair"], 2), near(never_sold._line(st, str(NEW), "Etc")[-1][1], nv["fair"], 1e-6)), (round(10 ** (F.cut_quotes([3.0] * 4 + [lg(90_000)] * 2, 6.0)[0]) / 1.06, 2), True)))
# the chart's replay: the same fair and level as the table's
ev = [(r[3], 0, "sale", float(r[0]), r[1], r[2], None) for r in e1["s"]]
ev += [(t, 1, "quote", rid, lp) for t, rid, lp in json.loads(st.execute("SELECT pts FROM quote WHERE key = ?", (f"{CAP}|{CK}",)).fetchone()[0])]
ev.sort(key=lambda x: x[:2])
info = {"item_id": CAP, "group": "Equipment", "fair_kind": "Equipment", "first_seen_ms": None}
m = B.Copy(info, CK)
B.replay(m, ev, e1["nqt"] + 1)
v = m.price(e1["nqt"])
pq = EF.price(e1, None, None, now_ms=e1["nqt"], min_n=1)
checks.append(("the chart's replay: the same two medians, the same fair (unsmoothed) and lower median",
               (near(v["l_med"], pq["l_med"], 1e-6), near(v["lq_med"], pq["lq_med"], 1e-6), near(v["blend"], e1["bl0"], 0.001), round(v["fair_formula"])), (True, True, True, round(pq["fair_formula"]))))
it = B.Item({"item_id": ORE, "group": "Etc", "fair_kind": "Etc", "first_seen_ms": None})
g = json.loads(st.execute("SELECT g FROM grp WHERE key = ?", (str(ORE),)).fetchone()[0])
pts = json.loads(st.execute("SELECT pts FROM quote WHERE key = ?", (str(ORE),)).fetchone()[0])
for t, _, f, a in sorted([(r[0], 0, it.sale, (r[0], 10 ** r[1], r[3], r[4])) for r in g["s"]] + [(q[0], 1, it.quote, tuple(q)) for q in pts], key=lambda x: x[:2]):
    f(*a)
num = SF.Quotes(st).get(str(ORE))
checks.append(("... an item's as well", near(it.row(pts[-1][0])["blend"], max(10 ** SF.fair_at(g, num, 1.06, pts[-1][0]), 10 ** F.fair_min(g["S"], num[0], 1.06)), 1e-6), True))
old = pickle.loads(pickle.dumps(m))   # (a line saved under the rule before: a 7th field in its sales, its own numbers)
old.g.s = [r + [r[1] < 1_000_000] for r in old.g.s]
old.g.__dict__.update(kind="Equipment", ln=5.0)
for k in ("_sl", "_ql"):
    old.g.__dict__.pop(k)
old = pickle.loads(pickle.dumps(old))
old.sale(e1["nqt"] + 1000, 2_300_000, "w", "e1")
m.sale(e1["nqt"] + 1000, 2_300_000, "w", "e1")
checks.append(("... a line saved under the rule before goes on the same", near(old.price(e1["nqt"] + 2000)["blend"], m.price(e1["nqt"] + 2000)["blend"], 1e-9), True))
# nothing is out for good: the price really falls
for i in range(12):
    T.sale(db, 100 + i, CAP, 700_000, seller=f"f{i}", stats=T.STATS, serial=f"f{i:015x}")
_, p2, _ = run()
checks.append(("twelve sales at 700,000: that is the sales median, none of them out", (round(p2["l_med"]), p2["l_med"] == p2["s_med"]), (700_000, True)))
# a state of the rule before
keys = [k for k, in st.execute("SELECT key FROM grp")]
want = {k: json.loads(st.execute("SELECT g FROM grp WHERE key = ?", (k,)).fetchone()[0]) for k in keys}
own = dict(st.execute("SELECT key, ql FROM quote"))
for k in keys:
    g = json.loads(json.dumps(want[k]))
    g["s"] = [r + [1] * (j % 3 == 0) for j, r in enumerate(g["s"])]
    for x in ("SL", "kL", "cL"):
        g.pop(x, None)
    g.update(SL=5.0, NL=3.0, NLt=g["Nt"], sf=5.5)
    st.execute("UPDATE grp SET g = ? WHERE key = ?", (json.dumps(g), k))
st.executescript("DELETE FROM meta WHERE k = 'cut'; INSERT INTO meta VALUES ('cheap', '1'); CREATE TABLE q2 (key TEXT PRIMARY KEY, pts TEXT, q REAL, n REAL, nt INTEGER) WITHOUT ROWID; "
                 "INSERT INTO q2 SELECT key, pts, q, n, nt FROM quote; DROP TABLE quote; ALTER TABLE q2 RENAME TO quote;")
checks.append(("a state no refresh with the cut has written: the pages read its plain median", (never_sold.read(st, lambda k: k != str(NEW))[0][6] == never_sold.read(st, lambda k: k != str(NEW))[0][1]), True))
st.close()
st = SF.open_state(os.path.join(TMP, "st"))
e3, p3, r3 = run()
now = {k: json.loads(g) for k, g in st.execute("SELECT key, g FROM grp")}
same = lambda k: ([now[k].get(x) for x in ("SL", "kL", "cL", "S", "N")] == [want[k].get(x) for x in ("SL", "kL", "cL", "S", "N")] and "NL" not in now[k]   # noqa: E731
                  and all(len(r) == 7 for r in now[k]["s"]))
checks.append(("a state of the rule before: its marks gone, both sides cut again, as a state that never had them", ([k for k in keys if not same(k)], dict(st.execute("SELECT key, ql FROM quote")) == own), ([], True)))
checks.append(("... the fair at its blend, not smoothed there from the old one", (e3["bl"] == e3["bl0"], SF.meta(st, "cut"), SF.meta(st, "cheap")), (True, 1.5, None)))
before = st.execute("SELECT key, g FROM grp ORDER BY key").fetchall()
run()
checks.append(("... once: the next run changes nothing", st.execute("SELECT key, g FROM grp ORDER BY key").fetchall() == before, True))

bad = 0
for name, got, want_ in checks:
    ok = got == want_
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want_}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
