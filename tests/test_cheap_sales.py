"""Giveaways out of THE fair's sales median (owner, 2026-12-24: "We use the 80% and chance line and anything below that we don't
include in sales median", for the list price only, held items as any other; OWNER_DECISIONS 328; pricing.cheap_line).

Through the server's refresh (research/lean/sales_fair.run) on made-up sales and offers in a temp folder, a cap like the Black
Napoleon of that day (sales at 2.1M to 2.5M, offers at 2.5M; then 418,888 and 650,000):
  - the fair, what our store lists at, stays; the sales median we buy by, the bid and the chance count every sale, as before
  - a sale over the line counts everywhere; one that came before 5 sales of an item too
  - the traders price it the same from the buyers' table (equip_feed.price), the chart's replay (buy_level.Copy) as well
  - an item and a held item by the same line
  - a state from before the rule: its kept sales marked once, the fair started again at the blend
Ends with "FAILURES: n".

    python tests/test_cheap_sales.py
"""
import json
import math
import os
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
import feed as FEED  # noqa: E402,F401
import pricing as P  # noqa: E402
import sales_fair as SF  # noqa: E402

TMP, lg, checks = tempfile.mkdtemp(), math.log10, []
near = lambda a, b, tol=0.002: abs(a / b - 1) <= tol   # noqa: E731
CAP, ORE, RING, CK = 1002000, 4000000, 1112223, EF.copy_key(T.STATS)
db = T.make_db(os.path.join(TMP, "c.db"))
db.execute("INSERT INTO game_items (item_id, name, category, is_cash, max_stack) VALUES (?, 'Ring', 'Equip', 1, '1')", (RING,))
CAPS = (2_100_000, 2_300_000, 2_500_000, 2_200_000, 2_400_000, 2_333_333)
for i, p in enumerate(CAPS):
    T.listing(db, i, CAP, 2_500_000, f"q{i}", T.STATS, f"a{i:015x}")
    T.sale(db, i, CAP, p, seller=f"y{i}", stats=T.STATS, serial=f"b{i:015x}")
    for item, x in ((ORE, 100_000), (RING, 8_000_000)):
        T.listing(db, i, item, x * 1.1, f"r{i}", None, None)
        T.sale(db, i, item, x + i, seller=f"z{i}")
st, out = SF.open_state(os.path.join(TMP, "st")), os.path.join(TMP, "out")
quiet = lambda m: None   # noqa: E731


def run():
    SF.run(db, st, out, log=quiet)
    eq = json.load(open(os.path.join(out, "equip_deviation_web", "equip_feed.json")))["items"][str(CAP)][CK]
    return eq, EF.price(eq, None, None, now_ms=eq["nt"], min_n=1), T.rows(out)


e0, p0, r0 = run()
line = 10 ** P.cheap_line("Equipment", lg(p0["s_med"]), e0["ns"], lg(e0["q"]), e0["nq"], 6)
checks.append(("the line: 0.80 x the lower median x the chance it sells", near(line, 0.8 * p0["fair_formula"] * p0["chance"]), True))
checks.append(("... none for a copy never sold, nor for an item under 5 sales",
               (P.cheap_line("Equipment", None, 0, 6.0, 5, 0), P.cheap_line("Scroll", 5.0, 4, None, 0, 4), P.cheap_line("Scroll", 5.0, 5, None, 0, 5) is None),
               (None, None, False)))
# the two giveaways of 2026-12-24, a refresh each
T.sale(db, 40, CAP, 418_888, seller="g1", stats=T.STATS, serial=f"c{1:015x}")
e1, p1, _ = run()
T.sale(db, 60, CAP, 650_000, seller="g2", stats=T.STATS, serial=f"c{2:015x}")
for item, x in ((ORE, 100_000), (RING, 8_000_000)):
    T.sale(db, 60, item, x * 0.3, seller="g3")
    T.sale(db, 61, item, x * 0.3, seller="g4")
    T.sale(db, 62, item, x * 0.3, seller="g5")
e2, p2, r2 = run()
checks.append(("two giveaways: the fair stays, the sales median we buy by falls to one of them, as before",
               (near(p2["blend"], p0["blend"], 0.02), round(p2["s_med"]), round(p2["fair_formula"]) == round(p2["s_med"])), (True, 650_000, True)))
plain = {k: v for k, v in e2.items() if k not in ("nl", "nlt")}
plain["s"] = [r[:4] for r in e2["s"]]
pp = EF.price(plain, None, None, now_ms=e2["nt"], min_n=1)
checks.append(("... the bid, the chance and the sales N as if every sale counted",
               (p2["bid"], p2["chance"], p2["s_n"], p2["n"]), (pp["bid"], pp["chance"], pp["s_n"], 8)))
