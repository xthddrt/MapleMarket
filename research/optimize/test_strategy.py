"""Tests of the Scalp strategy module and the web exporters' shared helpers (code review items 2, 4, 12 OPT-7, 14,
19, 21, 23, 27). Standard unittest (no pytest needed):

    .venv/bin/python research/optimize/test_strategy.py [-v]
    SCALP_WEB=central/scalp_web .venv/bin/python research/optimize/test_strategy.py   (also checks an export folder)

Read-only on the snapshot; temporary files only in a temporary folder.
"""
import json
import math
import os
import random
import shutil
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "backtest"))
import strategy as ST  # noqa: E402
import export_web as W  # noqa: E402


def lp_edge(times, ids, prices, qtys, fairs, fee=W.FEE):
    """The market edge as a linear program (bipartite b-matching: integral), the reference for round_trips."""
    from scipy.optimize import linprog
    order = sorted(range(len(times)), key=lambda i: (times[i], ids[i]))
    pos = {i: k for k, i in enumerate(order)}
    ok = [i for i in range(len(times)) if math.isfinite(fairs[i]) and math.isfinite(prices[i]) and qtys[i] > 0]
    buys = [i for i in ok if prices[i] < fairs[i] * (1 - W.AT_FAIR)]       # (a sale at fair is neither)
    sells = [i for i in ok if prices[i] > fairs[i] * (1 + W.AT_FAIR)]
    pairs = [(b, s, prices[s] * (1 - fee) - prices[b]) for b in buys for s in sells
             if pos[b] < pos[s] and prices[s] * (1 - fee) - prices[b] > 0]
    if not pairs:
        return 0.0
    idx = {i: k for k, i in enumerate(buys + sells)}
    A = np.zeros((len(idx), len(pairs)))
    for j, (b, s, _) in enumerate(pairs):
        A[idx[b], j] = A[idx[s], j] = 1
    cap = [qtys[i] for i in buys + sells]
    r = linprog([-g for *_, g in pairs], A_ub=A, b_ub=cap, bounds=(0, None), method="highs")
    assert r.status == 0, r.message
    return -r.fun


def greedy_edge(times, ids, prices, qtys, fairs, fee=W.FEE):
    """The earlier greedy market edge (cheapest pile unit first, never re-assigned): a lower bound."""
    import heapq
    order = sorted(range(len(times)), key=lambda i: (times[i], ids[i]))
    pile, edge = [], 0.0
    for i in order:
        p, n, f = prices[i], qtys[i], fairs[i]
        if not (math.isfinite(f) and math.isfinite(p)) or n <= 0:
            continue
        if p < f:
            heapq.heappush(pile, [p, float(n)])
        elif p > f:
            left = float(n)
            while left > 0 and pile and p * (1 - fee) - pile[0][0] > 0:
                m = min(left, pile[0][1])
                edge += m * (p * (1 - fee) - pile[0][0])
                left -= m
                pile[0][1] -= m
                if pile[0][1] <= 0:
                    heapq.heappop(pile)
    return edge


