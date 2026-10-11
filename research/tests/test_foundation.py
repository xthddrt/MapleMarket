"""Tests for research/mm_paths.py: the path settings (unchanged), the snapshot fingerprint and cache stamps
(code review 2.3) and the double-counted sales found by content (code review 1.7).

    .venv/bin/python research/tests/test_foundation.py        (standard library only; also runs under pytest)

The snapshot tests read central/research.db and central/research_s1.db read-only and are skipped when a
snapshot is missing. Nothing here prints a seller name.
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest

RESEARCH = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RESEARCH)
import mm_paths  # noqa: E402

REPO = os.path.dirname(RESEARCH)
CUR = os.path.join(REPO, "central", "research.db")
S1 = os.path.join(REPO, "central", "research_s1.db")


def _need(path):
    return unittest.skipUnless(os.path.exists(path), f"snapshot missing: {path}")


def _tiny_db(path, sales):
    """A minimal snapshot with the columns mm_paths reads. sales: tuples (id, kind, item_id, item_name, quantity,
    unit_price, bundle_size, seen_at, prev_listing_id)."""
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE scans (id INTEGER PRIMARY KEY, scanned_at TEXT NOT NULL, excluded TEXT);
        CREATE TABLE listings (id INTEGER PRIMARY KEY, scan_id INTEGER, quantity INTEGER, price INTEGER,
                               sold INTEGER NOT NULL);
        CREATE TABLE sales (id INTEGER PRIMARY KEY, kind TEXT NOT NULL, item_id INTEGER, item_name TEXT,
                            quantity INTEGER, unit_price INTEGER, bundle_size INTEGER, seen_at TEXT,
                            prev_listing_id INTEGER);
        CREATE TABLE corrections (machine TEXT, tbl TEXT, local_id INTEGER, col TEXT, value, was, note TEXT, at TEXT);
        INSERT INTO scans VALUES (1, '2026-10-10T01:00:00-06:00', NULL), (2, '2026-10-10T02:00:00-06:00', NULL);
        INSERT INTO listings VALUES (10, 1, 10, 309, 0), (11, 1, 2, 349, 0), (12, 2, 5, 100, 0);
    """)
    con.executemany("INSERT INTO sales VALUES (?,?,?,?,?,?,?,?,?)", sales)
    con.commit()
    con.close()


TWINS = [(1, "sold", 4010000, "Bronze Ore", 10, 309, 1, "2026-10-10T04:26:27-06:00", 10),
         (2, "sold", 4010000, "Bronze Ore", 10, 309, 1, "2026-10-10T05:54:54-06:00", 10),
         (3, "sold_on_first_sight", 1092012, "Battle Shield", 1, 15999, 1, "2026-10-10T05:00:00-06:00", None),
         (4, "partial", 4020006, "Topaz Ore", 2, 349, 1, "2026-10-10T04:26:27-06:00", 11)]


class Paths(unittest.TestCase):
    """The settings every module relies on behave as before (MM_DB / MM_WORK / MM_TAG / MM_LEAN)."""

    def _dump(self, **env):
        code = ("import sys, json; sys.path.insert(0, %r); import mm_paths as m; "
                "print(json.dumps([m.REPO, m.WORK, m.TAG, m.LEAN, m.DB, m.ro_uri(), m.work_dir('/d', 'q')]))"
                % RESEARCH)
        e = {k: v for k, v in os.environ.items() if not k.startswith("MM_")}
        e.update(env)
        return json.loads(subprocess.check_output([sys.executable, "-c", code], env=e, text=True))

    def test_defaults(self):
        self.assertEqual(self._dump(), [REPO, None, "", False, CUR, f"file:{CUR}?mode=ro", "/d"])

    def test_env(self):
        w = "/tmp/mm work"
        self.assertEqual(self._dump(MM_WORK=w, MM_LEAN="1", MM_TAG="s1"),
                         [REPO, w, "s1", True, w + "/research.db", "file:/tmp/mm%20work/research.db?mode=ro",
                          w + "/q"])
        self.assertEqual(self._dump(MM_DB=S1)[4], S1)

    @_need(S1)
    def test_last_scan(self):
        self.assertEqual(mm_paths.last_scan_jd(S1), 2461324.2639930556)   # the 2026-10-10 12:20 snapshot