checks.append(("... the table marks them, and them alone", [r[0] for r in e2["s"] if len(r) > 4], [418_888, 650_000]))
checks.append(("... the fair's own median and N: the six ordinary sales'",
               (near(p2["l_med"], p0["s_med"], 1e-6), p2["l_used"], round(p2["l_n"], 1)), (True, 6, round(p0["s_n"] * 0.5 ** ((e2["nt"] - e0["nt"]) / 864e5), 1))))
for item, kind in ((ORE, "Etc"), (RING, "NX")):
    a, b = r0[str(item)], r2[str(item)]
    checks.append((f"item {item} ({kind}{', held' if item == RING else ''}), three sales at 30%: its fair stays, its sales median doesn't",
                   (near(b["fair"], a["fair"], 0.02), b["s_med"] < 0.5 * a["s_med"], b["l_out"], near(b["l_med"], a["s_med"], 0.01)), (True, True, 3, True)))
    fr = {x["item_id"]: x for x in FEED.build(db, st, os.path.join(out, "fair_web"))["items"]}[item]
    checks.append(("... what we buy on is the lower median, what our store lists at the fair", (near(fr["fair"], b["s_med"], 0.01), near(fr["blend"], b["fair"], 0.01)), (True, True)))
# a sale over the line counts everywhere
T.sale(db, 80, CAP, 1_900_000, seller="n1", stats=T.STATS, serial=f"d{1:015x}")
e3, p3, _ = run()
checks.append(("a sale at 1.9M, over the line of then: not marked, in the fair's median", ([r[0] for r in e3["s"] if len(r) > 4], p3["l_used"]), ([418_888, 650_000], 7)))
# the chart's replay: the same fair and level as the table's
info = {"item_id": CAP, "group": "Equipment", "fair_kind": "Equipment", "first_seen_ms": None}
ev = []
for r in e3["s"]:
    ev.append((r[3], 0, "sale", float(r[0]), r[1], r[2], None))
for t, rid, lp in json.loads(st.execute("SELECT pts FROM quote WHERE key = ?", (f"{CAP}|{CK}",)).fetchone()[0]):
    ev.append((t, 1, "quote", rid, lp))
ev.sort(key=lambda x: x[:2])
m = B.Copy(info, CK)
pts, at = B.replay(m, ev, e3["nt"] + 1)
v = m.price(e3["nt"])
checks.append(("the chart's replay: the same sales marked, the same fair (unsmoothed) and lower median",
               ([round(r[1]) for r in m.g.s if r[6]], near(v["blend"], e3["bl0"]), round(v["fair_formula"])), ([418_888, 650_000], True, round(p3["fair_formula"]))))
import pickle  # noqa: E402
old = pickle.loads(pickle.dumps(m))
old.g.s = [r[:6] for r in old.g.s]
for k in ("kind", "ln"):
    old.g.__dict__.pop(k, None)
old = pickle.loads(pickle.dumps(old))
checks.append(("... a line saved before the rule: its kept sales marked as it is read", [round(r[1]) for r in old.g.s if r[6]], [418_888, 650_000]))
# a state from before the rule: no marks, its fair pulled down
g = json.loads(st.execute("SELECT g FROM grp WHERE key = ?", (f"{CAP}|{CK}",)).fetchone()[0])
g["s"] = [r[:7] for r in g["s"]]
g["sf"] = lg(1_400_000)
for k in ("SL", "NL", "NLt"):
    g.pop(k)
st.execute("UPDATE grp SET g = ? WHERE key = ?", (json.dumps(g), f"{CAP}|{CK}"))
st.execute("DELETE FROM meta WHERE k = 'cheap'")
e4, p4, _ = run()
checks.append(("a state from before the rule: marked once, the fair at its blend again, not smoothed up from the old one",
               ([r[0] for r in e4["s"] if len(r) > 4], near(p4["blend"], p3["l_med"], 0.1), e4["bl"] == e4["bl0"]), ([418_888, 650_000], True, True)))
before = st.execute("SELECT g FROM grp WHERE key = ?", (f"{CAP}|{CK}",)).fetchone()[0]
run()
checks.append(("... once: the next run changes nothing", st.execute("SELECT g FROM grp WHERE key = ?", (f"{CAP}|{CK}",)).fetchone()[0] == before, True))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