class RoundTrips(unittest.TestCase):
    def test_sale_at_fair_is_neither_side(self):
        """A sale priced at fair (up to float noise) is not a buy below fair nor a sell above it."""
        f = 15000.0
        for noise in (-1e-11, 0.0, 1e-11):
            e = W.round_trips([1, 2], [1, 2], [15000.0, 16000.0], [1, 1], [f * (1 + noise), f])[0]
            self.assertEqual(e, 0.0, noise)
        self.assertGreater(W.round_trips([1, 2], [1, 2], [14000.0, 16000.0], [1, 1], [f, f])[0], 0.0)

    def test_toy_takeover(self):
        # buy 1 @1, a sale @3, then a sale @100: greedy matches 1 -> 3; the best is 1 -> 100
        e, u, mq, me = W.round_trips([1, 2, 3], [1, 2, 3], [1.0, 3.0, 100.0], [1, 1, 1], [2.0, 2.0, 2.0])
        self.assertAlmostEqual(e, 100 * 0.97 - 1)
        self.assertAlmostEqual(u, 1)
        self.assertEqual([round(x, 9) for x in mq], [1, 0, 1])          # the 3-sale gave its unit to the 100-sale
        self.assertAlmostEqual(sum(me), e)
        self.assertAlmostEqual(greedy_edge([1, 2, 3], [1, 2, 3], [1.0, 3.0, 100.0], [1, 1, 1], [2.0] * 3), 3 * 0.97 - 1)

    def test_random_against_lp(self):
        rnd = random.Random(7)
        worse = 0
        for case in range(300):
            n = rnd.randint(1, 14)
            t = sorted(rnd.random() for _ in range(n))
            p = [rnd.choice([rnd.uniform(50, 100), rnd.uniform(100, 200)]) for _ in range(n)]
            q = [rnd.choice([1, 1, 2, 3, 10]) for _ in range(n)]
            f = [rnd.choice([100.0, 90.0, 120.0, float("nan")]) for _ in range(n)]
            e, u, mq, me = W.round_trips(t, list(range(n)), p, q, f)
            self.assertAlmostEqual(e, lp_edge(t, list(range(n)), p, q, f), places=6, msg=f"case {case}")
            self.assertAlmostEqual(sum(me), e, places=6)
            self.assertTrue(all(x >= -1e-9 for x in mq))
            self.assertTrue(all(mq[i] <= q[i] + 1e-9 for i in range(n)))
            g = greedy_edge(t, list(range(n)), p, q, f)
            self.assertLessEqual(g, e + 1e-9)
            worse += g < e - 1e-9
        self.assertGreater(worse, 0)   # the greedy is beaten somewhere

    @unittest.skipUnless(os.environ.get("SCALP_WEB"), "set SCALP_WEB=<export folder> to check its item files")
    def test_export_folder_against_lp(self):
        """On a real export: each item's market edge (from its own sales and fair values) equals the LP's."""
        folder = os.environ["SCALP_WEB"]
        d = json.load(open(os.path.join(folder, "items.json")))
        w0, w1 = d["meta"]["window_ms"]
        rows = sorted(d["items"], key=lambda r: -(r["mkt_edge"] or 0))[:40]
        rows += random.Random(3).sample(d["items"], 40)
        for r in rows:
            s = json.load(open(os.path.join(folder, "item", W.item_file(r["key"]) + ".json")))["s"]
            s = [x for x in s if w0 <= x[0] <= w1]
            args = ([x[0] for x in s], list(range(len(s))), [float(x[2]) for x in s], [x[3] for x in s],
                    [float("nan") if x[5] is None else float(x[5]) for x in s])
            e = W.round_trips(*args)[0]
            self.assertAlmostEqual(e, lp_edge(*args), delta=1e-6 * max(1.0, e), msg=r["key"])
            # and the published file reproduces the exported number (fair is stored with enough digits that no
            # sale priced at fair flips side; verifier follow-up to review 4.3)
            self.assertAlmostEqual(e, r["mkt_edge"] or 0.0, delta=max(1.0, 1e-6 * abs(e)), msg=r["key"])

    @unittest.skipUnless(os.environ.get("SCALP_WEB"), "set SCALP_WEB=<export folder> to check its item files")
    def test_export_folder_edge_total(self):
        """Every item's market edge recomputed from its published file equals the exported mkt_edge."""
        folder = os.environ["SCALP_WEB"]
        d = json.load(open(os.path.join(folder, "items.json")))
        w0, w1 = d["meta"]["window_ms"]
        bad = []
        for r in d["items"]:
            s = json.load(open(os.path.join(folder, "item", W.item_file(r["key"]) + ".json")))["s"]
            s = [x for x in s if w0 <= x[0] <= w1]
            e = W.round_trips([x[0] for x in s], list(range(len(s))), [float(x[2]) for x in s], [x[3] for x in s],
                              [float("nan") if x[5] is None else float(x[5]) for x in s])[0]
            if abs(e - (r["mkt_edge"] or 0.0)) > max(1.0, 1e-6 * abs(e)):
                bad.append((r["key"], e, r["mkt_edge"]))
        self.assertEqual(bad, [])