class Fingerprint(unittest.TestCase):
    @_need(CUR)
    def test_stable_and_same_for_every_way_to_name_the_db(self):
        t = time.time()
        fp = mm_paths.fingerprint(CUR)
        dt = time.time() - t
        self.assertLess(dt, 10)
        self.assertEqual(json.loads(json.dumps(fp)), fp)                    # JSON-able as is
        self.assertEqual(mm_paths.fingerprint(mm_paths.ro_uri(CUR)), fp)
        con = sqlite3.connect(mm_paths.ro_uri(CUR), uri=True)
        try:
            self.assertEqual(mm_paths.fingerprint(con), fp)
        finally:
            con.close()
        self.assertEqual(fp["last_scan_jd"], mm_paths.last_scan_jd(CUR))
        self.assertEqual(fp["realpath"], os.path.realpath(CUR))
        for k in ("scans_n", "scans_max_id", "listings_n", "listings_max_id", "sales_n", "sales_max_id",
                  "lean", "keying", "fp_version", "corrections_n", "corrections_max_at"):
            self.assertIn(k, fp)
        self.assertEqual(fp["lean"], mm_paths.LEAN)
        print(f"\n  fingerprint(research.db) in {dt:.2f} s: scans {fp['scans_n']}/{fp['scans_max_id']}, "
              f"listings {fp['listings_n']}/{fp['listings_max_id']}, sales {fp['sales_n']}/{fp['sales_max_id']}")

    @_need(CUR)
    @_need(S1)
    def test_snapshots_lean_keying_differ(self):
        cur, s1 = mm_paths.fingerprint(CUR), mm_paths.fingerprint(S1)
        self.assertNotEqual(cur, s1)
        self.assertLess(s1["last_scan_jd"], cur["last_scan_jd"])
        self.assertNotEqual(mm_paths.fingerprint(S1, lean=True), mm_paths.fingerprint(S1, lean=False))
        self.assertNotEqual(mm_paths.fingerprint(S1, keying="v1"), s1)

    def test_detects_changes_in_place(self):
        """A listing or sale corrected without a new scan, a new exclusion or correction: a new fingerprint."""
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "snap.db")
            _tiny_db(p, TWINS)
            self.assertIsNone(mm_paths.fingerprint(p)["scans_complete_sum"])   # (a column the snapshot lacks)
            con = sqlite3.connect(p)
            con.executescript("""
                ALTER TABLE scans ADD COLUMN complete INTEGER; UPDATE scans SET complete = 1;
                ALTER TABLE listings ADD COLUMN item_id INTEGER; UPDATE listings SET item_id = 4010000;
                ALTER TABLE listings ADD COLUMN bundle_size INTEGER; UPDATE listings SET bundle_size = 1;
                ALTER TABLE sales ADD COLUMN sold_after TEXT; UPDATE sales SET sold_after = '2026-10-10T03:00:00-06:00';
                ALTER TABLE sales ADD COLUMN listing_id INTEGER; UPDATE sales SET listing_id = id + 100;""")
            con.commit()
            con.close()
            fp0 = mm_paths.fingerprint(p)
            self.assertEqual(fp0["auto_exclusions_n"], None)                 # (older snapshots lack tables)
            for sql in ("UPDATE listings SET price = 390 WHERE id = 10",
                        "UPDATE sales SET quantity = 9 WHERE id = 1",
                        "UPDATE sales SET item_id = 4010001 WHERE id = 1",
                        "UPDATE scans SET excluded = 'x' WHERE id = 2",
                        "INSERT INTO corrections VALUES ('m', 'listings', 1, 'price', 1, 2, '', '2026-10-11')",
                        # in-place edits that write no correction (verifier follow-up to review 2.3)
                        "UPDATE sales SET kind = 'sold_on_first_sight' WHERE id = 4",
                        "UPDATE sales SET sold_after = '2026-10-10T02:00:00-06:00' WHERE id = 1",
                        "UPDATE sales SET seen_at = '2026-10-10T04:26:28-06:00' WHERE id = 1",
                        "UPDATE sales SET prev_listing_id = 12 WHERE id = 4",
                        "UPDATE sales SET bundle_size = 2 WHERE id = 1",
                        "UPDATE listings SET item_id = 4010001 WHERE id = 10",
                        "UPDATE listings SET bundle_size = 10 WHERE id = 10",
                        "UPDATE scans SET complete = 0 WHERE id = 2"):
                q = os.path.join(d, "changed.db")
                shutil.copy(p, q)
                fq0 = mm_paths.fingerprint(q)
                self.assertEqual({k: v for k, v in fq0.items() if k != "realpath"},
                                 {k: v for k, v in fp0.items() if k != "realpath"})   # a copy: same data
                con = sqlite3.connect(q)
                con.execute(sql)
                con.commit()
                con.close()
                self.assertNotEqual(mm_paths.fingerprint(q), fq0, sql)
        finally:
            shutil.rmtree(d)

    def test_missing_db(self):
        with self.assertRaises(FileNotFoundError):
            mm_paths.fingerprint("/nonexistent/research.db")