@unittest.skipUnless(os.environ.get("SCALP_WEB") and os.environ.get("BACKTEST_WEB"), "set SCALP_WEB and BACKTEST_WEB")
class TabsAgree(unittest.TestCase):
    def test_backtest_is_the_scalp_recent_window(self):
        """The Backtest tab (export_web --source scalp) and the Scalp tab's recent window are the same run."""
        a = json.load(open(os.path.join(os.environ["SCALP_WEB"], "items.json")))
        b = json.load(open(os.path.join(os.environ["BACKTEST_WEB"], "items.json")))
        self.assertEqual(a["meta"]["snapshot_ms"], b["meta"]["snapshot_ms"])
        rec = next(w for w in a["meta"]["windows"] if w["name"] == "recent")
        self.assertEqual(b["meta"]["window_ms"], [rec["start_ms"], rec["end_ms"]])
        sa = {r["key"]: r for r in a["items"]}
        n = 0
        for r in b["items"]:
            if r.get("buys"):
                n += 1
                self.assertAlmostEqual(r["J"], sa[r["key"]]["J_recent"], delta=max(1.0, 1e-6 * abs(r["J"])), msg=r["key"])
        self.assertGreater(n, 0)


class Store(unittest.TestCase):
    def test_tie_break_is_causal(self):
        """Entries starting at the same instant go in (time, key, lot) order, whatever their end time or J."""
        c = [ST.Cand("piece", "b", "b#1", 100.0, [(1.0, 2.0)], (1.0, "b", "b#1")),
             ST.Cand("piece", "a", "a#1", -5.0, [(1.0, 9.0)], (1.0, "a", "a#1"))]
        J, per = ST.store_fcfs(c, {"a", "b"}, slots=1)
        self.assertEqual(per, {"a": -5.0})                 # 'a' first by key, though it ends later and earns less
        J2, per2 = ST.store_fcfs(list(reversed(c)), {"a", "b"}, slots=1)
        self.assertEqual(per2, per)

    def _frames(self, units=1.0, sold=0.0):
        buys = pd.DataFrame(dict(key=["k"], lot_id=["k#1"], t=[1.0], units=[units], price_each=[100.0]))
        fills = pd.DataFrame(dict(lot_id=["k#1"], t_credit=[1.5], units=[sold], pnl=[10.0 * sold]))
        return buys, (fills if sold else fills.iloc[0:0])

    def test_nan_mark_is_a_full_loss(self):
        b, f = self._frames()
        c = ST.candidates(b, f, {"k": float("nan")}, set(), t_end=2.0)
        self.assertEqual(len(c), 1)
        self.assertAlmostEqual(c[0].J, -100.0)              # min(0, 0 - cost): was min(0, nan) = 0 (free)
        self.assertEqual(c[0].iv, [(1.0, 2.0)])
        c = ST.candidates(b, f, {"k": 80.0}, set(), t_end=2.0)
        self.assertAlmostEqual(c[0].J, -20.0)

    def test_a_stack_takes_a_slot_per_stack(self):
        """150 units of an item stacking to 100 hold 2 slots (owner, 2026-10-11): they don't fit 1 slot."""
        buys = pd.DataFrame(dict(key=["k"], lot_id=["k#1"], t=[1.0], units=[150.0], price_each=[100.0]))
        c = ST.candidates(buys, pd.DataFrame(dict(lot_id=[], t_credit=[], units=[], pnl=[])), {"k": 120.0}, {"k"},
                          t_end=2.0, limits={"k": 100})
        self.assertEqual(sorted(c[0].iv), [(1.0, 2.0), (1.0, 2.0)])   # 2 slot-days
        self.assertEqual(ST.store_fcfs(c, {"k"}, slots=1), (0.0, {}))
        self.assertAlmostEqual(ST.store_fcfs(c, {"k"}, slots=2)[0], 150 * 20.0)

    def test_sales_free_stack_slots_and_lots_merge(self):
        """Lots of one item merge into its stacks; units sold free their slot for a later buy, not an earlier one."""
        buys = pd.DataFrame(dict(key=["k", "k"], lot_id=["k#1", "k#2"], t=[1.0, 1.2], units=[60.0, 60.0],
                                 price_each=[100.0, 100.0]))
        fills = pd.DataFrame(dict(lot_id=["k#1"], t_credit=[1.5], units=[60.0], pnl=[600.0]))
        c = ST.candidates(buys, fills, {"k": 100.0}, {"k"}, t_end=2.0, limits={"k": 100})
        self.assertEqual(sorted(iv for x in c for iv in x.iv), [(1.0, 2.0), (1.2, 1.5)])   # 120 units: 2 slots, then 1
        piece = lambda t: ST.Cand("piece", "p", f"p@{t}", 5.0, [(t, 2.0)], (t, "p", f"p@{t}"))
        self.assertEqual(ST.store_fcfs(c + [piece(1.4)], {"k", "p"}, slots=2)[1].get("p"), None)   # 2 slots taken
        self.assertEqual(ST.store_fcfs(c + [piece(1.6)], {"k", "p"}, slots=2)[1].get("p"), 5.0)    # one freed at 1.5

    def test_piece_lot_never_stacks(self):
        b, f = self._frames(units=3.0)
        with self.assertRaises(AssertionError):
            ST.candidates(b, f, {"k": 90.0}, set(), t_end=2.0)
        c = ST.candidates(b, f, {"k": 90.0}, {"k"}, t_end=2.0)   # stackable: fine
        self.assertEqual(c[0].kind, "stack")

    def test_rank_and_pass(self):
        c = [ST.Cand("piece", "x", "x#1", 50.0, [(0.0, 1 / 24)], (0.0, "x", "x#1")),
             ST.Cand("piece", "y", "y#1", 60.0, [(0.0, 2 / 24)], (0.0, "y", "y#1")),
             ST.Cand("piece", "z", "z#1", -1.0, [(0.0, 1 / 24)], (0.0, "z", "z#1"))]
        self.assertEqual([k for _, k, _, _ in ST.rank_items(c)], ["x", "y"])
        self.assertTrue(ST.passes([1.0, 1.0], 10_000))
        self.assertFalse(ST.passes([1.0, -1.0], 50_000))
        self.assertFalse(ST.passes([1.0, 1.0], 9_999))


class Kinds(unittest.TestCase):
    def test_stackable_rule(self):
        import sqlite3
        import engine
        con = sqlite3.connect(engine.DB_URI, uri=True)
        ids = dict(con.execute("SELECT name, item_id FROM game_items WHERE name IN ('Item Megaphone', 'Safety Charm')"))
        one = [str(i) for (i,) in con.execute(
            "SELECT item_id FROM game_items WHERE category IN ('Etc','Use','Setup') AND max_stack = 1 AND item_id NOT IN "
            "(SELECT item_id FROM listings WHERE quantity > 1 AND item_id IS NOT NULL) LIMIT 3")]
        equip = [str(i) for (i,) in con.execute(
            "SELECT DISTINCT l.item_id FROM listings l JOIN game_items g ON g.item_id = l.item_id "
            "WHERE g.category = 'Equip' LIMIT 20")]
        con.close()
        keys = [str(v) for v in ids.values()] + one + equip
        s = ST.stackable(keys)
        for name, i in ids.items():                       # Cash, max_stack NULL, but listed 12 to a slot
            self.assertIn(str(i), s, name)
        self.assertFalse(set(one) & s)                     # max_stack 1 and never seen stacked
        self.assertFalse(set(equip) & s)


class FillTables(unittest.TestCase):
    """The A_rank table rules (verifier follow-up to review 1.1): coverage / censoring in fill_check, and the engine's
    strict refusals (an unusable table, another snapshot's, one without the rules, a thin bin the run reaches)."""

    @staticmethod
    def _table(**kw):
        import engine
        import mm_paths
        t = dict(fit_version=2, valid=True, reason=None, k_def=engine.K_DEF, bins=list(engine.K_BINS),
                 labels=list(engine.K_LABELS), p=[0.2, 0.15, 0.1, 0.08, 0.05, 0.02], se=[0.01] * 6,
                 n_intervals=[300] * 6, min_bin=100, cutoff=engine.T_START, book_age_h=3.0, valid_until="hard",
                 fingerprint={"realpath": os.path.realpath(mm_paths.DB)})
        t.update(kw)
        return t

    def _check(self, table, **cfg):
        import engine
        c = dict(engine.DEFAULT, fill="A_rank", fill_table=table, fair="blend", buy_start=engine.T_START)
        c.update(cfg)
        return engine.check_config({"key_start": engine.T_START - 1}, c)

    def test_strict_refusals(self):
        import engine
        self._check(self._table())                                            # a good table passes
        with self.assertRaises(engine.FillTableUnusable):
            self._check(self._table(valid=False, reason="no full-coverage hours", p=[None] * 6))
        with self.assertRaisesRegex(ValueError, "not on this run's snapshot"):
            self._check(self._table(fingerprint={"realpath": "/elsewhere/research_s1.db"}))
        self._check(self._table(fingerprint={"realpath": "/elsewhere/research_s1.db"}), fill_table_strict=False)
        with self.assertRaisesRegex(ValueError, "fit_version"):
            self._check(self._table(fit_version=1))
        with self.assertRaisesRegex(ValueError, "after buy_start"):
            self._check(self._table(cutoff=engine.T_START + 0.01))

    def test_thin_bin_reached(self):
        import engine

        class Lot:
            def __init__(self, ks):
                self.epochs = [{"k_cheaper": k} for k in ks]
        t = self._table(n_intervals=[300, 300, 40, 300, 300, 2])
        self.assertEqual(engine.thin_bins_reached(t, [Lot([0, 1, 7])]), [])
        self.assertEqual(engine.thin_bins_reached(t, [Lot([0]), Lot([3, 25])]), ["3-4", "20+"])

    def test_coverage_and_censoring(self):
        import sqlite3
        import fill_check as FC
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "tiny.db")
            con = sqlite3.connect(p)
            con.execute("CREATE TABLE scans (id INTEGER PRIMARY KEY, scanned_at TEXT, excluded TEXT)")
            rows = [(f"2026-10-10T10:{m:02d}:{sec:02d}+00:00", None) for m in range(60) for sec in range(0, 60, 2)]
            rows += [(f"2026-10-10T11:{m:02d}:00+00:00", None) for m in range(60)]      # 60 scans: a pilot hour
            rows += [(f"2026-10-10T12:{m:02d}:{sec:02d}+00:00", "x") for m in range(60) for sec in range(0, 60, 2)]
            con.executemany("INSERT INTO scans (scanned_at, excluded) VALUES (?, ?)", rows)
            con.commit()
            con.close()
            uri = f"file:{p}?mode=ro"
            h10 = int(sqlite3.connect(":memory:").execute("SELECT julianday('2026-10-10T10:30:00+00:00')").fetchone()[0] * 24)
            end = (h10 + 3) / 24
            self.assertEqual(FC.full_hours(end, 1000, uri), {h10})           # 1,800 scans; 60; excluded ones skipped
            self.assertEqual(FC.full_hours((h10 + 0.5) / 24, 1000, uri), set())  # an hour counts once it has ended
            inside = FC._in_hours([(h10 + 0.1) / 24, (h10 + 0.9) / 24], [(h10 + 0.8) / 24, (h10 + 1.2) / 24], {h10})
            self.assertEqual(inside.tolist(), [True, False])                 # the second runs into the pilot hour
        finally:
            shutil.rmtree(d)