class Stamps(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.fp = {"fp_version": 1, "realpath": "/x/research.db", "last_scan_jd": 2461324.480729167,
                   "sales_n": 49098, "lean": False, "keying": "v2"}

    def tearDown(self):
        shutil.rmtree(self.d)

    def test_roundtrip_and_mismatch(self):
        obj = os.path.join(self.d, "prepared.pkl")
        self.assertFalse(mm_paths.check_stamp(obj, self.fp))               # no cache
        with open(obj, "wb") as f:
            f.write(b"payload")
        self.assertFalse(mm_paths.check_stamp(obj, self.fp))               # an unstamped (old) cache
        self.assertIsNone(mm_paths.stamp_diff(obj, self.fp))
        sp = mm_paths.stamp_pickle(obj, self.fp)
        self.assertEqual(sp, obj + ".stamp.json")
        self.assertTrue(mm_paths.check_stamp(obj, self.fp))
        self.assertEqual(mm_paths.stamp_diff(obj, self.fp), {})
        other = dict(self.fp, sales_n=48207, lean=True)
        self.assertFalse(mm_paths.check_stamp(obj, other))
        self.assertEqual(set(mm_paths.stamp_diff(obj, other)), {"sales_n", "lean"})
        self.assertFalse(mm_paths.check_stamp(obj, dict(self.fp, extra=1)))  # a new field = a new fingerprint

    def test_cache_rewritten_after_its_stamp(self):
        obj = os.path.join(self.d, "events.pkl")
        with open(obj, "wb") as f:
            f.write(b"old")
        mm_paths.stamp_pickle(obj, self.fp)
        time.sleep(0.01)
        with open(obj, "wb") as f:
            f.write(b"new contents")
        self.assertFalse(mm_paths.check_stamp(obj, self.fp))
        self.assertIn("file", mm_paths.stamp_diff(obj, self.fp))

    def test_directory_cache_and_bad_stamp(self):
        obj = os.path.join(self.d, "cache")
        os.makedirs(obj)
        with self.assertRaises(FileNotFoundError):
            mm_paths.stamp_pickle(os.path.join(self.d, "nothing.pkl"), self.fp)
        mm_paths.stamp_pickle(obj, self.fp)
        self.assertTrue(mm_paths.check_stamp(obj, self.fp))
        with open(obj + ".stamp.json", "w") as f:
            f.write("{not json")
        self.assertFalse(mm_paths.check_stamp(obj, self.fp))

    @_need(S1)
    def test_real_fingerprint_roundtrip(self):
        obj = os.path.join(self.d, "quote_events.pkl.s1")
        with open(obj, "wb") as f:
            f.write(b"x")
        mm_paths.stamp_pickle(obj, mm_paths.fingerprint(S1))
        self.assertTrue(mm_paths.check_stamp(obj, mm_paths.fingerprint(mm_paths.ro_uri(S1))))
        if os.path.exists(CUR):
            self.assertFalse(mm_paths.check_stamp(obj, mm_paths.fingerprint(CUR)))


class DuplicateSales(unittest.TestCase):
    @_need(S1)
    def test_s1(self):
        """research_s1.db: the misread-seller pair, the ids the code hardcoded until now."""
        self.assertEqual(mm_paths.duplicate_sales(S1, expect=2), [46676, 46677])

    @_need(CUR)
    def test_current(self):
        """research.db: the same two sales (listing and scan ids are not renumbered, sale ids are); 46676/46677
        are genuine first-sight sales there and must stay."""
        drop = mm_paths.duplicate_sales(CUR, expect=2)
        con = sqlite3.connect(mm_paths.ro_uri(CUR), uri=True)
        try:
            rows = con.execute(f"SELECT id, kind, item_name, quantity, unit_price, scan_id, prev_listing_id "
                               f"FROM sales WHERE id IN ({','.join('?' * len(drop))}) ORDER BY id", drop).fetchall()
            keep = con.execute("SELECT id, kind, item_name, unit_price, prev_listing_id FROM sales "
                               "WHERE id IN (46676, 46677) ORDER BY id").fetchall()
        finally:
            con.close()
        print(f"\n  research.db drops {drop}: {[r[2:5] for r in rows]}")
        self.assertEqual([(r[2], r[3], r[4], r[5], r[6]) for r in rows],
                         [("Bronze Ore", 10, 309, 12621, 66533), ("Topaz Ore", 2, 349, 12621, 66536)])
        if mm_paths.fingerprint(CUR)["sales_max_id"] == 49104:          # the 2026-10-10 17:32 snapshot
            self.assertEqual(drop, [26087, 26088])
            self.assertEqual(keep, [(46676, "sold_on_first_sight", "Battle Shield", 15999, None),
                                    (46677, "sold_on_first_sight", "Brown Doroness Robe", 7999, None)])
        self.assertFalse({46676, 46677} & set(drop))

    def test_rules(self):
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "a.db")
            _tiny_db(p, TWINS)
            self.assertEqual(mm_paths.duplicate_sales(p), [2])                # later twin dropped
            with self.assertRaises(AssertionError):
                mm_paths.duplicate_sales(p, expect=3)
            # the earliest by seen_at is kept even when its id is higher; ties go to the lower id
            p2 = os.path.join(d, "b.db")
            _tiny_db(p2, [(7, "sold", 4010000, "Bronze Ore", 10, 309, 1, "2026-10-10T04:00:00-06:00", 10),
                          (5, "sold", 4010000, "Bronze Ore", 10, 309, 1, "2026-10-10T05:00:00-06:00", 10),
                          (9, "sold", 4010000, "Bronze Ore", 10, 309, 1, "2026-10-10T04:00:00-06:00", 10),
                          (8, "partial", 4020006, "Topaz Ore", 2, 349, 1, "2026-10-10T03:00:00-06:00", 11),
                          (6, "partial", 4020006, "Topaz Ore", 2, 349, 1, "2026-10-10T03:00:00-06:00", 11)])
            self.assertEqual(mm_paths.duplicate_sales(p2, expect=3), [5, 8, 9])
            # a repeat that is not a plain copy (different quantity or price) fails loudly
            for bad in ((2, "sold", 4010000, "Bronze Ore", 9, 309, 1, "2026-10-10T05:54:54-06:00", 10),
                        (2, "sold", 4010000, "Bronze Ore", 10, 319, 1, "2026-10-10T05:54:54-06:00", 10),
                        (2, "sold", 4010001, "Bronze Ore", 10, 309, 1, "2026-10-10T05:54:54-06:00", 10)):
                p3 = os.path.join(d, f"c{bad[4]}{bad[5]}{bad[2]}.db")
                _tiny_db(p3, [TWINS[0], bad])
                with self.assertRaises(AssertionError):
                    mm_paths.duplicate_sales(p3)
            p4 = os.path.join(d, "none.db")
            _tiny_db(p4, [TWINS[0], TWINS[2], TWINS[3]])
            self.assertEqual(mm_paths.duplicate_sales(p4, expect=0), [])
        finally:
            shutil.rmtree(d)


if __name__ == "__main__":
    unittest.main(verbosity=2)