class Publish(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.out = os.path.join(self.d, "web")
        os.makedirs(os.path.join(self.out, "item"))
        W.write_json(os.path.join(self.out, "items.json"), {"meta": {"generated_ms": 1}, "items": []})

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def _write(self, gen, file_gen=None, fail=False):
        def w(tmp):
            W.write_json(os.path.join(tmp, "item", "123.json"), {"generated_ms": file_gen or gen, "key": "123"})
            W.write_json(os.path.join(tmp, "items.json"), {"meta": {"generated_ms": gen}, "items": [{"key": "123"}]})
            if fail:
                raise SystemExit("check failed")
            return gen
        return w

    def test_publish_and_failures(self):
        self.assertEqual(W.publish(self.out, "dir", self._write(5)), 5)
        self.assertEqual(json.load(open(os.path.join(self.out, "items.json")))["meta"]["generated_ms"], 5)
        with self.assertRaises(SystemExit):              # a failed check: the published folder stays
            W.publish(self.out, "dir", self._write(6, fail=True))
        with self.assertRaises(AssertionError):          # an item file from another export
            W.publish(self.out, "dir", self._write(7, file_gen=3))
        self.assertEqual(json.load(open(os.path.join(self.out, "items.json")))["meta"]["generated_ms"], 5)
        self.assertEqual(sorted(os.listdir(self.d)), ["web"])     # no temporary folder left

    def test_link_swap_and_leftovers(self):
        dead = 999_999                                   # (no such pid)
        os.makedirs(os.path.join(self.d, f"web.tmp{dead}"))
        os.symlink("x", os.path.join(self.d, f".web.link{dead}"))
        mine = os.path.join(self.d, f"web.tmp{os.getpid()}x")      # not a leftover name: kept
        os.makedirs(mine)
        W.publish(self.out, "link", self._write(8))
        self.assertTrue(os.path.islink(self.out))
        names = sorted(os.listdir(self.d))
        self.assertNotIn(f"web.tmp{dead}", names)
        self.assertNotIn(f".web.link{dead}", names)
        self.assertIn(os.path.basename(mine), names)
        W.publish(self.out, "link", self._write(9))
        self.assertEqual(json.load(open(os.path.join(self.out, "items.json")))["meta"]["generated_ms"], 9)
        self.assertEqual(sum(n.startswith("web.v") for n in os.listdir(self.d)), 2)   # current + the one before


class Pieces(unittest.TestCase):
    def test_piecewise_fair(self):
        import export_scalp as E

        class M:
            def __init__(self, v):
                self.v = v

            def predict(self, key, t):
                return np.full(len(t), self.v), np.full(len(t), 0.1)

            def path(self, key, a, b, step_min=5):
                t = np.arange(a, b, step_min / 1440)
                return pd.DataFrame(dict(t=t, fair_log10=self.v, sigma_log10=0.1))
        pw = E.Piecewise([(1.0, M(2.0)), (2.0, M(3.0))])
        f, _ = pw.predict("k", [0.5, 1.5, 1.999, 2.0, 2.5])
        self.assertEqual(list(f), [2.0, 2.0, 2.0, 3.0, 3.0])
        p = pw.path("k", 0.9, 2.5, step_min=60)
        self.assertTrue((p[p.t < 2.0].fair_log10 == 2.0).all() and (p[p.t >= 2.0].fair_log10 == 3.0).all())
        self.assertTrue(p.t.is_monotonic_increasing)


if __name__ == "__main__":
    unittest.main()
